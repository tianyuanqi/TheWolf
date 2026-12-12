"""深市申赎清单。按公开目录绑定单只基金、清单日和原件，再读取原件中的上一净值日。"""
from datetime import date
from hashlib import sha256
import re
from urllib.parse import urlencode

from ..stock_lookup.sources import StockError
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
    from .szse_daily import SZ, _date, _sz_rows
    results, count = {}, None
    for page in (1, 2):
        args = dict(SHOWTYPE="JSON", CATALOGID="sgshqd", TABKEY="tab1", PAGENO=page,
                    txtJCorDH=code, txtStart=left, txtEnd=right)
        url = SZ + "?" + urlencode(args)
        raw = get(url)
        _, rows, n, pages, _ = _sz_rows(raw, code, "sgshqd", page)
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
    from .receipts import Batch, fact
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


def history(get, store, sid, start, until, old, stop, *, manual=True):
    from .daily import SOURCE_ERRORS
    from .receipts import Batch
    known = {r["date"]:r for r in old if r["kind"]=="pcf"}
    keys = {on:{"pcf"} for on in known}
    with store.db.read() as c:
        receipts = checkpoints(c,sid)
    unresolved = {}
    deferred = []
    failures = 0
    def periods():
        for first, last in months(start, until):
            if needs_period(receipts,"sz_pcf",first,last,until,keys):
                yield first, last, None, False
        if manual:
            yield from deferred

    for first, last, remaining, resumed in periods():
        if stop.is_set():
            raise InterruptedError
        if failures >= 3 and not resumed:
            deferred.append((first,last,None,True))
            continue
        if failures > 3:
            break
        prior = receipts.get(("sz_pcf",first))
        try:
            files = index(get,sid[:6],first,last) if remaining is None else remaining
        except InterruptedError:
            raise
        except SOURCE_ERRORS as error:
            yield Batch([], None).problem("pcf", "深交所申赎清单索引", first, last, "深交所申赎清单待补", error=error)
            if isinstance(error, StockError) and error.stops_source:
                break
            failures += 1
            continue
        pending = []
        blocked = False
        queue = [(on,url) for on,url in sorted(files.items(),reverse=True)
                 if on not in known or known[on]["source"] != url]
        for pos,(on,url) in enumerate(queue):
            if stop.is_set():
                raise InterruptedError
            if failures >= 3 and (not resumed or failures > 3):
                if not resumed:
                    deferred.append((first,last,dict(queue[pos:]),True))
                pending.extend(d for d,_ in queue[pos:])
                break
            try:
                batch = parse(get(url),url,sid[:6],on,until,known.get(on))
                known[on] = batch[0]
                keys[on] = {"pcf"}
                yield batch, ""
                failures = 0
            except InterruptedError:
                raise
            except SOURCE_ERRORS as error:
                pending.append(on)
                yield Batch([], None).problem("pcf", "深交所申赎清单", on, on, "清单原件待补", error=error)
                if isinstance(error, StockError) and error.stops_source:
                    pending.extend(d for d, _ in queue[pos+1:])
                    blocked = True
                    break
                failures += 1
        # 残段补完后仍保留原月账中的缺项，只清除已有正式原件的日期。
        omitted = set(prior[2].get("pcf",())) - set(files) - known.keys() if prior else set()
        complete = {on for on,url in files.items() if on in known and known[on]["source"] == url}
        missing = set(pending) | omitted | (unresolved.get(first,set()) - complete)
        unresolved[first] = missing
        receipt = Batch([],None)
        receipt.checkpoint = ("sz_pcf",first,last,{"pcf":list(files)},{"缺清单":sorted(missing)} if missing else {})
        yield receipt, ""
        if blocked:
            break
        if not missing:
            failures = 0
