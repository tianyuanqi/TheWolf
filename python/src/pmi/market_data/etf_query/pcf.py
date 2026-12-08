"""深市申赎清单。按公开目录绑定单只基金、清单日和原件，再读取原件中的上一净值日。"""
from datetime import date, timedelta
from hashlib import sha256
import re
from urllib.parse import urlencode

from .history import checkpoints, months, needs_period
from .reports import numeric

FILES = "https://reportdocs.static.szse.cn"
FILE = re.compile(r"/files/text/etf/ETF([0-9]{6})([0-9]{8})\.txt", re.I)


def file_matches(url, sid):
    if not sid.endswith(".SZ") or not url.startswith(FILES + "/"):
        return False
    match = FILE.fullmatch(url[len(FILES):])
    return bool(match and match[1] == sid[:6])


def index(get, code, left, right):
    from .official import SZ, _date, _sz_rows
    results, count = {}, None
    for page in (1, 2):
        args = dict(SHOWTYPE="JSON", CATALOGID="sgshqd", TABKEY="tab1", PAGENO=page,
                    txtJCorDH=code, txtStart=left, txtEnd=right)
        url = SZ + "?" + urlencode(args)
        raw = get(url)
        _, rows, n, pages = _sz_rows(raw, code, "sgshqd", page)
        if n > 31 or pages > 2 or count not in (None, n):
            raise ValueError("清单索引总数不符")
        count = n
        for row in rows:
            cell = row["jjdm"]
            paths = re.findall(r"""\bencode-open=['"]([^'"]+)['"]""", cell)
            if len(paths) != 1 or not (match := FILE.fullmatch(paths[0])) or match[1] != code:
                raise ValueError("清单链接身份不符")
            on = _date(match[2])
            if not left <= on <= right or on in results or on not in cell:
                raise ValueError("清单索引日期不符")
            results[on] = FILES + paths[0]
        if page >= pages:
            break
    if count != len(results):
        raise ValueError("清单索引页数不完整")
    return results


def parse(raw, url, code, on, observed, previous):
    from .official import Batch, fact
    try:
        body = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        body = raw.decode("gb18030")
    if (not re.search(r"(?m)^\s*基金代码[：:]\s*" + code + r"\s*$",body)
            or "申购赎回清单" not in body or not re.search(r"(?m)^\s*[（(]\s*" + on + r"\s*[）)]\s*$",body)):
        raise ValueError("清单正文基金代码或清单日不符")
    fields = {"sha256":sha256(raw).hexdigest()}
    sections = re.split(r"(?m)^\s*(\d{4}-\d{2}-\d{2})日\s*信息内容\s*$",body)
    for nav_day, section in zip(sections[1::2], sections[2::2]):
        matches = re.findall(r"(?m)^\s*基金份额净值[：:]\s*(\d+(?:\.\d+)?)\s*元\s*$",section)
        if len(matches)==1 and date.fromisoformat(nav_day).isoformat() == nav_day < on and numeric(matches[0]) > 0:
            fields.update(nav=matches[0],nav_date=nav_day)
    # 同一清单日后发的更正，首次看到改值时才对回看可见。
    public = on if previous is None else (
        previous["public"] if previous["data"].get("sha256") == fields["sha256"] else observed)
    changed = previous is not None and previous["data"].get("sha256") != fields["sha256"]
    return Batch([fact("pcf", on, public, url, fields, first_seen=changed)],raw)


def history(get, store, sid, start, until, old, stop):
    from .daily import SOURCE_ERRORS
    from .official import Batch
    known = {r["date"]:r for r in old if r["kind"]=="pcf"}
    keys = {on:{"pcf"} for on in known}
    with store.db.read() as c:
        receipts = checkpoints(c,sid)
    failures = 0
    for first, last in months(start, until):
        if not needs_period(receipts,"sz_pcf",first,last,until,keys):
            continue
        try:
            files = index(get,sid[:6],first,last)
            prior = receipts.get(("sz_pcf",first))
            stale = prior and (date.fromisoformat(until)-date.fromisoformat(prior[1][:10])).days >= 30
            recent = (date.fromisoformat(until)-timedelta(days=29)).isoformat()
            pending = []
            last_file = None
            for on,url in sorted(files.items(),reverse=True):
                if stop.is_set():
                    raise InterruptedError
                if on not in known or on >= recent or stale:
                    try:
                        batch = parse(get(url),url,sid[:6],on,until,known.get(on))
                        if last_file is not None:
                            yield last_file, ""
                        last_file = batch
                    except InterruptedError:
                        raise
                    except SOURCE_ERRORS:
                        pending.append(on)
                        if len(pending) >= 3:
                            break
            if pending:
                if last_file is not None:
                    yield last_file, ""
                yield [], f"{first} 至 {last} 深交所申赎清单原件未通过核对，已存版本可读"
                failures += 1
                if failures >= 3:
                    break
                continue
            receipt = last_file if last_file is not None else Batch([],None)
            omitted = set(prior[2].get("pcf",())) - set(files) - known.keys() if prior else set()
            receipt.checkpoint = ("sz_pcf",first,last,{"pcf":list(files)},{"缺清单":sorted(omitted)} if omitted else {})
            yield receipt, ""
            failures = 0
        except InterruptedError:
            raise
        except SOURCE_ERRORS:
            yield [], f"{first} 至 {last} 深交所申赎清单待补"
            failures += 1
            if failures >= 3:
                break
