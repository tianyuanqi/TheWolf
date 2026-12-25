"""单机新版后端。只使用新库，绝不回退至其他配置或数据目录。"""

import socket
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from pmi.web import create_app
from pmi.web.local import DATABASE, MATERIALS, local_services


if __name__ == "__main__":
    # 先占用固定端口，端口冲突时不能执行第二次启动回收。
    with socket.create_server(("127.0.0.1", 8000)) as sock:
        app = create_app(local_services(DATABASE, MATERIALS))
        config = uvicorn.Config(app, proxy_headers=False, access_log=False)
        uvicorn.Server(config).run(sockets=[sock])
