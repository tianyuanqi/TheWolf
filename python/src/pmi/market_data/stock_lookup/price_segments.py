"""按本股的日历找缺口，把每个通过校验的交易所区间留给下次续传。"""
from pmi.market_data import run_log
from pmi.market_data.index_history_calendar import TradingRange, missing_ranges
from pmi.market_data.storage.database import StorageError, canonical
from .sources import StockError, day, invalid, price_start, validate_price_row


class PriceGap(StockError):
    def __init__(self, window, reason):
        gaps = window.all_gaps()
        missing = [on for span in gaps for on in span.dates]
        spans = '、'.join(span.start if span.start == span.end else f'{span.start} 至 {span.end}' for span in gaps)
        rows = sorted(window.rows.values(), key=lambda row: row['date'])
        info = f"已核实 {len(rows)} 天" + (f"（{rows[0]['date']} 至 {rows[-1]['date']}）" if rows else '')
        if rows and missing and missing[0] < rows[0]['date'] and not window.material.spec.get('listed_on'):
            info += '，首条行情之前的上市及停牌情况待核'
        super().__init__('stock_price_gap', f'{reason}。{info}，待补 {len(missing)} 天（{spans}）')
        data = window.data()
        data.update(coverage_start=rows[0]['date'] if rows else None, coverage_end=rows[-1]['date'] if rows else None)
        self.preview = dict(note=f"目标收盘日 {window.end} · {self.message}", target=str(window.end), missing=missing, data=data,
                            source=window.material.spec.get('source', ''))
        if window.failed_ranges:
            self.preview['failed_ranges'] = window.failed_ranges


class PriceWindow:
    def __init__(self, inputs, sid, end, material, previous, basis, *, origin=None):
        self.inputs, self.sid, self.end, self.material, self.basis = inputs, sid, end, material, basis
        self.rows = {r['date']: r for r in (previous or {}).get('rows', [])}
        self.on_target = inputs.plan.get("on_target_price")
        self.invalid_row = None
        self.failed_ranges = []
        requested = material.spec.get("price_from")
        start = day(requested) if requested else price_start(end)
        self.first = min(start, day(min(self.rows))) if self.rows else start
        if origin is None:
            origin = inputs.saved_price_origin(basis)
        # 分段只证明已取得的交易日。未完成的旧任务不能把新任务扩到配置范围以外。
        # 上方已发布的连续历史仍保留，扩大年限时再复用命中本次窗口的分段。
        material.retained_from = self.first
        spec = material.spec
        for facts in (previous or {}, origin):
            if not facts.get('listed_on'):
                continue
            if spec.get('listed_on', facts['listed_on']) != facts['listed_on']:
                raise invalid('既有行情与本次核实的上市日期不符')
            for key in ('listed_on', 'listing_evidence', 'listing_object'):
                if key in facts:
                    spec.setdefault(key, facts[key])
        if spec.get('listing_object'):
            material.retained.add(spec['listing_object'])
        suspensions = {r['date']: r for facts in (origin, previous or {}, spec) for r in facts.get('suspensions', [])}
        if suspensions:
            spec['suspensions'] = [r for on, r in sorted(suspensions.items()) if str(self.first) <= on <= str(end)]
        self.expected = inputs.source.expected_price_dates(sid, self.first, end, spec)
        if not self.expected:
            raise invalid('截至目标收盘日没有应有的交易日')
        wanted = set(self.expected)
        # 留存窗口可早于本单，任何恢复、补段和重试均不得扩大用户选择。
        self.allowed = wanted.intersection(spec.get("allowed_dates", wanted))
        limit = price_start(end).isoformat()
        self.allowed = {on for on in self.allowed if on >= max(requested or limit, limit)}
        if self.rows.keys() - wanted:
            raise invalid('已有行情与本次核实的上市日、停牌记录或交易日历不符')
        for part in inputs.price_segments(basis, wanted - self.rows.keys()):
            for row in part['rows']:
                on = row['date']
                if on in wanted:
                    if on in self.rows and self.rows[on] != row:
                        raise invalid('已核实的两个区间在同一天有不同的行情')
                    self.rows[on] = row
            material.retained.update(r['object_id'] for r in part['files'])

    def fetch_prices(self, url, limit, dates, is_empty):
        """仅在手动单日请求当天收盘时复查合法空表，旧日期和整段历史按原规则处理。"""
        plan = self.inputs.plan
        if (len(dates) != 1 or dates[0] != plan.get("as_of")
                or not (plan.get("first_click_at") or "allowed_dates" in self.material.spec)):
            return self.inputs.fetch("prices", url, limit)

        def pending(raw):
            try:
                return is_empty(raw)
            except (ValueError, StockError, TypeError, KeyError, IndexError):
                # 交还原解析流程，保留原有的错码、错日和归档分界判定。
                return False
        return self.inputs.fetch("prices", url, limit, pending=pending)

    def notify_target(self):
        """仍缺旧段先核当日股本。行情已齐时由调用方先发布整段再核股本。"""
        row = self.rows.get(str(self.end))
        if row and self.on_target and self.all_gaps():
            callback, self.on_target = self.on_target, None
            callback(row)

    def all_gaps(self):
        return missing_ranges(TradingRange(self.expected), self.rows.keys())

    def gaps(self, defer=()):
        excluded = set(self.expected) - self.allowed
        return missing_ranges(TradingRange(self.expected), self.rows.keys() | excluded | set(defer))

    def accept(self, rows, requested, url, raw, media, *, cached=False, archive_evidence=None):
        rows = sorted(rows, key=lambda r: r['date'])
        received = {r['date'] for r in rows}
        if len(received) != len(rows) or received - set(requested):
            raise invalid('交易所返回了重复日期或所请求区间以外的行情')
        valid = []
        for row in rows:
            try:
                validate_price_row(row)
            except (StockError, KeyError) as exc:
                self.invalid_row = f"{row['date']} · {exc}"
                continue
            valid.append(row)
        complete_validation = len(valid) == len(rows)
        if not complete_validation:
            archive_evidence = None
        rows = valid
        received = {r['date'] for r in rows}
        if rows or archive_evidence is not None:
            segment = (self.basis, rows, self.first, self.history(), self.material) if rows else None
            evidence = {"archive_evidence": archive_evidence} if archive_evidence is not None else {}
            refs = self.inputs.save('prices', url, [(url, raw)], media, reusable=received == set(requested), cached=cached,
                                    price_segment=segment, **evidence)
        if rows:
            self.material.retained.add(refs[0]['object_id'])
            self.material.spec['source_url'] = url
            self.rows.update((r['date'], r) for r in rows)
            self.notify_target()
        run_log.event("segment.checked", asset=self.sid, kind="prices", first=min(requested, default=None), last=max(requested, default=None),
                      count=len(valid), state="valid" if complete_validation and len(valid)==len(requested) else "partial")
        return complete_validation

    def history(self):
        return {k: self.material.spec[k] for k in ('listed_on', 'listing_evidence', 'previous_code', 'suspensions', 'listing_object', 'mapping_object')
                if k in self.material.spec}

    def data(self):
        return dict(stock_id=self.sid, kind='prices', price_type='不复权', currency='CNY', turnover_basis=self.basis,
                    volume_unit='股', amount_unit='元', coverage_start=str(self.first), coverage_end=str(self.end),
                    rows=[self.rows[on] for on in sorted(self.rows)], **self.history())

    def collect(self, fetch, *, recover=None, order_gaps=None, resume=None):
        try:
            self.notify_target()
            if recover:
                recover()
            gaps = self.gaps()
            if order_gaps is not None:
                gaps = order_gaps(gaps)
            for gap in gaps:
                fetch(gap)
            if resume:
                resume()
        except StockError as exc:
            raise PriceGap(self, exc.message) from exc
        except StorageError:
            raise
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            raise PriceGap(self, '交易所返回的行或字段无法核实') from exc
        if self.all_gaps():
            reason = self.invalid_row or '交易所未返回全部应有日期'
            if self.failed_ranges:
                issue = self.failed_ranges[-1]
                reason = f"{issue['source']} {issue['first']} 至 {issue['last']} · {issue['reason']}"
            raise PriceGap(self, reason)
        return canonical(self.data())
