"""四页共用一个本地 API。仅显式提交的更新进队列，读操作不会触发采集。"""

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from pmi.services import Preview, Receipt, Services, events, overview as market, pools, stock as stock_svc
from pmi.services.catalog import Security
from pmi.services.console import Balance, DeleteResult, Inventory, UpdateRecord
from pmi.store.database import FILENAME, SCHEMA_VERSION

from . import models as m


def create_app(services: Services | None = None, *, origin: str = "http://127.0.0.1:5173") -> FastAPI:
    """正常入口传入单一服务实例。无实例时仅生成契约，不能启动或接触本机配置。"""
    instance = uuid4().hex

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if services is None:
            raise RuntimeError("启动须提供独立库和业务服务")
        app.state.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="updates")
        try:
            yield
        finally:
            services.stopping.set()
            app.state.worker.shutdown(cancel_futures=True)
            services.cancel_queued()

    app = FastAPI(title="TheWolf", version="1", docs_url=None, redoc_url=None,
                  openapi_url=None, lifespan=lifespan, responses={"4XX": {"model": m.RequestError}})
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.headers.get("origin", origin) != origin:
            return JSONResponse({"detail": "仅允许本机工作台访问"}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        field = " / ".join(map(str, error.errors()[0]["loc"]))
        return JSONResponse({"detail": f"请求参数不符合要求（{field}）"}, 422)

    @app.exception_handler(ValueError)
    async def invalid(request: Request, error: ValueError):
        return JSONResponse({"detail": str(error)}, 400)

    @app.exception_handler(sqlite3.Error)
    async def database_error(request: Request, error: sqlite3.Error):
        reason = getattr(error, "sqlite_errorname", type(error).__name__)
        return JSONResponse({"detail": f"本地数据库操作失败（{reason}）"}, 503)

    def dispatch(ticket: Receipt) -> Receipt:
        app.state.worker.submit(services.run_queued, ticket.job_id, ticket.updated_at)
        return ticket

    def start(plan: Preview) -> Receipt:
        return dispatch(services.enqueue(plan))

    @app.get("/api/health")
    def health() -> m.Health:
        root = services.root
        return m.Health(instance_id=instance, db_id=services.db_id, schema_version=SCHEMA_VERSION,
                        writable=os.access(root, os.W_OK) and os.access(root / FILENAME, os.W_OK))

    @app.get("/api/overview", response_model=m.Market)
    def overview(period: m.Period = "day", pct_mode: market.PercentileMode = "1y",
                 pct_anchor_sid: str | None = None, pct_start: date | None = None, pct_end: date | None = None):
        return services.market(period, pct_mode=pct_mode, pct_anchor_sid=pct_anchor_sid,
                               pct_start=pct_start, pct_end=pct_end)

    @app.put("/api/overview/anchors")
    def save_anchors(body: m.AnchorInput) -> market.Anchors:
        return services.save_overview_anchors(**body.model_dump())

    @app.post("/api/overview/update", status_code=202)
    def update_overview() -> Receipt:
        return start(services.preview_overview())

    @app.get("/api/flows", response_model=m.Flows)
    def flows(pool_id: int | None = None):
        return services.flows(pool_id)

    @app.post("/api/flows/update", status_code=202)
    def update_flows(body: m.PoolSelection = m.PoolSelection()) -> Receipt:
        return start(services.preview_flows(body.pool_id))

    @app.post("/api/flows/reports", status_code=202)
    def load_pool_reports(body: m.PoolSelection = m.PoolSelection()) -> Receipt:
        return start(services.preview_reports(pool_id=body.pool_id))

    @app.post("/api/flow-pools")
    def create_pool(body: m.NewPool) -> pools.FlowPool:
        return services.create_pool(body.name, body.members)

    @app.patch("/api/flow-pools/{pool_id}")
    def update_pool(pool_id: int, body: m.PoolEdit) -> pools.FlowPool:
        return services.update_pool(pool_id, **body.model_dump(exclude_unset=True))

    @app.put("/api/flow-pools/{pool_id}/home")
    def set_home_pool(pool_id: int) -> list[pools.FlowPool]:
        return services.set_home_pool(pool_id)

    @app.delete("/api/flow-pools/{pool_id}")
    def delete_pool(pool_id: int) -> list[pools.FlowPool]:
        return services.delete_pool(pool_id)

    @app.get("/api/market-events")
    def market_events(year: int | None = None, tag: events.Tag | None = None,
                      starred_only: bool = False) -> events.EventList:
        return services.market_events(year, tag, starred_only)

    @app.post("/api/market-events")
    def new_event(body: m.NewEvent) -> events.MarketEvent:
        return services.save_event(**body.model_dump())

    @app.patch("/api/market-events/{event_id}")
    def update_event(event_id: int, body: m.EventEdit) -> events.MarketEvent:
        return services.save_event(event_id, **body.model_dump(exclude_unset=True))

    @app.delete("/api/market-events/{event_id}")
    def delete_event(event_id: int) -> m.DeletedEvent:
        return m.DeletedEvent(deleted=services.delete_event(event_id))

    @app.post("/api/catalog/update", status_code=202)
    def update_catalog(body: m.CatalogSelection = m.CatalogSelection()) -> Receipt:
        return start(services.preview_catalog(body.kind))

    @app.get("/api/securities")
    def search(q: str = "", kind: m.Kind | None = None) -> list[Security]:
        return services.search(q, kind)

    @app.get("/api/favorites")
    def favorites() -> list[Security]:
        return services.watchlist()

    @app.put("/api/favorites/{sid}")
    def favorite(sid: str, body: m.Favorite) -> list[Security]:
        services.favorite(sid, body.enabled)
        return services.watchlist()

    @app.get("/api/recent")
    def recent() -> list[Security]:
        return services.watchlist("recent")

    @app.post("/api/recent/{sid}")
    def visit(sid: str) -> list[Security]:
        services.visit(sid)
        return services.watchlist("recent")

    @app.get("/api/stocks/{sid}", response_model=m.StockDetail)
    def stock(sid: str, period: m.Period = "day", focus: date | None = None,
              quarter: bool = False, annual: bool = False):
        return services.stock_detail(sid, period=period, focus=focus, quarter=quarter, annual=annual)

    @app.put("/api/stocks/{sid}/anchors")
    def save_stock_anchors(sid: str, body: m.StockAnchorInput) -> stock_svc.StockAnchors:
        return services.save_stock_anchors(sid, **body.model_dump())

    @app.get("/api/etfs/{sid}", response_model=m.EtfDetail)
    def fund(sid: str):
        return services.etf_detail(sid)

    @app.post("/api/securities/{sid}/update", status_code=202)
    def update(sid: str, body: m.Options = m.Options()) -> Receipt:
        return start(services.preview(sid, **body.model_dump()))

    @app.post("/api/etfs/{sid}/reports", status_code=202)
    def load_reports(sid: str) -> Receipt:
        return start(services.preview_reports(sid))

    @app.get("/api/inventory")
    def inventory(q: str = "", kind: m.Kind | None = None, pending: bool = False) -> Inventory:
        return services.inventory(query=q, kind=kind, pending_only=pending)

    @app.get("/api/balances")
    def balances() -> tuple[Balance, ...]:
        return services.balances()

    @app.post("/api/balances/calibrate")
    def calibrate(body: m.Calibration) -> tuple[Balance, ...]:
        services.calibrate(body.alias, body.used)
        return services.balances()

    @app.get("/api/settings")
    def settings() -> m.Settings:
        return m.Settings(years=services.history_years())

    @app.put("/api/settings")
    def set_years(body: m.Settings) -> m.Settings:
        services.set_years(body.years)
        return body

    def selection(body: m.Selection) -> Preview:
        if body.sid is not None:
            return services.preview(body.sid, finance=body.finance, daily=not body.history)
        return services.preview_batch(finance=body.finance, history=body.history)

    def estimate(plan: Preview) -> m.Estimate:
        work = plan.work[0] if plan.work else None
        return m.Estimate(count=plan.count, targets=plan.targets, estimated_requests=plan.estimated_requests,
                          balances=plan.balances, first=work.first if work else None, last=work.last if work else None)

    @app.post("/api/updates/preview")
    def preview(body: m.Selection) -> m.Estimate:
        return estimate(selection(body))

    @app.post("/api/updates", status_code=202)
    def execute(body: m.Confirm) -> Receipt:
        # 客户端不能自定工作项或日期。跨日、年限或批量成员变化需重新预览。
        plan = selection(body)
        current = estimate(plan).model_dump(mode="json")
        if not plan.count or any(current[key] != getattr(body, key) for key in ("targets", "first", "last")):
            raise ValueError("更新范围为空或已变化，请重新预览")
        return start(plan)

    @app.get("/api/updates")
    def records(q: str = "", status: m.RecordStatus | None = None) -> list[UpdateRecord]:
        return services.records(query=q, status=status)

    @app.post("/api/updates/delete")
    def delete_records(body: m.DeleteJobsInput) -> DeleteResult:
        return services.delete_records(body.job_ids)

    @app.get("/api/updates/{job_id}")
    def record(job_id: int) -> Receipt:
        return services.record(job_id)

    @app.delete("/api/updates/{job_id}")
    def delete_record(job_id: int) -> DeleteResult:
        return services.delete_records([job_id])

    @app.get("/api/updates/{job_id}/details", response_model=list[m.JobDetail])
    def details(job_id: int):
        return services.details(job_id)

    @app.post("/api/updates/{job_id}/cancel")
    def cancel(job_id: int) -> Receipt:
        return services.cancel(job_id)

    @app.post("/api/updates/{job_id}/retry", status_code=202)
    def retry(job_id: int) -> Receipt:
        return dispatch(services.enqueue_retry(job_id))

    return app
