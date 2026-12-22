"""报表公共数据打包：供 HTML 仪表盘与 PDF 报告复用，保证与 Excel 口径完全一致。"""
from __future__ import annotations

from .engine import COST_ORDER, prev_month
from .insights import insights


def _chg(a, b):
    return (a / b - 1) if (a is not None and b) else None


def _round(v, n=2):
    return round(v, n) if isinstance(v, (int, float)) else None


def _has_rent(cfg, key):
    return any(str(s["from"]) <= key <= str(s["to"]) for s in cfg.get("rent_schedule", []))


def list_pl_months(engine, max_month: str | None = None, year: str | None = None) -> list[str]:
    """列出所有具备营业额和房租摊销口径的月份（支持跨年自动扩展）。"""
    out = []
    for m in sorted(engine.wb.revenue):
        if year and not m.startswith(f"{year}-"):
            continue
        if max_month and m > max_month:
            continue
        if _has_rent(engine.cfg, m):
            out.append(m)
    return out


def _family_return(net: float, fixed_salary: float, non_op: list[dict]) -> dict:
    """计算门店创造的家庭总回报与实际支取对照。"""
    owner_draw = sum(x["amount"] for x in non_op if x["cls"] == "老板自取")
    spouse_draw = sum(x["amount"] for x in non_op if x["cls"] == "老板娘支取")
    other_non_op = sum(x["amount"] for x in non_op if x["cls"] not in ("老板自取", "老板娘支取"))
    personal_draw = owner_draw + spouse_draw
    total_non_op = personal_draw + other_non_op
    total_return = (net or 0.0) + (fixed_salary or 0.0)
    return {
        "net_profit": _round(net, 2),
        "fixed_salary": _round(fixed_salary, 2),
        "total_return": _round(total_return, 2),
        "owner_draw": _round(owner_draw, 2),
        "spouse_draw": _round(spouse_draw, 2),
        "personal_draw": _round(personal_draw, 2),
        "other_non_op": _round(other_non_op, 2),
        "total_non_op": _round(total_non_op, 2),
        "retained_after_draw": _round(total_return - personal_draw, 2),
        "retained_after_all": _round(total_return - total_non_op, 2),
    }


def build_month_snapshot(engine, key: str) -> dict:
    """打包单月完整经营数据（KPI、渠道、利润表、趋势、解读、明细）。"""
    cfg = engine.cfg
    cur = engine.pl(key)
    p_key, y_key = prev_month(key), prev_month(key, 12)
    prev = engine.pl(p_key) if engine.wb.revenue.get(p_key) else None
    yrev = engine.revenue(y_key)

    rv = cur["revenue"] or {}
    pv = (prev or {}).get("revenue") or {}
    y_orders_ok = bool(yrev and rv and yrev["order_channels"] == rv["order_channels"])

    def g(d, k):
        return d.get(k) if d else None

    kpis = {
        "revenue": {
            "label": "营业额",
            "value": cur["revenue_total"],
            "prev": g(prev, "revenue_total"),
            "mom": _chg(cur["revenue_total"], g(prev, "revenue_total")),
            "yoy_base": g(yrev, "total"),
            "yoy": _chg(cur["revenue_total"], g(yrev, "total")),
            "kind": "money",
        },
        "net": {
            "label": "净利润（含其他收入）",
            "value": cur["net"],
            "prev": g(prev, "net"),
            "mom": _chg(cur["net"], g(prev, "net")),
            "op_profit": cur["op_profit"],
            "net_margin": cur["net_margin"],
            "prev_net_margin": g(prev, "net_margin"),
            "margin_mom_pp": (cur["net_margin"] - g(prev, "net_margin"))
            if (cur["net_margin"] is not None and g(prev, "net_margin") is not None)
            else None,
            "alert": (
                cur["net_margin"] is not None
                and cur["net_margin"] < cfg["alerts"]["net_margin_min"]
            ),
            "kind": "money",
        },
        "gross_margin": {
            "label": "毛利率",
            "value": cur["gross_margin"],
            "prev": g(prev, "gross_margin"),
            "mom_pp": (cur["gross_margin"] - g(prev, "gross_margin"))
            if (cur["gross_margin"] is not None and g(prev, "gross_margin") is not None)
            else None,
            "gross": cur["gross"],
            "kind": "pct",
        },
        "food_rate": {
            "label": "食材成本率",
            "value": cur["food_rate"],
            "prev": g(prev, "food_rate"),
            "mom_pp": (cur["food_rate"] - g(prev, "food_rate"))
            if (cur["food_rate"] is not None and g(prev, "food_rate") is not None)
            else None,
            "food": cur["food"],
            "alert": bool(
                cur["food_rate"] and cur["food_rate"] > cfg["alerts"]["food_cost_rate_max"]
            ),
            "kind": "pct",
        },
        "labor_rate": {
            "label": "人工成本率",
            "value": cur["labor_rate"],
            "prev": g(prev, "labor_rate"),
            "mom_pp": (cur["labor_rate"] - g(prev, "labor_rate"))
            if (cur["labor_rate"] is not None and g(prev, "labor_rate") is not None)
            else None,
            "labor": cur["labor"],
            "kind": "pct",
        },
        "orders": {
            "label": "订单数（有单量渠道）",
            "value": g(rv, "orders"),
            "prev": g(pv, "orders"),
            "mom": _chg(g(rv, "orders"), g(pv, "orders")),
            "yoy": _chg(g(rv, "orders"), g(yrev, "orders")) if y_orders_ok else None,
            "avg_ticket": g(rv, "avg_ticket"),
            "prev_avg_ticket": g(pv, "avg_ticket"),
            "avg_mom": _chg(g(rv, "avg_ticket"), g(pv, "avg_ticket")),
            "kind": "int",
        },
    }

    # 渠道明细
    channels = []
    for ch, c in rv.get("channels", {}).items():
        pc = pv.get("channels", {}).get(ch, {})
        channels.append({
            "name": ch,
            "group": c["group"],
            "amount": _round(c["amount"], 2),
            "share": _round(c["share"], 4),
            "orders": int(c["orders"]) if c["orders"] else None,
            "avg": _round(c["avg"], 1),
            "prev_amount": _round(pc.get("amount"), 2),
            "mom": _round(_chg(c["amount"], pc.get("amount")), 4),
        })

    groups = {
        "到店": _round(rv.get("groups", {}).get("到店", 0.0), 2),
        "外卖": _round(rv.get("groups", {}).get("外卖", 0.0), 2),
        "prev_到店": _round(pv.get("groups", {}).get("到店"), 2),
        "prev_外卖": _round(pv.get("groups", {}).get("外卖"), 2),
        "yoy_到店": _round((yrev or {}).get("groups", {}).get("到店"), 2),
        "yoy_外卖": _round((yrev or {}).get("groups", {}).get("外卖"), 2),
    }

    # 利润表结构
    R = cur["revenue_total"]
    notes = {
        "食材：总部进货": f"进货 {cur['purchases']:,.0f} + 期初库存 {cur['inv_open'] or 0:,.0f} − 期末库存 {cur['inv_close'] or 0:,.0f}",
        "房租": f"按摊销表每月 {cur['rent_monthly'] or 0:,.2f}",
        "人工：人员工资": f"员工实付（含次月月初归属）{cur['employee_wages']:,.0f} + 老板娘固定 {cur['fixed_salary']:,.0f}",
    }
    cost_rows = []
    for item in COST_ORDER:
        v = cur["costs"][item]
        cost_rows.append({
            "item": item,
            "amount": _round(v, 2),
            "share": _round(v / R, 4) if R else None,
            "note": notes.get(item, ""),
        })

    # 成本大类结构（用于可视化堆叠条）
    cost_blocks = [
        {"name": "食材成本", "amount": _round(cur["food"], 2), "rate": _round(cur["food_rate"], 4), "color": "#E67E22"},
        {"name": "物料包材", "amount": _round(cur["costs"]["物料：包材及用品"], 2), "rate": _round(cur["costs"]["物料：包材及用品"] / R, 4) if R else 0, "color": "#F39C12"},
        {"name": "人工工资", "amount": _round(cur["labor"], 2), "rate": _round(cur["labor_rate"], 4), "color": "#2E86C1"},
        {"name": "房租水电运营", "amount": _round(cur["fixed"], 2), "rate": _round(cur["fixed"] / R, 4) if R else 0, "color": "#7D3C98"},
        {"name": "经营利润", "amount": _round(cur["op_profit"], 2), "rate": _round(cur["op_profit"] / R, 4) if R else 0, "color": "#27AE60"},
    ]

    # 近 13 个月趋势（含去年同期）
    trend = []
    for k in reversed([prev_month(key, i) for i in range(13)]):
        rv_k = engine.revenue(k)
        if not rv_k:
            continue
        p = engine.pl(k) if _has_rent(cfg, k) else None
        trend.append({
            "month": k,
            "revenue": _round(rv_k["total"], 2),
            "dine_in": _round(rv_k["groups"].get("到店", 0.0), 2),
            "delivery": _round(rv_k["groups"].get("外卖", 0.0), 2),
            "orders": int(rv_k["orders"]) if rv_k["orders"] else None,
            "avg_ticket": _round(rv_k["avg_ticket"], 1),
            "food_rate": _round(p["food_rate"], 4) if p else None,
            "gross_margin": _round(p["gross_margin"], 4) if p else None,
            "labor_rate": _round(p["labor_rate"], 4) if p else None,
            "net": _round(p["net"], 2) if p else None,
            "net_margin": _round(p["net_margin"], 4) if p else None,
        })

    # 支出明细
    details = []
    for e, cls in cur["details"]:
        if cls.startswith("食材"):
            cat = "食材"
        elif cls.startswith("物料"):
            cat = "物料"
        elif cls.startswith("人工"):
            cat = "人工"
        elif cls.startswith("房租") or cls == "水电燃煤":
            cat = "房租水电"
        elif cls in ("老板自取", "老板娘支取", "非经营支出"):
            cat = "非经营支出"
        else:
            cat = "其他"
        details.append({
            "date": str(e.date),
            "column": e.column,
            "amount": _round(e.amount, 2),
            "category": cat,
            "target": cls,
            "note": e.note,
            "cross_month": "归入" in cls,
            "pending": "待确认" in cls,
        })

    non_op = [
        {"date": str(e.date), "cls": cls, "amount": _round(e.amount, 2), "note": e.note}
        for e, cls in cur["non_operating"]
    ]
    family_ret = _family_return(cur["net"], cur["fixed_salary"], non_op)

    return {
        "store_name": cfg["store_name"],
        "month": key,
        "period_type": "month",
        "period_label": f"{int(key.split('-')[0])}年{int(key.split('-')[1])}月",
        "prev_month": p_key if prev else None,
        "yoy_month": y_key if yrev else None,
        "kpis": kpis,
        "groups": groups,
        "channels": channels,
        "revenue_total": _round(R, 2),
        "cost_total": _round(cur["cost_total"], 2),
        "cost_rows": cost_rows,
        "cost_blocks": cost_blocks,
        "gross": _round(cur["gross"], 2),
        "gross_margin": _round(cur["gross_margin"], 4),
        "op_profit": _round(cur["op_profit"], 2),
        "other_income": [{"name": n, "amount": _round(a, 2)} for n, a in cur["other_income"]],
        "net": _round(cur["net"], 2),
        "net_margin": _round(cur["net_margin"], 4),
        "non_operating": non_op,
        "family_return": family_ret,
        "insights": insights(engine, key),
        "checks": [{"level": lv, "msg": msg} for lv, msg in cur["checks"]],
        "trend": trend,
        "details": details,
        "alerts_cfg": cfg["alerts"],
    }


def build_year_snapshot(engine, year: str, months: list[str]) -> dict:
    """打包年度合计数据（如 2026年度，涵盖当年已有全部月份，同比自动对齐去年相同月份区间）。"""
    cfg = engine.cfg
    months = sorted(months)
    n_mon = len(months)
    m_start = int(months[0].split("-")[1])
    m_end = int(months[-1].split("-")[1])
    range_txt = "全年 1–12 月" if n_mon == 12 else f"{m_start}–{m_end} 月（共 {n_mon} 个月）"

    pls = [engine.pl(k) for k in months]
    revs = [p["revenue"] for p in pls if p["revenue"]]

    # 去年同期相同月份集合（做严谨的累计同比）
    prev_year = str(int(year) - 1)
    yoy_keys = [f"{prev_year}-{k.split('-')[1]}" for k in months]
    yoy_revs = [engine.revenue(k) for k in yoy_keys]
    yoy_ok = all(r is not None for r in yoy_revs) and len(yoy_revs) == n_mon

    R = sum(p["revenue_total"] for p in pls)
    yoy_R = sum(r["total"] for r in yoy_revs) if yoy_ok else None

    # 渠道合计 + 仅用有单量月份计算加权客单价
    ch_names = list(cfg["channels"].keys())
    channels = []
    tot_orders = 0
    tot_amt_with_orders = 0.0
    for ch in ch_names:
        amt = sum(r["channels"][ch]["amount"] for r in revs if ch in r["channels"])
        ord_months = [r["channels"][ch] for r in revs if ch in r["channels"] and r["channels"][ch]["orders"]]
        ch_orders = sum(x["orders"] for x in ord_months) if ord_months else None
        ch_amt_ord = sum(x["amount"] for x in ord_months) if ord_months else 0.0
        if ch_orders:
            tot_orders += ch_orders
            tot_amt_with_orders += ch_amt_ord
        yoy_amt = (
            sum(r["channels"][ch]["amount"] for r in yoy_revs if ch in r["channels"])
            if yoy_ok else None
        )
        channels.append({
            "name": ch,
            "group": cfg["channels"][ch]["group"],
            "amount": _round(amt, 2),
            "share": _round(amt / R, 4) if R else 0,
            "orders": int(ch_orders) if ch_orders else None,
            "avg": _round(ch_amt_ord / ch_orders, 1) if ch_orders else None,
            "prev_amount": _round(yoy_amt, 2) if yoy_amt is not None else None,
            "mom": _round(_chg(amt, yoy_amt), 4) if yoy_amt else None,
        })

    din = sum(r["groups"].get("到店", 0.0) for r in revs)
    delv = sum(r["groups"].get("外卖", 0.0) for r in revs)
    yoy_din = sum(r["groups"].get("到店", 0.0) for r in yoy_revs) if yoy_ok else None
    yoy_delv = sum(r["groups"].get("外卖", 0.0) for r in yoy_revs) if yoy_ok else None
    groups = {
        "到店": _round(din, 2),
        "外卖": _round(delv, 2),
        "prev_到店": _round(yoy_din, 2) if yoy_din is not None else None,
        "prev_外卖": _round(yoy_delv, 2) if yoy_delv is not None else None,
        "yoy_到店": _round(yoy_din, 2) if yoy_din is not None else None,
        "yoy_外卖": _round(yoy_delv, 2) if yoy_delv is not None else None,
    }

    # 成本与利润汇总
    costs = {item: sum(p["costs"].get(item, 0.0) for p in pls) for item in COST_ORDER}
    cost_total = sum(costs.values())
    food = sum(p["food"] for p in pls)
    labor = sum(p["labor"] for p in pls)
    fixed = sum(p["fixed"] for p in pls)
    gross = sum(p["gross"] for p in pls)
    op_profit = sum(p["op_profit"] for p in pls)
    net = sum(p["net"] for p in pls)
    purchases = sum(p["purchases"] for p in pls)
    emp_wages = sum(p["employee_wages"] for p in pls)
    fixed_sal = sum(p["fixed_salary"] for p in pls)

    other_income = []
    for p in pls:
        for name, amt in p["other_income"]:
            other_income.append({"name": f"{name}（{p['key']}）", "amount": _round(amt, 2)})

    inv_open = pls[0]["inv_open"]
    inv_close = pls[-1]["inv_close"]
    inv_diff_sum = sum(p["inv_diff"] for p in pls if p["inv_diff"] is not None)
    if inv_open is not None and inv_close is not None:
        inv_note = f"累计进货 {purchases:,.0f} + 年初库存 {inv_open:,.0f} − 期末库存 {inv_close:,.0f}"
    else:
        inv_note = f"累计进货 {purchases:,.0f} + 库存调整 {inv_diff_sum:+,.0f}（首月缺期初库存，自次月起按盘点差计）"
    notes = {
        "食材：总部进货": inv_note,
        "房租": f"{n_mon} 个月房租摊销合计 {costs['房租']:,.0f}",
        "人工：人员工资": f"员工实付累计 {emp_wages:,.0f} + 老板娘固定 {fixed_sal:,.0f}（{n_mon} 个月）",
    }
    cost_rows = [
        {
            "item": item,
            "amount": _round(costs[item], 2),
            "share": _round(costs[item] / R, 4) if R else None,
            "note": notes.get(item, ""),
        }
        for item in COST_ORDER
    ]

    food_rate = food / R if R else None
    gross_margin = gross / R if R else None
    labor_rate = labor / R if R else None
    net_margin = net / R if R else None
    avg_ticket = tot_amt_with_orders / tot_orders if tot_orders else None

    cost_blocks = [
        {"name": "食材成本", "amount": _round(food, 2), "rate": _round(food_rate, 4), "color": "#E67E22"},
        {"name": "物料包材", "amount": _round(costs["物料：包材及用品"], 2), "rate": _round(costs["物料：包材及用品"] / R, 4) if R else 0, "color": "#F39C12"},
        {"name": "人工工资", "amount": _round(labor, 2), "rate": _round(labor_rate, 4), "color": "#2E86C1"},
        {"name": "房租水电运营", "amount": _round(fixed, 2), "rate": _round(fixed / R, 4) if R else 0, "color": "#7D3C98"},
        {"name": "经营利润", "amount": _round(op_profit, 2), "rate": _round(op_profit / R, 4) if R else 0, "color": "#27AE60"},
    ]

    kpis = {
        "revenue": {
            "label": f"{year}年度营业额",
            "value": _round(R, 2),
            "prev": _round(yoy_R, 2) if yoy_R is not None else None,
            "mom": None,
            "monthly_avg": _round(R / n_mon, 2) if n_mon else None,
            "yoy_base": _round(yoy_R, 2) if yoy_R is not None else None,
            "yoy": _round(_chg(R, yoy_R), 4) if yoy_R else None,
            "kind": "money",
        },
        "net": {
            "label": f"{year}年度净利润",
            "value": _round(net, 2),
            "prev": None,
            "mom": None,
            "monthly_avg": _round(net / n_mon, 2) if n_mon else None,
            "op_profit": _round(op_profit, 2),
            "net_margin": _round(net_margin, 4),
            "prev_net_margin": None,
            "margin_mom_pp": None,
            "alert": bool(net_margin is not None and net_margin < cfg["alerts"]["net_margin_min"]),
            "kind": "money",
        },
        "gross_margin": {
            "label": "年度综合毛利率",
            "value": _round(gross_margin, 4),
            "prev": None,
            "mom_pp": None,
            "gross": _round(gross, 2),
            "kind": "pct",
        },
        "food_rate": {
            "label": "年度食材成本率",
            "value": _round(food_rate, 4),
            "prev": None,
            "mom_pp": None,
            "food": _round(food, 2),
            "alert": bool(food_rate and food_rate > cfg["alerts"]["food_cost_rate_max"]),
            "kind": "pct",
        },
        "labor_rate": {
            "label": "年度人工成本率",
            "value": _round(labor_rate, 4),
            "prev": None,
            "mom_pp": None,
            "labor": _round(labor, 2),
            "kind": "pct",
        },
        "orders": {
            "label": "年度订单数（已记录渠道）",
            "value": int(tot_orders) if tot_orders else None,
            "prev": None,
            "mom": None,
            "yoy": None,
            "avg_ticket": _round(avg_ticket, 1),
            "prev_avg_ticket": None,
            "avg_mom": None,
            "kind": "int",
        },
    }

    # 年度月度趋势（当年各月）
    trend = []
    for p in pls:
        rv_k = p["revenue"] or {}
        trend.append({
            "month": p["key"],
            "revenue": _round(p["revenue_total"], 2),
            "dine_in": _round(rv_k.get("groups", {}).get("到店", 0.0), 2),
            "delivery": _round(rv_k.get("groups", {}).get("外卖", 0.0), 2),
            "orders": int(rv_k["orders"]) if rv_k.get("orders") else None,
            "avg_ticket": _round(rv_k.get("avg_ticket"), 1),
            "food_rate": _round(p["food_rate"], 4),
            "gross_margin": _round(p["gross_margin"], 4),
            "labor_rate": _round(p["labor_rate"], 4),
            "net": _round(p["net"], 2),
            "net_margin": _round(p["net_margin"], 4),
        })

    # 年度支出明细（跳过「已归入」镜像行，避免跨月工资在年度总览里重复显示/重复汇总）
    details = []
    non_op = []
    for p in pls:
        for e, cls in p["details"]:
            if "已归入" in cls:
                continue
            target_lbl = cls
            if "次月月初实付" in cls:
                target_lbl = f"人工（归属 {p['key']}）"
            if target_lbl.startswith("食材"):
                cat = "食材"
            elif target_lbl.startswith("物料"):
                cat = "物料"
            elif target_lbl.startswith("人工"):
                cat = "人工"
            elif target_lbl.startswith("房租") or target_lbl == "水电燃煤":
                cat = "房租水电"
            elif target_lbl in ("老板自取", "老板娘支取", "非经营支出"):
                cat = "非经营支出"
            else:
                cat = "其他"
            details.append({
                "date": str(e.date),
                "column": e.column,
                "amount": _round(e.amount, 2),
                "category": cat,
                "target": target_lbl,
                "note": e.note,
                "cross_month": "归属 " in target_lbl,
                "pending": "待确认" in target_lbl,
            })
        for e, cls in p["non_operating"]:
            non_op.append({"date": str(e.date), "cls": cls, "amount": _round(e.amount, 2), "note": e.note})

    details.sort(key=lambda x: x["date"])
    non_op.sort(key=lambda x: x["date"])

    # 年度自动经营解读
    best_m = max(pls, key=lambda p: p["revenue_total"])
    worst_m = min(pls, key=lambda p: p["revenue_total"])
    top_ch = max(channels, key=lambda c: c["amount"] or 0)
    yoy_str = f"，较去年同期（{yoy_R:,.0f} 元）同比 {_chg(R, yoy_R):+.1%}" if yoy_R else ""
    year_insights = [
        f"{year} 年 {range_txt} 累计营业额 {R:,.0f} 元（月均 {R / n_mon:,.0f} 元）{yoy_str}。",
        f"年度峰值月份为 {best_m['key']}（{best_m['revenue_total']:,.0f} 元，净利 {best_m['net']:,.0f} 元），低谷月份为 {worst_m['key']}（{worst_m['revenue_total']:,.0f} 元，净利 {worst_m['net']:,.0f} 元）。",
        f"年度最大渠道为「{top_ch['name']}」（{top_ch['amount']:,.0f} 元，占 {top_ch['share']:.0%}）；到店 {din:,.0f} 元 / 外卖 {delv:,.0f} 元，外卖占比 {delv / R:.0%}。",
        f"累计毛利 {gross:,.0f} 元（毛利率 {gross_margin:.1%}），食材成本率 {food_rate:.1%}，人工成本率 {labor_rate:.1%}，房租水电运营占 {fixed / R:.1%}。",
        f"累计净利润 {net:,.0f} 元（月均 {net / n_mon:,.0f} 元，综合净利率 {net_margin:.1%}）；另有非经营支出（老板/老板娘支取及还款理财等）合计 {sum(x['amount'] for x in non_op):,.0f} 元。",
    ]

    # 年度预警汇总
    a = cfg["alerts"]
    food_hi = [p["key"] for p in pls if p["food_rate"] and p["food_rate"] > a["food_cost_rate_max"]]
    margin_lo = [p["key"] for p in pls if p["net_margin"] is not None and p["net_margin"] < a["net_margin_min"]]
    year_checks = []
    if food_hi:
        year_checks.append({
            "level": "警告",
            "msg": f"共 {len(food_hi)} 个月食材成本率高于 {a['food_cost_rate_max']:.0%} 预警线（{', '.join(food_hi)}），年度均值 {food_rate:.1%}。",
        })
    if margin_lo:
        year_checks.append({
            "level": "警告",
            "msg": f"共 {len(margin_lo)} 个月净利率低于 {a['net_margin_min']:.0%} 预警线（{', '.join(margin_lo)}），年度综合净利率 {net_margin:.1%}。",
        })
    if n_mon < 12:
        year_checks.append({
            "level": "提示",
            "msg": f"当前 {year} 年度统计范围为 {m_start}–{m_end} 月累计（共 {n_mon} 个月），后续月份录入后将自动并入全年合计。",
        })

    family_ret = _family_return(net, fixed_sal, non_op)

    return {
        "store_name": cfg["store_name"],
        "month": f"{year}-ALL",
        "year": year,
        "period_type": "year",
        "period_label": f"{year}年度",
        "period_range": range_txt,
        "prev_month": None,
        "yoy_month": None,
        "kpis": kpis,
        "groups": groups,
        "channels": channels,
        "revenue_total": _round(R, 2),
        "cost_total": _round(cost_total, 2),
        "cost_rows": cost_rows,
        "cost_blocks": cost_blocks,
        "gross": _round(gross, 2),
        "gross_margin": _round(gross_margin, 4),
        "op_profit": _round(op_profit, 2),
        "other_income": other_income,
        "net": _round(net, 2),
        "net_margin": _round(net_margin, 4),
        "non_operating": non_op,
        "family_return": family_ret,
        "insights": year_insights,
        "checks": year_checks,
        "trend": trend,
        "details": details,
        "alerts_cfg": cfg["alerts"],
    }
