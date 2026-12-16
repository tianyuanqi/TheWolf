"""扩长窗口时补回已发布且同口径的旧日期。当前版本优先，旧版只能提供更早的日期。"""
from __future__ import annotations

from .ranges import Ranges


def earlier(connection, domain: str, subject: str, policy: str, start: str, before: str):
    """倒序挑选能向前延伸的版本。返回每版可复用的半开区间，不复活后来改动的行。"""
    if start >= before:
        return []
    versions = connection.execute("""SELECT id,coverage_start,coverage_end FROM publication
        WHERE domain_id=? AND subject=? AND legacy_status='published' AND coverage_start<? AND coverage_end>=?
        ORDER BY sequence DESC""", (domain, subject, before, start))
    result = []
    reader = Ranges(connection)
    for pid, first, last in versions:
        if first >= before or reader.header(pid, domain, subject)['source_policy_version'] != policy:
            continue
        result.append((pid, max(first, start), before))
        before = first
        if before <= start:
            break
    return result
