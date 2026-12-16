"""手动行情总览的历史窗口和已核定的来源范围。"""

HISTORY_CALENDAR = "cn-indices-sse-szse-2016-2026-v2"
HISTORY_BEFORE = "overview-before-shanghai-day-v2"
HISTORY_CLOSE = "overview-through-shanghai-close-v2"
PRICE_POLICY = "index-official-daily-v3"
ACTIVITY_POLICY = "activity-exchange-dayk-v3"
BSE_OPEN = "2021-11-15"
# 深交所实测约 200 个收盘日。留出盘中行、节假日和短期跨日续传空间。
SZSE_RECENT_SESSIONS = 180
FIRST_SESSION = {"sse:000688:price": "2019-12-31"}
