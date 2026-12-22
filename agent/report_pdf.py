"""生成 A4 排版 PDF 经营月报（HTML+矢量 SVG → Chrome Headless 打印）。"""
from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import tempfile
from html import escape
from pathlib import Path

from .charts_svg import channel_bar_svg, donut_svg, trend_line_svg
from .report_data import build_month_snapshot, build_year_snapshot

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
]


def find_browser() -> str | None:
    for cand in CHROME_CANDIDATES:
        if cand.startswith("/"):
            if Path(cand).exists():
                return cand
        else:
            found = shutil.which(cand)
            if found:
                return found
    return None


def _money(v) -> str:
    return "—" if v is None else f"{v:,.0f}"


def _pct(v) -> str:
    return "—" if v is None else f"{v * 100:.1f}%"


def _badge_chg(v, invert: bool = False, prefix: str = "") -> str:
    if v is None:
        return f'<span class="tag tag-flat">{prefix}—</span>'
    good = (v <= 0) if invert else (v >= 0)
    cls = "tag-flat" if abs(v) < 0.0005 else ("tag-up" if good else "tag-down")
    return f'<span class="tag {cls}">{prefix}{v:+.1%}</span>'


def _badge_pp(v, invert: bool = False, prefix: str = "") -> str:
    if v is None:
        return f'<span class="tag tag-flat">{prefix}—</span>'
    good = (v <= 0) if invert else (v >= 0)
    cls = "tag-flat" if abs(v) < 0.0005 else ("tag-up" if good else "tag-down")
    return f'<span class="tag {cls}">{prefix}{v * 100:+.1f} pct</span>'


def render_pdf_html(snap: dict) -> str:
    is_year = snap.get("period_type") == "year"
    if is_year:
        title = f"{snap['store_name']} {snap['period_label']} 经营报告"
        sub_banner = f"统计区间：{snap['period_range']} · 同比自动对齐去年同期 · 数据来源：营业额表 + 出账流水 + 库存盘点"
    else:
        y, m = snap["month"].split("-")
        title = f"{snap['store_name']} {y}年{int(m)}月 经营月报"
        sub_banner = "数据来源：营业额表（平台抄录）+ 出账流水 + 库存盘点"
    k = snap["kpis"]
    gen_date = dt.datetime.now().strftime("%Y-%m-%d")

    # 6 张 KPI 卡片
    avg_t_txt = f"¥{k['orders']['avg_ticket']:.1f}" if k["orders"]["avg_ticket"] is not None else "—"
    if is_year:
        kpi_html = f"""
        <div class="kpi-grid">
          <div class="kpi-card primary">
            <div class="kpi-lbl">{escape(snap['period_label'])}营业额</div>
            <div class="kpi-val">¥{_money(k['revenue']['value'])}</div>
            <div class="kpi-sub">月均 <b>¥{_money(k['revenue']['monthly_avg'])}</b> {_badge_chg(k['revenue']['yoy'], prefix='同比 ')}</div>
          </div>
          <div class="kpi-card {'warn' if k['net']['alert'] else 'primary'}">
            <div class="kpi-lbl">{escape(snap['period_label'])}净利润</div>
            <div class="kpi-val">¥{_money(k['net']['value'])}</div>
            <div class="kpi-sub">净利率 <b>{_pct(k['net']['net_margin'])}</b> · 月均 ¥{_money(k['net']['monthly_avg'])}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">年度综合毛利率</div>
            <div class="kpi-val">{_pct(k['gross_margin']['value'])}</div>
            <div class="kpi-sub">累计毛利 ¥{_money(k['gross_margin']['gross'])}</div>
          </div>
          <div class="kpi-card {'warn' if k['food_rate']['alert'] else ''}">
            <div class="kpi-lbl">年度食材成本率</div>
            <div class="kpi-val">{_pct(k['food_rate']['value'])}</div>
            <div class="kpi-sub">累计食材 ¥{_money(k['food_rate']['food'])}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">年度人工成本率</div>
            <div class="kpi-val">{_pct(k['labor_rate']['value'])}</div>
            <div class="kpi-sub">累计人工 ¥{_money(k['labor_rate']['labor'])}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">年度订单 / 客单价</div>
            <div class="kpi-val">{_money(k['orders']['value'])} 单</div>
            <div class="kpi-sub">加权客单价 <b>{avg_t_txt}</b></div>
          </div>
        </div>
        """
    else:
        kpi_html = f"""
        <div class="kpi-grid">
          <div class="kpi-card primary">
            <div class="kpi-lbl">本月营业额</div>
            <div class="kpi-val">¥{_money(k['revenue']['value'])}</div>
            <div class="kpi-sub">{_badge_chg(k['revenue']['mom'], prefix='环比 ')} {_badge_chg(k['revenue']['yoy'], prefix='同比 ')}</div>
          </div>
          <div class="kpi-card {'warn' if k['net']['alert'] else 'primary'}">
            <div class="kpi-lbl">净利润（含其他收入）</div>
            <div class="kpi-val">¥{_money(k['net']['value'])}</div>
            <div class="kpi-sub">净利率 <b>{_pct(k['net']['net_margin'])}</b> {_badge_pp(k['net']['margin_mom_pp'])}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">毛利率</div>
            <div class="kpi-val">{_pct(k['gross_margin']['value'])}</div>
            <div class="kpi-sub">毛利 ¥{_money(k['gross_margin']['gross'])} {_badge_pp(k['gross_margin']['mom_pp'])}</div>
          </div>
          <div class="kpi-card {'warn' if k['food_rate']['alert'] else ''}">
            <div class="kpi-lbl">食材成本率</div>
            <div class="kpi-val">{_pct(k['food_rate']['value'])}</div>
            <div class="kpi-sub">食材 ¥{_money(k['food_rate']['food'])} {_badge_pp(k['food_rate']['mom_pp'], invert=True)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">人工成本率</div>
            <div class="kpi-val">{_pct(k['labor_rate']['value'])}</div>
            <div class="kpi-sub">人工 ¥{_money(k['labor_rate']['labor'])} {_badge_pp(k['labor_rate']['mom_pp'], invert=True)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-lbl">订单数 / 客单价</div>
            <div class="kpi-val">{_money(k['orders']['value'])} 单</div>
            <div class="kpi-sub">客单价 <b>{avg_t_txt}</b> {_badge_chg(k['orders']['mom'], prefix='订单环比 ')}</div>
          </div>
        </div>
        """

    insights_li = "".join(f"<li>{escape(line)}</li>" for line in snap["insights"])
    checks = snap["checks"] or [{"level": "正常", "msg": "核心经营指标均在预警线内，无异常待确认事项。"}]
    alerts_html = "".join(
        f'<div class="alert {"lv-warn" if c["level"] in ("错误", "警告") else ("lv-ok" if c["level"] == "正常" else "lv-tip")}">'
        f'<b>[{"✓ 正常" if c["level"] == "正常" else escape(c["level"])}]</b> {escape(c["msg"])}</div>'
        for c in checks
    )

    # 渠道图表与表
    donut = donut_svg(snap["groups"]["到店"], snap["groups"]["外卖"], width=200, height=200)
    cbar = channel_bar_svg(
        snap["channels"],
        width=460,
        height=200,
        cur_label="今年累计" if is_year else "本月",
        prev_label="去年同期" if is_year else "上月",
    )
    ch_rows = "".join(
        f"<tr>"
        f"<td><b>{escape(c['name'])}</b></td>"
        f"<td>{escape(c['group'])}</td>"
        f'<td class="num">¥{_money(c["amount"])}</td>'
        f'<td class="num">{_pct(c["share"])}</td>'
        f'<td class="num">{_money(c["orders"])}</td>'
        f'<td class="num">{("¥" + format(c["avg"], ".1f")) if c["avg"] is not None else "—"}</td>'
        f'<td class="num">{("¥" + _money(c["prev_amount"])) if c["prev_amount"] is not None else "—"}</td>'
        f'<td class="num">{_badge_chg(c["mom"])}</td>'
        f"</tr>"
        for c in snap["channels"]
    )
    ch_rows += (
        f'<tr class="row-total">'
        f"<td>合计</td><td></td>"
        f'<td class="num">¥{_money(snap["revenue_total"])}</td>'
        f'<td class="num">100.0%</td>'
        f'<td class="num">{_money(k["orders"]["value"])}</td>'
        f'<td class="num">{("¥" + format(k["orders"]["avg_ticket"], ".1f")) if k["orders"]["avg_ticket"] is not None else "—"}</td>'
        f'<td class="num">{("¥" + _money(k["revenue"]["prev"])) if k["revenue"]["prev"] is not None else "—"}</td>'
        f'<td class="num">{_badge_chg(k["revenue"]["yoy"] if is_year else k["revenue"]["mom"])}</td>'
        f"</tr>"
    )

    # 成本构成堆叠条
    pos_blocks = [b for b in snap["cost_blocks"] if (b["amount"] or 0) > 0]
    sum_pos = sum(b["amount"] for b in pos_blocks) or 1
    stack_segs = "".join(
        f'<div class="stack-seg" style="width:{b["amount"] / sum_pos * 100:.2f}%;background:{b["color"]}">'
        f'{(format(b["rate"] * 100, ".0f") + "%") if (b["amount"] / sum_pos) >= 0.08 else ""}</div>'
        for b in pos_blocks
    )
    stack_leg = "".join(
        f'<span><i style="background:{b["color"]}"></i>{escape(b["name"])} ¥{_money(b["amount"])}（{_pct(b["rate"])}）</span>'
        for b in snap["cost_blocks"]
    )

    # 利润表
    R = snap["revenue_total"]
    pl_rows = [
        f'<tr class="row-total"><td>一、营业收入</td><td class="num">¥{_money(R)}</td><td class="num">100.0%</td><td>平台营业额表合计</td></tr>',
        f'<tr class="row-total"><td>二、成本费用</td><td class="num">¥{_money(snap["cost_total"])}</td><td class="num">{_pct(snap["cost_total"] / R if R else None)}</td><td>统一科目口径</td></tr>',
    ]
    for r in snap["cost_rows"]:
        if r["amount"] == 0 and r["item"] == "杂费：其他":
            continue
        pl_rows.append(
            f'<tr class="row-sub"><td>{escape(r["item"])}</td>'
            f'<td class="num">¥{_money(r["amount"])}</td>'
            f'<td class="num">{_pct(r["share"])}</td>'
            f'<td class="note-cell">{escape(r["note"])}</td></tr>'
        )
    pl_rows.append(
        f'<tr class="row-total"><td>三、毛利（营收 − 食材物料）</td><td class="num">¥{_money(snap["gross"])}</td><td class="num">{_pct(snap["gross_margin"])}</td><td></td></tr>'
    )
    pl_rows.append(
        f'<tr class="row-total"><td>四、经营利润</td><td class="num">¥{_money(snap["op_profit"])}</td><td class="num">{_pct(snap["op_profit"] / R if R else None)}</td><td></td></tr>'
    )
    for o in snap["other_income"]:
        pl_rows.append(
            f'<tr class="row-sub"><td>{escape(o["name"])}</td><td class="num">¥{_money(o["amount"])}</td><td class="num">—</td><td class="note-cell">当月特殊项</td></tr>'
        )
    pl_rows.append(
        f'<tr class="row-net"><td>五、净利润</td><td class="num">¥{_money(snap["net"])}</td><td class="num">{_pct(snap["net_margin"])}</td><td></td></tr>'
    )

    # 家庭总回报 vs 实际支取对照 + 非经营支出
    fr = snap.get("family_return")
    fam_html = ""
    if fr:
        rd = fr["retained_after_draw"]
        ra = fr["retained_after_all"]
        fam_html = (
            f'<div class="non-op-box" style="background:#FFFDFD;border-style:solid;border-color:#F5B7B1;">'
            f'<b>家庭总回报 vs 实际支取：</b>'
            f'家庭总回报 <b>¥{_money(fr["total_return"])}</b>（净利 ¥{_money(fr["net_profit"])} + 老板娘固定 ¥{_money(fr["fixed_salary"])}）｜'
            f'实际支取 <b>¥{_money(fr["personal_draw"])}</b>（老板 ¥{_money(fr["owner_draw"])} + 老板娘 ¥{_money(fr["spouse_draw"])}）｜'
            f'支取后留存 <b>{"+" if rd >= 0 else "-"}¥{_money(abs(rd))}</b>｜'
            f'还款/理财等 ¥{_money(fr["other_non_op"])}（扣全部非经营后 {"+" if ra >= 0 else "-"}¥{_money(abs(ra))}）'
            f"</div>"
        )

    non_op_html = ""
    if snap["non_operating"] and not is_year:
        items_txt = "；".join(
            f'{x["date"][5:]} {escape(x["cls"])} ¥{_money(x["amount"])}' + (f'（{escape(x["note"])}）' if x["note"] else "")
            for x in snap["non_operating"]
        )
        non_sum = sum(x["amount"] for x in snap["non_operating"])
        non_op_html = (
            f'<div class="non-op-box"><b>非经营支出明细（不计入利润，合计 ¥{_money(non_sum)}）：</b>{items_txt}</div>'
        )

    # 趋势图 + 关键月度简表（紧凑高度确保第 2 页始终 1 页容纳，含全年 12 个月）
    trend_h = 136 if is_year else 166
    trend_svg = trend_line_svg(snap["trend"], width=720, height=trend_h, yoy_month=snap.get("yoy_month"))
    t26 = [t for t in snap["trend"] if t["net"] is not None]
    shown_trend = t26 if is_year else t26[-6:]
    trend_rows = "".join(
        f'<tr class="{"row-cur" if t["month"] == snap["month"] else ""}">'
        f'<td>{t["month"]}</td>'
        f'<td class="num">¥{_money(t["revenue"])}</td>'
        f'<td class="num">¥{_money(t["delivery"])}</td>'
        f'<td class="num">¥{_money(t["dine_in"])}</td>'
        f'<td class="num">{_pct(t["food_rate"])}</td>'
        f'<td class="num">{_pct(t["gross_margin"])}</td>'
        f'<td class="num">¥{_money(t["net"])}</td>'
        f'<td class="num">{_pct(t["net_margin"])}</td>'
        f"</tr>"
        for t in shown_trend
    )
    if is_year:
        trend_rows += (
            f'<tr class="row-total">'
            f'<td>合计/综合</td>'
            f'<td class="num">¥{_money(snap["revenue_total"])}</td>'
            f'<td class="num">¥{_money(snap["groups"]["外卖"])}</td>'
            f'<td class="num">¥{_money(snap["groups"]["到店"])}</td>'
            f'<td class="num">{_pct(k["food_rate"]["value"])}</td>'
            f'<td class="num">{_pct(k["gross_margin"]["value"])}</td>'
            f'<td class="num">¥{_money(snap["net"])}</td>'
            f'<td class="num">{_pct(snap["net_margin"])}</td>'
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{escape(title)}</title>
<style>
  @page {{ size: A4; margin: 11mm 12mm; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "STHeiti", sans-serif;
    color: #1F2937; font-size: 11px; line-height: 1.45; background: #fff;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }}
  .page {{ width: 100%; }}
  .page-break {{ page-break-after: always; }}

  .banner {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 12px 16px; border-radius: 8px;
    background: linear-gradient(135deg, #C0392B, #A93226);
    color: #fff; margin-bottom: 12px;
  }}
  .banner h1 {{ font-size: 18px; font-weight: 800; letter-spacing: .5px; }}
  .banner .sub {{ font-size: 10px; opacity: .88; margin-top: 2px; }}
  .banner .meta {{ text-align: right; font-size: 10px; opacity: .92; }}

  .kpi-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 11px; }}
  .kpi-card {{
    border: 1px solid #E5E7EB; border-radius: 7px; padding: 9px 11px; background: #FAFAFB;
    border-top: 2.5px solid #D5D8DC;
  }}
  .kpi-card.primary {{ border-top-color: #C0392B; background: #FFFDFD; }}
  .kpi-card.warn {{ border-top-color: #E74C3C; background: #FEF6F6; border-color: #F5B7B1; }}
  .kpi-lbl {{ font-size: 10px; color: #6B7280; font-weight: 600; }}
  .kpi-val {{ font-size: 18px; font-weight: 800; color: #111827; margin: 2px 0 4px; }}
  .kpi-sub {{ font-size: 9.5px; color: #4B5563; }}

  .tag {{
    display: inline-block; padding: 1px 5px; border-radius: 99px;
    font-size: 9px; font-weight: 700;
  }}
  .tag-up {{ background: #E9F7EF; color: #1E8449; }}
  .tag-down {{ background: #FBEAEA; color: #C0392B; }}
  .tag-flat {{ background: #EEF0F3; color: #6B7280; }}

  .sec-title {{
    font-size: 12.5px; font-weight: 700; color: #C0392B;
    border-left: 3.5px solid #C0392B; padding-left: 8px;
    margin: 10px 0 7px;
  }}
  .two-col {{ display: grid; grid-template-columns: 1.55fr 1fr; gap: 10px; margin-bottom: 10px; }}
  .box {{ border: 1px solid #E5E7EB; border-radius: 7px; padding: 9px 11px; background: #fff; }}
  .insights {{ list-style: none; display: flex; flex-direction: column; gap: 4.5px; }}
  .insights li {{ font-size: 10.5px; color: #374151; padding-left: 10px; position: relative; }}
  .insights li::before {{ content: "•"; color: #C0392B; font-weight: 700; position: absolute; left: 0; }}
  .alert {{ padding: 6px 8px; border-radius: 5px; font-size: 10px; margin-bottom: 5px; }}
  .alert:last-child {{ margin-bottom: 0; }}
  .lv-warn {{ background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; }}
  .lv-tip {{ background: #FEF9E7; color: #854D0E; border: 1px solid #FDE68A; }}
  .lv-ok {{ background: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0; }}

  .charts-row {{ display: grid; grid-template-columns: 195px 1fr; gap: 10px; align-items: center; margin-bottom: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10px; }}
  th {{
    background: #C0392B; color: #fff; font-weight: 700; text-align: left;
    padding: 5px 7px; white-space: nowrap;
  }}
  td {{ padding: 4.5px 7px; border-bottom: 1px solid #ECEFF1; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .row-total td {{ font-weight: 700; background: #FBEAEA; color: #111827; }}
  .row-net td {{ font-weight: 800; background: #C0392B; color: #fff; }}
  .row-sub td:first-child {{ padding-left: 18px; }}
  .row-cur td {{ font-weight: 700; background: #FDF2F2; }}
  .note-cell {{ color: #6B7280; font-size: 9.5px; }}

  .stack-bar {{ display: flex; height: 18px; border-radius: 5px; overflow: hidden; margin: 4px 0 6px; }}
  .stack-seg {{ display: flex; align-items: center; justify-content: center; color: #fff; font-size: 9px; font-weight: 700; }}
  .stack-legend {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 9.5px; color: #4B5563; margin-bottom: 8px; }}
  .stack-legend span {{ display: inline-flex; align-items: center; gap: 4px; }}
  .stack-legend i {{ width: 8px; height: 8px; border-radius: 2px; display: inline-block; }}

  .non-op-box {{
    margin-top: 7px; padding: 6px 9px; background: #F8F9FA; border: 1px dashed #D5D8DC;
    border-radius: 5px; font-size: 9.5px; color: #4B5563;
  }}
  .footer {{
    margin-top: 10px; padding-top: 6px; border-top: 1px solid #E5E7EB;
    display: flex; justify-content: space-between; font-size: 9px; color: #9CA3AF;
  }}
  .page2 table {{ font-size: 9.5px; }}
  .page2 th {{ padding: 4px 6px; }}
  .page2 td {{ padding: 3px 6px; }}
  .page2 .sec-title {{ margin: 7px 0 5px; }}
  .page2 .stack-bar {{ height: 15px; margin: 3px 0 4px; }}
  .page2 .stack-legend {{ margin-bottom: 5px; font-size: 9px; }}
  .page2 .non-op-box {{ margin-top: 5px; padding: 4.5px 8px; font-size: 9px; line-height: 1.35; }}
  .page2 .footer {{ margin-top: 7px; padding-top: 5px; }}
</style>
</head>
<body>

<!-- ==================== 第 1 页：经营概览与渠道分析 ==================== -->
<div class="page page-break">
  <div class="banner">
    <div>
      <h1>{escape(title)}</h1>
      <div class="sub">{escape(sub_banner)}</div>
    </div>
    <div class="meta">
      <div>报告日期：{gen_date}</div>
      <div>第 1 / 2 页 · 经营概览</div>
    </div>
  </div>

  {kpi_html}

  <div class="sec-title">{"渠道结构与同比表现（对比去年同期）" if is_year else "渠道结构与环比表现"}</div>
  <div class="box" style="margin-bottom:8px;">
    <div class="charts-row">
      <div>{donut}</div>
      <div>{cbar}</div>
    </div>
  </div>
  <table style="margin-bottom:10px;">
    <thead>
      <tr>
        <th>渠道</th><th>类型</th><th class="num">{"年度营业额" if is_year else "本月营业额"}</th><th class="num">占比</th>
        <th class="num">订单量</th><th class="num">客单价</th><th class="num">{"去年同期" if is_year else "上月营业额"}</th><th class="num">{"同比" if is_year else "环比"}</th>
      </tr>
    </thead>
    <tbody>{ch_rows}</tbody>
  </table>

  <div class="two-col" style="margin-bottom:0;">
    <div class="box">
      <div class="sec-title" style="margin-top:0">经营解读</div>
      <ul class="insights">{insights_li}</ul>
    </div>
    <div class="box">
      <div class="sec-title" style="margin-top:0">异常预警与提醒</div>
      {alerts_html}
    </div>
  </div>
</div>

<!-- ==================== 第 2 页：利润表与近 12 个月趋势 ==================== -->
<div class="page page2">
  <div class="banner" style="padding:8px 16px;margin-bottom:7px;">
    <div>
      <h1 style="font-size:14.5px;">{escape(title)} · 利润表与趋势分析</h1>
    </div>
    <div class="meta">第 2 / 2 页 · 财务与趋势</div>
  </div>

  <div class="sec-title" style="margin-top:0;">{"年度营收去向与汇总利润表" if is_year else "营收去向与月度利润表"}</div>
  <div class="stack-bar">{stack_segs}</div>
  <div class="stack-legend">{stack_leg}</div>

  <table>
    <thead>
      <tr><th>项目</th><th class="num">金额（元）</th><th class="num">占营业额</th><th>口径说明</th></tr>
    </thead>
    <tbody>{"".join(pl_rows)}</tbody>
  </table>
  {fam_html}
  {non_op_html}

  <div class="sec-title">{escape(snap["period_label"]) + "各月经营趋势 · " + escape(snap["period_range"]) if is_year else "近 13 个月经营趋势（含去年同期）"}</div>
  <div class="box" style="padding:4px 6px;margin-bottom:6px;">
    {trend_svg}
  </div>

  <table>
    <thead>
      <tr>
        <th>月份</th><th class="num">营业额</th><th class="num">外卖</th><th class="num">到店</th>
        <th class="num">食材率</th><th class="num">毛利率</th><th class="num">净利润</th><th class="num">净利率</th>
      </tr>
    </thead>
    <tbody>{trend_rows}</tbody>
  </table>

  <div class="footer">
    <span>口径说明：食材成本已含期初期末库存差；房租按季度摊销；人工按员工实付（含次月月初归属）+ 老板娘固定 5,000 元。</span>
    <span>{escape(snap['store_name'])} · 报表 Agent 自动生成</span>
  </div>
</div>

</body>
</html>
"""


def _render_pdf_from_snap(snap: dict, out_path: Path) -> dict:
    html = render_pdf_html(snap)
    browser = find_browser()
    if not browser:
        raise RuntimeError("未找到 Chrome/Edge/Chromium，无法渲染 PDF；请安装 Google Chrome 或改用网页仪表盘打印。")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "report.html"
        html_path.write_text(html, encoding="utf-8")
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--user-data-dir={Path(tmp) / 'chrome-profile'}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_path.resolve()}",
            html_path.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not out_path.exists():
            raise RuntimeError(f"Chrome 生成 PDF 失败（退出码 {res.returncode}）：{res.stderr.strip()}")
    return snap


def build_pdf(engine, key: str, out_path: Path) -> dict:
    """渲染单月 A4 PDF 经营月报。"""
    return _render_pdf_from_snap(build_month_snapshot(engine, key), out_path)


def build_year_pdf(engine, year: str, months: list[str], out_path: Path) -> dict:
    """渲染年度 A4 PDF 经营总结报告。"""
    return _render_pdf_from_snap(build_year_snapshot(engine, year, months), out_path)
