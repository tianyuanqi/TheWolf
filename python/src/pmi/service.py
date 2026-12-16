"""独立浏览器服务入口；显式配置，启动不初始化样本或自动更新。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pmi.service_config import ServiceConfig


def main() -> None:
    """输出公开连接描述，或按同一冻结配置启动单进程服务。"""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("describe-config", "describe-index-config", "describe-activity-config", "describe-etf-config", "serve"))
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--origin", required=True, action="append")
    parser.add_argument("--index-write-id", action="append", default=[])
    parser.add_argument("--startup-index-id", action="append", default=[])
    parser.add_argument("--index-max-attempts", type=int, default=16)
    parser.add_argument("--index-max-bytes", type=int, default=16 * 1024 * 1024)
    parser.add_argument("--activity-root", type=Path)
    parser.add_argument("--activity-write-series", action="append", default=[])
    parser.add_argument("--activity-startup-series", action="append", default=[])
    parser.add_argument("--activity-block", action="append", default=[], help="series_id=evidence_sha256，撤回后整系列隔离")
    parser.add_argument("--activity-budget-ledger", type=Path)
    parser.add_argument("--activity-budget-cycle", default="activity-budget-v1")
    parser.add_argument("--activity-max-attempts", type=int, default=0)
    parser.add_argument("--activity-max-bytes", type=int, default=0)
    parser.add_argument("--etf-root", type=Path)
    parser.add_argument("--etf-configuration", type=Path)
    parser.add_argument("--etf-evidence", type=Path)
    parser.add_argument("--etf-grant", type=Path)
    parser.add_argument("--etf-write", choices=("false", "true"), default="false")
    parser.add_argument("--etf-refresh-revision")
    for key in ('daily-requests', 'daily-bytes', 'monthly-requests', 'monthly-bytes'):
        parser.add_argument('--periodic-'+key, type=int)
    parser.add_argument("--periodic-manual")
    parser.add_argument("--stock-source-root", type=Path)
    parser.add_argument("--stock-daily-at")
    parser.add_argument("--stock-catalog-daily-root", type=Path)
    parser.add_argument("--stock-source-host", action="append", default=[])
    parser.add_argument("--managed-run-id")
    parser.add_argument("--managed-control-fd", type=int)
    parser.add_argument("--managed-watch-fd", type=int)
    parser.add_argument("--log-dir", type=Path)
    args = parser.parse_args()
    managed = (args.managed_run_id, args.managed_control_fd, args.managed_watch_fd)
    if any(x is not None for x in managed) and (any(x is None for x in managed) or args.action != "serve"):
        parser.error("托管参数必须完整且仅用于serve")
    try:
        from pmi.market_data import ActivityOptions as Options
        activity = Options(args.activity_root, tuple(args.activity_write_series), tuple(tuple(x.split("=")) for x in args.activity_block),
                           args.activity_max_attempts, args.activity_max_bytes, args.activity_budget_cycle,
                           args.activity_budget_ledger, tuple(args.activity_startup_series)) if args.activity_root else None
        if activity is None and (args.activity_startup_series or args.activity_write_series or args.activity_block or args.activity_budget_ledger or args.activity_max_attempts or args.activity_max_bytes):
            raise ValueError("量额选项须显式量额根")
        from pmi.market_data.periodic_budget import ManualGrant, PeriodicOptions
        limits = {key: getattr(args, 'periodic_'+key) for key in ('daily_requests', 'daily_bytes', 'monthly_requests', 'monthly_bytes')}
        periodic = None
        if args.periodic_manual is not None or any(item is not None for item in limits.values()):
            if any(item is None for item in limits.values()):
                raise ValueError('周期额度四项必须完整指定')
            periodic = PeriodicOptions(**limits, manual=ManualGrant.parse(json.loads(args.periodic_manual))
                                       if args.periodic_manual is not None else None)
        etf = None
        if any((args.etf_root, args.etf_configuration, args.etf_evidence, args.etf_grant, args.etf_refresh_revision)) or args.etf_write == "true":
            if any(x is None for x in (args.etf_root, args.etf_configuration, args.etf_evidence)):
                raise ValueError("ETF根、观察池配置和证据配置必须完整指定")
            from pmi.market_data import EtfOptions
            etf = EtfOptions(args.etf_root, args.etf_configuration, args.etf_evidence, args.etf_grant,
                             args.etf_write == "true", args.etf_refresh_revision)
        from pmi.market_data import StockSource
        from pmi.managed_config import disjoint
        stock = None
        if args.stock_source_root:
            if not disjoint(args.data_root, args.stock_source_root):
                raise ValueError('股票来源和工作库须分开')
            stock = StockSource(args.stock_source_root, args.stock_daily_at, tuple(args.stock_source_host))
        elif args.stock_daily_at or args.stock_source_host:
            raise ValueError('股票选项须显式指定来源目录')
        config = ServiceConfig(args.data_root, args.port, tuple(args.origin),
                               index_write_ids=tuple(args.index_write_id), startup_index_ids=tuple(args.startup_index_id),
                               index_max_attempts=args.index_max_attempts, index_max_bytes=args.index_max_bytes, activity_options=activity, periodic_options=periodic, etf_options=etf, stock_source=stock, stock_catalog_daily_root=args.stock_catalog_daily_root)
    except ValueError as error:
        parser.error(str(error))
    if args.action in {"describe-config", "describe-index-config", "describe-activity-config", "describe-etf-config"}:
        descriptor = config.public_descriptor() if args.action == "describe-config" else config.public_index_descriptor()
        if args.action == "describe-activity-config":
            descriptor = config.public_activity_descriptor()
        if args.action == "describe-etf-config":
            descriptor = config.public_etf_descriptor()
        print(json.dumps(descriptor, ensure_ascii=False, sort_keys=True))
        return
    serve_local(config, args.log_dir, managed)


def serve_local(config: ServiceConfig, log_dir: Path | None, managed=(None, None, None)) -> None:
    """两个启动方式使用相同的应用装配、日志和关闭流程。"""
    from pmi.market_data import run_log
    from pmi.runtime_sources import pinned_sources
    if log_dir is not None:
        run_log.configure(log_dir)
    run_log.event("service.start", port=config.port)
    try:
        with pinned_sources():
            _serve(config, managed)
    except Exception as exc:
        run_log.event("service.failed", error=exc)
        raise
    finally:
        run_log.event("service.stop")


def _serve(config: ServiceConfig, managed: tuple) -> None:
    from pmi.api import create_app
    from pmi.hot_reload import HotReload
    app = create_app(config)
    app.add_middleware(HotReload, config=config)
    if managed[0]:
        from pmi.managed_service import serve
        serve(app, config, *managed)
        return
    import uvicorn

    class LocalServer(uvicorn.Server):
        def handle_exit(self, sig, frame):
            # 在 npm 和集成终端里同一次停止会送达父子进程。重复信号也要走完后台任务的关闭流程。
            self.should_exit = True

    server = LocalServer(uvicorn.Config(app, host="127.0.0.1", port=config.port, workers=1,
                                       reload=False, proxy_headers=False, server_header=False, access_log=False))
    server.run()
    if not server.started:
        raise RuntimeError("本机服务未能启动")


if __name__ == "__main__":
    main()
