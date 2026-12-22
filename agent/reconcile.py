"""核对：Agent 计算结果 vs 你手工做的利润表。"""
from __future__ import annotations

ITEMS = [
    "营业收入", "食材：总部进货", "食材：快驴", "食材：自采食材", "物料：包材及用品",
    "人工：人员工资", "房租", "品牌运营费", "水电燃煤", "净利润",
]


def agent_value(res, item):
    if item == "营业收入":
        return res["revenue_total"]
    if item == "净利润":
        return res["op_profit"]  # 手工表的净利润不含其他收入
    return res["costs"].get(item, 0.0)


def reconcile(engine, months):
    rows = []
    for key in months:
        res = engine.pl(key)
        manual = engine.wb.manual_pl.get(key, {})
        for item in ITEMS:
            a = agent_value(res, item)
            m = manual.get(item)
            diff = None if m is None else a - m
            rows.append({"月份": key, "科目": item, "Agent": a, "手工": m, "差异": diff})
    return rows
