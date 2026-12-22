"""生成 Excel 月报。"""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .engine import COST_ORDER, prev_month
from .insights import insights
from .report_data import build_year_snapshot

RED = "C0392B"
HEAD_FILL = PatternFill("solid", fgColor=RED)
SUB_FILL = PatternFill("solid", fgColor="FBEAEA")
WHITE_B = Font(bold=True, color="FFFFFF")
BOLD = Font(bold=True)
THIN = Side(style="thin", color="DDDDDD")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY = '#,##0;[Red]-#,##0'
PCT = '0.0%;[Red]-0.0%'


def _title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=16, color=RED)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(color="888888")


def _table(ws, top, headers, rows, fmts=None, widths=None):
    for j, h in enumerate(headers, 1):
        c = ws.cell(top, j, h)
        c.fill, c.font, c.border = HEAD_FILL, WHITE_B, BOX
        c.alignment = Alignment(horizontal="center")
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(top + i, j, v)
            c.border = BOX
            if fmts and fmts[j - 1] and isinstance(v, (int, float)):
                c.number_format = fmts[j - 1]
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + j)].width = w
    return top + len(rows)


def _chg(a, b):
    return (a / b - 1) if (a is not None and b) else None


def build(engine, key, out_path, reconcile_rows=None):
    cfg = engine.cfg
    cur = engine.pl(key)
    p_key, y_key = prev_month(key), prev_month(key, 12)
    prev = engine.pl(p_key) if engine.wb.revenue.get(p_key) else None
    yrev = engine.revenue(y_key)
    y, m = key.split("-")
    title = f"{cfg['store_name']} {y}年{int(m)}月 经营月报"

    wb = Workbook()

    # ===== 1. 经营概览 =====
    ws = wb.active
    ws.title = "经营概览"
    _title(ws, title, "数据来源：营业额表（平台抄录）+ 出账流水 + 库存盘点")
    rv, pv = cur["revenue"] or {}, (prev or {}).get("revenue") or {}

    def g(d, k):
        return d.get(k) if d else None

    # 去年同月若有单量的渠道不同（例如 2025 年只记了堂食单量），订单数/客单价不做同比
    y_orders_ok = yrev and rv and yrev["order_channels"] == rv["order_channels"]
    kpis = [
        ("营业额", cur["revenue_total"], g(prev, "revenue_total"), g(yrev, "total"), MONEY),
        ("订单数（有单量的渠道）", g(rv, "orders"), g(pv, "orders"), g(yrev, "orders") if y_orders_ok else None, MONEY),
        ("客单价", g(rv, "avg_ticket"), g(pv, "avg_ticket"), g(yrev, "avg_ticket") if y_orders_ok else None, "0.0"),
        ("到店营业额", rv.get("groups", {}).get("到店"), pv.get("groups", {}).get("到店"), (yrev or {}).get("groups", {}).get("到店"), MONEY),
        ("外卖营业额", rv.get("groups", {}).get("外卖"), pv.get("groups", {}).get("外卖"), (yrev or {}).get("groups", {}).get("外卖"), MONEY),
        ("食材成本率", cur["food_rate"], g(prev, "food_rate"), None, PCT),
        ("毛利率", cur["gross_margin"], g(prev, "gross_margin"), None, PCT),
        ("人工成本率", cur["labor_rate"], g(prev, "labor_rate"), None, PCT),
        ("经营利润", cur["op_profit"], g(prev, "op_profit"), None, MONEY),
        ("净利润（含其他收入）", cur["net"], g(prev, "net"), None, MONEY),
        ("净利率", cur["net_margin"], g(prev, "net_margin"), None, PCT),
    ]
    top = 4
    headers = ["指标", "本月", "上月", "环比", "去年同月", "同比"]
    for j, h in enumerate(headers, 1):
        c = ws.cell(top, j, h)
        c.fill, c.font, c.border = HEAD_FILL, WHITE_B, BOX
    for i, (name, a, b, c_, fmt) in enumerate(kpis, 1):
        r = top + i
        is_rate = fmt == PCT
        vals = [name, a, b, (a - b) if (is_rate and a is not None and b is not None) else _chg(a, b),
                c_, _chg(a, c_)]
        for j, v in enumerate(vals, 1):
            cell = ws.cell(r, j, v)
            cell.border = BOX
            if j in (2, 3, 5) and isinstance(v, (int, float)):
                cell.number_format = fmt
            if j in (4, 6) and isinstance(v, (int, float)):
                cell.number_format = '+0.0%;[Red]-0.0%' if not is_rate or j == 6 else '+0.0" pct";[Red]-0.0" pct"'
                if is_rate and j == 4:
                    cell.value = v * 100
        ws.cell(r, 1).font = BOLD
    for col, w in zip("ABCDEF", (24, 14, 14, 12, 14, 12)):
        ws.column_dimensions[col].width = w

    r = top + len(kpis) + 2
    ws.cell(r, 1, "经营解读").font = Font(bold=True, size=13, color=RED)
    for line in insights(engine, key):
        r += 1
        ws.cell(r, 1, "• " + line)
    r += 2
    ws.cell(r, 1, "提醒与待确认").font = Font(bold=True, size=13, color=RED)
    for level, msg in cur["checks"] or [("正常", "无")]:
        r += 1
        ws.cell(r, 1, f"[{level}]").font = Font(bold=True, color=RED if level in ("错误", "警告") else "B9770E")
        ws.cell(r, 2, msg)

    # ===== 2. 渠道分析 =====
    ws = wb.create_sheet("渠道分析")
    _title(ws, f"{title} · 渠道分析")
    rows = []
    for ch, c in rv.get("channels", {}).items():
        pc = pv.get("channels", {}).get(ch, {})
        rows.append([ch, c["group"], c["amount"], c["share"], c["orders"], c["avg"],
                     pc.get("amount"), _chg(c["amount"], pc.get("amount"))])
    rows.append(["合计", "", cur["revenue_total"], 1.0, rv.get("orders"), rv.get("avg_ticket"),
                 g(prev, "revenue_total"), _chg(cur["revenue_total"], g(prev, "revenue_total"))])
    end = _table(ws, 3, ["渠道", "类型", "营业额", "占比", "订单量", "客单价", "上月营业额", "环比"], rows,
                 [None, None, MONEY, PCT, MONEY, "0.0", MONEY, PCT], [12, 8, 12, 9, 10, 9, 12, 9])
    for j in range(1, 9):
        ws.cell(end, j).font = BOLD
    ch = BarChart()
    ch.title, ch.y_axis.title = "各渠道营业额（本月 vs 上月）", "元"
    ch.add_data(Reference(ws, min_col=3, min_row=3, max_row=end - 1), titles_from_data=True)
    ch.add_data(Reference(ws, min_col=7, min_row=3, max_row=end - 1), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=4, max_row=end - 1))
    ch.height, ch.width = 8, 18
    ws.add_chart(ch, f"A{end + 2}")

    # ===== 3. 利润表 =====
    ws = wb.create_sheet("利润表")
    _title(ws, f"{title} · 利润表", "统一科目口径；食材成本已含库存差，房租按季度摊销")
    R = cur["revenue_total"]
    rows = [["一、营业收入", R, 1.0, ""]]
    for chn, c in rv.get("channels", {}).items():
        rows.append([f"    {chn}", c["amount"], c["share"], ""])
    rows.append(["二、成本费用", cur["cost_total"], cur["cost_total"] / R if R else None, ""])
    notes = {
        "食材：总部进货": f"进货 {cur['purchases']:,.0f} + 期初库存 {cur['inv_open'] or 0:,.0f} − 期末库存 {cur['inv_close'] or 0:,.0f}",
        "房租": f"按摊销表每月 {cur['rent_monthly'] or 0:,.2f}",
        "人工：人员工资": f"员工实付（含次月月初归属）{cur['employee_wages']:,.0f} + 老板娘固定 {cur['fixed_salary']:,.0f}",
    }
    for item in COST_ORDER:
        v = cur["costs"][item]
        rows.append([f"    {item}", v, v / R if R else None, notes.get(item, "")])
    rows.append(["三、毛利（营业收入 − 食材物料）", cur["gross"], cur["gross_margin"], ""])
    rows.append(["四、经营利润", cur["op_profit"], cur["op_profit"] / R if R else None, ""])
    for name, amt in cur["other_income"]:
        rows.append([f"    {name}", amt, None, "当月特殊项"])
    rows.append(["五、净利润", cur["net"], cur["net_margin"], ""])
    end = _table(ws, 4, ["项目", "金额", "占营业额", "说明"], rows, [None, MONEY, PCT, None], [34, 14, 11, 52])
    for i, row in enumerate(rows, 5):
        if not str(row[0]).startswith("    "):
            for j in range(1, 5):
                ws.cell(i, j).font = BOLD
                ws.cell(i, j).fill = SUB_FILL
    if cur["non_operating"]:
        r = end + 2
        ws.cell(r, 1, "非经营支出（不计入利润，仅列示）").font = Font(bold=True, color=RED)
        for e, cls in cur["non_operating"]:
            r += 1
            ws.cell(r, 1, f"{e.date}  {cls}")
            ws.cell(r, 2, e.amount).number_format = MONEY
            ws.cell(r, 4, e.note)

    # ===== 4. 近 13 个月趋势（含去年同期） =====
    ws = wb.create_sheet("月度趋势")
    _title(ws, "近 13 个月趋势（含去年同期）")
    rows = []
    for k in reversed([prev_month(key, i) for i in range(13)]):
        rv_k = engine.revenue(k)
        if not rv_k:
            continue
        has_rent = any(str(s["from"]) <= k <= str(s["to"]) for s in cfg.get("rent_schedule", []))
        p = engine.pl(k) if has_rent else None
        rows.append([k, rv_k["total"], rv_k["groups"].get("到店"), rv_k["groups"].get("外卖"),
                     rv_k["orders"], rv_k["avg_ticket"],
                     p and p["food_rate"], p and p["gross_margin"], p and p["net"], p and p["net_margin"]])
    end = _table(ws, 3, ["月份", "营业额", "到店", "外卖", "订单数", "客单价", "食材成本率", "毛利率", "净利润", "净利率"],
                 rows, [None, MONEY, MONEY, MONEY, MONEY, "0.0", PCT, PCT, MONEY, PCT],
                 [10, 12, 11, 11, 9, 9, 11, 9, 11, 9])
    lc = LineChart()
    lc.title, lc.height, lc.width = "营业额趋势", 8, 20
    lc.add_data(Reference(ws, min_col=2, max_col=4, min_row=3, max_row=end), titles_from_data=True)
    lc.set_categories(Reference(ws, min_col=1, min_row=4, max_row=end))
    ws.add_chart(lc, f"A{end + 2}")
    ws.cell(end + 1, 1, "注：按统一科目与房租摊销口径逐月核算").font = Font(color="888888")

    # ===== 5. 支出明细 =====
    ws = wb.create_sheet("支出明细")
    _title(ws, f"{key} 出账流水归类", "「待确认」标黄；跨月归属工资标蓝；规则可在 config.yaml 调整")
    rows = [[str(e.date), e.column, e.amount, cls, e.note] for e, cls in cur["details"]]
    _table(ws, 4, ["日期", "出账列", "金额", "归入科目", "备注"], rows, [None, None, MONEY, None, None], [12, 12, 12, 30, 50])
    for i, row in enumerate(rows, 5):
        if "待确认" in row[3]:
            for j in range(1, 6):
                ws.cell(i, j).fill = PatternFill("solid", fgColor="FFF3CD")
        elif "归入" in row[3]:
            for j in range(1, 6):
                ws.cell(i, j).fill = PatternFill("solid", fgColor="EBF5FB")

    # ===== 6. 核对 =====
    if reconcile_rows:
        ws = wb.create_sheet("与手工表核对")
        _title(ws, "Agent 计算 vs 手工利润表", "差异 = Agent − 手工；|差异| ≥ 100 标黄")
        rows = [[x["月份"], x["科目"], x["Agent"], x["手工"], x["差异"]] for x in reconcile_rows]
        _table(ws, 4, ["月份", "科目", "Agent", "手工", "差异"], rows, [None, None, MONEY, MONEY, MONEY], [10, 20, 12, 12, 12])
        for i, row in enumerate(rows, 5):
            if row[4] is not None and abs(row[4]) >= 100:
                for j in range(1, 6):
                    ws.cell(i, j).fill = PatternFill("solid", fgColor="FFF3CD")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return cur


def build_year(engine, year: str, months: list[str], out_path, reconcile_rows=None):
    """生成年度汇总 Excel 经营报告（年度概览 + 渠道分析 + 年度利润表 + 逐月趋势 + 年度支出明细）。"""
    snap = build_year_snapshot(engine, year, months)
    k = snap["kpis"]
    fr = snap["family_return"]
    title = f"{snap['store_name']} {snap['period_label']} 经营报告"

    wb = Workbook()

    # ===== 1. 年度概览 =====
    ws = wb.active
    ws.title = "年度概览"
    _title(ws, title, f"统计区间：{snap['period_range']} · 同比对齐去年同期")
    kpi_rows = [
        ["年度累计营业额", k["revenue"]["value"], k["revenue"]["monthly_avg"], k["revenue"]["yoy_base"], k["revenue"]["yoy"]],
        ["到店营业额", snap["groups"]["到店"], snap["groups"]["到店"] / len(months), snap["groups"]["yoy_到店"], _chg(snap["groups"]["到店"], snap["groups"]["yoy_到店"])],
        ["外卖营业额", snap["groups"]["外卖"], snap["groups"]["外卖"] / len(months), snap["groups"]["yoy_外卖"], _chg(snap["groups"]["外卖"], snap["groups"]["yoy_外卖"])],
        ["订单数（已记录渠道）", k["orders"]["value"], (k["orders"]["value"] / len(months)) if k["orders"]["value"] else None, None, None],
        ["加权客单价", k["orders"]["avg_ticket"], None, None, None],
        ["食材成本率", k["food_rate"]["value"], None, None, None],
        ["综合毛利率", k["gross_margin"]["value"], None, None, None],
        ["人工成本率", k["labor_rate"]["value"], None, None, None],
        ["年度经营利润", snap["op_profit"], snap["op_profit"] / len(months), None, None],
        ["年度净利润（含其他收入）", snap["net"], k["net"]["monthly_avg"], None, None],
        ["综合净利率", snap["net_margin"], None, None, None],
    ]
    end = _table(
        ws, 4, ["指标", "年度累计", "月均", "去年同期累计", "同比"], kpi_rows,
        [None, MONEY, MONEY, MONEY, PCT], [26, 15, 14, 15, 11],
    )
    for idx in (4,):  # 客单价
        ws.cell(5 + idx, 2).number_format = "0.0"
    for idx in (5, 6, 7, 10):  # 比率
        ws.cell(5 + idx, 2).number_format = PCT

    r = end + 2
    ws.cell(r, 1, "家庭总回报 vs 实际支取对照").font = Font(bold=True, size=12, color=RED)
    fam_rows = [
        ["门店家庭总回报（净利润 + 老板娘固定工资）", fr["total_return"], f"净利 {fr['net_profit']:,.0f} + 固定工资 {fr['fixed_salary']:,.0f}"],
        ["老板 / 老板娘实际支取", fr["personal_draw"], f"老板自取 {fr['owner_draw']:,.0f} + 老板娘支取 {fr['spouse_draw']:,.0f}"],
        ["支取后经营留存", fr["retained_after_draw"], "家庭总回报 − 个人实际支取"],
        ["其他非经营支出（还款 / 理财等）", fr["other_non_op"], f"扣全部非经营后净资金结余：{fr['retained_after_all']:+,.0f}"],
    ]
    r = _table(ws, r + 1, ["项目", "金额（元）", "说明"], fam_rows, [None, MONEY, None]) + 2
    ws.cell(r, 1, "年度经营解读").font = Font(bold=True, size=12, color=RED)
    for line in snap["insights"]:
        r += 1
        ws.cell(r, 1, "• " + line)
    r += 2
    ws.cell(r, 1, "提醒与异常汇总").font = Font(bold=True, size=12, color=RED)
    for chk in snap["checks"] or [{"level": "正常", "msg": "无"}]:
        r += 1
        ws.cell(r, 1, f"[{chk['level']}]").font = Font(bold=True, color=RED if chk["level"] in ("错误", "警告") else "B9770E")
        ws.cell(r, 2, chk["msg"])

    # ===== 2. 渠道分析 =====
    ws = wb.create_sheet("渠道分析")
    _title(ws, f"{title} · 渠道分析（对比去年同期）")
    rows = [
        [c["name"], c["group"], c["amount"], c["share"], c["orders"], c["avg"], c["prev_amount"], c["mom"]]
        for c in snap["channels"]
    ]
    rows.append(["合计", "", snap["revenue_total"], 1.0, k["orders"]["value"], k["orders"]["avg_ticket"],
                 k["revenue"]["yoy_base"], k["revenue"]["yoy"]])
    end = _table(ws, 3, ["渠道", "类型", "年度营业额", "占比", "订单量", "加权客单价", "去年同期", "同比"], rows,
                 [None, None, MONEY, PCT, MONEY, "0.0", MONEY, PCT], [12, 8, 13, 9, 10, 11, 13, 9])
    for j in range(1, 9):
        ws.cell(end, j).font = BOLD
    ch = BarChart()
    ch.title, ch.y_axis.title = "各渠道年度营业额（今年 vs 去年同期）", "元"
    ch.add_data(Reference(ws, min_col=3, min_row=3, max_row=end - 1), titles_from_data=True)
    ch.add_data(Reference(ws, min_col=7, min_row=3, max_row=end - 1), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=4, max_row=end - 1))
    ch.height, ch.width = 8, 18
    ws.add_chart(ch, f"A{end + 2}")

    # ===== 3. 年度利润表 =====
    ws = wb.create_sheet("年度利润表")
    _title(ws, f"{title} · 年度汇总利润表", f"{snap['period_range']}；食材已含年初/期末库存差，房租按月摊销")
    R = snap["revenue_total"]
    pl_rows = [["一、营业收入", R, 1.0, ""]]
    for c in snap["channels"]:
        pl_rows.append([f"    {c['name']}", c["amount"], c["share"], ""])
    pl_rows.append(["二、成本费用", snap["cost_total"], snap["cost_total"] / R if R else None, ""])
    for r_item in snap["cost_rows"]:
        pl_rows.append([f"    {r_item['item']}", r_item["amount"], r_item["share"], r_item["note"]])
    pl_rows.append(["三、毛利（营业收入 − 食材物料）", snap["gross"], snap["gross_margin"], ""])
    pl_rows.append(["四、经营利润", snap["op_profit"], snap["op_profit"] / R if R else None, ""])
    for o in snap["other_income"]:
        pl_rows.append([f"    {o['name']}", o["amount"], None, "特殊收支项"])
    pl_rows.append(["五、净利润", snap["net"], snap["net_margin"], ""])
    end = _table(ws, 4, ["项目", "金额", "占营业额", "说明"], pl_rows, [None, MONEY, PCT, None], [38, 14, 11, 52])
    for i, row in enumerate(pl_rows, 5):
        if not str(row[0]).startswith("    "):
            for j in range(1, 5):
                ws.cell(i, j).font = BOLD
                ws.cell(i, j).fill = SUB_FILL
    if snap["non_operating"]:
        r = end + 2
        ws.cell(r, 1, "非经营支出（不计入利润，仅列示）").font = Font(bold=True, color=RED)
        for x in snap["non_operating"]:
            r += 1
            ws.cell(r, 1, f"{x['date']}  {x['cls']}")
            ws.cell(r, 2, x["amount"]).number_format = MONEY
            ws.cell(r, 4, x["note"])

    # ===== 4. 逐月趋势 =====
    ws = wb.create_sheet("逐月趋势")
    _title(ws, f"{snap['period_label']} 逐月经营明细（{snap['period_range']}）")
    t_rows = [
        [t["month"], t["revenue"], t["dine_in"], t["delivery"], t["orders"], t["avg_ticket"],
         t["food_rate"], t["gross_margin"], t["labor_rate"], t["net"], t["net_margin"]]
        for t in snap["trend"]
    ]
    t_rows.append(["合计/综合", snap["revenue_total"], snap["groups"]["到店"], snap["groups"]["外卖"],
                   k["orders"]["value"], k["orders"]["avg_ticket"], k["food_rate"]["value"],
                   k["gross_margin"]["value"], k["labor_rate"]["value"], snap["net"], snap["net_margin"]])
    end = _table(
        ws, 3,
        ["月份", "营业额", "到店", "外卖", "订单数", "客单价", "食材成本率", "毛利率", "人工率", "净利润", "净利率"],
        t_rows, [None, MONEY, MONEY, MONEY, MONEY, "0.0", PCT, PCT, PCT, MONEY, PCT],
        [11, 12, 11, 11, 9, 9, 11, 9, 9, 11, 9],
    )
    for j in range(1, 12):
        ws.cell(end, j).font = BOLD
        ws.cell(end, j).fill = SUB_FILL
    lc = LineChart()
    lc.title, lc.height, lc.width = f"{snap['period_label']} 营业额与渠道趋势", 8, 20
    lc.add_data(Reference(ws, min_col=2, max_col=4, min_row=3, max_row=end - 1), titles_from_data=True)
    lc.set_categories(Reference(ws, min_col=1, min_row=4, max_row=end - 1))
    ws.add_chart(lc, f"A{end + 2}")

    # ===== 5. 年度支出明细 =====
    ws = wb.create_sheet("年度支出明细")
    _title(ws, f"{snap['period_label']} 出账流水归类（已去重跨月工资）")
    d_rows = [[d["date"], d["column"], d["amount"], d["target"], d["note"]] for d in snap["details"]]
    _table(ws, 4, ["日期", "出账列", "金额", "归入科目", "备注"], d_rows, [None, None, MONEY, None, None], [12, 12, 12, 26, 50])

    # ===== 6. 核对 =====
    if reconcile_rows:
        ws = wb.create_sheet("与手工表核对")
        _title(ws, "Agent 计算 vs 手工利润表", "差异 = Agent − 手工；|差异| ≥ 100 标黄")
        r_rows = [[x["月份"], x["科目"], x["Agent"], x["手工"], x["差异"]] for x in reconcile_rows]
        _table(ws, 4, ["月份", "科目", "Agent", "手工", "差异"], r_rows, [None, None, MONEY, MONEY, MONEY], [10, 20, 12, 12, 12])
        for i, row in enumerate(r_rows, 5):
            if row[4] is not None and abs(row[4]) >= 100:
                for j in range(1, 6):
                    ws.cell(i, j).fill = PatternFill("solid", fgColor="FFF3CD")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return snap
