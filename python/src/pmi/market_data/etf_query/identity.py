"""将基金目录身份投影到共用的自选、最近浏览与分页搜索。"""

from __future__ import annotations

import re

# 交易所原名中使用的管理人品牌与工商名称不同的情形。
_MANAGER_BRANDS = {
    "上海东方证券资产管理": "东方红",
    "上海国泰海通证券资产管理": "国泰海通",
    "华泰证券（上海）资产管理": "华泰",
    "浙江浙商证券资产管理": "浙商",
    "财通证券资产管理": "财通",
    "中银国际证券": "中银证券",
}


def money_market(fund: dict) -> bool:
    return fund.get("fund_type") in ("交易型货币基金", "货币市场基金", "货币型基金")


def display_name(fund: dict) -> str:
    """按管理人、产品主题、ETF 排列交易所扩位简称，保留增强、主动等产品特征。"""
    name = fund["name"]
    manager = fund.get("manager")
    if not manager:
        return name
    legal = re.split(r"基金管理|股份有限公司|有限责任公司|有限公司", manager, maxsplit=1)[0]
    company = _MANAGER_BRANDS.get(legal, legal)
    if not company:
        return name
    label = next((s for s in [*(fund.get("aliases") or []), name] if "ETF" in s), name)
    topic, marker, suffix = label.partition("ETF")
    # 原名可用管理人全称或缩写，如「工银」「国寿」。匹配基金自己的管理人。
    brands = [company[:i] for i in range(len(company), 1, -1)]
    if company == "兴证全球":
        brands.append("兴全")
    if suffix:
        brand = next((s for s in brands if suffix.endswith(s)), None)
        qualifier = suffix.removesuffix(brand) if brand else suffix
        if qualifier:
            topic = (fund.get("tracking_index") or "").removesuffix("指数") or topic + qualifier
    else:
        prefix = next((s for s in brands if topic.startswith(s)), None)
        if prefix:
            topic = topic.removeprefix(prefix)
        elif not marker:
            topic = (fund.get("tracking_index") or "").removesuffix("指数") or topic
    return company + topic + "ETF"


def visible_profile(fund: dict, catalog_day: str | None, profiles, cutoff: str) -> tuple[dict, list]:
    """目录和已披露档案逐字段合并。生效日晚者优先，同日按披露和入库顺序更正。"""
    versions = []
    if catalog_day and catalog_day <= cutoff:
        values = dict(fund, listed=fund.get("listed_on") or fund.get("listed"))
        versions.append((catalog_day, catalog_day, values))
    versions.extend((on, public, data) for on, public, data in profiles if on <= cutoff and public <= cutoff)
    identity, units = {}, []
    for on, public, data in sorted(versions, key=lambda row: row[:2]):
        identity.update((key, value) for key, value in data.items() if value is not None and value != "")
        if data.get("currency") or data.get("trade_currency"):
            units.append((on, public, data))
    return identity, units


def public_identity(fund: dict) -> dict:
    """只把稳定的证券身份返回给共用查询协议，其余原值留在基金档案。"""
    return {key: fund[key] for key in ("id", "code", "market")} | {
        "name": display_name(fund),
        "pinyin": None,
        "kind": "etf",
    }


def aliases(fund: dict) -> list[str]:
    """搜索简称、交易代码、扩位简称和目录提供的管理人与跟踪指数。"""
    labels = [fund.get(key) for key in ("code", "name", "full_name", "manager", "tracking_index", "index_code")]
    labels.extend(fund.get("aliases") or [])
    return [s for s in labels if isinstance(s, str) and s.strip()]


def saved_names(connection, today: str) -> dict[str, set[str]]:
    """将已下载的官方基金全称与历史名称作为本地搜索别名，普通搜索不取数。"""
    import json

    if not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='etf_query_fact'"
    ).fetchone():
        return {}
    result = {}
    rows = connection.execute(
        "SELECT fund,payload FROM etf_query_fact WHERE kind='profile' AND public_day<=?", (today,)
    )
    for sid, payload in rows:
        profile = json.loads(payload)
        names = result.setdefault(sid, set())
        for key in ("full_name", "name", "tracking_index", "manager", "index_code"):
            if isinstance(profile.get(key), str) and profile[key].strip():
                names.add(profile[key])
    return result
