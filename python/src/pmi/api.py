"""独立浏览器HTTP装配；全部入口先执行目标协议边界，不初始化业务数据。"""
from __future__ import annotations

from pmi.market_data import run_log
import json
import logging
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from pmi.http_boundary import Boundary, Rejected, INDEX_SERIES_OPERATIONS, ACTIVITY_OPERATIONS, ETF_OPERATIONS, STOCK_OPERATIONS, CONSOLE_OPERATIONS
from pmi.http_contract import response_value, verify_resources
from pmi.market_data import ReadUnavailable, SnapshotError, StorageError
from pmi.service_config import ServiceConfig
from pmi.update_service import UpdateService

_LOGGER = logging.getLogger(__name__)
def _dispatch(boundary: Boundary, operation: str, paths: dict, query: dict, updates: UpdateService) -> Response:
    from time import monotonic
    started = monotonic()
    response = _dispatch_value(boundary, operation, paths, query, updates)
    if response.media_type == "application/json":
        try:
            boundary.response(operation, response.status_code, json.loads(response.body))
        except Exception as exc:
            run_log.event("response.invalid", operation=operation, error=exc)
            raise
    elapsed = round((monotonic() - started) * 1000)
    if response.status_code >= 400 or elapsed >= 1500 or operation.startswith("start"):
        run_log.event("response.checked", operation=operation, asset=paths.get("stock_id"),
                      request=paths.get("request_id"), status=response.status_code, elapsed_ms=elapsed)
    return response


def _dispatch_value(boundary: Boundary, operation: str, paths: dict, query: dict, updates: UpdateService) -> Response:
    if operation in STOCK_OPERATIONS | CONSOLE_OPERATIONS:
        return _dispatch_stock(boundary, operation, paths, query)
    if operation in ETF_OPERATIONS:
        return _dispatch_etf(boundary, operation, paths, query)
    if operation in ACTIVITY_OPERATIONS:
        return _dispatch_activity(boundary, operation, paths, query)
    if operation in INDEX_SERIES_OPERATIONS:
        return _dispatch_series(boundary, operation, paths, query, updates)
    if operation == "health":
        return JSONResponse(response_value("Health", {"status": "ok", "service": "thewolf-local-service", "storage": "sqlite"}))
    if operation == "sessionReady":
        descriptor = boundary.config.public_descriptor()
        descriptor.pop("endpoint")
        return JSONResponse(response_value("Ready", {"status": "ready", "instance_id": boundary.instance, **descriptor}))
    raise ValueError("未知业务操作")


def _series_error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(response_value("IndexSeriesError", {"detail": {"code": code, "message": message}}), status_code=status)


def _dispatch_series(boundary: Boundary, operation: str, paths: dict, query: dict,
                     updates: UpdateService) -> Response:
    """新特性只经公共数据门面访问；旧协议视图与新快照显式区分。"""
    if operation == "indexSeriesReady":
        descriptor = boundary.config.public_index_descriptor()
        descriptor.pop("endpoint")
        return JSONResponse(response_value("IndexSeriesReady", {"status": "ready", "instance_id": boundary.instance, **descriptor}))
    if operation in {"overviewRun", "startOverviewRun"}:
        start = operation == "startOverviewRun"
        value = updates.overview_run((paths if start else query)["request_id"], start=start)
        return JSONResponse(response_value("OverviewRun", value), status_code=202 if start else 200)
    if operation == "indexSeriesOperationResult":
        return JSONResponse(response_value("IndexSeriesOperationResult", updates.lookup({**query, "request_id": paths["request_id"]})))
    if operation == "startIndexSeries":
        status, value = updates.start_series(paths["index_id"], paths["request_id"])
        if value is None:
            return Response("Internal Server Error", status_code=500, media_type="text/plain")
        return JSONResponse(response_value("IndexSeriesAcceptedOperation" if status == 202 else "IndexSeriesError", value), status_code=status)
    try:
        boundary.config.check_location()
        data = boundary.config.market_data
        if operation == "marketVersions":
            component, value = "MarketVersions", data.market_versions(etf_daily=query.get("etf_daily") == "1")
        elif operation == "storageStatus":
            component, value = "StorageStatus", data.storage_status()
        elif operation == "overviewUpdateStatus":
            component, value = "OverviewUpdateStatus", data.periodic_status()
        elif operation == "indexSeriesCatalog":
            component, value = "IndexSeriesCatalog", data.index_catalog(query.get("query"))
        elif operation == "indexSeriesStatus":
            component, value = "IndexSeriesUpdateStatus", updates.series_status(paths["index_id"])
        elif operation == "indexSeriesEvidence":
            component, value = "IndexSeriesEvidenceView", data.read_evidence(paths["index_id"], paths["snapshot_id"], paths["object_id"])
        elif operation == "indexSeriesView":
            component = 'StoredPriceOverview' if query['detail'] == 'overview' else 'StoredPriceRange'
            value = data.price_view(paths['index_id'], boundary.config.index_config_id, query)
        elif operation == "indexSeriesCalculations":
            component, value = "IndexSeriesCalculations", data.read_index_calculations(
                paths["index_id"], paths["snapshot_id"], query["formula_version"])
        elif operation == "indexSeriesRange":
            component, value = "IndexSeriesRange", data.read_index_range(paths["index_id"], **query)
        else:
            component, value = "IndexSeriesView", data.read_daily(paths["index_id"], paths.get("snapshot_id", query.get("snapshot_id")))
        boundary.config.check_location()
    except (ReadUnavailable, SnapshotError, OSError, ValueError, KeyError, TypeError) as error:
        prefix = str(error).split(":", 1)[0] if isinstance(error, (SnapshotError, StorageError)) else ""
        if operation == "overviewUpdateStatus":
            message = "服务时钟回退，暂停取数；已有数据继续可读" if prefix == "periodic_clock_regressed" else "自动更新账本或状态暂时无法核验；保留已保存数据，不自动恢复账本"
            return _series_error(409, "index_series_invalid", message)
        if isinstance(error, StorageError):
            status = 422 if prefix in {'range_parameters_invalid', 'coverage_insufficient'} else 404 if prefix == 'storage_publication_not_found' else 409
            public = prefix if prefix in {'range_parameters_invalid', 'coverage_insufficient', 'storage_publication_not_found',
                'storage_observation_not_member', 'storage_activity_binding_invalid', 'storage_quarantined', 'storage_integrity_check_due', 'storage_maintenance_failed'} else 'index_series_invalid'
            return _series_error(status, public, '固定版本或所请求范围暂不可用；不会切换版本或自动恢复')
        if prefix == "calculation_parameters_invalid":
            return JSONResponse(response_value("IndexSeriesCalculationError", {"detail": {
                "code": prefix, "message": "计算参数或指数未准入"}}), status_code=422)
        if prefix == "index_range_invalid":
            return _series_error(422, prefix, "日期范围或字段未准入")
        if prefix == "coverage_insufficient":
            return _series_error(409, prefix, "所选固定快照不能覆盖请求范围")
        if prefix in {"index_evidence_not_found", "index_series_evidence_not_found"}:
            return _series_error(404, "index_series_evidence_not_found", "固定证据不存在或不属于此指数快照")
        return _series_error(409, "index_series_invalid", "本地资料缺失、正在写入或不能安全核验")
    if value is None:
        fixed = "snapshot_id" in paths or "snapshot_id" in query
        return _series_error(404, "index_series_snapshot_not_found" if fixed else "index_series_empty", "尚无对应的已保存资料")
    return JSONResponse(response_value(component, value))


def _dispatch_activity(boundary: Boundary, operation: str, paths: dict, query: dict) -> Response:
    """B业务只调用行情门面；来源未准入或撤回返回明确错误，绝不伪造快照。"""
    from datetime import date
    from pmi.market_data import ActivityError, ACTIVITY_MARKET as MARKET
    try:
        data = boundary.config.market_data
        if operation == "marketActivityReady":
            descriptor = boundary.config.public_activity_descriptor()
            descriptor.pop("endpoint")
            component, value = "MarketActivityReady", {**descriptor, "status": "ready", "instance_id": boundary.instance, "market_anchor_date": data.activity_anchor_date, "market_anchors": data.activity_market_anchors}
        elif operation == "marketActivityOperation":
            component, value = "MarketActivityOperation", data.activity("lookup", query["series_id"], paths["request_id"], boundary.config.activity_config_id, boundary.instance)
        elif operation == "startMarketActivity":
            component, value = "MarketActivityOperation", data.activity("start", paths["series_id"], paths["request_id"], paths["activity_body"], boundary.config.activity_config_id, boundary.instance)
        elif operation == 'marketActivityView':
            component = 'StoredMarketOverview' if query['detail'] == 'overview' else 'StoredActivityRange'
            value = data.activity_view(paths['series_id'], boundary.config.activity_config_id, query)
        elif operation == 'currentMarketActivity':
            key = 'anchor_date' if paths['series_id'] in (MARKET, 'cn-a-turnover-sse-szse') else 'price_snapshot_id'
            if set(query) != {key}:
                raise ActivityError('invalid_activity_parameters', 422)
            component, value = 'MarketActivityCurrent', data.activity('current', paths['series_id'], query[key])
        else:
            components = {"fixedMarketActivity": ("fixed", "MarketActivitySnapshot"),
                          "marketActivityCalculations": ("calculations", "MarketActivityCalculations"),
                          "marketActivityEvidence": ("evidence", "MarketActivityEvidence")}
            action, component = components[operation]
            args = [paths["series_id"], paths["activity_id"]]
            if action == "calculations":
                args.append(query["formula_version"])
            if action == "evidence":
                args.append(paths["object_id"])
            value = data.activity(action, *args)
        if value is None:
            raise ActivityError("activity_not_found", 404)
        return JSONResponse(response_value(component, value))
    except StorageError as error:
        code = str(error)
        status = 422 if code in {'range_parameters_invalid', 'coverage_insufficient'} else 404 if code == 'storage_publication_not_found' else 409
        return JSONResponse(response_value('MarketActivityError', {'detail': {'code': code, 'message': '固定量额版本、绑定或请求范围不可用'}}), status_code=status)
    except ActivityError as error:
        return JSONResponse(response_value("MarketActivityError", {"detail": {"code": error.code, "message": "量额资料不可用；请核对来源准入、固定引用或更新状态"}}), status_code=error.status)
    except (ReadUnavailable, SnapshotError, OSError, ValueError, KeyError, TypeError):
        return JSONResponse(response_value("MarketActivityError", {"detail": {"code": "activity_invalid", "message": "量额资料不能安全重放；只读入口不会恢复"}}), status_code=409)


def _dispatch_etf(boundary: Boundary, operation: str, paths: dict, query: dict) -> Response:
    """ETF正式端点只调用公开数据用例；不存在假数据或隐式初始化后备。"""
    from pmi.market_data import EtfError as FlowError, PeriodicBudgetError as BudgetError
    try:
        data, status = boundary.config.market_data, 200
        if operation == "etfFlowReady":
            descriptor = boundary.config.public_etf_descriptor()
            descriptor.pop("endpoint")
            component, value = "EtfReady", {**descriptor, "status": "ready", "instance_id": boundary.instance}
        elif operation == "currentEtfFlow":
            component, value = "EtfCurrent", data.etf_flow("current", boundary.instance)
        elif operation == "etfFlowView":
            component, value = "EtfView", data.etf_flow("view", paths["snapshot_id"], mode=query["mode"],
                period=int(query["period"]), end=query.get("end"), group=query.get("group"),
                daily_revision=query.get("daily_revision"))
        elif operation == "etfFlowEvidence":
            component, value = "EtfEvidence", data.etf_flow("evidence", paths["snapshot_id"], paths["object_id"])
        elif operation == "etfFlowHolderReport":
            component, value = "EtfHolderReport", data.etf_flow("holder_report", paths["snapshot_id"],
                paths["member_id"], paths["report_id"], query['end'], daily_revision=query.get("daily_revision"))
        elif operation == "etfFlowOperation":
            component, value = "EtfOperation", data.etf_flow("operation", paths["request_id"], boundary.instance)
        elif operation == "startEtfFlow":
            status, value = data.etf_flow("start", paths["request_id"], paths["etf_body"], boundary.instance)
            component = "EtfOperation"
        else:
            raise FlowError("etf_unknown_operation", 404)
        return JSONResponse(response_value(component, value), status_code=status)
    except (FlowError, BudgetError) as error:
        return JSONResponse(response_value("EtfError", {"detail": {"code": error.code,
            "message": "ETF资料或更新状态不可用；请核对配置、授权额度及原请求记录，读取不会自动取数或恢复"}}), status_code=error.status)
    except (ReadUnavailable, SnapshotError, OSError, ValueError, KeyError, TypeError):
        return JSONResponse(response_value("EtfError", {"detail": {"code": "etf_invalid_data",
            "message": "ETF资料或引用无法安全核验；已保存版本保留，不用假数据代替"}}), status_code=409)


def _dispatch_stock(boundary: Boundary, operation: str, paths: dict, query: dict) -> Response:
    from pmi.market_data import StockError, StockReadErrors
    stock = boundary.config.market_data.stock_lookup
    try:
        boundary.config.check_location()
        status = 200
        mixed = query.get("include_etf") == "1"
        if operation == "dataConsole":
            value = stock.snapshot(quick=query.get("quick") == "1")
        elif operation == "dataConsolePreview":
            value = stock.preview(query.get("asset"), query["kinds"].split(","), query.get("price_scope", "daily"))
            if not paths.get("console_scope"):
                value.pop("scope_notes", None)
        elif operation == "startDataConsole":
            status, value = 202, stock.update(paths["request_id"], paths["stock_body"])
        elif operation == "stockCatalog":
            value = stock.catalog(query.get("query", ""), int(query.get("offset", "0")), include_etf=mixed)
        elif operation == "stockQuotes":
            boundary.config.check_write_paths()
            value = stock.quotes(query["ids"].split(","), quick=query.get("quick") == "1")
        elif operation == "stockEtfQuery":
            value = stock.read_etf(paths["stock_id"], manager_coverage=paths["etf_manager"],
                              quick=paths["etf_price_note"] and query.get("quick") == "1",
                              estimates=paths["etf_estimates"], dated_metrics=paths["etf_dated"], availability=paths["etf_availability"], report_sources=paths["etf_reports"], as_of=query.get("as_of"),
                              report=query.get("report"), window=int(query.get("days", "60")),
                              nav_page=int(query["nav_page"]) if "nav_page" in query else None)
            if not paths["etf_price_note"]:
                for row in (*value["rows"], *value.get("latest_rows", {}).values()):
                    row.pop("price_change_note", None)
            if not paths["etf_shares"]:
                for row in value["rows"]:
                    for field in ("raw_change", "raw_issue", "change_issue", "flow_issue"):
                        row.pop(field, None)
                value["totals"] = [{k:t[k] for k in ("days", "value")} for t in value["totals"]]
            if not paths["etf_history"]:
                value["job"].pop("after_close", None)
                for row in value["rows"]:
                    for field in ("open", "high", "low", "cumulative_nav", "reported_size_cny"):
                        row.pop(field, None)
        elif operation == "startStockEtfDownload":
            boundary.config.check_write_paths()
            sid = paths["stock_id"]
            status, value = 202, stock.download_etf(sid, paths["request_id"], after_close=paths["stock_body"].get("after_close"))
            if not paths["etf_history"] and "after_close" not in paths["stock_body"]:
                value.pop("after_close", None)
            if not paths["etf_availability"]:
                value.pop("result", None)
        elif operation == "stockFavorites":
            value = stock.favorites()
        elif operation == "stockRecent":
            value = stock.recent()
        elif operation == "stockDefault":
            boundary.config.check_write_paths()
            value = {"stock": stock.default_stock(include_etf=mixed)}
        elif operation == "recordStockVisit":
            boundary.config.check_write_paths()
            value = stock.record_visit(paths["stock_id"], paths["request_id"])
        elif operation == "setStockFavorite":
            boundary.config.check_write_paths()
            value = stock.set_favorite(paths["stock_id"], paths["stock_body"]["selected"], paths["request_id"])
        elif operation == "stockResearch":
            boundary.config.check_write_paths()
            options = {"as_of":query["as_of"]} if "as_of" in query else {}
            value = stock.research(paths["stock_id"], quarter_series=paths.get("quarter_series", False), **options)
            if not paths.get("business_profile"):
                for report in value.get("business", []):
                    report.pop("source_totals", None)
            if not paths.get("roe_profile"):
                for report in value.get("finance", []):
                    for metric in report["metrics"]:
                        if metric.pop("quarter_method", None) == "估算":
                            metric.update(quarter=None, quarter_reason="新版财务趋势可查看本项单季估算", quarter_proof="")
                    for point in report.get("quarter_series", []):
                        if point.pop("method", None) == "估算":
                            point.update(value=None, reason="新版财务趋势可查看本项单季估算", proof="")
            if not paths.get("finance_profile"):
                value["valuation"].pop("dividend", None)
                for r in value.get("finance", []):
                    for field in ("ttm_parent", "ttm_sales", "disclosure"):
                        r.pop(field, None)
            if not paths.get("a_share_profile"):
                value["valuation"].pop("a_share_cap", None)
                value["valuation"].pop("a_share_note", None)
            if not paths.get("structured_profile"):
                value.pop("filings", None)
                for report in value.get("business", []):
                    report["lines"] = [line for line in report["lines"] if "page" in line]
        elif operation == "stockDetails":
            boundary.config.check_write_paths()
            value = stock.details(paths["stock_id"])
        elif operation in {"stockPeerDownload", "startStockPeerDownload"}:
            boundary.config.check_write_paths()
            if operation == "startStockPeerDownload":
                status, value = 202, stock.download_peers(paths["stock_id"], paths["request_id"])
            else:
                value = stock.peer_status(paths["stock_id"])
        elif operation == "startStockDownload":
            # start 在取得同一写租约后检查维护状态，并原子登记请求与订单。
            body = paths["stock_body"]
            status, value = 202, stock.start(paths["stock_id"], paths["request_id"], body["plan_id"], body.get("report_kind"))
        else:
            boundary.config.check_write_paths()
            value = stock.file(paths["stock_id"], paths["kind"], paths["object_id"])
        if not mixed and operation in {"stockFavorites", "stockRecent", "recordStockVisit", "setStockFavorite"}:
            value = {"items": [r for r in value["items"] if r.get("kind") != "etf"]}
        if operation in {"stockDetails", "startStockDownload"}:
            value = dict(value, requested_id=paths["stock_id"])
            if not paths.get("structured_profile"):
                value.pop("page_complete", None)
                value.pop("job_active", None)
            if not paths.get("filing_coverage"):
                value.pop("local_plan_id", None)
                value["materials"] = [{k: v for k, v in part.items() if k not in ("coverage", "periods_to_check")}
                                      for part in value["materials"]]
        boundary.config.check_location()
        varies = any(key in paths for key in ("filing_coverage", "quarter_series", "etf_history", "console_scope"))
        return JSONResponse(value, status_code=status, headers={"Vary":"Accept"} if varies else None)
    except StockError as error:
        run_log.event("stock.rejected", operation=operation, asset=paths.get("stock_id"), error=error)
        if operation == "startStockDownload":
            _LOGGER.info("个股订单 %s %s：%s", paths["stock_id"], paths["request_id"], error.code)
        return JSONResponse({"detail": {"code": error.code, "message": error.message}}, status_code=error.status)
    except StockReadErrors as error:
        run_log.event("stock.read_failed", operation=operation, asset=paths.get("stock_id"), error=error)
        message = "本地资料库暂不可用，请重试读取当前状态"
        if isinstance(error, StorageError):
            if str(error) == "storage_writer_busy":
                message = "本地资料库正忙，请稍后重试"
            elif str(error) == "storage_maintenance_failed":
                message = "本地资料库维护检查失败，请检查本地服务状态"
            elif str(error).startswith("storage_etf_query_"):
                message = "ETF 本地资料完整性校验失败，请核对原件和版本记录"
        if operation == "startStockDownload":
            detail = str(error) if isinstance(error, StorageError) else type(error).__name__
            _LOGGER.warning("个股订单 %s %s：%s", paths["stock_id"], paths["request_id"], detail)
            message += f"（请求 {paths['request_id']}）"
        return JSONResponse({"detail": {"code": "stock_store_unavailable", "message": message}}, status_code=409)


def create_app(config: ServiceConfig) -> FastAPI:
    """从显式配置装配一个实例；没有环境默认根或隐式样本，启写仍须显式请求。"""
    verify_resources()
    app = FastAPI(title="TheWolf Local Service", docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False)
    boundary = Boundary(config, str(uuid.uuid4()))
    app.state.config = config
    app.state.boundary = boundary
    run_log.event("service.configured", instance=boundary.instance, port=config.port)
    updates = UpdateService(boundary)
    app.state.updates = updates
    app.add_event_handler("startup", config.market_data.start_maintenance)
    app.add_event_handler("startup", updates.start_startup)
    app.add_event_handler("startup", config.market_data.stock_lookup.start_schedule)
    app.add_event_handler("startup", config.market_data.stock_lookup.start_inventory)
    app.add_event_handler("shutdown", config.market_data.stock_lookup.close)

    async def close_index_workers() -> None:
        if not await run_in_threadpool(updates.close):
            raise RuntimeError("指数worker未在关闭期限内退出")

    app.add_event_handler("shutdown", close_index_workers)

    async def endpoint(request: Request) -> Response:
        operation, paths, query = request.state.invocation
        return await run_in_threadpool(_dispatch, boundary, operation, paths, query, updates)

    for path, item in boundary.spec["paths"].items():
        for method in ("get", "post", "options"):
            if method in item:
                app.add_api_route(path, endpoint, methods=[method.upper()], name=item[method]["operationId"])

    @app.middleware("http")
    async def guard(request: Request, call_next) -> Response:
        # 中间件覆盖框架404/405/异常；任何拒绝均在业务入口之前完成。
        bound = False
        ready = False
        operation = None
        try:
            headers = boundary.headers(request)
            if request.method == "OPTIONS":
                method, names = boundary.preflight(request, headers)
                response = Response(status_code=204, headers={
                    "Access-Control-Allow-Methods": method, "Access-Control-Allow-Headers": names,
                    "Access-Control-Max-Age": "0", "Vary": "Origin, Access-Control-Request-Method, Access-Control-Request-Headers"})
            else:
                operation, paths, query, bound = await boundary.actual(request, headers)
                ready = operation in {"sessionReady", "indexSeriesReady", "marketActivityReady", "etfFlowReady"}
                request.state.invocation = (operation, paths, query)
                response = await call_next(request)
        except Rejected as error:
            run_log.event("api.rejected", operation=operation, error=error, status=error.status)
            value = {"detail": {"code": error.code, "message": error.message}}
            response = JSONResponse(response_value("BoundaryError" + str(error.status), value), status_code=error.status)
            if error.allow:
                response.headers["Allow"] = error.allow
        except Exception as error:
            # 边界不返回原异常/路径；异常类型保留供本机诊断，不能伪装成功。
            run_log.event("api.exception", operation=operation, error=error)
            _LOGGER.error("本地API内部失败：%s", type(error).__name__)
            response = Response("Internal Server Error", status_code=500, media_type="text/plain")
            bound = ready = False
        if request.method != "OPTIONS":
            response.headers["Cache-Control"] = "no-store"
        if bound or ready:
            response.headers["X-Wolf-Instance"] = boundary.instance
            response.headers["X-Wolf-Config"] = boundary.configuration_id(operation)
        origins = [v.decode("latin-1") for k, v in request.scope["headers"] if k.lower() == b"origin"]
        if len(origins) == 1 and origins[0] in config.allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origins[0]
            response.headers["Access-Control-Expose-Headers"] = "X-Wolf-Instance, X-Wolf-Config"
        if request.method != "OPTIONS" or "Vary" not in response.headers:
            response.headers.add_vary_header("Origin")
        if request.method == "HEAD":
            response = Response(status_code=response.status_code, headers=dict(response.headers))
        return response

    return app
