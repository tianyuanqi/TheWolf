"""按北京时间每日一次，完整三市名录准备就绪后才向搜索发布。"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from time import monotonic

from .catalog import read_catalog
from .exchanges import make_row, sh_catalog, sz_catalog, write_json
from .repository import StockRepository
from .sources import SHANGHAI, StockError, local_bytes

ROOT = Path(__file__).resolve().parents[5]
BJ = "https://www.bse.cn/nq/listedcompany.html"


def today():
    return datetime.now(SHANGHAI).date()


def fingerprint(p):
    return sha256(local_bytes(p, 16 * 1024 * 1024)).hexdigest()


@contextmanager
def day_lock(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "daily.lock").open("a+b") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def browser_pages(evidence, stopping):
    """停止项目时终止自有的浏览器采集进程，不启动后续翻页。"""
    try:
        process = subprocess.Popen(["node", str(ROOT / "tools/stock_catalog_bse.cjs"), str(evidence)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    except FileNotFoundError:
        raise ValueError("北交所名录读取缺少 Node 运行环境") from None
    with process as proc:
        deadline = monotonic() + 300
        try:
            while not stopping() and monotonic() < deadline:
                try:
                    _, err = proc.communicate(timeout=0.5)
                except subprocess.TimeoutExpired:
                    continue
                if proc.returncode:
                    raise ValueError("北交所浏览器未取齐：" + (err.strip().splitlines() or ["无响应"])[0][:140])
                return
            raise ValueError("北交所读取被停止或超时")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()


def bse_catalog(raw, observed, stopping=lambda: False):
    evidence = raw / "bj-visible-pages.json"
    browser_pages(evidence, stopping)
    pages = json.loads(local_bytes(evidence, 6*1024*1024))
    if not pages or len(pages)>120 or any(len(p)!=20 for p in pages[:-1]) or not 1<=len(pages[-1])<=20:
        raise ValueError("北交所分页不完整")
    codes = [code for p in pages for code,_ in p]
    if codes != sorted(set(codes)):
        raise ValueError("北交所分页顺序或代码重复")
    return {"source_id":"R19c","source_url":BJ,"as_of":observed,"boards":{"北交所":{
        "total":len(codes),"page_count":len(pages),"pages":[
            {"number":i,"rows":[make_row(c,n) for c,n in p]} for i,p in enumerate(pages,1)]}}}


def collect(folder, stamp, stopping):
    raw = folder / "raw"
    raw.mkdir(mode=0o700,exist_ok=True)
    for market,fn in [("SH",sh_catalog),("SZ",sz_catalog),("BJ",bse_catalog)]:
        try:
            if stopping():
                raise ValueError("项目正在退出")
            val = fn(raw,stamp) if market != "BJ" else fn(raw,stamp,stopping=stopping)
            write_json(folder / f"catalog-{market}.json", val)
        except Exception as exc:
            raise ValueError(f"{market} 名录获取或分板核对失败：{exc}") from exc


def verified(folder, day, receipt):
    if (receipt["as_of"] != day.isoformat() or set(receipt["files"]) !=
            {f"catalog-{market}.json" for market in ("SH","SZ","BJ")}):
        raise ValueError("当日来源凭据不符")
    for name, expected in receipt["files"].items():
        if fingerprint(folder / name) != expected:
            raise ValueError("当日目录文件已变动")
    batch = read_catalog(folder, day)
    batch["sources"] = {k: {"id":src,"sha256":receipt["files"][f"catalog-{k}.json"]}
                        for k,src in (("SH","R19a"),("SZ","R19b"),("BJ","R19c"))}
    return batch


def update_stock_catalog(state: Path, store: StockRepository, *, apply=True, collect_fn=collect,
                         clock=today, stopping=lambda: False, check_writes=lambda: None):
    """项目内日更方法。同一北京时间日期最多采集一轮，重开项目先查持久化结果。"""
    day = clock()
    stamp = day.isoformat()
    with day_lock(state):
        if stopping():
            return {"as_of":stamp,"status":"stopped"}
        folder = state / stamp
        folder.mkdir(mode=0o700,exist_ok=True)
        ready, started, failed = (folder / n for n in ("ready.json","started.json","failed.json"))
        with store.db.read() as c:
            if store.read(c,"catalog-day") == stamp:
                return {"as_of":stamp,"status":"already_published"}
        check_writes()
        if failed.exists():
            failure = json.loads(failed.read_bytes())
            if apply:
                store.catalog_failed(stamp,failure["market_issue"])
            raise ValueError(failure["market_issue"])
        if not ready.exists():
            if started.exists():
                raise ValueError("当日采集已开始但无完整回执；不再联网，不发布")
            write_json(started,{"day":stamp,"started_at":datetime.now(SHANGHAI).isoformat()})
            try:
                collect_fn(folder, stamp, stopping)
                if clock() != day:
                    raise ValueError("采集已跨北京时间自然日")
                read_catalog(folder,day)
                write_json(ready, {"as_of":stamp,"files":{
                    f"catalog-{m}.json":fingerprint(folder/f"catalog-{m}.json") for m in ("SH","SZ","BJ")}})
            except Exception as exc:
                msg=str(exc)
                # 页面只显示安全的市场提示，网络/代理细节不进数据库。
                market = msg.split(" ",1)[0]
                label = {"SH":"沪市","SZ":"深市","BJ":"北市"}.get(market,"三市")
                issue = f"{label}目录未通过当天获取与核对，保留原目录"
                write_json(failed,{"as_of":stamp,"market_issue":issue,"error_type":type(exc).__name__})
                if apply and not stopping():
                    store.catalog_failed(stamp,issue)
                raise ValueError(issue) from exc
        receipt = json.loads(ready.read_bytes())
        batch = verified(folder,day,receipt)
        result = {"as_of":stamp,"counts":dict(Counter(r["market"] for r in batch["stocks"])),
                  "status":"verified"}
        if stopping():
            return {"as_of":stamp,"status":"stopped"}
        if apply:
            if clock() != day:
                raise ValueError("已跨日，不发布上一观察日为今日目录")
            check_writes()
            try:
                store.refresh(batch,stamp)
            except StockError as exc:
                store.catalog_failed(stamp,exc.message)
                raise
            with store.db.read() as c:
                saved=store.catalog_data(c)
                if (saved.get("sources")!=batch["sources"] or not saved["complete"] or
                        saved["as_of"]!=stamp or len(saved["stocks"])!=len(batch["stocks"])):
                    raise ValueError("正式目录指针未指向本次批次")
            result["status"]="published"
        return result
