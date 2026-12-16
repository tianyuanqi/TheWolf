"""三市原始资料夹具。仅在隔离根写市场发布批次，任何公司都没有下载清单或预生成详情。"""

from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from pmi.market_data.index_history_calendar import period_calendar
from pmi.market_data.overview_policy import HISTORY_CALENDAR
from pmi.market_data.stock_lookup import StockLookup, StockSource
from pmi.market_data.stock_lookup.sources import KINDS, price_start
from pmi.market_data.storage.database import canonical
from sqlite_fixture import initialize
from test_stock_lookup import exchange_pages

CUTOFF = date(2026, 11, 20)
SAMPLES = {"601232.SH": ("明河", 21), "001234.SZ": ("明河能源", 32), "920234.BJ": ("北地研究", 43)}
PEER_ONLY = "688321.SH"
BANK_INTERIM_STATEMENT = """未经审计合并利润表
（除特别注明外，货币单位均以人民币百万元列示）
截至6月30日止6个月期间
项目 附注 2026年 2025年
营业收入
净利息收入 10 6
净手续费及佣金收入 4 3
其他净收入小计 (2) 1
营业收入合计 12 10
营业支出
业务及管理费 (6) (5)
营业支出合计 (6) (5)
净利润 5 4
归属于：
本行股东的净利润 4 3
少数股东的净利润 1 1"""


def put(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(data))


def report_pdf(lines: list[str]) -> bytes:
    """单页中文文本 PDF，原报页中实际含所核对的数字和业务段落，无第三方制表依赖。"""
    text = "BT\n/F 12 Tf\n16 TL\n30 750 Td\n"
    text += "".join("<" + line.encode("utf-16-be").hex() + "> Tj T*\n" for line in lines) + "ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F 4 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /STSong-Light /Encoding /UniGB-UCS2-H /DescendantFonts [5 0 R] >>",
        b"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /STSong-Light /CIDSystemInfo << /Registry (Adobe) /Ordering (GB1) /Supplement 4 >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream".encode(),
    ]
    raw, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    start = len(raw)
    raw += b"xref\n0 7\n0000000000 65535 f \n"
    raw += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    return raw + f"trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()


def filing(base: Path, sid: str, name: str, n: int, end: str, published: str, kind: str) -> dict:
    """报告和独立披露索引各自持有原件指纹，三家公司给出不同的原表金额与主营段落。"""
    revenue, profit = n * 100000000, n * 1000000
    labels = ["单位：元 币种：人民币", "项目 本期金额 上期金额"]
    raw = report_pdf(
        [
            f"{name} {sid} 期末 {end} 披露 {published}",
            "合并利润表",
            labels[0],
            "项目 年初至报告期末 上年同期",
            f"营业总收入 {revenue} {revenue}",
            f"营业收入 {revenue} {revenue}",
            f"归属于母公司股东的净利润 {profit} {profit}",
            "合并资产负债表",
            labels[0],
            "项目 期末余额 期初余额",
            f"普通股股东净资产 {profit * 10} {profit * 10}",
            "报告期内公司从事的主要业务",
            "公司主要从事" + name + "的合成主营业务。",
            "营业收入构成",
            *labels,
            f"营业收入合计 {revenue} {revenue}",
            "分产品",
            f"{name}产品 {revenue // 2} {revenue // 2}",
            "本期原表未披露地区分拆",
        ]
    )
    version = sha256(raw).hexdigest()
    (base / "filings").mkdir(exist_ok=True)
    (base / "filings" / (version + ".pdf")).write_bytes(raw)
    amounts = {
        "营业总收入": n * 100000000,
        "营业收入": n * 100000000,
        "归母净利润": n * 1000000,
        "普通股股东净资产": n * 10000000,
    }
    fields = [dict(label=key, unit="元", value=str(amount), page=1) for key, amount in amounts.items()]
    source = dict(stock_id=sid, period_end=end, published_at=published, sha256=version)
    disclosure = dict(**source, kind=kind, evidence="https://example.invalid/isolated/" + version)
    if sid.endswith(".SH"):
        return disclosure  # 沪市完全从 PDF 原页提取，未提供结构化原表。
    original = dict(
        **source,
        scope="合并",
        currency="CNY",
        comparable_basis="同口径合并人民币原表",
        current=fields,
        operations={
            "profile": {"text": "公司主要从事" + name + "的合成主营业务。", "page": 1},
            "income": {
                "unit": "元",
                "total": str(amounts["营业收入"]),
                "page": 1,
                "rows": [
                    dict(
                        dimension="product", name=name + "产品", page=1, amount=str(amounts["营业收入"] // 2)
                    )
                ],
                "notes": {"region": "本期原表未披露地区分拆"},
            },
        },
    )
    table_version = sha256(canonical(original)).hexdigest()
    put(base / "filings" / (table_version + ".json"), original)
    return dict(**disclosure, tables_sha256=table_version)


def make_sources(root: Path) -> None:
    start = price_start(CUTOFF)
    cursor, dates = start, []
    while cursor <= CUTOFF:
        end = min(cursor + timedelta(days=30), CUTOFF)
        dates.extend(period_calendar(cursor, end, HISTORY_CALENDAR))
        cursor = end + timedelta(days=1)
    put(
        root / "calendar-BJ.json",
        dict(market="BJ", start=str(start), end=str(CUTOFF), source="北市合成交易日历", dates=dates),
    )
    for sid, (name, n) in SAMPLES.items():
        market = sid[-2:]
        directory = root / "markets" / market
        scope = dict(market=market, as_of=str(CUTOFF))
        put(directory / "current.json", scope)
        base = directory / str(CUTOFF)
        put(
            base / "sources.json",
            dict(**scope, sources={k: f"隔离 {market} {k} 来源" for k in (*KINDS, "shares")}),
        )
        rows = [
            dict(
                date=d,
                open=str(n),
                close=str(n),
                high=str(n + 1),
                low=str(n - 1),
                volume="1000",
                amount=str(n * 1000),
            )
            for d in dates
        ]
        put(
            base / "prices" / (sid + ".json"),
            dict(
                stock_id=sid,
                kind="prices",
                currency="CNY",
                price_type="不复权",
                volume_unit="股",
                amount_unit="元",
                coverage_start=str(start),
                coverage_end=str(CUTOFF),
                rows=rows,
            ),
        )
        reports = []
        for year in range(2021, 2027):
            for suffix, release, kind in (
                ("03-31", "04-25", "q1"),
                ("06-30", "08-20", "interim"),
                ("09-30", "10-21", "q3"),
                ("12-31", "03-25", "annual"),
            ):
                if year < 2026 and kind != "annual" and year < 2025:
                    continue
                if year == 2026 and kind == "annual":
                    continue
                reports.append(
                    filing(
                        base, sid, name, n, f"{year}-{suffix}", f"{year + (kind == 'annual')}-{release}", kind
                    )
                )
        put(base / "disclosures" / (sid + ".json"), dict(stock_id=sid, as_of=str(CUTOFF), reports=reports))
        put(
            base / "capital" / (sid + ".json"),
            dict(
                stock_id=sid,
                as_of=str(CUTOFF),
                records=[
                    dict(
                        effective="2026-11-01",
                        known_by="2026-10-30",
                        verified_through=str(CUTOFF),
                        equal_rights=True,
                        proof=name + "合成股本公告 p.1 及截至收盘的变动核对",
                        classes=[{"class": "A", "market": "A", "outstanding": "1000000"}],
                    )
                ],
            ),
        )


def seed(root: Path) -> StockLookup:
    sources, store = root / "sources", root / "store"
    sources.mkdir()
    store.mkdir()
    exchange_pages(sources, CUTOFF, old_bj="830234")
    make_sources(sources)
    app = StockLookup(initialize(store, activity=False), StockSource(sources))
    app.store.refresh(app.source.catalog(CUTOFF), str(CUTOFF))
    with app.store.transaction() as c:
        app.store.write(c, "f10-industry:" + PEER_ONLY, "isolated")
        app.store.write(
            c,
            "f10-members:isolated",
            dict(
                path="合成行业/材料/部件",
                version="isolated-members",
                observed=str(CUTOFF),
                members=[PEER_ONLY],
            ),
        )
    return app


def seed_browsing(store):
    """A 至 J 共用一项已核对的行业缓存，K 只有目录身份。"""
    items = [
        dict(id=f"6001{i:02}.SH", code=f"6001{i:02}", market="SH", name=chr(65 + i), pinyin=None)
        for i in range(11)
    ]
    ids = [item["id"] for item in items]
    with store.transaction() as c:
        batch = store.catalog_data(c)
        store.write(c, "catalog", dict(batch, stocks=batch["stocks"] + items))
        for sid in ids[:10]:
            store.write(c, "f10-industry:" + sid, "recent-group")
        store.write(c, "f10-members:recent-group", dict(
            path="合成/行业/浏览", version="r1", observed=str(CUTOFF), members=ids[:10],
        ))
    return items
