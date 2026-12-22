"""经营解读（规则版）：自动生成 3–5 条结论。"""
from __future__ import annotations

from .engine import prev_month


def _pct(x):
    return f"{x:+.1%}"


def insights(engine, key):
    out = []
    cur = engine.pl(key)
    rv = cur["revenue"]
    if not rv:
        return ["本月营业数据缺失，无法生成解读。"]
    p_rev = engine.revenue(prev_month(key))
    y_rev = engine.revenue(prev_month(key, 12))

    s = f"本月营业额 {cur['revenue_total']:,.0f} 元"
    if p_rev and p_rev["total"]:
        s += f"，环比 {_pct(cur['revenue_total'] / p_rev['total'] - 1)}"
    if y_rev and y_rev["total"]:
        s += f"，同比 {_pct(cur['revenue_total'] / y_rev['total'] - 1)}"
    out.append(s + "。")

    chans = rv["channels"]
    top = max(chans.items(), key=lambda x: x[1]["amount"])
    g = rv["groups"]
    out.append(
        f"最大渠道是「{top[0]}」（占 {top[1]['share']:.0%}）；到店 {g.get('到店', 0):,.0f} 元 / 外卖 {g.get('外卖', 0):,.0f} 元，"
        f"外卖占比 {g.get('外卖', 0) / cur['revenue_total']:.0%}。"
    )

    if p_rev:
        moves = []
        for ch, c in chans.items():
            pa = p_rev["channels"].get(ch, {}).get("amount")
            if pa and pa > 500:
                moves.append((ch, c["amount"] / pa - 1, c["amount"] - pa))
        if moves:
            up = max(moves, key=lambda x: x[2])
            dn = min(moves, key=lambda x: x[2])
            parts = []
            if up[2] > 0:
                parts.append(f"「{up[0]}」增长最多（{up[2]:+,.0f} 元，{_pct(up[1])}）")
            if dn[2] < 0:
                parts.append(f"「{dn[0]}」下降最多（{dn[2]:+,.0f} 元，{_pct(dn[1])}）")
            if parts:
                out.append("渠道变化：" + "；".join(parts) + "。")

    # 食材成本率 vs 近 6 月均值
    hist = []
    for i in range(1, 7):
        k = prev_month(key, i)
        if engine.wb.revenue.get(k) and any(str(s["from"]) <= k <= str(s["to"]) for s in engine.cfg.get("rent_schedule", [])):
            r = engine.pl(k)["food_rate"]
            if r:
                hist.append(r)
    if cur["food_rate"] and hist:
        avg = sum(hist) / len(hist)
        diff = cur["food_rate"] - avg
        tone = "偏高，建议检查损耗、赠品和进货价" if diff > 0.02 else ("控制较好" if diff < -0.02 else "基本正常")
        out.append(f"食材成本率 {cur['food_rate']:.1%}，近 {len(hist)} 个月均值 {avg:.1%}，{tone}。")

    if cur["net_margin"] is not None:
        out.append(
            f"净利润 {cur['net']:,.0f} 元，净利率 {cur['net_margin']:.1%}；"
            f"人工占 {cur['labor_rate']:.1%}，房租水电等固定费用占 {cur['fixed'] / cur['revenue_total']:.1%}。"
        )
    return out
