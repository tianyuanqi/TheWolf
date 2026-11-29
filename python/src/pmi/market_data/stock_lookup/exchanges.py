"""沪深股票目录；只访问 R19a/b 的固定官方地址，原始响应留在当日私有目录。"""
from __future__ import annotations

import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import requests

from .sources import local_bytes

SH = "https://www.sse.com.cn/assortment/stock/list/share/"
SZ = "https://www.szse.cn/market/product/stock/list/index.html"
SH_STATS = "https://www.sse.com.cn/market/stockdata/overview/day/"
SZ_STATS = "https://www.szse.cn/market/overview/index.html"
SH_API = "https://query.sse.com.cn/sseQuery/commonQuery.do"
SZ_API = "https://www.szse.cn/api/report/ShowReport"
LIMIT = 12 * 1024 * 1024


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def get(raw: Path, name: str, url: str, ref: str, params: dict) -> bytes:
    # A completed response can be replayed offline during same-day validation.
    path = raw / name
    if path.exists():
        return local_bytes(path, LIMIT)
    with requests.get(url, params=params, headers={"Referer": ref}, timeout=(6, 25),
                      allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise ValueError(f"{name}: HTTP {response.status_code}")
        body = bytearray()
        for block in response.iter_content(65536):
            body.extend(block)
            if len(body) > LIMIT:
                raise ValueError(f"{name}: 超出单份上限")
    if not body:
        raise ValueError(f"{name}: 空响应")
    with path.open("xb") as f:
        f.write(body)
    return bytes(body)


def json_at(*args):
    return json.loads(get(*args).decode("utf-8-sig"))


def sse_page(raw, part, page):
    args = {"STOCK_TYPE": part, "REG_PROVINCE": "", "CSRC_CODE": "", "STOCK_CODE": "",
            "sqlId": "COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L", "COMPANY_STATUS": "2,4,5,7,8",
            "type": "inParams", "isPagination": "true", "pageHelp.cacheSize": "1",
            "pageHelp.pageSize": "10000", "pageHelp.beginPage": str(page),
            "pageHelp.endPage": str(page), "pageHelp.pageNo": str(page)}
    return json_at(raw, f"sh-{part}-{page}.json", SH_API, SH, args)


def sz_meta(raw):
    return json_at(raw, "sz-list-total.json", SZ_API + "/data", SZ,
                   {"CATALOGID": "1110", "TABKEY": "tab1", "SHOWTYPE": "JSON", "PAGENO": "1"})


def sz_sheet(raw):
    return get(raw, "sz-list.xlsx", SZ_API, SZ,
               {"CATALOGID": "1110", "TABKEY": "tab1", "SHOWTYPE": "xlsx"})


def sh_stats(raw):
    return json_at(raw, "sh-board-counts.json", SH_API, SH_STATS,
                   {"sqlId": "COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C", "PRODUCT_CODE": "01,02,03,11,17",
                    "type": "inParams"})


def sz_stats(raw, stat_day):
    return json_at(raw, f"sz-board-counts-{stat_day}.json", SZ_API + "/data", SZ_STATS,
                   {"CATALOGID": "1803_sczm", "TABKEY": "tab1", "SHOWTYPE": "JSON",
                    "PAGENO": "1", "txtQueryDate": stat_day})


def excel_rows(body):
    """交易所导出的首张表，按列坐标读取；不执行公式或展开其他附件。"""
    with ZipFile(io.BytesIO(body)) as z:
        def xml(file):
            if z.getinfo(file).file_size > 24 * 1024 * 1024:
                raise ValueError("XLSX 条目过大")
            return ET.fromstring(z.read(file))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(t.text or "" for t in si.iterfind(".//{*}t"))
                      for si in xml("xl/sharedStrings.xml").findall("{*}si")]
        for row in xml("xl/worksheets/sheet1.xml").iterfind(".//{*}sheetData/{*}row"):
            cells = {}
            for cell in row.findall("{*}c"):
                col = re.fullmatch(r"([A-Z]+)[1-9][0-9]*", cell.attrib["r"])[1]
                if cell.find("{*}f") is not None:
                    continue
                val = cell.findtext("{*}v", "")
                kind = cell.get("t")
                if kind == "s":
                    val = shared[int(val)]
                elif kind == "inlineStr":
                    val = "".join(t.text or "" for t in cell.iterfind(".//{*}t"))
                cells[col] = (val, kind)
            yield cells


def single(rows, key, value):
    selected = [r for r in rows if r[key] == value]
    if len(selected) != 1:
        raise ValueError(f"核对字段 {key}={value} 未唯一匹配")
    return selected[0]


def make_row(code, name, kind="普通A股"):
    if (not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code)
            or not isinstance(name, str) or not name.strip() or name.strip() in {"-", "--"}):
        raise ValueError("股票代码或简称缺失")
    return {"code": code, "name": name.strip(), "security_type": kind}


def sh_catalog(raw, observed):
    from datetime import date
    board_counts = sh_stats(raw)["result"]
    boards, stat_days = {}, set()
    for part, group, product in [("1", "主板", "01"), ("8", "科创板", "03")]:
        check = single(board_counts, "PRODUCT_CODE", product)
        stat_day = date.fromisoformat(check["TRADE_DATE"]).isoformat()
        if stat_day > observed:
            raise ValueError("沪市核对日期晚于取数日")
        stat_days.add(stat_day)
        expected = int(check["LIST_NUM"])
        pages, seen = [], set()
        for number in range(1, 33):
            listing = sse_page(raw, part, number)
            ph = listing["pageHelp"]
            if (listing.get("actionErrors") or listing.get("fieldErrors") or int(ph["pageNo"]) != number
                    or int(ph["total"]) != expected or not listing["result"]):
                raise ValueError(f"沪市{group}分页或挂牌数不符")
            rows = []
            for item in listing["result"]:
                code = item["A_STOCK_CODE"]
                if code in seen or item["STOCK_TYPE"] != part:
                    raise ValueError(f"沪市{group}重复代码或证券类型不符")
                seen.add(code)
                kind = "普通A股"
                if part == "8" and code.startswith("689"):
                    kind = "存托凭证"
                elif not (re.fullmatch(r"60[0135][0-9]{3}", code) if part == "1" else
                          re.fullmatch(r"688[0-9]{3}", code)):
                    raise ValueError(f"沪市{group}未知代码段")
                rows.append(make_row(code, item["SEC_NAME_CN"], kind))
            pages.append({"number": number, "rows": rows})
            if len(seen) >= expected:
                break
        if len(seen) != expected:
            raise ValueError("沪市分板清单不全")
        boards[group] = {"total": expected, "page_count": len(pages), "pages": pages}
    if len(stat_days) != 1:
        raise ValueError("沪市分板统计日期不一致")
    return {"source_id": "R19a", "source_url": SH, "as_of": observed,
            "statistics_date": stat_days.pop(), "boards": boards}


def sz_catalog(raw, observed):
    from datetime import date
    from html import unescape
    meta = single([t["metadata"] for t in sz_meta(raw)], "tabkey", "tab1")
    stat_day = date.fromisoformat(meta["subname"].strip()).isoformat()
    if meta["name"] != "A股列表" or stat_day > observed:
        raise ValueError("深市报表或日期不符")
    stats, = [t for t in sz_stats(raw, stat_day) if t["metadata"]["tabkey"] == "tab1"]
    if stats["metadata"]["subname"].strip() != stat_day:
        raise ValueError("深市分板核对日期不符")
    totals = [{"board": unescape(r["lbmc"]).strip(), "n": int(r["zqsl"].replace(",", ""))}
              for r in stats["data"] if unescape(r["lbmc"]).strip() in ("主板A股", "创业板A股")]
    listing = iter(excel_rows(sz_sheet(raw)))
    header = next(listing)
    def col(name):
        k, = [key for key, (s, _) in header.items() if s == name]
        return k
    cc, nc, bc = (col(k) for k in ("A股代码", "A股简称", "板块"))
    groups = {"主板": [], "创业板": []}
    for cells in listing:
        if not any(v[0] for v in cells.values()):
            continue
        code, kind = cells[cc]
        if kind in (None, "n") and re.fullmatch(r"[0-9]{1,6}", code):
            code = code.zfill(6)
        groups[cells[bc][0]].append(make_row(code, cells[nc][0]))
    if sum(map(len, groups.values())) != int(meta["recordcount"]):
        raise ValueError("深市导出数量与公布总数不符")
    boards = {}
    for group, rows in groups.items():
        if not rows or len(rows) != single(totals, "board", group + "A股")["n"]:
            raise ValueError(f"深市{group}数量与当日分类统计不符")
        boards[group] = {"total": len(rows), "page_count": 1, "pages": [{"number": 1, "rows": rows}]}
    return {"source_id": "R19b", "source_url": SZ, "as_of": observed,
            "statistics_date": stat_day, "boards": boards}
