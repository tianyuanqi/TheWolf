"""IDE 后端入口。也可为独立前端导出公开配置，不监听端口或启动调度。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]


def main() -> None:
    """与联启复用配置和端口，只将公开的连接预期提供给前端。"""
    # spawn 导入本文件时沿用服务传给它的源码目录，不能把工作区重新插到最前面。
    sys.path.insert(0, str(REPO / "python/src"))
    from pmi.managed_config import location, parse
    from pmi.service import serve_local

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--config", default=str(REPO / ".local-data/config.json"))
    parser.add_argument("--inherit-proxy", action="store_true")
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    if not args.inherit_proxy and sys.platform == "darwin":
        for key in list(os.environ):
            if key.lower().endswith("_proxy"):
                del os.environ[key]
    path = location(args.config, directory=False)
    if path.stat().st_size > 65536:
        parser.error("本地配置过大")
    _, config, _ = parse(path.read_text(), REPO, fixed_ports=True)
    if args.describe:
        descriptions = {"": config.public_descriptor(), "INDEX_": config.public_index_descriptor()}
        if config.activity_options:
            descriptions["ACTIVITY_"] = config.public_activity_descriptor()
        if config.etf_options:
            descriptions["ETF_"] = config.public_etf_descriptor()
        print(json.dumps(descriptions))
        return
    serve_local(config, path.parent / "logs")


if __name__ == "__main__":
    main()
