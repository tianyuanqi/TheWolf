"""按本股及日期完整读取交易所公告。股本变动不能用关键词或定期报告索引代替。"""

from dataclasses import dataclass
from datetime import date, time
import re
from urllib.parse import urljoin, urlsplit

from . import bse_reports, sse_reports, szse
from .reports import readable_pdf, text_pages
from .sources import MAX_FILE, day, decode, invalid


@dataclass(frozen=True)
class Notice:
    published: date
    clock: time | None
    code: str
    issuer: str
    title: str
    url: str


class CapitalDisclosures:
    def __init__(self, inputs):
        self.inputs = inputs
        self.sid = inputs.plan["stock_id"]
        self.market = self.sid[-2:]
        self.objects = set()
        self.windows = []
        self.index_evidence = []
        self.bse = (
            bse_reports.BseReports(self.sid, day(inputs.plan["as_of"]), inputs) if self.market == "BJ" else None
        )

    def locator(self, start, end, page):
        if self.market == "SH":
            return sse_reports.index_url(self.sid, start, end, page, keyword="")
        if self.market == "BJ":
            return bse_reports.index_url(self.sid, start, end, page, keyword="")
        return szse.SzseReports.index_url(self.sid, start, end, page) + "&pageSize=30"

    def page(self, url, start, end, page, refs):
        if refs is not None:
            if page > len(refs) or refs[page - 1]["url"] != url:
                raise invalid("已存股本公告目录的页码不匹配")
            raw = self.inputs.originals.get(refs[page - 1]["object_id"], limit=sse_reports.INDEX_LIMIT)
        elif self.market == "SZ":
            body = dict(
                stock=[self.sid[:6]],
                seDate=[start, end],
                channelCode=["listedNotice_disc"],
                pageSize=30,
                pageNum=page,
            )
            raw = self.inputs.fetch("capital", szse.ANNOUNCEMENTS, sse_reports.INDEX_LIMIT, json_body=body)
        else:
            raw = self.inputs.fetch("capital", url, sse_reports.INDEX_LIMIT)
        if self.market == "SZ":
            data = decode(raw)
            total, rows = data.get("announceCount"), data.get("data")
            if (
                type(total) is not int
                or total < 0
                or not isinstance(rows, list)
                or len(rows) != min(30, max(0, total - (page - 1) * 30))
            ):
                raise invalid("深交所本股全部公告的总数与分页行数不符")
        else:
            parse = sse_reports.index_page if self.market == "SH" else bse_reports.index_page
            total, rows = parse(raw, page)
        return raw, total, rows

    def notice(self, row, start, end):
        stamp = None
        if self.market == "SH":
            code, issuer, title = row["SECURITY_CODE"], row["SECURITY_NAME"], row["TITLE"]
            public = day(row["SSEDATE"])
            path = row["URL"]
            parsed = urlsplit(urljoin("https://www.sse.com.cn/", path))
            if not parsed.path.lower().endswith(".pdf"):
                if (
                    parsed.scheme not in ("http", "https")
                    or parsed.netloc not in sse_reports.PDF_HOSTS
                    or parsed.query
                    or parsed.fragment
                    or not re.fullmatch(r"/disclosure/listedinfo/announcement/[\w./-]+", parsed.path)
                    or ".." in parsed.path
                ):
                    raise invalid("上交所公告附件地址无法核对")
                url = parsed._replace(scheme="https").geturl()
            else:
                url = sse_reports.pdf_url(path)
            if path.startswith("/") and "static.sse.com.cn" in self.inputs.source.hosts:
                url = url.replace("https://www.sse.com.cn/", "https://static.sse.com.cn/", 1)
        elif self.market == "BJ":
            code, issuer, title = row["companyCd"], row["companyName"], row["disclosureTitle"]
            title += row.get("disclosurePostTitle") or ""
            public = day(row["publishDate"])
            path = row["destFilePath"]
            if (
                not re.fullmatch(r"/disclosure/(20\d{2})/\1-\d\d-\d\d/[\w-]+\.\w+", path)
                or path.rsplit(".", 1)[1].lower() != row.get("fileExt", "").lower()
            ):
                raise invalid("北交所股本核实所用公告原件地址无法核对")
            url = bse_reports.BASE + path
            if code != self.sid[:6]:
                if self.bse.old_code is None:
                    self.bse.verify_old_code("capital", issuer)
                if code != self.bse.old_code:
                    raise invalid("北交所股本公告证券代码与换码记录不符")
                self.objects.update(self.bse.index_objects)
        else:
            codes, names = row["secCode"], row["secName"]
            if (
                not isinstance(codes, list)
                or not isinstance(names, list)
                or len(names) != len(codes)
                or codes.count(self.sid[:6]) != 1
            ):
                raise invalid("深交所股本公告与查询证券不一致")
            code = self.sid[:6]
            issuer, title = names[codes.index(code)], row["title"]
            timestamp = row["publishTime"]
            if not re.fullmatch(r"\d{4}-\d\d-\d\d(?: \d\d:\d\d:\d\d)?", timestamp):
                raise invalid("深交所股本公告的披露时间无效")
            public = day(timestamp[:10])
            if len(timestamp) > 10 and timestamp[11:] != "00:00:00":
                stamp = time.fromisoformat(timestamp[11:])
            path = row["attachPath"]
            if (
                isinstance(path, str)
                and not path.lower().endswith(".pdf")
                and re.fullmatch(
                    r"/+(?:download/)?disc/(?:disk\d+/)?finalpage/\d{4}-\d\d-\d\d/[\w-]+\.\w+", path
                )
            ):
                url = "https://" + szse.PDF_HOST + "/" + path.lstrip("/")
            else:
                url = szse.announcement_pdf_url(path)
        if (
            (self.market != "BJ" and code != self.sid[:6])
            or not start <= str(public) <= end
            or not isinstance(issuer, str)
            or not issuer.strip()
            or not isinstance(title, str)
            or not title.strip()
        ):
            raise invalid("股本公告目录的证券、披露日期或发行人不符")
        return Notice(public, stamp, code, issuer.strip(), title.strip(), url)

    def between(self, first: date, last: date) -> list[Notice]:
        start, end = first.isoformat(), last.isoformat()
        locator = self.locator(start, end, 1)
        refs = self.inputs.stored(locator)
        files, entries, seen = [], [], set()
        page, total = 1, None
        while total is None or len(entries) < total:
            url = self.locator(start, end, page)
            raw, count, rows = self.page(url, start, end, page, refs)
            if total is not None and count != total:
                raise invalid("股本公告分页期间总数发生变化")
            total = count
            for row in rows:
                notice = self.notice(row, start, end)
                if notice.url in seen:
                    raise invalid("股本公告目录出现重复原件，无法确认区间完整")
                seen.add(notice.url)
                entries.append(notice)
            if refs is None:
                files.append((url, raw))
            page += 1
        if refs is None:
            refs = self.inputs.save(
                "capital",
                locator,
                files,
                "application/json" if self.market == "SZ" else "application/javascript",
            )
        if len(entries) != total or len(refs) != page - 1:
            raise invalid("股本公告目录的实际覆盖不完整")
        self.objects.update(ref["object_id"] for ref in refs)
        self.windows.append((first, locator, not entries))
        self.index_evidence.append(dict(start=start, end=end, count=total, pages=refs))
        return entries

    def recheck_indexes(self):
        if self.windows:
            latest = max(self.windows)[0]
            for start, locator, empty in self.windows:
                if start == latest or empty:
                    self.inputs.recheck("capital", locator)

    def document(self, notice):
        if not urlsplit(notice.url).path.lower().endswith(".pdf"):
            raise invalid(f"《{notice.title}》缺少可核对的 PDF 全文")
        refs = self.inputs.stored(notice.url)
        if refs is None:
            raw = self.inputs.fetch("capital", notice.url, MAX_FILE)
        elif len(refs) == 1 and refs[0]["url"] == notice.url:
            raw = self.inputs.originals.get(refs[0]["object_id"], limit=MAX_FILE)
        else:
            raise invalid("股本公告与已存原件的地址不一致")
        if not readable_pdf(raw):
            raise invalid(f"{notice.published}《{notice.title}》原件无法读取")
        pages = text_pages(raw)
        if not pages or not any(p.strip() for p in pages):
            raise invalid(f"{notice.published}《{notice.title}》没有可核对的文本")
        if refs is None:
            refs = self.inputs.save("capital", notice.url, [(notice.url, raw)], "application/pdf")
        version = refs[0]["object_id"]
        self.objects.add(version)
        return pages, version
