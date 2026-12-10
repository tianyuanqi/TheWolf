"""按股从已发布的本地交易所目录原表核对上市日期，仅在手动下载时读取。"""

from datetime import date
from hashlib import sha256

from .exchanges import LIMIT, SH, SZ, excel_rows
from .sources import day, decode, invalid, local_bytes


def listing_for(folder, sid, name):
    market, code = sid[-2:], sid[:6]
    if market not in ("SH", "SZ") or folder is None or not (folder / "ready.json").is_file():
        return None
    catalog = "catalog-" + market + ".json"
    ready = decode(local_bytes(folder / "ready.json", LIMIT))
    contents = local_bytes(folder / catalog, LIMIT)
    if ready["as_of"] != folder.name or ready["files"][catalog] != sha256(contents).hexdigest():
        raise invalid("上市日期所用的目录与已发布版本不符")
    catalog_data = decode(contents)
    boards = {label for label, board in catalog_data["boards"].items() for page in board["pages"] for r in page["rows"]
              if r["code"] == code and r["name"] == name and r["security_type"] == "普通A股"}
    if not boards:
        return None
    raw = folder / "raw"
    if market == "SH":
        if len(boards) != 1 or not boards <= {"主板", "科创板"}:
            raise invalid("上市日期所用的沪市板块无法核对")
        board = {"主板": "1", "科创板": "8"}[boards.pop()]
        matches = []
        for path in sorted(raw.glob("sh-" + board + "-*.json")):
            rows = decode(local_bytes(path, LIMIT)).get("result", [])
            for row in rows:
                if row.get("A_STOCK_CODE") == code and row.get("SEC_NAME_CN") == name and row.get("LIST_DATE") not in ("-", "", None):
                    matches.append((date.fromisoformat(row["LIST_DATE"]), SH, path))
    else:
        path = raw / "sz-list.xlsx"
        if not path.is_file():
            return None
        sheet = iter(excel_rows(local_bytes(path, LIMIT)))
        columns = {"".join(value[0].split()): col for col, value in next(sheet).items()}
        code_col, name_col, date_col = (columns[k] for k in ("A股代码", "A股简称", "A股上市日期"))
        matches = [(day(row[date_col][0]), SZ, path) for row in sheet
                   if row.get(code_col, ("",))[0] == code and row.get(name_col, ("",))[0] == name and row.get(date_col)]
    if len(matches) > 1:
        raise invalid("交易所目录中该股上市日期不唯一")
    return matches[0] if matches else None
