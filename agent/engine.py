"""计算引擎：营业指标 + 统一科目利润表 + 校验提醒。"""
from __future__ import annotations

from collections import defaultdict

from .loader import Workbook

COST_ORDER = [
    "食材：总部进货", "食材：快驴", "食材：自采食材", "物料：包材及用品",
    "人工：人员工资",
    "房租", "品牌运营费", "水电燃煤",
    "杂费：其他",
]
DIRECT = {"食材：总部进货", "食材：快驴", "食材：自采食材", "物料：包材及用品"}
FOOD = {"食材：总部进货", "食材：快驴", "食材：自采食材"}
LABOR = {"人工：人员工资"}
FIXED = {"房租", "品牌运营费", "水电燃煤"}


def prev_month(key: str, n: int = 1) -> str:
    y, m = map(int, key.split("-"))
    m -= n
    while m <= 0:
        m += 12
        y -= 1
    return f"{y}-{m:02d}"


def _in_range(key, a, b):
    return str(a) <= key <= str(b)


class Engine:
    def __init__(self, wb: Workbook, cfg: dict):
        self.wb, self.cfg = wb, cfg

    # ---------- 营业 ----------
    def revenue(self, key):
        rows = self.wb.revenue.get(key)
        if not rows:
            return None
        chans = {}
        for ch, v in rows.items():
            o = v["orders"]
            chans[ch] = {
                "amount": v["amount"],
                "orders": o,
                "avg": v["amount"] / o if o else None,
                "group": self.cfg["channels"][ch]["group"],
            }
        total = sum(c["amount"] for c in chans.values())
        with_orders = [c for c in chans.values() if c["orders"]]
        orders = sum(c["orders"] for c in with_orders)
        amt_with_orders = sum(c["amount"] for c in with_orders)
        groups = defaultdict(float)
        for c in chans.values():
            groups[c["group"]] += c["amount"]
        for c in chans.values():
            c["share"] = c["amount"] / total if total else 0
        return {
            "channels": chans,
            "total": total,
            "orders": orders,
            "avg_ticket": amt_with_orders / orders if orders else None,
            "order_channels": frozenset(ch for ch, c in chans.items() if c["orders"]),
            "groups": dict(groups),
        }

    # ---------- 工资分类与归属月份 ----------
    def _manual_wage_rule(self, e):
        for mc in self.cfg["wages"].get("manual_classification") or []:
            if str(mc["date"]) == str(e.date) and abs(float(mc["amount"]) - e.amount) < 0.01:
                return mc
        return None

    def classify_wage(self, e):
        w = self.cfg["wages"]
        mc = self._manual_wage_rule(e)
        if mc and mc.get("class"):
            return mc["class"]
        note = e.note or ""
        if any(k in note for k in w.get("exclude_keywords", [])):
            return "非经营支出"
        if any(p in note for p in w.get("owner_names", [])):
            return "老板自取"
        if any(p in note for p in w.get("spouse_names", [])):
            return "老板娘支取"
        if not note and e.amount >= w.get("unlabeled_owner_min", float("inf")):
            return "老板自取"
        if not note and e.amount >= w.get("unlabeled_confirm_min", float("inf")):
            return "人工（无备注大额，待确认）"
        return "人工"

    def wage_month(self, e):
        """员工工资归属月份：月初（1~cutoff 号）支付的整月工资计入上个月。"""
        mc = self._manual_wage_rule(e)
        if mc and mc.get("month"):
            return str(mc["month"])
        w = self.cfg["wages"]
        cutoff = int(w.get("early_month_cutoff_day") or 0)
        min_amt = float(w.get("early_month_min_amount") or 0)
        m = e.date.strftime("%Y-%m")
        if cutoff and e.date.day <= cutoff and e.amount >= min_amt:
            return prev_month(m)
        return m

    # ---------- 利润表 ----------
    def pl(self, key):
        cfg, wb = self.cfg, self.wb
        checks, details = [], []
        rev = self.revenue(key)
        if not rev:
            checks.append(("错误", f"{key} 营业额表没有数据"))
        costs = defaultdict(float)
        non_operating = []
        month_exp = [e for e in wb.expenses if e.date.strftime("%Y-%m") == key]
        if not month_exp:
            checks.append(("错误", f"{key} 出账流水没有任何记录"))

        purchases = 0.0
        employee_wages = 0.0
        for e in month_exp:
            if e.column == "房租水电费":
                if e.amount >= cfg["rent_threshold"] or "房租" in e.note:
                    details.append((e, "房租实付（按摊销表计入）"))
                    checks.append(("提示", f"{e.date} 支付房租 {e.amount:,.0f}，请确认 rent_schedule 摊销是否已更新"))
                else:
                    costs["水电燃煤"] += e.amount
                    details.append((e, "水电燃煤"))
            elif e.column == "工资支出":
                cls = self.classify_wage(e)
                if cls.startswith("人工"):
                    acc_m = self.wage_month(e)
                    if acc_m == key:
                        costs["人工：人员工资"] += e.amount
                        employee_wages += e.amount
                        details.append((e, cls))
                    else:
                        details.append((e, f"{cls}（月初实付，已归入 {acc_m}）"))
                else:
                    details.append((e, cls))
                    non_operating.append((e, cls))
            elif e.column == "退货":
                if e.amount < 0:
                    costs["食材：总部进货"] += e.amount
                    purchases += e.amount
                    details.append((e, "食材：总部进货（退货冲减）"))
                else:
                    # 退货列正数大额（如还大姐 10 万、投资胡恰 11 万）属于非经营支出，不计入食材成本
                    details.append((e, "非经营支出"))
                    non_operating.append((e, "非经营支出"))
            elif e.column in cfg["expense_mapping"]:
                item = cfg["expense_mapping"][e.column]
                costs[item] += e.amount
                if e.column == "总部进货":
                    purchases += e.amount
                details.append((e, item))
            else:
                costs["杂费：其他"] += e.amount
                details.append((e, "杂费：其他"))

        # 跨月归属：次月月初支付但归属本月的员工工资
        for e in wb.expenses:
            if e.column != "工资支出" or e.date.strftime("%Y-%m") == key:
                continue
            cls = self.classify_wage(e)
            if cls.startswith("人工") and self.wage_month(e) == key:
                costs["人工：人员工资"] += e.amount
                employee_wages += e.amount
                details.append((e, f"{cls}（次月月初实付，归入本月）"))

        details.sort(key=lambda x: x[0].date)

        # 固定工资（老板娘每月固定 5000）
        fixed_sal = float(cfg["wages"].get("fixed_monthly_salary") or 0)
        if fixed_sal:
            costs["人工：人员工资"] += fixed_sal

        # 库存差：食材成本 = 进货 + 期初库存 − 期末库存
        inv_open = wb.inventory.get(prev_month(key))
        inv_close = wb.inventory.get(key)
        inv_diff = None
        if inv_open is not None and inv_close is not None:
            inv_diff = inv_open - inv_close
            costs["食材：总部进货"] += inv_diff
        else:
            checks.append(("警告", f"{key} 缺少期初或期末库存盘点，食材成本未做库存调整"))

        # 房租摊销
        rent = None
        for s in cfg.get("rent_schedule", []):
            if _in_range(key, s["from"], s["to"]):
                rent = float(s["monthly"])
        if rent is None:
            checks.append(("警告", f"{key} 没有房租摊销设置（config.yaml → rent_schedule）"))
        else:
            costs["房租"] += rent

        for item, amt in (cfg.get("fixed_monthly") or {}).items():
            costs[item] += amt

        other_income = []
        for adj in (cfg.get("adjustments") or {}).get(key, []):
            if adj["item"].startswith("其他收入"):
                other_income.append((adj["item"], float(adj["amount"])))
            else:
                costs["杂费：其他"] += float(adj["amount"])

        revenue_total = rev["total"] if rev else 0.0
        other_total = sum(a for _, a in other_income)
        cost_total = sum(costs.values())
        direct = sum(v for k, v in costs.items() if k in DIRECT)
        food = sum(v for k, v in costs.items() if k in FOOD)
        labor = sum(v for k, v in costs.items() if k in LABOR)
        fixed = sum(v for k, v in costs.items() if k in FIXED)
        gross = revenue_total - direct
        op_profit = revenue_total - cost_total
        net = op_profit + other_total
        r = lambda x: x / revenue_total if revenue_total else None

        res = {
            "key": key,
            "revenue": rev,
            "revenue_total": revenue_total,
            "costs": {k: costs.get(k, 0.0) for k in COST_ORDER},
            "cost_total": cost_total,
            "direct": direct, "food": food, "labor": labor, "fixed": fixed,
            "gross": gross, "gross_margin": r(gross),
            "food_rate": r(food), "labor_rate": r(labor),
            "op_profit": op_profit,
            "other_income": other_income,
            "net": net, "net_margin": r(net),
            "purchases": purchases, "inv_open": inv_open, "inv_close": inv_close, "inv_diff": inv_diff,
            "employee_wages": employee_wages, "fixed_salary": fixed_sal,
            "rent_monthly": rent,
            "non_operating": non_operating,
            "details": details,
            "checks": checks,
        }
        self._alerts(res)
        return res

    def _alerts(self, res):
        a, key, checks = self.cfg["alerts"], res["key"], res["checks"]
        if res["revenue_total"] > 0 and res["employee_wages"] == 0:
            checks.append(("警告", "本月无员工工资实付记录（张阿姨工资通常在当月 28 日至次月 5 日发放），请确认是否尚未发薪或漏记"))
        if res["food_rate"] and res["food_rate"] > a["food_cost_rate_max"]:
            checks.append(("警告", f"食材成本率 {res['food_rate']:.1%}，高于预警线 {a['food_cost_rate_max']:.0%}"))
        if res["net_margin"] is not None and res["net_margin"] < a["net_margin_min"]:
            checks.append(("警告", f"净利率 {res['net_margin']:.1%}，低于预警线 {a['net_margin_min']:.0%}"))
        prev = self.revenue(prev_month(key))
        if prev and res["revenue"] and prev["total"]:
            chg = res["revenue_total"] / prev["total"] - 1
            if chg < -a["mom_revenue_drop"]:
                checks.append(("警告", f"营业额环比下降 {-chg:.1%}"))
        pend = [x for x in res["details"] if "待确认" in x[1]]
        if pend:
            checks.append(("待确认", f"有 {len(pend)} 笔工资类支出需要确认归类（见「支出明细」）"))
