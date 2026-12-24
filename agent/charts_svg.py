"""纯 SVG 矢量图表生成器：零外部依赖，PDF 与离线 HTML 均高清渲染。"""
from __future__ import annotations

import math
from html import escape


CHANNEL_COLORS = {
    "美团外卖": "#F2B632",
    "淘宝闪购": "#E55A24",
    "京东": "#C9333F",
    "堂食": "#3D9979",
    "美团团购": "#3A7BD5",
    "抖音团购": "#B83B7E",
}


def _fmt_k(v: float) -> str:
    if abs(v) >= 10000:
        return f"{v / 10000:.1f}万"
    return f"{v:,.0f}"


def channel_bar_svg(
    channels: list[dict],
    width: int = 440,
    height: int = 210,
    cur_label: str = "本月",
    prev_label: str = "上月",
) -> str:
    """各渠道营业额水平对比柱状图（本月 vs 上月，或年度 vs 去年同期）。"""
    if not channels:
        return ""
    items = sorted(channels, key=lambda x: x["amount"] or 0, reverse=True)
    max_v = max([max(c["amount"] or 0, c["prev_amount"] or 0) for c in items] + [1])
    pad_l, pad_r, pad_t, pad_b = 76, 92, 24, 10
    plot_w = width - pad_l - pad_r
    row_h = (height - pad_t - pad_b) / len(items)
    prev_x = pad_l + 24 + len(cur_label) * 11

    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">',
        '<g font-size="10" fill="#666">',
        f'<rect x="{pad_l}" y="6" width="10" height="8" rx="2" fill="#C0392B"/>',
        f'<text x="{pad_l + 14}" y="14">{escape(cur_label)}</text>',
        f'<rect x="{prev_x}" y="6" width="10" height="8" rx="2" fill="#D5D8DC"/>',
        f'<text x="{prev_x + 14}" y="14">{escape(prev_label)}</text>',
        '</g>',
    ]
    for i, c in enumerate(items):
        y0 = pad_t + i * row_h
        cur_w = max(2, (c["amount"] or 0) / max_v * plot_w) if (c["amount"] or 0) > 0 else 0
        prv_w = max(2, (c["prev_amount"] or 0) / max_v * plot_w) if (c["prev_amount"] or 0) > 0 else 0
        bar_h = min(11, row_h * 0.36)
        cy1 = y0 + row_h * 0.14
        cy2 = cy1 + bar_h + 2
        ch_color = CHANNEL_COLORS.get(c["name"], "#C0392B")
        parts.append(
            f'<text x="{pad_l - 8}" y="{y0 + row_h * 0.52:.1f}" text-anchor="end" '
            f'font-size="11" font-weight="600" fill="#2C3E50">{escape(c["name"])}</text>'
        )
        parts.append(
            f'<rect x="{pad_l}" y="{cy1:.1f}" width="{cur_w:.1f}" height="{bar_h:.1f}" rx="2" fill="{ch_color}"/>'
        )
        if prv_w:
            parts.append(
                f'<rect x="{pad_l}" y="{cy2:.1f}" width="{prv_w:.1f}" height="{bar_h * 0.85:.1f}" rx="2" fill="#D5D8DC"/>'
            )
        lbl = f'{c["amount"]:,.0f}'
        if c["mom"] is not None:
            mom_color = "#1E8449" if c["mom"] >= 0 else "#C0392B"
            mom_txt = f' ({c["mom"]:+.0%})'
            parts.append(
                f'<text x="{pad_l + max(cur_w, prv_w) + 6:.1f}" y="{cy1 + bar_h - 1:.1f}" font-size="10" fill="#2C3E50">'
                f'{lbl}<tspan fill="{mom_color}" font-weight="600">{mom_txt}</tspan></text>'
            )
        else:
            parts.append(
                f'<text x="{pad_l + cur_w + 6:.1f}" y="{cy1 + bar_h - 1:.1f}" font-size="10" fill="#2C3E50">{lbl}</text>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def donut_svg(dine_in: float, delivery: float, width: int = 210, height: int = 210) -> str:
    """到店 vs 外卖占比环形图。"""
    total = (dine_in or 0) + (delivery or 0)
    if total <= 0:
        return ""
    cx, cy, r, sw = width / 2, 84, 56, 20
    circ = 2 * math.pi * r
    del_pct = delivery / total
    din_pct = dine_in / total
    del_len = circ * del_pct
    din_len = circ * din_pct

    return f"""<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#EAECEE" stroke-width="{sw}"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#C0392B" stroke-width="{sw}"
          stroke-dasharray="{del_len:.2f} {circ:.2f}" transform="rotate(-90 {cx} {cy})"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#F39C12" stroke-width="{sw}"
          stroke-dasharray="{din_len:.2f} {circ:.2f}" stroke-dashoffset="{-del_len:.2f}" transform="rotate(-90 {cx} {cy})"/>
  <text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="18" font-weight="700" fill="#C0392B">{del_pct:.0%}</text>
  <text x="{cx}" y="{cy + 14}" text-anchor="middle" font-size="10" fill="#666">外卖占比</text>
  <g font-size="11" fill="#2C3E50">
    <rect x="20" y="160" width="10" height="10" rx="2" fill="#C0392B"/>
    <text x="35" y="169">外卖：{delivery:,.0f} 元 ({del_pct:.1%})</text>
    <rect x="20" y="180" width="10" height="10" rx="2" fill="#F39C12"/>
    <text x="35" y="189">到店：{dine_in:,.0f} 元 ({din_pct:.1%})</text>
  </g>
</svg>"""


def trend_line_svg(trend: list[dict], width: int = 720, height: int = 215, yoy_month: str | None = None) -> str:
    """近 13 个月（含去年同期）营业额 / 外卖 / 到店 / 净利润组合趋势图。"""
    if not trend:
        return ""
    pad_l, pad_r, pad_t, pad_b = 54, 24, 28, 34
    inset = 18
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = len(trend)
    max_v = max([t["revenue"] or 0 for t in trend] + [10000])
    # 向上取整到 2 万刻度
    step = 20000 if max_v > 60000 else 10000
    y_max = math.ceil(max_v / step) * step

    def sx(i):
        usable = plot_w - 2 * inset
        return pad_l + inset + (usable * i / (n - 1) if n > 1 else usable / 2)

    def sy(v):
        return pad_t + plot_h - (max(0, v) / y_max * plot_h)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">',
        '<g font-size="10" fill="#555">',
        f'<line x1="{pad_l}" y1="11" x2="{pad_l + 14}" y2="11" stroke="#C0392B" stroke-width="2.5"/>',
        f'<text x="{pad_l + 18}" y="14">总营业额</text>',
        f'<line x1="{pad_l + 76}" y1="11" x2="{pad_l + 90}" y2="11" stroke="#E67E22" stroke-width="1.8" stroke-dasharray="4 2"/>',
        f'<text x="{pad_l + 94}" y="14">外卖</text>',
        f'<line x1="{pad_l + 132}" y1="11" x2="{pad_l + 146}" y2="11" stroke="#2E86C1" stroke-width="1.8" stroke-dasharray="2 2"/>',
        f'<text x="{pad_l + 150}" y="14">到店</text>',
        f'<rect x="{pad_l + 188}" y="6" width="10" height="9" rx="2" fill="#27AE60" fill-opacity="0.35"/>',
        f'<text x="{pad_l + 202}" y="14">净利润</text>',
        "</g>",
    ]

    # 水平网格线
    for tick in range(0, int(y_max) + 1, step):
        y = sy(tick)
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#ECF0F1" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{y + 3:.1f}" text-anchor="end" font-size="9.5" fill="#888">{_fmt_k(tick)}</text>')

    # 净利润浅绿柱
    bar_w = min(20, plot_w / max(n, 1) * 0.42)
    for i, t in enumerate(trend):
        if t["net"] is not None and t["net"] > 0:
            x = sx(i) - bar_w / 2
            y = sy(t["net"])
            h = pad_t + plot_h - y
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" fill="#27AE60" fill-opacity="0.28"/>'
            )

    # 折线
    def polyline(vals, color, sw, dash=""):
        pts = " ".join(f"{sx(i):.1f},{sy(v):.1f}" for i, v in enumerate(vals))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="{sw}"{da} points="{pts}"/>')

    polyline([t["delivery"] or 0 for t in trend], "#E67E22", 1.6, "4 2")
    polyline([t["dine_in"] or 0 for t in trend], "#2E86C1", 1.6, "2 2")
    polyline([t["revenue"] or 0 for t in trend], "#C0392B", 2.4)

    # 点 + X 轴标签 + 数值标注（突出本月与去年同期）
    for i, t in enumerate(trend):
        x = sx(i)
        y = sy(t["revenue"] or 0)
        is_last = i == n - 1
        is_yoy = bool(yoy_month and t["month"] == yoy_month)
        stroke = "#B9770E" if is_yoy else "#C0392B"
        fill = "#C0392B" if is_last else ("#FEF5E7" if is_yoy else "#FFFFFF")
        txt_col = "#C0392B" if is_last else ("#B9770E" if is_yoy else "#555")
        x_col = "#C0392B" if is_last else ("#B9770E" if is_yoy else "#666")
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4 if (is_last or is_yoy) else 2.8}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-size="8.5" '
            f'font-weight="{"700" if (is_last or is_yoy) else "500"}" fill="{txt_col}" '
            f'paint-order="stroke" stroke="#FFFFFF" stroke-width="3" stroke-linejoin="round">{_fmt_k(t["revenue"])}</text>'
        )
        lbl = t["month"][2:] + ("(同期)" if is_yoy else "")
        parts.append(
            f'<text x="{x:.1f}" y="{height - 12}" text-anchor="middle" font-size="9" '
            f'font-weight="{"700" if (is_last or is_yoy) else "400"}" fill="{x_col}">{lbl}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)
