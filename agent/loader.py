"""读取记账 Excel：营业额表、出账流水、库存盘点、手工利润表。"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string

_SAFE_FORMULA = re.compile(r"^=[\d.+\-*/() ]+$")


def cell_number(v_cached, v_formula):
    """优先取缓存值；缺失时安全计算简单算式（如 =146.48+1317.02）。"""
    if isinstance(v_cached, (int, float)):
        return float(v_cached)
    if isinstance(v_formula, (int, float)):
        return float(v_formula)
    if isinstance(v_formula, str) and _SAFE_FORMULA.match(v_formula.strip()):
        try:
            return float(eval(v_formula.strip()[1:], {"__builtins__": {}}))
        except Exception:
            return None
    return None


def excel_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, (int, float)) and 30000 < v < 80000:
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
    return None


def clean_comment(c):
    if not c:
        return ""
    lines = [l.strip() for l in c.text.splitlines() if l.strip()]
    # 去掉批注作者行（如 "Tony's book:" / "ethan:" / "Tony's book"）
    if lines and (lines[0].endswith(":") or lines[0].lower().startswith(("tony's book", "ethan"))):
        lines = lines[1:]
    return " ".join(lines)


@dataclass
class Expense:
    date: dt.date
    column: str          # 出账表列名
    amount: float
    note: str = ""


@dataclass
class Workbook:
    revenue: dict = field(default_factory=dict)      # "2026-10" -> {渠道: {amount, orders}}
    expenses: list = field(default_factory=list)     # [Expense]
    inventory: dict = field(default_factory=dict)    # "2026-10" -> 月末库存金额
    manual_pl: dict = field(default_factory=dict)    # "2026-10" -> {科目: 金额}
    warnings: list = field(default_factory=list)


def load(path: Path, cfg: dict) -> Workbook:
    wv = openpyxl.load_workbook(path, data_only=True)
    wf = openpyxl.load_workbook(path)
    wb = Workbook()
    _load_revenue(wv, wf, cfg, wb)
    _load_expenses(wv, wf, wb)
    _load_inventory(wv, wb)
    for k, v in (cfg.get("inventory_override") or {}).items():
        wb.inventory[str(k)] = float(v)
    _load_manual_pl(wv, wb)
    return wb


# ---------------- 营业额表 ----------------
def _load_revenue(wv, wf, cfg, wb):
    sv, sf = wv["营业额"], wf["营业额"]
    year = None
    for r in range(1, sv.max_row + 1):
        label = sv.cell(r, 1).value
        if not isinstance(label, str):
            continue
        label = label.strip()
        m_year = re.match(r"^(\d{4})年$", label)
        if m_year:
            year = int(m_year.group(1))
            continue
        m_mon = re.match(r"^(\d{1,2})月份?$", label)
        if not (m_mon and year):
            continue
        key = f"{year}-{int(m_mon.group(1)):02d}"
        row = {}
        for ch, spec in cfg["channels"].items():
            c = column_index_from_string(spec["amount_col"])
            amt = cell_number(sv.cell(r, c).value, sf.cell(r, c).value)
            orders = None
            if spec.get("orders_col"):
                oc = column_index_from_string(spec["orders_col"])
                orders = cell_number(sv.cell(r, oc).value, sf.cell(r, oc).value)
            row[ch] = {"amount": amt or 0.0, "orders": orders}
        if any(v["amount"] for v in row.values()):
            wb.revenue[key] = row


# ---------------- 出账流水 ----------------
def _load_expenses(wv, wf, wb):
    sv, sf = wv["出账"], wf["出账"]
    headers = {c: sv.cell(1, c).value for c in range(2, 9)}
    total_col = next((c for c in range(2, 12) if str(sv.cell(1, c).value or "").strip() == "合计"), None)
    for r in range(2, sv.max_row + 1):
        d = excel_date(sv.cell(r, 1).value)
        if not d:
            continue
        row_items = []
        for c, name in headers.items():
            if not name or name in ("合计",):
                continue
            amt = cell_number(sv.cell(r, c).value, sf.cell(r, c).value)
            if amt:
                # 备注优先取这个单元格自己的批注
                note = clean_comment(sv.cell(r, c).comment)
                row_items.append(Expense(d, name.strip(), amt, note))
        # 当某行仅有一笔出账且单元格无批注时，回退读取「合计」列批注（如 2025-09-29 投资胡恰）
        if len(row_items) == 1 and not row_items[0].note and total_col:
            row_items[0].note = clean_comment(sv.cell(r, total_col).comment)
        wb.expenses.extend(row_items)


# ---------------- 库存盘点（合计行） ----------------
def _load_inventory(wv, wb):
    for sheet, year in (("25年库存", 2025), ("26年库存", 2026)):
        if sheet not in wv.sheetnames:
            continue
        ws = wv[sheet]
        for r in range(1, ws.max_row + 1):
            if str(ws.cell(r, 1).value).strip() == "合计":
                for m in range(1, 13):
                    v = ws.cell(r, 5 + 2 * (m - 1)).value
                    if isinstance(v, (int, float)) and v > 0:
                        wb.inventory[f"{year}-{m:02d}"] = float(v)
                break


# ---------------- 手工利润表（用于核对） ----------------
_MANUAL_MAP = [
    ("营业收入", "营业收入"),
    ("总部进货", "食材：总部进货"),
    ("快驴", "食材：快驴"),
    ("自采", "食材：自采食材"),
    ("物料", "物料：包材及用品"),
    ("人员工资", "人工：人员工资"),
    ("员工餐", "人工：员工餐及福利"),
    ("绩效", "人工：员工绩效"),
    ("房租", "房租"),
    ("品牌运营", "品牌运营费"),
    ("水电", "水电燃煤"),
    ("净利润", "净利润"),
]


def _load_manual_pl(wv, wb):
    year = 2026
    for name in wv.sheetnames:
        m = re.match(r"^(\d{1,2})月$", name)
        if not m:
            continue
        ws = wv[name]
        key = f"{year}-{int(m.group(1)):02d}"
        items = {}
        for row in ws.iter_rows():
            for c in row:
                # 科目名只在前两列，右侧的备注区（如 4 月的开店投资清单）不读
                if c.column > 2 or not isinstance(c.value, str) or len(c.value) > 30:
                    continue
                for kw, item in _MANUAL_MAP:
                    if kw in c.value and item not in items:
                        v = ws.cell(c.row, c.column + 1).value
                        if isinstance(v, (int, float)):
                            items[item] = float(v)
                        break
        wb.manual_pl[key] = items
