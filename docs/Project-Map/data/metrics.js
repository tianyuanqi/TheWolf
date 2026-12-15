"use strict";

// feature 是地图路径，source 为接口 id，field 指向原始列。相同字段可支持多个指标。
// 只描述总览新版上证指数的日线。指标样本从 sources.js 同一组原始行推导。
const metricList = [
  {
    "id": "close", "name": "收盘点位", "kind": "原始值",
    "feature": "overview/index", "source": "sse-dayk", "field": "close",
    "place": "指数日 K 图上方的「收」", "unit": "点",
    "selector": "series.rows[i].close",
    "read": "按选中交易日读取同一价格版本的收盘点位。对齐该行的 end 日期，不能用顶部概况的最新值替换历史日。",
    "operation": "取当日收盘点位，显示时四舍五入到两位。绘图、比较和后续计算仍用原精度。",
    "missing": "缺少当天有效价格时没有可用读数，不借前一日的收盘点位。",
    "links": ["chart","format","readPrice"]
  },
  {
    "id": "amount", "name": "成交额", "kind": "单位换算",
    "feature": "overview/activity", "source": "sse-dayk", "field": "amount",
    "place": "指数副图切换到「成交额」后的当日读数", "unit": "亿元",
    "selector": "series.rows[i].total.value",
    "read": "取同一交易日、同一指数及对应价格版本的量额。日线的 total 只覆盖当天，沪深北市场合计使用另一套数据。",
    "operation": "后端返回单位为元的十进制金额。前端移八位小数点换成亿元，最后四舍五入到两位。",
    "missing": "量额缺失、版本不匹配或日期未对齐时不能显示该值。价格仍可能可用。",
    "links": ["chart","scale","sum"]
  },
  {
    "id": "ma5", "name": "MA5", "kind": "派生计算",
    "feature": "overview/averages", "source": "sse-dayk", "field": "close",
    "place": "日 K 主图的价格均线 MA5", "unit": "点",
    "selector": "series.rows[i].ma[].value", "period": 5,
    "formula": "close-sma-half-up-4-v1",
    "read": "按 parameters.period = \"5\" 找均线，并用 input_ref 核对取值区间。即使只看最后一天，后端也会读取所需的前四个交易日。",
    "operation": "含当天在内的五个连续交易日，先对同一价格版本的原精度收盘点位求平均。后端按四舍五入保留四位，前端文字再保留两位。",
    "missing": "样本不足时返回空值和 insufficient_samples，界面留空或显示缺值符号。周 K、月 K 按周、月取样。",
    "links": ["chart","series","sma","range"]
  }
];
