"""方案 1 独立取数适配器。导入时不联网、不打开数据库或私有配置。"""

from .core import Request, Result, https, run

__all__ = ["Request", "Result", "https", "run"]
