"""从有发行人和日期依据的公告原文读取绝对股数。圆整市值、持股比例和金额均不能反推股数。"""

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re
from unicodedata import normalize

from .filing_identity import TITLE, PERIODS, verify_filing_pages
from .sources import invalid

NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
QUANTITY = rf"({NUMBER})(?:\.0+)?股(?!东)"
DATE = r"(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})(?:日)?"
ISSUED = rf"(?:普通股总股本|公司总股本|本行总股本|总股本|已发行普通股(?:总数|股数))[为共计:]*{QUANTITY}"
TREASURY = rf"(?:回购(?:专用证券账[户号]|专用账[户号]|专户)(?:中|内)?(?:持有|的)?(?:的)?(?:本公司|本行|公司)?(?:股份数(?:量)?|股份|股数)?|库存(?:普通)?股(?:数量)?|回购的股份)[共合计为:]*{QUANTITY}"
NET = rf"(?:发行在外(?:的)?(?:同权)?普通股(?:总数|股数|数量)?|同权在外普通股(?:总数|股数)?)[为共计:]*{QUANTITY}"
NET_AFTER_BUYBACK = rf"总股本(?:扣除|减去)回购(?:专用证券账户|专户)(?:中|内)?的?(?:股份数(?:量)?|股份|股数)(?:后)?[为共计:]*{QUANTITY}"
FILING = re.compile(r"(?:年|年度|半年度|季度|中期)报告(?:[（(](?:全文|更正后|修订版)[）)])?$")
DISTRIBUTION = re.compile(r"(?:权益分派|分红派息|利润分配)实施公告")
ACTION = re.compile(
    r"回购|回購|库存股|庫存股|注销股份|股份注销|股本变动|股份变动|股份變動|股本變動|股本结构|股份结构|发行在外|新增股份|发行股份|发行股票|增发|配股|转增|送红股|送股|可转债|可转换公司债券|转股|行权|归属登记|股权激励|限制性股票|配售|合股|拆股|类别股|特别表决权|表决权差异|月報表|月报表|翌日披露|境外上市|变更注册资本|减少注册资本|增加注册资本|减资|定向发行|向特定对象发行|股份发行|股本更正"
)
OPEN_ACTION = re.compile(
    r"回购(?:股份|公司股份|本公司股份)?(?:的)?(?:进展|進展|方案|报告书)|首次回购|回购期间|开始转股|行权期"
)
FINISHED = re.compile(r"实施(?:结果|完毕)|完成(?:回购|注销|登记)|已(?:全部)?(?:注销|完成)|回购结果")
# 常规事项本身不改变发行人股数。未识别的决议仍读正文检查。
ROUTINE = re.compile(
    r"法律意见书|投资者关系活动记录|业绩说明会|董事离任|会计政策变更|审计报告|业绩快报|业绩预告|募集资金存放|日常关联交易|股东.{0,12}(?:质押|减持|增持)|解除质押|股东会通知|股东大会通知"
)
ANCILLARY = re.compile(
    r"(?:环境[、与和]?社会[、与和及]*(?:公司)?(?:治理|管治)(?:\(ESG\))?|ESG|可持续发展|社会责任|"
    r"独立董事述职|内部控制评价|审计委员会履职情况|财务(?:有限)?公司(?:的)?风险评估)"
    r"(?:年度)?报告(?:摘要|全文)?[》]?(?:\((?:中文版|英文版|中英文版|修订版|更新版)\))?(?:的公告)?$",
    re.I,
)
DECISION = re.compile(r"决议|议案|会议资料|重大事项|资本运作|修改公司章程|修订公司章程|资产重组|换股")


def needs_document(title, filing, capital_title):
    """全目录保留在核对依据中。已知无关的单项披露可由标题识别，混合事项和未明议题仍看正文。"""
    if filing or capital_title or DISTRIBUTION.search(title) or DECISION.search(title):
        return True
    return not (
        ANCILLARY.search(title) or ROUTINE.search(title) or re.search(r"报告摘要|报告\(英文|报告英文版", title)
    )


def matching_title(title):
    # 只接受这些等义表述。日期、决议或结果、修订状态等仍须匹配。
    return title.replace("股份回购实施结果", "回购股份实施结果").replace(
        "关于公司高级管理人员", "关于高级管理人员"
    )


REPORT_CHANGE = re.compile(
    r"(?:本公司|本行|公司)(?:已|本期|于.{5,13})?(?:累计回购股份|完成.{0,6}(?:股份注销|回购注销|转股登记|新增股份登记))"
)
BUYBACK_RESULT = re.compile(
    DATE + rf"[,，](?:本?公司|本行)(?:回购股份|股份回购)实施完成[,，]实际回购(?:公司|本行)?股份{QUANTITY}"
)
BUYBACK_REFERENCE = re.compile(
    r"根据(?:本?公司|本行)" + DATE + r"披露的《([^》]{1,120})》(?:\([^()]{1,60}\))?[,，]"
    rf"(?:本?公司|本行)累计回购股份{QUANTITY}[,，]?并在[^。;；]{{1,60}}完成注销[,，]"
    rf"(?:本?公司|本行)股份总数由{QUANTITY}减少至{QUANTITY}"
)
BUYBACK_RESTATEMENT = re.compile(
    rf"截至资产负债表日[,，](?:本?公司|本行)已累计回购股份{QUANTITY}"
    r"(?:[,，]已支付总金额[^。;；]{1,70})?[,，]并已在[^。;；]{1,65}办理完成注销"
)


def reported_buyback(pages):
    """识别财报引述的同一笔回购和注销。其他变动、未完成注销及矛盾数量仍待核。"""
    changes = []
    references = []
    restatements = []
    for page_num, raw in enumerate(pages, 1):
        page = compact(raw)
        changes.extend((page_num, m.start()) for m in REPORT_CHANGE.finditer(page))
        for m in BUYBACK_REFERENCE.finditer(page):
            year, month, d, title, repurchased, before, after = m.groups()
            qty, old, new = (int(v.replace(",", "")) for v in (repurchased, before, after))
            if "回购股份实施结果" in matching_title(title) and qty > 0 and old - new == qty and new > 0:
                ref = dict(
                    published=str(date(int(year), int(month), int(d))),
                    title=matching_title(title),
                    quantity=str(qty),
                    issued_after=str(new),
                )
                references.append((page_num, m.span(), ref))
        restatements.extend(
            (page_num, m.span(), str(int(m[1].replace(",", "")))) for m in BUYBACK_RESTATEMENT.finditer(page)
        )
    if len(references) != 1:
        return None
    page_num, span, ref = references[0]
    covered = [
        (page_num, span),
        *((page, bounds) for page, bounds, qty in restatements if qty == ref["quantity"]),
    ]
    if any(not any(page == loc and lo <= pos < hi for loc, (lo, hi) in covered) for page, pos in changes):
        return None
    return page_num, ref


def compact(text):
    return "".join(normalize("NFKC", text).split())


def dated(match):
    return date(*(int(n) for n in match.groups()[:3]))


def unique_count(pattern, text):
    found = {int(value.replace(",", "")) for value in re.findall(pattern, text)}
    if len(found) > 1:
        raise invalid("同一处披露列出不同股数，尚未核清日期和口径")
    return found.pop() if found else None


def public_day(notice):
    if notice.clock is not None and notice.clock.isoformat() <= "15:00:00":
        return notice.published
    return notice.published + timedelta(days=1)


def class_scope(pages, code):
    """用公司自己列出的股票种类识别范围。名称或目录中的 A 股身份不能证明没有其他股类。"""
    scopes = set()
    for page in pages:
        text = compact(page)
        if re.search(r"(?:公司|本行)(?:全部|所有)普通股(?:分为|包括|由)A股(?:及|和|与)H股", text):
            scopes.add("multi")
        if re.search(
            r"(?:公司|本行)(?:(?:仅|只)发行(?:了|有)?|(?:全部普通股|发行的股份)(?:均|全部)为)(?:人民币)?(?:普通股\(A股\)|A股普通股|人民币普通股)[。，;；]",
            text,
        ):
            scopes.add("A")
        if "股票种类" in text and "股票代码" in text:
            section = text.split("股票种类", 1)[1][:600]
            # 避免下一节的境外股东信息落入股票种类表。
            section = re.split(r"[四五六七八九十]、|其他有关资料", section)[0]
            if re.search(r"A股(?:上海|深圳|北京)证券交易所.{0,55}" + code, section):
                scopes.add(
                    "multi"
                    if re.search(r"(?:[BH]股|境外上市外资股).{0,30}(?:交易所|联合交易)", section)
                    else "A"
                )
        if (
            "公司股票上市交易所北京证券交易所上市时间" in text
            and "普通股总股本(股)" in text
            and re.search(r"优先股总股本\(股\)0(?!\d)", text)
        ):
            scopes.add("A")
        if re.search(
            r"(?:H股|境外上市外资股)(?:股票)?(?:香港联合交易所|香港联交所)|B股(?:上海|深圳)证券交易所", text
        ):
            return "multi"
    return next(iter(scopes)) if len(scopes) == 1 else ("multi" if scopes else None)


def class_counts(text):
    """一段已明确日期的绝对股数，含限售股，库存股只扣一次。"""
    if re.search(r"(?:子公司|标的公司|参股公司|控股股东)(?:的)?(?:总股本|发行在外|回购)", text):
        return None
    after_buyback = unique_count(NET_AFTER_BUYBACK, text)
    text = re.sub(NET_AFTER_BUYBACK, "", text)
    issued, treasury, net = (unique_count(p, text) for p in (ISSUED, TREASURY, NET))
    if after_buyback is not None:
        if net is not None and net != after_buyback:
            raise invalid("两处披露的在外普通股数不一致")
        net = after_buyback
    if treasury is None and re.search(
        r"(?:公司|本行)(?:未持有(?:本公司股份|库存股)|无库存股)[。，;；]|(?:库存股数量|回购专户股份数)为零股",
        text,
    ):
        treasury = 0
    if issued is not None and treasury is not None:
        if not 0 <= treasury < issued or net is not None and net != issued - treasury:
            raise invalid("公告列示的发行、库存与在外普通股数不一致")
        return {"issued": str(issued), "treasury": str(treasury)}
    if net is not None and net > 0 and (issued is None or net <= issued):
        return {"outstanding": str(net)}
    return None


def separate_classes(text):
    if not re.search(
        r"(?:A股(?:及|和|与)H股|两类(?:普通)?股(?:份)?)(?:普通股)?(?:享有相同(?:的)?每股经济权益|同股同权)",
        text,
    ):
        return None
    values = []
    for market in ("A", "H"):
        match = re.search(
            market + rf"股(?:发行在外(?:的)?(?:普通)?股(?:数|份数)?|在外普通股数)[为:]*{QUANTITY}", text
        )
        if not match:
            return None
        values.append(
            {"class": market + "股同权普通股", "market": market, "outstanding": match[1].replace(",", "")}
        )
    return {"classes": values}


def completed_change(text):
    """只取本次已实施的数量。累计回购、拟发行和收到申请不能作为一笔新增变动。"""
    if re.search(r"预计|拟|上限|不超过|计划|累计", text):
        return None
    patterns = (
        (
            r"(?:本公司|公司|本行)(?:本次)?(?:已完成|完成)(?:新增发行|发行)(?:人民币)?(?:A股)?普通股(?:登记)?",
            1,
            0,
        ),
        (
            r"(?:本公司|公司|本行)(?:本次)?(?:已完成|完成)注销(?:已回购(?:并持有)?的?(?:本公司)?(?:普通股|股份)|回购专户股份)",
            -1,
            -1,
        ),
        (r"(?:本公司|公司|本行)(?:本次)?(?:已完成|完成)回购(?:人民币)?(?:A股)?普通股", 0, 1),
        (r"(?:本公司|公司|本行)(?:本次)?(?:已完成|完成)(?:出售|转让)库存(?:普通)?股", 0, -1),
    )
    for label, issued, treasury in patterns:
        n = unique_count(label + r"[共计为:]*" + QUANTITY, text)
        if n:
            return {"delta": [issued * n, treasury * n]}
    return None


def registration_day(text):
    matches = list(re.finditer(r"(?:股权|权益)登记日(?:期)?(?:为|是)?[:：]?" + DATE, text))
    if not matches:
        matches = list(re.finditer(r"股份类别股权登记日.{0,45}?A股" + DATE, text))
    values = {dated(m) for m in matches}
    return values.pop() if len(values) == 1 else None


DIVIDEND_NET = re.compile(
    rf"(?:本?公司|本行)总股本(?:扣除|减去)回购专用(?:证券)?账[户号](?:中|内)的?股份"
    rf"(?:数(?:量)?)?(?:后的?|后为)?{QUANTITY}为基数"
)


def cash_checked_basis(basis, text, whole_document):
    """核实已扣回购股份的绝对数量，另以同一现金分配方案的总额校验。"""
    if re.search(
        r"(?:另行|另需|另须|还需|还须)(?:扣除|剔除)|(?:放弃|不享有)(?:本次)?(?:分红权|分配权)|"
        r"(?:股东|持股计划|限制性股票|限售股|激励对象)(?:均|将|自愿)?不参与(?:本次)?(?:利润分配|权益分派|分红)",
        whole_document,
    ):
        raise invalid("权益分派还涉及其他扣除或放弃分配权，股数范围待核")
    net = unique_count(DIVIDEND_NET, whole_document)
    amount = rf"({NUMBER}(?:\.\d+)?)"
    cash = re.match(
        rf"[,，]每(10|1)?股派发(?:人民币)?现金红利{amount}元(?:\(含税\))?[,，]"
        rf"(?:共计|合计)派发(?:人民币)?现金红利{amount}元",
        text[basis.end() :],
    )
    if net is None or not cash:
        raise invalid("扣除回购股份后的分配基数尚缺同一方案的每股现金红利和总额核对")
    per_share = Decimal(cash[2].replace(",", "")) / int(cash[1] or 1)
    total = Decimal(cash[3].replace(",", ""))
    if (
        net <= 0
        or per_share <= 0
        or (net * per_share).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) != total
    ):
        raise invalid("扣除回购股份后的分配基数与现金红利总额不符")
    return net


def dividend_counts(text, whole_document):
    # 实施公告必须明确全体股东和分配基数。其他原因导致的差异分红不能当成库存股。
    if not re.search(r"(?:全体(?:普通股|A股)?股东|应分配总股数等于股权登记日总股本)", text):
        return None
    net = None
    basis = DIVIDEND_NET.search(text)
    if basis:
        if not re.search(r"(?:登记在册的|向|分派对象为)(?:本?公司|本行)?全体(?:普通股|A股)?股东", text):
            return None
        net = cash_checked_basis(basis, text, whole_document)
        # 这串数字已经扣了回购专户，不能再将它读取为库存股。
        text = DIVIDEND_NET.sub("", text)
    issued = unique_count(ISSUED, text)
    base = unique_count(
        rf"(?:应分配股数|参与(?:本次)?(?:利润|权益)?分配的?(?:总股数|股份数(?:量)?)|实际参与分配的?股(?:份)?数|参与分配的股本总数)[共合计为:]*{QUANTITY}",
        text,
    )
    if net is not None and (base is not None and base != net or issued is not None and net > issued):
        raise invalid("权益分派的净分配基数与另列股数不符")
    if issued is None:
        return {"outstanding": str(net)} if net is not None else None
    treasury = unique_count(TREASURY, text)
    if treasury is not None:
        if treasury >= issued or any(n is not None and n != issued - treasury for n in (base, net)):
            raise invalid("权益分派公告的总股本、回购股和参与分配股数不能勾稽")
        return {"issued": str(issued), "treasury": str(treasury)}
    if net is not None:
        return {"outstanding": str(net)}
    if treasury is None and (
        base == issued
        or re.search(
            rf"以(?:本公司|本行|公司)(?:现有)?总股本{issued:,}股为基数[,，]向全体(?:普通股)?股东", text
        )
        or re.search(rf"以(?:本公司|本行|公司)(?:现有)?总股本{issued}股为基数[,，]向全体(?:普通股)?股东", text)
    ):
        if not re.search(
            r"扣除|差异化分红|差异化权益分派|剔除|不参与(?:本次)?(?:利润|权益)?分配", whole_document
        ):
            return {"issued": str(issued), "treasury": "0"}
    return None


def stock_dividend_change(text):
    """登记日的分配基数不能直接沿用到送股或转增实施之后。"""
    action = r"(?:送(?:红)?股|送红股数|转增(?:股本|股数)?|送(?=[0-9]))"
    remaining = re.sub(r"(?:不以.{0,15}?转增股本|不(?:进行|实施)?(?:送红股|送股|转增股本))", "", text)
    # 现金分派也列示通用除权公式。只有代入的送、转两项都为零，才排除此处公式。
    remaining = re.sub(
        r"(?:按总股本折算的)?每股送红股数\+(?:按总股本折算的)?每股转增股数"
        r"\)=\([^()]{1,45}\)[÷/]\(1\+0(?:\.0+)?\+0(?:\.0+)?\)",
        "",
        remaining,
    )
    amounts = list(re.finditer(action + r"(?:为|计)?([0-9]+(?:\.[0-9]+)?|零)股", remaining))
    for match in reversed(amounts):
        if match[1] == "零" or Decimal(match[1]) == 0:
            remaining = remaining[: match.start()] + remaining[match.end() :]
    if not re.search(action, remaining):
        return None
    dates = {
        dated(m)
        for m in re.finditer(
            r"(?:新增(?:无限售条件流通)?股份上市日|红股上市日|除权(?:\(息\)|除息)?日)(?:期)?(?:为|是)?[:：]?"
            + DATE,
            text,
        )
    }
    if len(dates) == 1:
        return dates.pop(), "送股或转增实施后的在外普通股数尚未核清"
    record = registration_day(text)
    if record:
        return record + timedelta(days=1), "登记日后的送股或转增生效日及在外普通股数尚未核清"
    return None, "送股或转增的登记日、生效日和在外普通股数尚未核清"


def period_counts(pages, period_end):
    """财报明示的期末股数，直接值或同一报告期的已发行数与本公司库存数。"""
    issued, treasury, outstanding = {}, {}, {}
    for n, page in enumerate(pages, 1):
        text = compact(page)
        for fields, label in (
            (outstanding, r"(?:报告期末|本期末)(?:公司|本行)?发行在外的?普通股(?:总数|股数|数量)"),
            (issued, r"(?:报告期末|本期末)(?:公司|本行)?(?:已发行)?普通股(?:总股本|总数|股数)"),
            (treasury, r"(?:报告期末|本期末)(?:公司|本行)(?:已回购且仍持有的普通股数|库存普通股(?:数量|股数))"),
        ):
            for value in re.findall(label + r"(?:\(股\))?[为:]*" + QUANTITY, text):
                fields[int(value.replace(",", ""))] = n
    if any(len(fields) > 1 for fields in (issued, treasury, outstanding)):
        raise invalid("财报的不同时段或报表列出现多个期末股数")
    if issued and treasury:
        total, own = next(iter(issued)), next(iter(treasury))
        if own >= total or outstanding and next(iter(outstanding)) != total - own:
            raise invalid("财报期末发行、库存和在外股数不能勾稽")
        return [(period_end, {"issued": str(total), "treasury": str(own)}, f"{issued[total]}、{treasury[own]}")]
    if outstanding and 0 not in outstanding:
        value = next(iter(outstanding))
        return [(period_end, {"outstanding": str(value)}, outstanding[value])]
    return []


def filing_info(notice, sid):
    title = compact(notice.title)
    m = TITLE.search(title)
    if not m or not FILING.search(title) or "摘要" in title or "英文" in title:
        return None
    kind, end = PERIODS[m[2]]
    return dict(stock_id=sid, kind=kind, period_end=m[1] + "-" + end, published_at=str(notice.published))


def extract_notice(notice, sid, pages, version):
    """返回可定位到具体页的绝对数量、生效日及种类依据。没有日期或只有计划数均不作数。"""
    filing = filing_info(notice, sid)
    if filing:
        verify_filing_pages(pages, filing, notice.issuer, code=notice.code)
    else:
        head = compact("".join(pages[:2])[:1800])
        codes = set(re.findall(r"(?:证券|股票|公司|A股)代码[:：]?(\d{6})(?!\d)", head))
        if codes != {notice.code} or compact(notice.issuer) not in head:
            raise invalid("公告首页的证券代码或发行人与目录不符")
        title = re.sub(r"^\[(?:临时公告|定期报告)\]", "", compact(notice.title))
        title = re.sub(
            r"^.*?(?:股份有限公司|" + re.escape(compact(notice.issuer)) + r")[:：]?", "", title, count=1
        )
        heading = re.split(r"本公司董事会及|本公司及董事会|重要内容提示", head, maxsplit=1)[0]
        if not title or matching_title(title) not in matching_title(heading):
            raise invalid("公告首页标题与披露目录不符")
    scope = class_scope(pages[:16], notice.code)
    snapshots = period_counts(pages, date.fromisoformat(filing["period_end"])) if filing else []
    for index, page in enumerate(pages, 1):
        text = compact(page)
        if not filing and "回购股份实施结果" in matching_title(notice.title):
            for result in BUYBACK_RESULT.finditer(text):
                when = dated(result)
                quantity = int(result[4].replace(",", ""))
                if (
                    when <= notice.published
                    and quantity > 0
                    and not re.search(r"拟|预计|假设", text[max(0, result.start() - 12) : result.start()])
                ):
                    # 数量是整个方案的累计执行数，不能当成本日又新增了同等数量的库存股。
                    snapshots.append(
                        (
                            when,
                            dict(
                                completed_buyback=str(quantity),
                                title=matching_title(compact(notice.title)),
                                issue="回购已实施完成，尚需完成时或之后的在外股数依据",
                            ),
                            index,
                        )
                    )
        for match in re.finditer(r"(?:截至|截止|生效日期[为:]|自|于)" + DATE, text):
            tail = text[match.end() : match.end() + 300]
            tail = re.split(r"。|；|;|截至|截止", tail, maxsplit=1)[0]
            if match[0].startswith("于") and re.search(
                r"(?:本公司|公司|本行)$", text[max(0, match.start() - 3) : match.start()]
            ):
                tail = "公司" + tail
            if not re.match(
                r"^[起时止,，:：]*(?:(?:本?公司|本行)(?:的)?|普通股|同权|发行在外|总股本|已发行|A股)", tail
            ):
                continue
            if re.search(r"预计|拟.{0,8}(?:为|发行)|测算|假设|不超过|约为", tail):
                continue
            counts = separate_classes(tail)
            if not counts and not re.search("[BH]股", tail):
                counts = class_counts(tail)
            if not counts and not filing:
                counts = completed_change(tail.lstrip("起时止,，:："))
            effective = dated(match)
            if counts and (
                effective <= notice.published
                or not filing
                and match[0].startswith(("生效日期", "自"))
                and not re.search(r"拟|预计|假设", text[max(0, match.start() - 12) : match.start()])
            ):
                snapshots.append((effective, counts, index))
    if DISTRIBUTION.search(notice.title) and not re.search("预案|取消|更正|修订|补充", notice.title):
        pages_text = [compact(p) for p in pages]
        whole_document = "".join(pages_text)
        date_of_record = registration_day(whole_document)
        if date_of_record:
            for index, page in enumerate(pages_text, 1):
                counts = dividend_counts(page, whole_document)
                if counts:
                    snapshots.append((date_of_record, counts, index))
                    text = whole_document
                    if (
                        scope is None
                        and not re.search(r"[BH]股|境外上市外资股|特别表决权", text)
                        and re.search(r"股份类别股权登记日.{0,45}?A股20\d{2}", text)
                        and re.search(r"登记在册的(?:本公司|公司|本行)全体(?:普通股)?股东", text)
                    ):
                        scope = "A"
    return scope, snapshots
