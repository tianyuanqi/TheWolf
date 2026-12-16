"""HTTP 只接收应用操作，存储、来源与后台执行器留在数据层。"""


class StockApplication:
    def __init__(self, lookup):
        self.start_schedule = lookup.start_schedule
        self.start_inventory = lookup.console.start_inventory
        self.close = lookup.close
        self.snapshot = lookup.console.snapshot
        self.preview = lookup.console.preview
        self.update = lookup.console.start
        self.catalog = lookup.catalog
        self.quotes = lookup.quotes
        self.read_etf = lookup.read_etf
        self.download_etf = lookup.download_etf
        self.favorites = lookup.favorites
        self.recent = lookup.recent
        self.default_stock = lookup.default_stock
        self.record_visit = lookup.record_visit
        self.set_favorite = lookup.set_favorite
        self.research = lookup.research
        self.details = lookup.details
        self.download_peers = lookup.peers.start
        self.peer_status = lookup.peers.status
        self.start = lookup.start
        self.file = lookup.file
