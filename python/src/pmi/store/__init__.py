"""方案 1 的本地关系库。只有 initialize 可以创建数据库。"""

from .database import initialize, read, write

__all__ = ["initialize", "read", "write"]
