"""仅由手动命令入口解析托管配置，不启动日常服务。"""
from pathlib import Path

from .managed_config import parse


def configuration(path: Path):
    _, config, _ = parse(path.read_text(), Path(__file__).resolve().parents[3], fixed_ports=True)
    return config
