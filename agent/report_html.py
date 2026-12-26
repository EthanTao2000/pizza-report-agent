"""生成离线单文件交互式网页仪表盘（零外部 CDN 依赖，浏览器直接打开）。"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .report_data import build_month_snapshot, build_year_snapshot, list_pl_months


def build_payload(
    engine,
    key: str,
    reconcile_rows=None,
    default_key: str | None = None,
) -> dict:
    """构建跨年全部月份及各年度合计的仪表盘数据包。"""
    cfg = engine.cfg
    avail_months = list_pl_months(engine, max_month=key)
    if key not in avail_months and engine.wb.revenue.get(key):
        avail_months.append(key)
        avail_months.sort()

    snapshots = {m: build_month_snapshot(engine, m) for m in avail_months}
    years = sorted({m.split("-")[0] for m in avail_months})
    year_keys = []
    for yr in years:
        yr_months = [m for m in avail_months if m.startswith(f"{yr}-")]
        yk = f"{yr}-ALL"
        snapshots[yk] = build_year_snapshot(engine, yr, yr_months)
        year_keys.append({"key": yk, "year": yr, "label": f"{yr}年度"})

    init_key = default_key if (default_key and default_key in snapshots) else key
    return {
        "store_name": cfg["store_name"],
        "default_key": init_key,
        "latest_month": avail_months[-1] if avail_months else key,
        "years": year_keys,
        "months": avail_months,
        "snapshots": snapshots,
        "reconcile": reconcile_rows or [],
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def build_html(
    engine,
    key: str,
    out_path: Path,
    reconcile_rows=None,
    default_key: str | None = None,
) -> dict:
    """生成交互式 HTML 仪表盘，自动打包截至目标月的跨年全部月份及各年度合计。"""
    payload = build_payload(engine, key, reconcile_rows, default_key)
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    init_snap = payload["snapshots"][payload["default_key"]]
    page_title = f"{payload['store_name']} {init_snap['period_label']} 经营仪表盘"
    html = _TEMPLATE.replace("__TITLE__", page_title).replace("__DATA_JSON__", data_json)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return init_snap


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__TITLE__</title>
<style>
  :root {
    --brand: #C0392B;
    --brand-soft: #FBEAEA;
    --brand-dark: #96281B;
    --sidebar-w: 232px;
    --bg: #F5F6F8;
    --card: #FFFFFF;
    --text: #1F2937;
    --muted: #6B7280;
    --border: #E5E7EB;
    --green: #1E8449;
    --green-soft: #E9F7EF;
    --amber: #B9770E;
    --amber-soft: #FEF5E7;
    --blue: #2471A3;
    --blue-soft: #EBF5FB;
    --shadow: 0 1px 3px rgba(15, 23, 42, .06), 0 1px 2px rgba(15, 23, 42, .04);
    --radius: 12px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }

  /* ===== 整体应用骨架：左侧导航栏 + 右侧主内容区 ===== */
  .app-shell {
    display: flex;
    min-height: 100vh;
  }
  .sidebar {
    width: var(--sidebar-w);
    flex-shrink: 0;
    background: #FFFFFF;
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    position: sticky;
    top: 0;
    height: 100vh;
    z-index: 40;
  }
  .sidebar-brand {
    padding: 20px 18px 18px;
    border-bottom: 1px solid #F1F3F5;
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .brand-logo {
    width: 42px; height: 42px; flex-shrink: 0;
    background: transparent;
    display: flex; align-items: center; justify-content: center;
  }
  .brand-name { font-size: 17px; font-weight: 800; color: var(--text); letter-spacing: .3px; line-height: 1.2; }
  .brand-tagline { font-size: 11.5px; color: var(--muted); margin-top: 2px; }

  .sidebar-section-label {
    font-size: 11px; font-weight: 700; color: #9CA3AF; letter-spacing: .6px;
    padding: 18px 20px 8px; text-transform: uppercase;
  }
  .side-nav {
    display: flex; flex-direction: column; gap: 4px;
    padding: 0 12px; flex: 1;
  }
  .nav-item {
    display: flex; align-items: center; gap: 11px;
    width: 100%; border: none; background: transparent;
    padding: 10px 13px; border-radius: 10px;
    font-size: 14px; font-weight: 600; color: #4B5563;
    cursor: pointer; transition: all .15s ease; text-align: left;
  }
  .nav-item svg {
    width: 18px; height: 18px; flex-shrink: 0;
    stroke: currentColor; fill: none; stroke-width: 1.9;
    stroke-linecap: round; stroke-linejoin: round;
    opacity: .78;
  }
  .nav-item:hover {
    background: #F3F4F6; color: var(--text);
  }
  .nav-item.active {
    background: var(--brand-soft); color: var(--brand);
    box-shadow: inset 3px 0 0 var(--brand);
  }
  .nav-item.active svg { opacity: 1; }

  .sidebar-footer {
    padding: 14px 18px;
    border-top: 1px solid #F1F3F5;
    font-size: 11.5px; color: var(--muted);
    background: #FAFAFB;
  }
  .sidebar-footer .sf-row { display: flex; align-items: center; gap: 6px; margin-bottom: 3px; }
  .sidebar-footer .sf-dot { width: 7px; height: 7px; border-radius: 50%; background: #27AE60; display: inline-block; }

  /* ===== 右侧主区域 ===== */
  .main-area {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  /* ===== 顶部吸顶区：标题日期栏 + KPI 核心指标条始终锁定在最上方 ===== */
  .sticky-top {
    position: sticky; top: 0; z-index: 30;
    background: rgba(245, 246, 248, .96);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    box-shadow: 0 4px 14px rgba(15, 23, 42, .05);
  }
  .topbar {
    background: rgba(255, 255, 255, .92);
    border-bottom: 1px solid #ECEEF2;
  }
  .topbar-inner {
    max-width: 1220px; margin: 0 auto; padding: 11px 26px;
    display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  }
  .kpi-sticky-inner {
    max-width: 1220px; margin: 0 auto; padding: 10px 26px 12px;
  }
  .page-title-wrap { display: flex; flex-direction: column; gap: 2px; }
  .page-title-row { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
  .page-title { font-size: 18px; font-weight: 800; color: var(--text); }
  .period-pill {
    font-size: 11.5px; font-weight: 700; padding: 2px 9px; border-radius: 99px;
    background: var(--brand-soft); color: var(--brand);
  }
  .page-sub { font-size: 12px; color: var(--muted); }

  .controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

  /* 日期一键切换组：< [2026年10月 ▾] > */
  .date-switcher {
    display: inline-flex; align-items: center;
    background: #FFFFFF; border: 1px solid var(--border); border-radius: 9px;
    overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.03);
  }
  .step-btn {
    border: none; background: transparent; color: #374151;
    width: 32px; height: 34px; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
    transition: background .15s, color .15s;
  }
  .step-btn:hover:not(:disabled) { background: var(--brand-soft); color: var(--brand); }
  .step-btn:disabled { opacity: .32; cursor: not-allowed; }
  .step-btn svg { width: 15px; height: 15px; stroke: currentColor; fill: none; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }

  select.month-select {
    appearance: none; border: none;
    border-left: 1px solid #ECEEF2; border-right: 1px solid #ECEEF2;
    background: #fff;
    padding: 0 28px 0 13px; height: 34px;
    font-size: 13.5px; font-weight: 700; color: var(--text);
    cursor: pointer; outline: none;
    background-image: linear-gradient(45deg, transparent 50%, #6B7280 50%), linear-gradient(135deg, #6B7280 50%, transparent 50%);
    background-position: calc(100% - 13px) 14px, calc(100% - 8px) 14px;
    background-size: 5px 5px, 5px 5px; background-repeat: no-repeat;
  }
  select.month-select:hover { background-color: #FAFAFB; }

  .btn-year {
    display: inline-flex; align-items: center; gap: 5px;
    border: 1px solid var(--border); background: #fff; color: #374151;
    padding: 0 12px; height: 36px; border-radius: 9px;
    font-size: 13px; font-weight: 700; cursor: pointer; transition: .15s;
    white-space: nowrap;
  }
  .btn-year:hover { border-color: var(--brand); color: var(--brand); background: #FFFDFD; }
  .btn-year.active { background: var(--brand-soft); border-color: #F5B7B1; color: var(--brand); }
  .btn-year svg { width: 14px; height: 14px; stroke: currentColor; fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }

  .btn-print {
    display: inline-flex; align-items: center; gap: 6px;
    border: 1px solid var(--border); background: #fff; color: var(--text);
    padding: 0 13px; height: 36px; border-radius: 9px;
    font-size: 13px; font-weight: 600; cursor: pointer; transition: .15s;
  }
  .btn-print svg { width: 15px; height: 15px; stroke: currentColor; fill: none; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
  .btn-print:hover { border-color: var(--brand); color: var(--brand); background: #FFFDFD; }

  .container { max-width: 1220px; width: 100%; margin: 0 auto; padding: 16px 26px 48px; }
  .panel { display: none; }
  .panel.active { display: block; }

  .kpi-grid {
    display: grid; grid-template-columns: repeat(6, 1fr); gap: 11px; margin-bottom: 0;
  }
  @media (max-width: 1200px) { .kpi-grid { grid-template-columns: repeat(3, 1fr); } }
  @media (max-width: 640px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); } }
  .kpi-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 13px; box-shadow: var(--shadow); position: relative; overflow: hidden;
  }
  .kpi-card.warn { border-color: #F5B7B1; background: linear-gradient(180deg, #FFFDFD, #FEF5F5); }
  .kpi-card.warn .kpi-value { color: #C0392B; }
  .kpi-card::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 3px; background: transparent;
  }
  .kpi-card.primary::before { background: var(--brand); }
  .kpi-card.warn::before { background: #E74C3C; }
  .kpi-label { font-size: 11.5px; color: var(--muted); font-weight: 600; margin-bottom: 3px; }
  .kpi-value { font-size: 20px; font-weight: 800; letter-spacing: -.3px; color: var(--text); line-height: 1.25; }
  .kpi-sub { font-size: 11px; color: var(--muted); margin-top: 4px; display: flex; flex-wrap: wrap; gap: 4px 7px; align-items: center; }
  .kpi-pair { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }

  .family-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px;
  }
  @media (max-width: 980px) { .family-grid { grid-template-columns: repeat(2, 1fr); } }
  @media (max-width: 560px) { .family-grid { grid-template-columns: 1fr; } }
  .fam-box {
    border: 1px solid var(--border); border-radius: 10px; padding: 13px 14px; background: #FAFAFB;
  }
  .fam-box.highlight { background: #FFFDFD; border-color: #F5B7B1; }
  .fam-box.pos { background: #F4FBF7; border-color: #BCE3CB; }
  .fam-box.neg { background: #FEF6F6; border-color: #F5B7B1; }
  .fam-lbl { font-size: 12px; color: var(--muted); font-weight: 600; margin-bottom: 4px; }
  .fam-val { font-size: 20px; font-weight: 800; color: var(--text); font-variant-numeric: tabular-nums; }
  .fam-val.up { color: var(--green); }
  .fam-val.down { color: var(--brand); }
  .fam-desc { font-size: 11.5px; color: #6B7280; margin-top: 5px; line-height: 1.4; }

  .row-click { cursor: pointer; }
  .row-click:hover td { background: #FDF2F2 !important; }
  .txt-warn { color: #B9770E; font-weight: 700; }
  .txt-danger { color: #C0392B; font-weight: 700; }

  .badge {
    display: inline-flex; align-items: center; padding: 1px 7px; border-radius: 99px;
    font-size: 11px; font-weight: 700; white-space: nowrap;
  }
  .badge-up { background: var(--green-soft); color: var(--green); }
  .badge-down { background: var(--brand-soft); color: var(--brand); }
  .badge-flat { background: #F3F4F6; color: var(--muted); }
  .badge-warn { background: var(--amber-soft); color: var(--amber); }
  .badge-blue { background: var(--blue-soft); color: var(--blue); }

  .grid-2 { display: grid; grid-template-columns: 1.35fr 1fr; gap: 16px; margin-bottom: 18px; }
  @media (max-width: 980px) { .grid-2 { grid-template-columns: 1fr; } }

  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 18px 20px; box-shadow: var(--shadow); margin-bottom: 16px;
  }
  .grid-2 .card { margin-bottom: 0; }
  .card-head {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    margin-bottom: 14px; flex-wrap: wrap;
  }
  .card-title { font-size: 15px; font-weight: 700; color: var(--text); display: flex; align-items: center; gap: 8px; }
  .card-title .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--brand); }
  .card-sub { font-size: 12px; color: var(--muted); }

  .insight-list { list-style: none; display: flex; flex-direction: column; gap: 9px; }
  .insight-list li {
    padding: 9px 12px; background: #F9FAFB; border-left: 3px solid var(--brand);
    border-radius: 0 8px 8px 0; font-size: 13.5px; color: #374151;
  }
  .alert-list { display: flex; flex-direction: column; gap: 8px; }
  .alert-item {
    display: flex; align-items: flex-start; gap: 9px; padding: 10px 12px;
    border-radius: 8px; font-size: 13px;
  }
  .alert-item.lv-warn { background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; }
  .alert-item.lv-tip { background: #FEF9E7; color: #854D0E; border: 1px solid #FDE68A; }
  .alert-item.lv-ok { background: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0; }

  .seg-btns { display: inline-flex; background: #F3F4F6; border-radius: 8px; padding: 2px; gap: 2px; }
  .seg-btn {
    border: none; background: transparent; padding: 5px 11px; border-radius: 6px;
    font-size: 12px; font-weight: 600; color: var(--muted); cursor: pointer;
  }
  .seg-btn.active { background: #fff; color: var(--brand); box-shadow: 0 1px 2px rgba(0,0,0,.08); }

  .chart-wrap { position: relative; width: 100%; }
  .tooltip {
    position: absolute; pointer-events: none; display: none; z-index: 20;
    background: rgba(17, 24, 39, .95); color: #fff; padding: 10px 12px;
    border-radius: 8px; font-size: 12px; min-width: 190px;
    box-shadow: 0 8px 20px rgba(0,0,0,.22);
  }
  .tooltip .tt-title { font-weight: 700; margin-bottom: 5px; color: #FDE68A; border-bottom: 1px solid rgba(255,255,255,.15); padding-bottom: 4px; }
  .tooltip .tt-row { display: flex; justify-content: space-between; gap: 14px; margin: 2px 0; }
  .tooltip .tt-hint { margin-top: 5px; font-size: 10.5px; color: #9CA3AF; text-align: center; }

  .stack-bar {
    display: flex; height: 26px; border-radius: 8px; overflow: hidden;
    background: #F3F4F6; margin: 8px 0 12px;
  }
  .stack-seg {
    display: flex; align-items: center; justify-content: center;
    color: #fff; font-size: 11px; font-weight: 700; white-space: nowrap; overflow: hidden;
  }
  .stack-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: #4B5563; }
  .stack-legend span { display: inline-flex; align-items: center; gap: 6px; }
  .stack-legend i { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }

  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th {
    text-align: left; padding: 9px 10px; background: #F9FAFB; color: #4B5563;
    font-weight: 700; border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  td { padding: 9px 10px; border-bottom: 1px solid #F1F3F5; vertical-align: middle; }
  tr:hover td { background: #FAFAFB; }
  .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .row-strong td { font-weight: 700; background: #FDF2F2; color: #111827; }
  .row-sub td:first-child { padding-left: 24px; color: #374151; }
  .row-blue td { background: #F4F9FD; }
  .row-warn td { background: #FFFBEB; }

  .filter-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
  .pill {
    border: 1px solid var(--border); background: #fff; color: #4B5563;
    padding: 5px 12px; border-radius: 99px; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .pill.active { background: var(--brand); color: #fff; border-color: var(--brand); }
  .search-input {
    margin-left: auto; border: 1px solid var(--border); border-radius: 8px;
    padding: 6px 12px; font-size: 13px; min-width: 210px; outline: none;
  }
  .search-input:focus { border-color: var(--brand); }

  .channel-layout { display: grid; grid-template-columns: 210px 1fr; gap: 18px; align-items: center; }
  @media (max-width: 700px) { .channel-layout { grid-template-columns: 1fr; } }

  /* 平台月度趋势视图样式 */
  .pt-head-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap;
  }
  .pt-head-left { flex: 1 1 280px; min-width: 0; }
  .pt-head-mid { display: flex; align-items: center; justify-content: center; flex: 0 0 auto; }
  .pt-head-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .pt-cards {
    display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 16px;
  }
  @media (max-width: 1180px) { .pt-cards { grid-template-columns: repeat(3, 1fr); } }
  @media (max-width: 640px) { .pt-cards { grid-template-columns: repeat(2, 1fr); } }
  .pt-card {
    text-align: left; background: var(--card); border: 1px solid var(--border);
    border-radius: 11px; padding: 11px 12px; cursor: pointer; transition: all .15s;
    box-shadow: var(--shadow);
  }
  .pt-card:hover { border-color: #CBD5E1; transform: translateY(-1px); }
  .pt-card.solo { border-color: var(--brand); box-shadow: 0 0 0 2px rgba(192, 57, 43, .16); }
  .pt-card.dim { opacity: .42; }
  .pt-card-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; }
  .pt-card-name { display: inline-flex; align-items: center; gap: 6px; font-weight: 700; color: var(--text); }
  .pt-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
  .pt-card-val { font-size: 17px; font-weight: 800; color: var(--text); margin-top: 5px; font-variant-numeric: tabular-nums; }
  .pt-card-sub { font-size: 11px; color: var(--muted); margin-top: 3px; font-variant-numeric: tabular-nums; }
  .pt-legend { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .pt-leg-btn {
    display: inline-flex; align-items: center; gap: 6px;
    border: 1px solid var(--border); background: #FAFAFB; color: var(--text);
    padding: 4px 10px; border-radius: 99px; font-size: 12px; font-weight: 600; cursor: pointer; transition: .15s;
  }
  .pt-leg-btn.off { opacity: .38; background: transparent; border-color: transparent; }
  .pt-up { color: var(--green); font-weight: 700; }
  .pt-down { color: var(--brand); font-weight: 700; }
  .pt-new { color: var(--blue); font-weight: 700; }
  .pt-flat { color: var(--muted); }

  .footer { text-align: center; color: var(--muted); font-size: 12px; margin-top: 24px; }

  /* 移动端自适应：侧边栏折叠为顶部导航；小屏取消 KPI 吸顶以免遮挡内容 */
  @media (max-width: 900px) {
    .app-shell { flex-direction: column; }
    .sidebar {
      width: 100%; height: auto; position: static;
      border-right: none; border-bottom: 1px solid var(--border);
    }
    .sidebar-section-label, .sidebar-footer { display: none; }
    .side-nav { flex-direction: row; overflow-x: auto; padding: 8px 12px 10px; }
    .nav-item { width: auto; white-space: nowrap; padding: 8px 12px; }
    .nav-item.active { box-shadow: none; }
    .topbar-inner, .kpi-sticky-inner, .container { padding-left: 16px; padding-right: 16px; }
  }
  @media (max-width: 768px) {
    .sticky-top { position: static; box-shadow: none; }
  }

  @media print {
    .sidebar, .topbar .controls, .filter-bar, .seg-btns { display: none !important; }
    .sticky-top { position: static !important; box-shadow: none !important; border-bottom: none !important; background: #fff !important; }
    .panel { display: block !important; }
    body { background: #fff; }
    .card, .kpi-card { box-shadow: none; break-inside: avoid; }
  }
</style>
</head>
<body>

<div class="app-shell">
  <!-- ===== 左侧导航栏 ===== -->
  <aside class="sidebar">
    <div class="sidebar-brand">
      <div class="brand-logo" aria-label="至尊比萨 Logo">
        <!-- 透明底 · 饼图切角比萨徽标 -->
        <svg viewBox="0 0 44 44" width="40" height="40" xmlns="http://www.w3.org/2000/svg">
          <!-- 主体 3/4 饼：暖金芝士 + 焦香饼边 -->
          <path d="M20 24 L20 8 A16 16 0 1 0 36 24 Z" fill="#FDE68A"/>
          <path d="M20 8 A16 16 0 1 0 36 24" fill="none" stroke="#D97706" stroke-width="3.2" stroke-linecap="round"/>
          <!-- 主饼腊肠点缀 -->
          <circle cx="13.5" cy="21" r="2.2" fill="#C0392B"/>
          <circle cx="20" cy="31" r="2.2" fill="#C0392B"/>
          <circle cx="12.5" cy="29.5" r="1.7" fill="#E67E22"/>
          <circle cx="27.5" cy="29" r="1.8" fill="#C0392B"/>
          <!-- 右上角 1/4 切出饼块（品牌红 + 金边） -->
          <path d="M24 20 L24 5.5 A14.5 14.5 0 0 1 38.5 20 Z" fill="#C0392B"/>
          <path d="M24 5.5 A14.5 14.5 0 0 1 38.5 20" fill="none" stroke="#F59E0B" stroke-width="3" stroke-linecap="round"/>
          <circle cx="29.5" cy="14.5" r="2.0" fill="#FFFBEB"/>
        </svg>
      </div>
      <div>
        <div class="brand-name" id="sidebar-store">至尊比萨</div>
        <div class="brand-tagline">门店经营分析系统</div>
      </div>
    </div>

    <div class="sidebar-section-label">分析视图</div>
    <nav class="side-nav" id="nav-tabs" aria-label="主导航">
      <button class="nav-item active" data-tab="overview">
        <svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>
        <span>经营总览</span>
      </button>
      <button class="nav-item" data-tab="pl">
        <svg viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/><circle cx="20" cy="7" r="1.5"/></svg>
        <span>利润与成本</span>
      </button>
      <button class="nav-item" data-tab="expenses">
        <svg viewBox="0 0 24 24"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/><line x1="9" y1="12" x2="15" y2="12"/><line x1="9" y1="16" x2="13" y2="16"/></svg>
        <span>支出明细</span>
      </button>
      <button class="nav-item" data-tab="platforms">
        <svg viewBox="0 0 24 24"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>
        <span>平台趋势</span>
      </button>
      <button class="nav-item" data-tab="reconcile" id="tab-reconcile" style="display:none">
        <svg viewBox="0 0 24 24"><path d="M12 3l7 4v5c0 4.5-3 8-7 9-4-1-7-4.5-7-9V7l7-4z"/><path d="M9 12l2 2 4-4"/></svg>
        <span>手工表核对</span>
      </button>
    </nav>

    <div class="sidebar-footer">
      <div class="sf-row"><span class="sf-dot"></span><span id="sf-latest">离线交互版</span></div>
      <div id="sf-time"></div>
    </div>
  </aside>

  <!-- ===== 右侧主内容区 ===== -->
  <div class="main-area">
    <div class="sticky-top">
      <header class="topbar">
        <div class="topbar-inner">
          <div class="page-title-wrap">
            <div class="page-title-row">
              <h1 class="page-title" id="hdr-title">经营总览</h1>
              <span class="period-pill" id="hdr-pill"></span>
            </div>
            <div class="page-sub" id="hdr-sub">数据来源：营业额表（平台抄录）+ 出账流水 + 库存盘点</div>
          </div>

          <div class="controls">
            <div class="date-switcher">
              <button class="step-btn" id="btn-prev-month" title="上一个月" aria-label="上一个月">
                <svg viewBox="0 0 24 24"><polyline points="15 18 9 12 15 6"/></svg>
              </button>
              <select class="month-select" id="month-select" aria-label="切换日期区间"></select>
              <button class="step-btn" id="btn-next-month" title="下一个月" aria-label="下一个月">
                <svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg>
              </button>
            </div>

            <button class="btn-year" id="btn-year-toggle" title="一键切换年度合计与月度视图">
              <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
              <span id="btn-year-txt">看全年</span>
            </button>

            <button class="btn-print" onclick="window.print()">
              <svg viewBox="0 0 24 24"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
              <span>打印 / 存PDF</span>
            </button>
          </div>
        </div>
      </header>

      <!-- KPI 核心指标栏（随顶部锁定，滚动始终可见） -->
      <div class="kpi-sticky-inner">
        <section class="kpi-grid" id="kpi-grid"></section>
      </div>
    </div>

    <main class="container">
      <!-- 1. 经营总览 -->
      <section class="panel active" id="panel-overview">
        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>渠道分析（到店 vs 外卖）</div>
            <span class="card-sub" id="channel-sub"></span>
          </div>
          <div class="channel-layout">
            <div id="donut-svg"></div>
            <div id="channel-bars"></div>
          </div>
          <div style="margin-top:16px; overflow-x:auto;">
            <table>
              <thead>
                <tr>
                  <th>渠道</th><th>类型</th><th class="num" id="th-ch-cur">本月营业额</th><th class="num">占比</th>
                  <th class="num">订单量</th><th class="num">客单价</th><th class="num" id="th-ch-prev">上月营业额</th><th class="num" id="th-ch-chg">环比</th>
                </tr>
              </thead>
              <tbody id="channel-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <div class="card-title"><span class="dot"></span><span id="trend-title">近 13 个月经营趋势（含去年同期）</span></div>
              <div class="card-sub" id="trend-sub">鼠标悬停查看各月详细指标，点击 2026 年份柱点可直达该月</div>
            </div>
            <div class="seg-btns" id="trend-mode">
              <button class="seg-btn active" data-mode="rev">营业额与净利润</button>
              <button class="seg-btn" data-mode="rate">毛利率与成本率</button>
            </div>
          </div>
          <div class="chart-wrap" id="trend-chart-wrap">
            <div id="trend-svg"></div>
            <div class="tooltip" id="trend-tooltip"></div>
          </div>
        </div>

        <div class="card" id="year-monthly-card" style="display:none">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span><span id="ym-title">年度逐月经营总表</span></div>
            <span class="card-sub">点击任意月份行可直接进入该月详情（超预警线指标标色提示）</span>
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr>
                  <th>月份</th><th class="num">营业额</th><th class="num">外卖</th><th class="num">到店</th>
                  <th class="num">订单数</th><th class="num">食材率</th><th class="num">毛利率</th>
                  <th class="num">人工率</th><th class="num">净利润</th><th class="num">净利率</th>
                </tr>
              </thead>
              <tbody id="ym-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-head">
              <div class="card-title"><span class="dot"></span>经营解读</div>
              <span class="card-sub">自动生成</span>
            </div>
            <ul class="insight-list" id="insight-list"></ul>
          </div>
          <div class="card">
            <div class="card-head">
              <div class="card-title"><span class="dot"></span>提醒与异常预警</div>
              <span class="card-sub" id="alert-rules"></span>
            </div>
            <div class="alert-list" id="alert-list"></div>
          </div>
        </div>
      </section>

      <!-- 2. 利润与成本 -->
      <section class="panel" id="panel-pl">
        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>营收成本结构拆解</div>
            <span class="card-sub">每 100 元营业额的去向</span>
          </div>
          <div class="stack-bar" id="cost-stack"></div>
          <div class="stack-legend" id="cost-legend"></div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span><span id="pl-title">月度利润表</span></div>
            <span class="card-sub">食材已含期初期末库存差 · 房租按季度摊销 · 工资按实付含月初跨月归属 + 老板娘固定 5,000</span>
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr><th>项目</th><th class="num">金额（元）</th><th class="num">占营业额</th><th>口径说明</th></tr>
              </thead>
              <tbody id="pl-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="card" id="family-card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>家庭总回报 vs 实际支取对照</div>
            <span class="card-sub">门店创造总收益（净利润 + 老板娘固定工资）与实际拿走资金的清晰对照</span>
          </div>
          <div class="family-grid" id="family-grid"></div>
        </div>

        <div class="card" id="non-op-card" style="display:none">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>非经营支出（不计入利润，仅列示）</div>
            <span class="card-sub" id="non-op-sum"></span>
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr><th>日期</th><th>归类</th><th class="num">金额（元）</th><th>备注</th></tr>
              </thead>
              <tbody id="non-op-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- 3. 支出明细 -->
      <section class="panel" id="panel-expenses">
        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>出账流水归类明细</div>
            <span class="card-sub" id="exp-summary"></span>
          </div>
          <div class="filter-bar">
            <div id="exp-pills" style="display:flex;flex-wrap:wrap;gap:6px;"></div>
            <input type="search" class="search-input" id="exp-search" placeholder="搜索日期、科目、备注..." />
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr><th>日期</th><th>出账列</th><th class="num">金额（元）</th><th>归入科目</th><th>备注</th></tr>
              </thead>
              <tbody id="exp-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- 4. 平台月度营业额趋势（2025 / 2026+ 跨年筛选与涨跌幅分析） -->
      <section class="panel" id="panel-platforms">
        <div class="card">
          <div class="pt-head-bar">
            <div class="pt-head-left">
              <div class="card-title"><span class="dot"></span><span id="pt-title">各平台月度营业额趋势与涨跌幅</span></div>
              <div class="card-sub" id="pt-sub">点击下方平台卡片可单独聚焦查看各月涨跌幅 %，悬停任意月份查看全平台精确对比</div>
            </div>
            <!-- 中间空白位置：年度筛选 + 一键上下切换按钮 -->
            <div class="pt-head-mid">
              <div class="date-switcher" title="切换统计年份">
                <button class="step-btn" id="pt-prev-year" title="上一年" aria-label="上一年">
                  <svg viewBox="0 0 24 24"><polyline points="15 18 9 12 15 6"/></svg>
                </button>
                <select class="month-select" id="pt-year-select" aria-label="选择年份"></select>
                <button class="step-btn" id="pt-next-year" title="下一年" aria-label="下一年">
                  <svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg>
                </button>
              </div>
            </div>
            <div class="pt-head-right">
              <button class="pill active" id="pt-btn-all">全部平台</button>
              <button class="pill" id="pt-btn-pct">图上标注涨跌幅 %：开</button>
            </div>
          </div>
        </div>

        <div class="pt-cards" id="pt-cards"></div>

        <div class="card">
          <div class="card-head">
            <div class="pt-legend" id="pt-legend"></div>
            <span class="card-sub" id="pt-focus-hint"></span>
          </div>
          <div class="chart-wrap" id="pt-chart-wrap" style="overflow-x:auto;">
            <div id="pt-svg" style="min-width:680px;"></div>
            <div class="tooltip" id="pt-tooltip"></div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span><span id="pt-tbl-title">各平台月度营业额与环比涨跌幅（%）明细表</span></div>
            <span class="card-sub">上方为当月营业额，下方为较上月环比涨跌幅（绿涨 / 红跌；1 月自动衔接上年 12 月）</span>
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead><tr id="pt-tbl-head"></tr></thead>
              <tbody id="pt-tbl-body"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- 5. 手工表核对 -->
      <section class="panel" id="panel-reconcile">
        <div class="card">
          <div class="card-head">
            <div class="card-title"><span class="dot"></span>Agent 计算 vs 手工利润表核对</div>
            <div class="seg-btns" id="rec-filter">
              <button class="seg-btn active" data-rf="key">工资与净利润</button>
              <button class="seg-btn" data-rf="diff">仅看有差异</button>
              <button class="seg-btn" data-rf="all">全部明细</button>
            </div>
          </div>
          <div style="overflow-x:auto;">
            <table>
              <thead>
                <tr><th>月份</th><th>科目</th><th class="num">Agent</th><th class="num">手工表</th><th class="num">差异（Agent − 手工）</th></tr>
              </thead>
              <tbody id="rec-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <div class="footer" id="footer-txt"></div>
    </main>
  </div>
</div>

<script>
const DATA = __DATA_JSON__;
let currentKey = DATA.default_key;
let lastMonthByYear = {};
let currentTab = "overview";
let trendMode = "rev";
let expCat = "全部";
let expQuery = "";
let recFilter = "key";
let ptYear = "";
let ptVisible = new Set(["美团外卖", "淘宝闪购", "京东", "堂食", "美团团购", "抖音团购"]);
let ptShowPct = true;

const TAB_NAMES = {
  overview: "经营总览",
  pl: "利润与成本",
  expenses: "支出明细",
  platforms: "平台趋势",
  reconcile: "手工表核对"
};

const fmtMoney = (v) => v == null ? "—" : Math.round(v).toLocaleString("zh-CN");
const fmtMoney2 = (v) => v == null ? "—" : v.toLocaleString("zh-CN", { minimumFractionDigits: 0, maximumFractionDigits: 1 });
const fmtPct = (v) => v == null ? "—" : (v * 100).toFixed(1) + "%";
const fmtChg = (v, invert = false) => {
  if (v == null) return '<span class="badge badge-flat">—</span>';
  const good = invert ? v <= 0 : v >= 0;
  const cls = Math.abs(v) < 0.0005 ? "badge-flat" : (good ? "badge-up" : "badge-down");
  const sign = v > 0 ? "+" : "";
  return `<span class="badge ${cls}">${sign}${(v * 100).toFixed(1)}%</span>`;
};
const fmtPP = (v, invert = false) => {
  if (v == null) return '<span class="badge badge-flat">—</span>';
  const good = invert ? v <= 0 : v >= 0;
  const cls = Math.abs(v) < 0.0005 ? "badge-flat" : (good ? "badge-up" : "badge-down");
  const sign = v > 0 ? "+" : "";
  return `<span class="badge ${cls}">${sign}${(v * 100).toFixed(1)} pct</span>`;
};
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));

function init() {
  document.getElementById("sidebar-store").textContent = DATA.store_name;
  document.getElementById("sf-latest").textContent = `最新数据：${DATA.latest_month}`;
  document.getElementById("sf-time").textContent = `生成于 ${DATA.generated_at}`;

  // 记录每个年份最近一次查看的月份（默认取该年最新月）
  DATA.years.forEach(y => {
    const ms = DATA.months.filter(m => m.startsWith(y.year + "-"));
    if (ms.length) lastMonthByYear[y.year] = ms[ms.length - 1];
  });
  if (!currentKey.endsWith("-ALL")) {
    lastMonthByYear[currentKey.slice(0, 4)] = currentKey;
  }

  const sel = document.getElementById("month-select");
  const yearOpts = [...DATA.years].reverse().map(y =>
    `<option value="${y.key}">${y.label}（合计）</option>`
  ).join("");
  const monthGroups = [...DATA.years].reverse().map(y => {
    const opts = DATA.months.filter(m => m.startsWith(y.year + "-")).reverse().map(m => {
      const [yy, mo] = m.split("-");
      return `<option value="${m}">${yy}年${parseInt(mo, 10)}月</option>`;
    }).join("");
    return `<optgroup label="${y.year}年按月查看">${opts}</optgroup>`;
  }).join("");
  sel.innerHTML = `<optgroup label="年度汇总">${yearOpts}</optgroup>${monthGroups}`;
  sel.value = currentKey;
  sel.addEventListener("change", (e) => { setPeriod(e.target.value); });

  document.getElementById("btn-prev-month").addEventListener("click", () => stepMonth(-1));
  document.getElementById("btn-next-month").addEventListener("click", () => stepMonth(1));
  document.getElementById("btn-year-toggle").addEventListener("click", toggleYearMonth);

  document.querySelectorAll("#nav-tabs .nav-item").forEach(btn => {
    btn.addEventListener("click", () => {
      currentTab = btn.dataset.tab;
      document.querySelectorAll("#nav-tabs .nav-item").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("panel-" + currentTab).classList.add("active");
      updateHeader(DATA.snapshots[currentKey]);
    });
  });

  document.querySelectorAll("#trend-mode .seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#trend-mode .seg-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      trendMode = btn.dataset.mode;
      renderTrend(DATA.snapshots[currentKey]);
    });
  });

  document.getElementById("exp-search").addEventListener("input", (e) => {
    expQuery = e.target.value.trim().toLowerCase();
    renderExpenses(DATA.snapshots[currentKey]);
  });

  // 初始化「平台趋势」年度筛选器与一键上下按钮
  const ptSel = document.getElementById("pt-year-select");
  ptSel.innerHTML = [...DATA.years].reverse().map(y =>
    `<option value="${y.year}">${y.year}年</option>`
  ).join("");
  ptYear = currentKey.slice(0, 4);
  if (!DATA.years.some(y => y.year === ptYear) && DATA.years.length) {
    ptYear = DATA.years[DATA.years.length - 1].year;
  }
  ptSel.value = ptYear;
  ptSel.addEventListener("change", (e) => { ptYear = e.target.value; renderPlatformTrend(); });
  document.getElementById("pt-prev-year").addEventListener("click", () => stepPtYear(-1));
  document.getElementById("pt-next-year").addEventListener("click", () => stepPtYear(1));
  document.getElementById("pt-btn-all").addEventListener("click", () => {
    ptVisible = new Set(CHANNEL_ORDER);
    renderPlatformTrend();
  });
  document.getElementById("pt-btn-pct").addEventListener("click", () => {
    ptShowPct = !ptShowPct;
    document.getElementById("pt-btn-pct").textContent = `图上标注涨跌幅 %：${ptShowPct ? "开" : "关"}`;
    renderPlatformTrend();
  });

  if (DATA.reconcile && DATA.reconcile.length) {
    document.getElementById("tab-reconcile").style.display = "flex";
    document.querySelectorAll("#rec-filter .seg-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#rec-filter .seg-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        recFilter = btn.dataset.rf;
        renderReconcile();
      });
    });
    renderReconcile();
  }

  document.getElementById("footer-txt").textContent =
    `${DATA.store_name} · 报表 Agent 自动生成于 ${DATA.generated_at} · 单文件离线交互仪表盘`;
  render();
}

function setPeriod(key) {
  if (!DATA.snapshots[key]) return;
  currentKey = key;
  if (!key.endsWith("-ALL")) {
    lastMonthByYear[key.slice(0, 4)] = key;
  }
  document.getElementById("month-select").value = key;
  expCat = "全部";
  render();
}

function toggleYearMonth() {
  const s = DATA.snapshots[currentKey];
  if (s.period_type === "year") {
    const target = lastMonthByYear[s.year] || DATA.latest_month;
    setPeriod(target);
  } else {
    const yrKey = currentKey.slice(0, 4) + "-ALL";
    if (DATA.snapshots[yrKey]) setPeriod(yrKey);
  }
}

function stepMonth(delta) {
  const idx = DATA.months.indexOf(currentKey);
  if (idx === -1) {
    const yr = currentKey.slice(0, 4);
    const target = lastMonthByYear[yr] || DATA.latest_month;
    if (delta < 0 && target) setPeriod(target);
    return;
  }
  const nextIdx = idx + delta;
  if (nextIdx >= 0 && nextIdx < DATA.months.length) {
    setPeriod(DATA.months[nextIdx]);
  }
}

function updateHeader(s) {
  const isYear = s.period_type === "year";
  const tabName = TAB_NAMES[currentTab] || "经营总览";
  document.getElementById("hdr-title").textContent = `${s.period_label} · ${tabName}`;
  const pill = document.getElementById("hdr-pill");
  pill.textContent = isYear ? s.period_range : `${s.store_name} 月报`;
  document.title = `${s.store_name} ${s.period_label} 经营仪表盘`;

  const idx = DATA.months.indexOf(currentKey);
  const prevBtn = document.getElementById("btn-prev-month");
  const nextBtn = document.getElementById("btn-next-month");
  const yrBtn = document.getElementById("btn-year-toggle");
  const yrTxt = document.getElementById("btn-year-txt");

  if (isYear) {
    const backM = lastMonthByYear[s.year] || DATA.latest_month;
    const [by, bm] = backM.split("-");
    prevBtn.disabled = !backM;
    prevBtn.title = `切换到 ${by}年${parseInt(bm, 10)}月`;
    nextBtn.disabled = true;
    nextBtn.title = "当前为年度合计";
    yrBtn.classList.add("active");
    yrTxt.textContent = `回 ${parseInt(bm, 10)}月`;
    yrBtn.title = `返回 ${by}年${parseInt(bm, 10)}月 视图`;
  } else {
    const yr = currentKey.slice(0, 4);
    prevBtn.disabled = idx <= 0;
    prevBtn.title = idx > 0 ? `上一个月（${DATA.months[idx - 1]}）` : "已是最早月份";
    nextBtn.disabled = idx >= DATA.months.length - 1;
    nextBtn.title = idx < DATA.months.length - 1 ? `下一个月（${DATA.months[idx + 1]}）` : "已是最新月份";
    yrBtn.classList.remove("active");
    yrTxt.textContent = `看 ${yr} 全年`;
    yrBtn.title = `一键查看 ${yr}年度 汇总数据`;
  }
}

function render() {
  const s = DATA.snapshots[currentKey];
  updateHeader(s);
  renderKPIs(s);
  renderChannels(s);
  renderTrend(s);
  renderYearMonthlyTable(s);
  renderInsightsAndAlerts(s);
  renderPL(s);
  renderExpenses(s);
  const curYr = currentKey.slice(0, 4);
  if (DATA.years.some(y => y.year === curYr)) ptYear = curYr;
  renderPlatformTrend();
}

function renderKPIs(s) {
  const k = s.kpis;
  const isYear = s.period_type === "year";
  const cards = [
    {
      cls: "primary",
      label: isYear ? `${s.period_label}营业额` : "本月营业额",
      value: `¥${fmtMoney(k.revenue.value)}`,
      sub: isYear
        ? `<span class="kpi-pair">月均 <b>¥${fmtMoney(k.revenue.monthly_avg)}</b></span><span class="kpi-pair">同比 ${fmtChg(k.revenue.yoy)}</span>`
        : `<span class="kpi-pair">环比 ${fmtChg(k.revenue.mom)}</span><span class="kpi-pair">同比 ${fmtChg(k.revenue.yoy)}</span>`
    },
    {
      cls: k.net.alert ? "warn" : "primary",
      label: isYear ? `${s.period_label}净利润` : "净利润（含其他收入）",
      value: `¥${fmtMoney(k.net.value)}`,
      sub: isYear
        ? `<span class="kpi-pair">净利率 <b>${fmtPct(k.net.net_margin)}</b></span><span class="kpi-pair">月均 ¥${fmtMoney(k.net.monthly_avg)}</span>`
        : `<span class="kpi-pair">净利率 <b>${fmtPct(k.net.net_margin)}</b></span><span class="kpi-pair">${fmtPP(k.net.margin_mom_pp)}</span>`
    },
    {
      cls: "",
      label: isYear ? "年度综合毛利率" : "毛利率",
      value: fmtPct(k.gross_margin.value),
      sub: isYear
        ? `<span class="kpi-pair">累计毛利 ¥${fmtMoney(k.gross_margin.gross)}</span>`
        : `<span class="kpi-pair">毛利 ¥${fmtMoney(k.gross_margin.gross)}</span><span class="kpi-pair">${fmtPP(k.gross_margin.mom_pp)}</span>`
    },
    {
      cls: k.food_rate.alert ? "warn" : "",
      label: isYear ? "年度食材成本率" : "食材成本率",
      value: fmtPct(k.food_rate.value),
      sub: isYear
        ? `<span class="kpi-pair">累计食材 ¥${fmtMoney(k.food_rate.food)}</span>`
        : `<span class="kpi-pair">食材 ¥${fmtMoney(k.food_rate.food)}</span><span class="kpi-pair">${fmtPP(k.food_rate.mom_pp, true)}</span>`
    },
    {
      cls: "",
      label: isYear ? "年度人工成本率" : "人工成本率",
      value: fmtPct(k.labor_rate.value),
      sub: isYear
        ? `<span class="kpi-pair">累计人工 ¥${fmtMoney(k.labor_rate.labor)}</span>`
        : `<span class="kpi-pair">人工 ¥${fmtMoney(k.labor_rate.labor)}</span><span class="kpi-pair">${fmtPP(k.labor_rate.mom_pp, true)}</span>`
    },
    {
      cls: "",
      label: isYear ? "年度订单 / 客单价" : "订单数 / 客单价",
      value: `${fmtMoney(k.orders.value)} 单`,
      sub: isYear
        ? `<span class="kpi-pair">加权客单价 <b>¥${k.orders.avg_ticket != null ? k.orders.avg_ticket.toFixed(1) : "—"}</b></span>`
        : `<span class="kpi-pair">客单价 <b>¥${k.orders.avg_ticket != null ? k.orders.avg_ticket.toFixed(1) : "—"}</b></span><span class="kpi-pair">订单环比 ${fmtChg(k.orders.mom)}</span>`
    }
  ];
  document.getElementById("kpi-grid").innerHTML = cards.map(c => `
    <div class="kpi-card ${c.cls}">
      <div class="kpi-label">${c.label}</div>
      <div class="kpi-value">${c.value}</div>
      <div class="kpi-sub">${c.sub}</div>
    </div>
  `).join("");
}

function renderYearMonthlyTable(s) {
  const card = document.getElementById("year-monthly-card");
  if (s.period_type !== "year") {
    card.style.display = "none";
    return;
  }
  card.style.display = "block";
  document.getElementById("ym-title").textContent = `${s.period_label}逐月经营总表 · ${s.period_range}`;
  const a = s.alerts_cfg;
  const rows = s.trend.map(t => {
    const fCls = (t.food_rate != null && t.food_rate > a.food_cost_rate_max) ? "txt-danger" : "";
    const mCls = (t.net_margin != null && t.net_margin < a.net_margin_min) ? "txt-danger" : "";
    return `<tr class="row-click" onclick="setPeriod('${t.month}')">
      <td><b>${esc(t.month)}</b></td>
      <td class="num">¥${fmtMoney(t.revenue)}</td>
      <td class="num">¥${fmtMoney(t.delivery)}</td>
      <td class="num">¥${fmtMoney(t.dine_in)}</td>
      <td class="num">${fmtMoney(t.orders)}</td>
      <td class="num ${fCls}">${fmtPct(t.food_rate)}</td>
      <td class="num">${fmtPct(t.gross_margin)}</td>
      <td class="num">${fmtPct(t.labor_rate)}</td>
      <td class="num"><b>¥${fmtMoney(t.net)}</b></td>
      <td class="num ${mCls}">${fmtPct(t.net_margin)}</td>
    </tr>`;
  }).join("");
  const k = s.kpis;
  const totalRow = `<tr class="row-strong">
    <td>年度合计 / 综合</td>
    <td class="num">¥${fmtMoney(s.revenue_total)}</td>
    <td class="num">¥${fmtMoney(s.groups["外卖"])}</td>
    <td class="num">¥${fmtMoney(s.groups["到店"])}</td>
    <td class="num">${fmtMoney(k.orders.value)}</td>
    <td class="num">${fmtPct(k.food_rate.value)}</td>
    <td class="num">${fmtPct(k.gross_margin.value)}</td>
    <td class="num">${fmtPct(k.labor_rate.value)}</td>
    <td class="num">¥${fmtMoney(s.net)}</td>
    <td class="num">${fmtPct(s.net_margin)}</td>
  </tr>`;
  document.getElementById("ym-tbody").innerHTML = rows + totalRow;
}

function renderInsightsAndAlerts(s) {
  document.getElementById("insight-list").innerHTML = s.insights.map(t => `<li>${esc(t)}</li>`).join("");
  const a = s.alerts_cfg;
  document.getElementById("alert-rules").textContent =
    `预警线：食材 > ${(a.food_cost_rate_max*100).toFixed(0)}% · 净利率 < ${(a.net_margin_min*100).toFixed(0)}%`;
  const checks = s.checks.length ? s.checks : [{ level: "正常", msg: "核心经营指标均在正常区间，无待确认异常。" }];
  document.getElementById("alert-list").innerHTML = checks.map(c => {
    const cls = (c.level === "错误" || c.level === "警告") ? "lv-warn" : (c.level === "正常" ? "lv-ok" : "lv-tip");
    const tag = c.level === "正常" ? "✓ 正常" : `[${c.level}]`;
    return `<div class="alert-item ${cls}"><b>${esc(tag)}</b><span>${esc(c.msg)}</span></div>`;
  }).join("");
}

function renderTrend(s) {
  const isYear = s.period_type === "year";
  document.getElementById("trend-title").textContent = isYear
    ? `${s.period_label}各月经营趋势 · ${s.period_range}`
    : "近 13 个月经营趋势（含去年同期）";
  document.getElementById("trend-sub").textContent = isYear
    ? "鼠标悬停查看各月详细指标，点击任意月份可下钻进入该月详情"
    : "鼠标悬停查看各月详细指标，点击任意月份柱点可快速切换";

  const trend = s.trend;
  const W = 980, H = 260, padL = 58, padR = 28, padT = 30, padB = 34, inset = 24;
  const pW = W - padL - padR, pH = H - padT - padB;
  const n = trend.length;
  const sx = (i) => padL + inset + (n > 1 ? (pW - 2 * inset) * i / (n - 1) : (pW - 2 * inset) / 2);
  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" style="display:block">`;

  if (trendMode === "rev") {
    const maxV = Math.max(...trend.map(t => t.revenue || 0), 10000);
    const step = maxV > 60000 ? 20000 : 10000;
    const yMax = Math.ceil(maxV / step) * step;
    const sy = (v) => padT + pH - (Math.max(0, v) / yMax * pH);

    svg += `<g font-size="11" fill="#555">
      <line x1="${padL}" y1="12" x2="${padL+16}" y2="12" stroke="#C0392B" stroke-width="2.5"/><text x="${padL+22}" y="16">总营业额</text>
      <line x1="${padL+90}" y1="12" x2="${padL+106}" y2="12" stroke="#E67E22" stroke-width="2" stroke-dasharray="4 2"/><text x="${padL+112}" y="16">外卖</text>
      <line x1="${padL+155}" y1="12" x2="${padL+171}" y2="12" stroke="#2471A3" stroke-width="2" stroke-dasharray="2 2"/><text x="${padL+177}" y="16">到店</text>
      <rect x="${padL+220}" y="7" width="12" height="10" rx="2" fill="#27AE60" fill-opacity="0.35"/><text x="${padL+237}" y="16">净利润</text>
    </g>`;

    for (let tick = 0; tick <= yMax; tick += step) {
      const y = sy(tick);
      svg += `<line x1="${padL}" y1="${y}" x2="${W-padR}" y2="${y}" stroke="#EEF0F3"/>`;
      svg += `<text x="${padL-8}" y="${y+4}" text-anchor="end" font-size="11" fill="#888">${tick >= 10000 ? (tick/10000).toFixed(0)+'万' : tick}</text>`;
    }

    const barW = Math.min(26, pW / Math.max(n, 1) * 0.42);
    trend.forEach((t, i) => {
      if (t.net != null && t.net > 0) {
        const x = sx(i) - barW / 2, y = sy(t.net), h = padT + pH - y;
        svg += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="#27AE60" fill-opacity="0.30"/>`;
      }
    });

    const line = (vals, color, sw, dash="") => {
      const pts = vals.map((v, i) => `${sx(i).toFixed(1)},${sy(v).toFixed(1)}`).join(" ");
      return `<polyline fill="none" stroke="${color}" stroke-width="${sw}" ${dash ? `stroke-dasharray="${dash}"` : ""} points="${pts}"/>`;
    };
    svg += line(trend.map(t => t.delivery || 0), "#E67E22", 1.8, "4 2");
    svg += line(trend.map(t => t.dine_in || 0), "#2471A3", 1.8, "2 2");
    svg += line(trend.map(t => t.revenue || 0), "#C0392B", 2.6);

    trend.forEach((t, i) => {
      const x = sx(i), y = sy(t.revenue || 0), isCur = t.month === s.month, isYoy = t.month === s.yoy_month;
      const stroke = isYoy ? "#B9770E" : "#C0392B";
      const fill = isCur ? "#C0392B" : (isYoy ? "#FEF5E7" : "#fff");
      const lblColor = isCur ? "#C0392B" : (isYoy ? "#B9770E" : "#555");
      const xColor = isCur ? "#C0392B" : (isYoy ? "#B9770E" : "#666");
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${isCur || isYoy ? 5 : 3.5}" fill="${fill}" stroke="${stroke}" stroke-width="2"/>`;
      svg += `<text x="${x.toFixed(1)}" y="${(y-9).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="${isCur||isYoy?700:500}" fill="${lblColor}" paint-order="stroke" stroke="#FFFFFF" stroke-width="3" stroke-linejoin="round">${(t.revenue/10000).toFixed(1)}万</text>`;
      svg += `<text x="${x.toFixed(1)}" y="${H-10}" text-anchor="middle" font-size="11" font-weight="${isCur||isYoy?700:400}" fill="${xColor}">${t.month.slice(2)}${isYoy ? " 同期" : ""}</text>`;
    });
  } else {
    const sy = (v) => padT + pH - (Math.max(0, Math.min(0.7, v)) / 0.7 * pH);
    svg += `<g font-size="11" fill="#555">
      <line x1="${padL}" y1="12" x2="${padL+16}" y2="12" stroke="#1E8449" stroke-width="2.5"/><text x="${padL+22}" y="16">毛利率</text>
      <line x1="${padL+82}" y1="12" x2="${padL+98}" y2="12" stroke="#E67E22" stroke-width="2.5"/><text x="${padL+104}" y="16">食材成本率</text>
      <line x1="${padL+182}" y1="12" x2="${padL+198}" y2="12" stroke="#2471A3" stroke-width="2.5"/><text x="${padL+204}" y="16">净利率</text>
    </g>`;
    for (let tick = 0; tick <= 0.701; tick += 0.1) {
      const y = sy(tick);
      svg += `<line x1="${padL}" y1="${y}" x2="${W-padR}" y2="${y}" stroke="#EEF0F3"/>`;
      svg += `<text x="${padL-8}" y="${y+4}" text-anchor="end" font-size="11" fill="#888">${Math.round(tick*100)}%</text>`;
    }
    const drawRate = (field, color) => {
      const pts = [];
      trend.forEach((t, i) => {
        if (t[field] != null) pts.push(`${sx(i).toFixed(1)},${sy(t[field]).toFixed(1)}`);
      });
      if (pts.length) svg += `<polyline fill="none" stroke="${color}" stroke-width="2.4" points="${pts.join(' ')}"/>`;
      trend.forEach((t, i) => {
        if (t[field] != null) {
          const x = sx(i), y = sy(t[field]);
          svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5" fill="#fff" stroke="${color}" stroke-width="2"/>`;
        }
      });
    };
    drawRate("gross_margin", "#1E8449");
    drawRate("food_rate", "#E67E22");
    drawRate("net_margin", "#2471A3");
    trend.forEach((t, i) => {
      const isCur = t.month === s.month, isYoy = t.month === s.yoy_month;
      const xColor = isCur ? "#C0392B" : (isYoy ? "#B9770E" : "#666");
      svg += `<text x="${sx(i).toFixed(1)}" y="${H-10}" text-anchor="middle" font-size="11" font-weight="${isCur||isYoy?700:400}" fill="${xColor}">${t.month.slice(2)}${isYoy ? " 同期" : ""}</text>`;
    });
  }

  // 透明悬停感应列 + 点击下钻
  const colW = (pW - 2 * inset) / Math.max(n - 1, 1);
  trend.forEach((t, i) => {
    const x = Math.max(padL, sx(i) - colW / 2);
    const clickable = Boolean(DATA.snapshots[t.month]);
    svg += `<rect class="hover-col" data-idx="${i}" x="${x.toFixed(1)}" y="${padT}" width="${colW.toFixed(1)}" height="${pH}" fill="transparent" style="cursor:${clickable ? 'pointer' : 'default'}"/>`;
  });
  svg += "</svg>";

  document.getElementById("trend-svg").innerHTML = svg;
  const wrap = document.getElementById("trend-chart-wrap");
  const tt = document.getElementById("trend-tooltip");
  wrap.querySelectorAll(".hover-col").forEach(el => {
    const t = trend[parseInt(el.dataset.idx, 10)];
    el.addEventListener("click", () => {
      if (DATA.snapshots[t.month] && t.month !== currentKey) {
        tt.style.display = "none";
        setPeriod(t.month);
      }
    });
    el.addEventListener("mouseenter", () => {
      const canJump = Boolean(DATA.snapshots[t.month] && t.month !== currentKey);
      tt.innerHTML = `
        <div class="tt-title">${t.month}${t.month === s.yoy_month ? "（去年同期）" : ""}</div>
        <div class="tt-row"><span>总营业额</span><b>¥${fmtMoney(t.revenue)}</b></div>
        <div class="tt-row"><span>外卖 / 到店</span><span>¥${fmtMoney(t.delivery)} / ¥${fmtMoney(t.dine_in)}</span></div>
        <div class="tt-row"><span>订单 / 客单价</span><span>${fmtMoney(t.orders)} / ¥${t.avg_ticket ?? "—"}</span></div>
        ${t.net != null ? `
          <div class="tt-row"><span>毛利率 / 食材率</span><span>${fmtPct(t.gross_margin)} / ${fmtPct(t.food_rate)}</span></div>
          <div class="tt-row"><span>净利润 / 净利率</span><b>¥${fmtMoney(t.net)} (${fmtPct(t.net_margin)})</b></div>
        ` : `<div class="tt-row" style="color:#9CA3AF"><span>利润指标</span><span>2025年未设摊销</span></div>`}
        ${canJump ? `<div class="tt-hint">点击切换到 ${t.month} 详情</div>` : ""}
      `;
      tt.style.display = "block";
    });
    el.addEventListener("mousemove", (e) => {
      const rect = wrap.getBoundingClientRect();
      let left = e.clientX - rect.left + 14;
      if (left + 215 > rect.width) left = e.clientX - rect.left - 215;
      tt.style.left = Math.max(6, left) + "px";
      tt.style.top = Math.max(6, e.clientY - rect.top - 20) + "px";
    });
    el.addEventListener("mouseleave", () => { tt.style.display = "none"; });
  });
}

const CHANNEL_COLORS = {
  "美团外卖": "#F2B632",
  "淘宝闪购": "#E55A24",
  "京东": "#C9333F",
  "堂食": "#3D9979",
  "美团团购": "#3A7BD5",
  "抖音团购": "#B83B7E"
};
const CHANNEL_ORDER = ["美团外卖", "淘宝闪购", "京东", "堂食", "美团团购", "抖音团购"];
const chColor = (name, group) => CHANNEL_COLORS[name] || (group === "外卖" ? "#E55A24" : "#3D9979");

function renderChannels(s) {
  const isYear = s.period_type === "year";
  document.getElementById("th-ch-cur").textContent = isYear ? "年度营业额" : "本月营业额";
  document.getElementById("th-ch-prev").textContent = isYear ? "去年同期累计" : "上月营业额";
  document.getElementById("th-ch-chg").textContent = isYear ? "同比" : "环比";

  const din = s.groups["到店"] || 0, del = s.groups["外卖"] || 0, tot = din + del || 1;
  document.getElementById("channel-sub").textContent =
    `到店 ¥${fmtMoney(din)} (${(din/tot*100).toFixed(1)}%) · 外卖 ¥${fmtMoney(del)} (${(del/tot*100).toFixed(1)}%)`;

  // 多平台品牌色环形图（图一同款分段配色）
  const ordered = [...s.channels].sort((a, b) => {
    const ia = CHANNEL_ORDER.indexOf(a.name), ib = CHANNEL_ORDER.indexOf(b.name);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });
  const r = 64, cx = 100, cy = 84, circ = 2 * Math.PI * r;
  const activeChs = ordered.filter(c => (c.amount || 0) > 0);
  const gap = activeChs.length > 1 ? 2.2 : 0;
  let offset = 0;
  const segSvg = activeChs.map(c => {
    const frac = (c.amount || 0) / tot;
    const rawLen = circ * frac;
    const drawLen = Math.max(0.8, rawLen - gap);
    const col = chColor(c.name, c.group);
    const el = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${col}" stroke-width="20"
              stroke-dasharray="${drawLen.toFixed(2)} ${circ.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"
              transform="rotate(-90 ${cx} ${cy})"><title>${esc(c.name)}：¥${fmtMoney(c.amount)} (${(frac*100).toFixed(1)}%)</title></circle>`;
    offset += rawLen;
    return el;
  }).join("");

  document.getElementById("donut-svg").innerHTML = `
    <svg viewBox="0 0 200 205" width="200" height="205">
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#EAECEE" stroke-width="20"/>
      ${segSvg}
      <text x="${cx}" y="${cy-8}" text-anchor="middle" font-size="11" fill="#6B7280">营业额</text>
      <text x="${cx}" y="${cy+12}" text-anchor="middle" font-size="16" font-weight="800" fill="#1F2937">¥${fmtMoney(s.revenue_total)}</text>
      <g font-size="12" fill="#374151">
        <circle cx="24" cy="171" r="4.5" fill="#3D9979"/><text x="35" y="175">堂食占比 <tspan font-weight="700" fill="#1F2937">${(din/tot*100).toFixed(1)}%</tspan></text>
        <circle cx="24" cy="191" r="4.5" fill="#E55A24"/><text x="35" y="195">外卖占比 <tspan font-weight="700" fill="#1F2937">${(del/tot*100).toFixed(1)}%</tspan></text>
      </g>
    </svg>`;

  // 水平对比条（各平台独立品牌色）
  const items = [...s.channels].sort((a, b) => (b.amount || 0) - (a.amount || 0));
  const maxV = Math.max(...items.map(c => Math.max(c.amount || 0, c.prev_amount || 0)), 1);
  const cmpLegend = isYear
    ? `<div style="font-size:11px;color:#9CA3AF;margin-bottom:8px;">彩条：${s.period_label}累计 · 灰条：去年同期累计</div>`
    : `<div style="font-size:11px;color:#9CA3AF;margin-bottom:8px;">彩条：本月营业额 · 灰条：上月营业额</div>`;
  document.getElementById("channel-bars").innerHTML = cmpLegend + items.map(c => {
    const w1 = ((c.amount || 0) / maxV * 100).toFixed(1);
    const w2 = ((c.prev_amount || 0) / maxV * 100).toFixed(1);
    const col = chColor(c.name, c.group);
    return `
      <div style="margin-bottom:10px;">
        <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:3px;">
          <span style="display:inline-flex;align-items:center;gap:6px;"><i style="width:8px;height:8px;border-radius:50%;background:${col};display:inline-block;flex-shrink:0;"></i><b>${esc(c.name)}</b> <span style="color:#9CA3AF;font-size:11px;">${esc(c.group)}</span></span>
          <span><b>¥${fmtMoney(c.amount)}</b> ${fmtChg(c.mom)}</span>
        </div>
        <div style="background:#F3F4F6;border-radius:4px;height:9px;overflow:hidden;margin-bottom:2px;">
          <div style="width:${w1}%;height:100%;background:${col};border-radius:4px;"></div>
        </div>
        ${c.prev_amount != null ? `
          <div style="background:#F9FAFB;border-radius:4px;height:5px;overflow:hidden;">
            <div style="width:${w2}%;height:100%;background:#D1D5DB;border-radius:4px;"></div>
          </div>` : ""}
      </div>`;
  }).join("");

  // 明细表
  const rows = s.channels.map(c => {
    const col = chColor(c.name, c.group);
    return `
    <tr>
      <td><span style="display:inline-flex;align-items:center;gap:7px;"><i style="width:8px;height:8px;border-radius:50%;background:${col};display:inline-block;flex-shrink:0;"></i><b>${esc(c.name)}</b></span></td>
      <td><span class="badge ${c.group==='外卖'?'badge-down':'badge-warn'}">${esc(c.group)}</span></td>
      <td class="num">¥${fmtMoney(c.amount)}</td>
      <td class="num">${fmtPct(c.share)}</td>
      <td class="num">${c.orders != null ? fmtMoney(c.orders) : "—"}</td>
      <td class="num">${c.avg != null ? "¥" + c.avg.toFixed(1) : "—"}</td>
      <td class="num">${c.prev_amount != null ? "¥" + fmtMoney(c.prev_amount) : "—"}</td>
      <td class="num">${fmtChg(c.mom)}</td>
    </tr>`;
  }).join("");
  const k = s.kpis;
  const totalChg = isYear ? k.revenue.yoy : k.revenue.mom;
  document.getElementById("channel-tbody").innerHTML = rows + `
    <tr class="row-strong">
      <td>合计</td><td></td>
      <td class="num">¥${fmtMoney(s.revenue_total)}</td>
      <td class="num">100.0%</td>
      <td class="num">${fmtMoney(k.orders.value)}</td>
      <td class="num">${k.orders.avg_ticket != null ? "¥" + k.orders.avg_ticket.toFixed(1) : "—"}</td>
      <td class="num">${k.revenue.prev != null ? "¥" + fmtMoney(k.revenue.prev) : "—"}</td>
      <td class="num">${fmtChg(totalChg)}</td>
    </tr>`;
}

function renderPL(s) {
  const isYear = s.period_type === "year";
  document.getElementById("pl-title").textContent = isYear
    ? `${s.period_label}汇总利润表 · ${s.period_range}`
    : `${s.period_label} 利润表`;

  const posBlocks = s.cost_blocks.filter(b => b.amount > 0);
  const sumPos = posBlocks.reduce((acc, b) => acc + b.amount, 0) || 1;
  document.getElementById("cost-stack").innerHTML = posBlocks.map(b => {
    const w = (b.amount / sumPos * 100);
    return `<div class="stack-seg" style="width:${w.toFixed(2)}%;background:${b.color}" title="${b.name}：¥${fmtMoney(b.amount)} (${fmtPct(b.rate)})">${w >= 9 ? (b.rate*100).toFixed(0)+'%' : ''}</div>`;
  }).join("");
  document.getElementById("cost-legend").innerHTML = s.cost_blocks.map(b =>
    `<span><i style="background:${b.color}"></i>${esc(b.name)}：<b>¥${fmtMoney(b.amount)}</b>（${fmtPct(b.rate)}）</span>`
  ).join("");

  let html = `<tr class="row-strong"><td>一、营业收入</td><td class="num">¥${fmtMoney(s.revenue_total)}</td><td class="num">100.0%</td><td>平台营业额表合计</td></tr>`;
  s.channels.forEach(c => {
    html += `<tr class="row-sub"><td>${esc(c.name)}</td><td class="num">¥${fmtMoney(c.amount)}</td><td class="num">${fmtPct(c.share)}</td><td></td></tr>`;
  });
  html += `<tr class="row-strong"><td>二、成本费用</td><td class="num">¥${fmtMoney(s.cost_total)}</td><td class="num">${fmtPct(s.revenue_total ? s.cost_total/s.revenue_total : null)}</td><td></td></tr>`;
  s.cost_rows.forEach(r => {
    html += `<tr class="row-sub"><td>${esc(r.item)}</td><td class="num">¥${fmtMoney(r.amount)}</td><td class="num">${fmtPct(r.share)}</td><td style="color:#6B7280;font-size:12px;">${esc(r.note)}</td></tr>`;
  });
  html += `<tr class="row-strong"><td>三、毛利（营收 − 食材物料）</td><td class="num">¥${fmtMoney(s.gross)}</td><td class="num">${fmtPct(s.gross_margin)}</td><td></td></tr>`;
  html += `<tr class="row-strong"><td>四、经营利润</td><td class="num">¥${fmtMoney(s.op_profit)}</td><td class="num">${fmtPct(s.revenue_total ? s.op_profit/s.revenue_total : null)}</td><td></td></tr>`;
  s.other_income.forEach(o => {
    html += `<tr class="row-sub"><td>${esc(o.name)}</td><td class="num">¥${fmtMoney(o.amount)}</td><td class="num">—</td><td style="color:#6B7280;font-size:12px;">特殊收支项</td></tr>`;
  });
  html += `<tr class="row-strong"><td>五、净利润</td><td class="num">¥${fmtMoney(s.net)}</td><td class="num">${fmtPct(s.net_margin)}</td><td></td></tr>`;
  document.getElementById("pl-tbody").innerHTML = html;

  // 家庭总回报 vs 实际支取对照
  const fr = s.family_return;
  if (fr) {
    const retDraw = fr.retained_after_draw;
    const retAll = fr.retained_after_all;
    const signDraw = retDraw >= 0 ? "+" : "-";
    const signAll = retAll >= 0 ? "+" : "-";
    document.getElementById("family-grid").innerHTML = `
      <div class="fam-box highlight">
        <div class="fam-lbl">门店家庭总回报</div>
        <div class="fam-val">¥${fmtMoney(fr.total_return)}</div>
        <div class="fam-desc">净利润 ¥${fmtMoney(fr.net_profit)} + 老板娘固定工资 ¥${fmtMoney(fr.fixed_salary)}</div>
      </div>
      <div class="fam-box">
        <div class="fam-lbl">老板 / 老板娘实际支取</div>
        <div class="fam-val">¥${fmtMoney(fr.personal_draw)}</div>
        <div class="fam-desc">老板自取 ¥${fmtMoney(fr.owner_draw)} · 老板娘支取 ¥${fmtMoney(fr.spouse_draw)}</div>
      </div>
      <div class="fam-box ${retDraw >= 0 ? 'pos' : 'neg'}">
        <div class="fam-lbl">支取后经营留存</div>
        <div class="fam-val ${retDraw >= 0 ? 'up' : 'down'}">${signDraw}¥${fmtMoney(Math.abs(retDraw))}</div>
        <div class="fam-desc">${retDraw >= 0 ? '留存在店里 / 未支取经营结余' : '本期支取超过当期家庭总回报'}</div>
      </div>
      <div class="fam-box">
        <div class="fam-lbl">其他非经营 / 净资金结余</div>
        <div class="fam-val ${retAll >= 0 ? 'up' : 'down'}">${signAll}¥${fmtMoney(Math.abs(retAll))}</div>
        <div class="fam-desc">还款/理财等 ¥${fmtMoney(fr.other_non_op)} · 总非经营 ¥${fmtMoney(fr.total_non_op)}</div>
      </div>
    `;
  }

  const nonCard = document.getElementById("non-op-card");
  if (s.non_operating && s.non_operating.length) {
    nonCard.style.display = "block";
    const sum = s.non_operating.reduce((a, x) => a + x.amount, 0);
    document.getElementById("non-op-sum").textContent = `合计 ¥${fmtMoney(sum)}（${s.non_operating.length} 笔）`;
    document.getElementById("non-op-tbody").innerHTML = s.non_operating.map(x => `
      <tr><td>${esc(x.date)}</td><td><span class="badge badge-flat">${esc(x.cls)}</span></td><td class="num">¥${fmtMoney(x.amount)}</td><td>${esc(x.note || "—")}</td></tr>
    `).join("");
  } else {
    nonCard.style.display = "none";
  }
}

function renderExpenses(s) {
  const cats = ["全部", "食材", "物料", "人工", "房租水电", "非经营支出", "其他"];
  const counts = { "全部": s.details.length };
  s.details.forEach(d => { counts[d.category] = (counts[d.category] || 0) + 1; });

  document.getElementById("exp-pills").innerHTML = cats.filter(c => c === "全部" || counts[c]).map(c =>
    `<button class="pill ${expCat === c ? 'active' : ''}" data-cat="${c}">${c} (${counts[c] || 0})</button>`
  ).join("");
  document.querySelectorAll("#exp-pills .pill").forEach(btn => {
    btn.addEventListener("click", () => { expCat = btn.dataset.cat; renderExpenses(s); });
  });

  const filtered = s.details.filter(d => {
    if (expCat !== "全部" && d.category !== expCat) return false;
    if (expQuery) {
      const hay = `${d.date} ${d.column} ${d.target} ${d.note}`.toLowerCase();
      if (!hay.includes(expQuery)) return false;
    }
    return true;
  });
  const total = filtered.reduce((a, d) => a + d.amount, 0);
  document.getElementById("exp-summary").textContent = `共 ${filtered.length} 笔 · 金额合计 ¥${fmtMoney2(total)}`;

  document.getElementById("exp-tbody").innerHTML = filtered.map(d => {
    const cls = d.pending ? "row-warn" : (d.cross_month ? "row-blue" : "");
    const tag = d.cross_month ? `<span class="badge badge-blue">${esc(d.target)}</span>`
              : d.pending ? `<span class="badge badge-warn">${esc(d.target)}</span>`
              : esc(d.target);
    return `<tr class="${cls}">
      <td>${esc(d.date)}</td>
      <td>${esc(d.column)}</td>
      <td class="num">¥${fmtMoney2(d.amount)}</td>
      <td>${tag}</td>
      <td style="color:#4B5563">${esc(d.note || "")}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="5" style="text-align:center;color:#9CA3AF;padding:24px;">无匹配记录</td></tr>`;
}

function renderReconcile() {
  const rows = DATA.reconcile.filter(r => {
    if (recFilter === "key") return r["科目"] === "人工：人员工资" || r["科目"] === "净利润";
    if (recFilter === "diff") return r["差异"] != null && Math.abs(r["差异"]) >= 1;
    return true;
  });
  document.getElementById("rec-tbody").innerHTML = rows.map(r => {
    const d = r["差异"];
    const hi = d != null && Math.abs(d) >= 100 ? "row-warn" : "";
    const dTxt = d == null ? "—" : (d > 0 ? "+" : "") + fmtMoney2(d);
    return `<tr class="${hi}">
      <td>${esc(r["月份"])}</td>
      <td>${esc(r["科目"])}</td>
      <td class="num">${fmtMoney2(r["Agent"])}</td>
      <td class="num">${fmtMoney2(r["手工"])}</td>
      <td class="num" style="font-weight:700;color:${d != null && Math.abs(d) >= 100 ? '#B9770E' : '#374151'}">${dTxt}</td>
    </tr>`;
  }).join("");
}

function stepPtYear(delta) {
  const yrs = DATA.years.map(y => y.year);
  const idx = yrs.indexOf(ptYear);
  if (idx === -1) return;
  const next = idx + delta;
  if (next >= 0 && next < yrs.length) {
    ptYear = yrs[next];
    renderPlatformTrend();
  }
}

function togglePtPlatform(key, solo) {
  if (solo) {
    if (ptVisible.size === 1 && ptVisible.has(key)) {
      ptVisible = new Set(CHANNEL_ORDER);
    } else {
      ptVisible = new Set([key]);
    }
  } else {
    if (ptVisible.has(key)) {
      if (ptVisible.size > 1) ptVisible.delete(key);
    } else {
      ptVisible.add(key);
    }
  }
  renderPlatformTrend();
}

function calcPtMom(cur, prev) {
  if (prev == null) return { type: "flat", txt: "—" };
  if (prev === 0 && cur > 0) return { type: "new", txt: "新上线" };
  if (prev === 0 && cur === 0) return { type: "flat", txt: "—" };
  const pct = (cur - prev) / prev * 100;
  const sign = pct > 0 ? "+" : "";
  return { type: pct > 0.05 ? "up" : (pct < -0.05 ? "down" : "flat"), txt: `${sign}${pct.toFixed(1)}%` };
}

function ptMomSpan(m) {
  const cls = m.type === "up" ? "pt-up" : (m.type === "down" ? "pt-down" : (m.type === "new" ? "pt-new" : "pt-flat"));
  return `<span class="${cls}">${m.txt}</span>`;
}

function renderPlatformTrend() {
  const yrs = DATA.years.map(y => y.year);
  if (!yrs.length) return;
  if (!yrs.includes(ptYear)) ptYear = yrs[yrs.length - 1];
  const yrIdx = yrs.indexOf(ptYear);

  const ptSel = document.getElementById("pt-year-select");
  if (ptSel) ptSel.value = ptYear;
  const prevBtn = document.getElementById("pt-prev-year");
  const nextBtn = document.getElementById("pt-next-year");
  if (prevBtn) {
    prevBtn.disabled = yrIdx <= 0;
    prevBtn.title = yrIdx > 0 ? `切换到 ${yrs[yrIdx - 1]}年` : "已是最早年份";
  }
  if (nextBtn) {
    nextBtn.disabled = yrIdx >= yrs.length - 1;
    nextBtn.title = yrIdx < yrs.length - 1 ? `切换到 ${yrs[yrIdx + 1]}年` : "已是最新年份";
  }

  const yrMonths = DATA.months.filter(m => m.startsWith(ptYear + "-"));
  if (!yrMonths.length) return;

  // 构建该年各月各平台数据（同时取该年首月的前一个自然月，用于跨年 1 月环比计算）
  const firstIdx = DATA.months.indexOf(yrMonths[0]);
  const buildRow = (mKey) => {
    const snap = DATA.snapshots[mKey];
    const row = { month: mKey, total: snap ? (snap.revenue_total || 0) : 0 };
    CHANNEL_ORDER.forEach(k => { row[k] = 0; });
    if (snap && snap.channels) {
      snap.channels.forEach(c => { row[c.name] = c.amount || 0; });
    }
    return row;
  };
  const prevYearDec = firstIdx > 0 ? buildRow(DATA.months[firstIdx - 1]) : null;
  const rows = yrMonths.map(buildRow);

  const mRange = yrMonths.length === 12
    ? "1–12 月"
    : `${parseInt(yrMonths[0].slice(5), 10)}–${parseInt(yrMonths[yrMonths.length - 1].slice(5), 10)} 月（共 ${yrMonths.length} 个月）`;
  document.getElementById("pt-title").textContent = `${DATA.store_name} · ${ptYear} 年各平台月度营业额趋势与涨跌幅`;
  document.getElementById("pt-sub").textContent = `数据范围：${ptYear} 年 ${mRange} · 点击平台卡片可单线聚焦并直接标注各月涨跌幅 %`;
  document.getElementById("pt-tbl-title").textContent = `${ptYear} 年各平台月度营业额与环比涨跌幅（%）明细表`;
  document.getElementById("pt-btn-all").classList.toggle("active", ptVisible.size === CHANNEL_ORDER.length);

  // 1) 6 平台汇总卡片
  const grandTotal = rows.reduce((a, r) => a + r.total, 0) || 1;
  document.getElementById("pt-cards").innerHTML = CHANNEL_ORDER.map(k => {
    const col = chColor(k);
    const sum = rows.reduce((a, r) => a + (r[k] || 0), 0);
    const share = (sum / grandTotal * 100).toFixed(1);
    const peak = rows.reduce((b, r) => r[k] > b.v ? { m: r.month.slice(5), v: r[k] } : b, { m: "", v: -1 });
    const isSolo = ptVisible.size === 1 && ptVisible.has(k);
    const isDim = !ptVisible.has(k);
    return `<button class="pt-card ${isSolo ? "solo" : ""} ${isDim ? "dim" : ""}" onclick="togglePtPlatform('${k}', true)">
      <div class="pt-card-top">
        <span class="pt-card-name"><i class="pt-dot" style="background:${col}"></i>${esc(k)}</span>
        <span style="color:var(--muted);font-variant-numeric:tabular-nums;">${share}%</span>
      </div>
      <div class="pt-card-val">¥${fmtMoney(sum)}</div>
      <div class="pt-card-sub">峰值 ${peak.m ? parseInt(peak.m, 10) + "月" : "—"} ¥${fmtMoney(Math.max(0, peak.v))}</div>
    </button>`;
  }).join("");

  // 2) 图例切换条
  document.getElementById("pt-legend").innerHTML = CHANNEL_ORDER.map(k => {
    const on = ptVisible.has(k);
    return `<button class="pt-leg-btn ${on ? "" : "off"}" onclick="togglePtPlatform('${k}', false)">
      <i class="pt-dot" style="background:${chColor(k)}"></i>${esc(k)}
    </button>`;
  }).join("");

  // 3) 交互折线图
  const activePlats = CHANNEL_ORDER.filter(k => ptVisible.has(k));
  const isSingle = activePlats.length === 1;
  const maxRaw = Math.max(...rows.flatMap(r => activePlats.map(k => r[k] || 0)), 1000);
  const stepUnit = maxRaw > 40000 ? 15000 : (maxRaw > 15000 ? 5000 : (maxRaw > 5000 ? 2000 : 1000));
  const yMax = Math.ceil(maxRaw / stepUnit) * stepUnit;

  const w = 940, h = 330, padL = 56, padR = 26, padT = 36, padB = 34;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  const sx = (i) => rows.length > 1 ? padL + (plotW * i / (rows.length - 1)) : padL + plotW / 2;
  const sy = (v) => padT + plotH - (v / yMax) * plotH;

  let svg = "";
  for (let i = 0; i <= 4; i++) {
    const v = (yMax / 4) * i;
    const y = sy(v);
    svg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}" stroke="${i === 0 ? "#D1D5DB" : "#EEF0F4"}" stroke-dasharray="${i === 0 ? "" : "3 3"}" />`;
    const lbl = v >= 10000 ? (v / 10000).toFixed(v % 10000 === 0 ? 0 : 1) + "万" : Math.round(v).toLocaleString("zh-CN");
    svg += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#6B7280">${lbl}</text>`;
  }

  if (!isSingle && ptShowPct) {
    rows.forEach((r, i) => {
      const prev = i > 0 ? rows[i - 1] : prevYearDec;
      const m = calcPtMom(r.total, prev ? prev.total : null);
      if (m.type === "up" || m.type === "down") {
        const col = m.type === "up" ? "#1E8449" : "#C0392B";
        svg += `<text x="${sx(i).toFixed(1)}" y="17" text-anchor="middle" font-size="10.5" font-weight="700" fill="${col}">总${m.txt}</text>`;
      }
    });
  }

  if (isSingle) {
    const k = activePlats[0], col = chColor(k);
    const areaPts = rows.map((r, i) => `${sx(i).toFixed(1)},${sy(r[k]).toFixed(1)}`).join(" ");
    svg += `<polygon points="${sx(0).toFixed(1)},${sy(0).toFixed(1)} ${areaPts} ${sx(rows.length - 1).toFixed(1)},${sy(0).toFixed(1)}" fill="${col}" opacity="0.10" />`;
  }

  activePlats.forEach(k => {
    const col = chColor(k);
    const pts = rows.map((r, i) => `${sx(i).toFixed(1)},${sy(r[k]).toFixed(1)}`).join(" ");
    svg += `<polyline points="${pts}" fill="none" stroke="${col}" stroke-width="${isSingle ? 3 : 2.3}" stroke-linecap="round" stroke-linejoin="round" />`;
    rows.forEach((r, i) => {
      const x = sx(i), y = sy(r[k]);
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${isSingle ? 4.8 : 3.6}" fill="${col}" stroke="#FFFFFF" stroke-width="1.6" />`;
      if (isSingle && ptShowPct) {
        const prev = i > 0 ? rows[i - 1] : prevYearDec;
        const m = calcPtMom(r[k], prev ? prev[k] : null);
        const mCol = m.type === "up" ? "#1E8449" : (m.type === "down" ? "#C0392B" : "#6B7280");
        const valTxt = r[k] >= 10000 ? (r[k] / 10000).toFixed(2) + "万" : Math.round(r[k]).toLocaleString("zh-CN");
        const topY = Math.max(26, y - 10);
        svg += `<text x="${x.toFixed(1)}" y="${(topY - 12).toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${mCol}">${m.txt}</text>`;
        svg += `<text x="${x.toFixed(1)}" y="${topY.toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#1F2937">¥${valTxt}</text>`;
      }
    });
  });

  const colW = rows.length > 1 ? plotW / (rows.length - 1) : plotW;
  rows.forEach((r, i) => {
    const x = sx(i);
    svg += `<text x="${x.toFixed(1)}" y="${h - 10}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#4B5563">${parseInt(r.month.slice(5), 10)}月</text>`;
    svg += `<line id="pt-guide-${i}" x1="${x.toFixed(1)}" y1="${padT}" x2="${x.toFixed(1)}" y2="${padT + plotH}" stroke="#9CA3AF" stroke-dasharray="3 3" opacity="0" />`;
    svg += `<rect class="pt-hit" data-idx="${i}" x="${(x - colW / 2).toFixed(1)}" y="${padT}" width="${colW.toFixed(1)}" height="${plotH}" fill="transparent" style="cursor:pointer;" />`;
  });

  document.getElementById("pt-svg").innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" style="display:block">${svg}</svg>`;
  document.getElementById("pt-focus-hint").textContent = isSingle
    ? `当前聚焦：${activePlats[0]}（节点上方已标金额与环比 %，再点卡片恢复全部）`
    : "点击平台卡片单线聚焦 · 悬停月份看全平台涨跌明细";

  const wrap = document.getElementById("pt-chart-wrap");
  const tt = document.getElementById("pt-tooltip");
  document.querySelectorAll(".pt-hit").forEach(el => {
    const idx = parseInt(el.dataset.idx, 10);
    el.addEventListener("mouseenter", () => {
      const g = document.getElementById(`pt-guide-${idx}`);
      if (g) g.setAttribute("opacity", "0.5");
      const r = rows[idx], prev = idx > 0 ? rows[idx - 1] : prevYearDec;
      const totM = calcPtMom(r.total, prev ? prev.total : null);
      const totColor = totM.type === "up" ? "#6EE7B7" : (totM.type === "down" ? "#FCA5A5" : "#D1D5DB");
      const lines = activePlats.map(k => {
        const m = calcPtMom(r[k], prev ? prev[k] : null);
        const mc = m.type === "up" ? "#6EE7B7" : (m.type === "down" ? "#FCA5A5" : "#9CA3AF");
        return `<div class="tt-row">
          <span style="display:inline-flex;align-items:center;gap:5px;"><i style="width:7px;height:7px;border-radius:50%;background:${chColor(k)};display:inline-block;"></i>${esc(k)}</span>
          <span><b>¥${fmtMoney(r[k])}</b> <span style="color:${mc};font-size:11px;">${m.txt}</span></span>
        </div>`;
      }).join("");
      tt.innerHTML = `<div class="tt-title">${r.month} · 合计 ¥${fmtMoney(r.total)} <span style="color:${totColor}">${totM.txt}</span></div>${lines}`;
      tt.style.display = "block";
    });
    el.addEventListener("mousemove", (e) => {
      const rect = wrap.getBoundingClientRect();
      let left = e.clientX - rect.left + wrap.scrollLeft + 14;
      if (left + 235 > wrap.scrollWidth) left = e.clientX - rect.left + wrap.scrollLeft - 240;
      tt.style.left = Math.max(8, left) + "px";
      tt.style.top = Math.max(8, e.clientY - rect.top - 16) + "px";
    });
    el.addEventListener("mouseleave", () => {
      const g = document.getElementById(`pt-guide-${idx}`);
      if (g) g.setAttribute("opacity", "0");
      tt.style.display = "none";
    });
  });

  // 4) 营业额 & 环比涨跌幅矩阵明细表
  document.getElementById("pt-tbl-head").innerHTML =
    `<th>月份</th>` +
    CHANNEL_ORDER.map(k => `<th class="num"><span style="display:inline-flex;align-items:center;gap:5px;"><i class="pt-dot" style="background:${chColor(k)}"></i>${esc(k)}</span></th>`).join("") +
    `<th class="num">月度总计</th>`;

  const bodyHtml = rows.map((r, i) => {
    const prev = i > 0 ? rows[i - 1] : prevYearDec;
    const tds = CHANNEL_ORDER.map(k => {
      const m = calcPtMom(r[k], prev ? prev[k] : null);
      return `<td class="num">
        <div><b>${r[k] > 0 ? "¥" + fmtMoney(r[k]) : "—"}</b></div>
        <div style="font-size:11px;">${ptMomSpan(m)}</div>
      </td>`;
    }).join("");
    const totM = calcPtMom(r.total, prev ? prev.total : null);
    return `<tr class="row-click" onclick="setPeriod('${r.month}')">
      <td><b>${r.month}</b></td>
      ${tds}
      <td class="num" style="background:#FAFAFB;">
        <div><b>¥${fmtMoney(r.total)}</b></div>
        <div style="font-size:11px;">${ptMomSpan(totM)}</div>
      </td>
    </tr>`;
  }).join("");

  const sumCells = CHANNEL_ORDER.map(k => {
    const s = rows.reduce((a, r) => a + (r[k] || 0), 0);
    return `<td class="num"><div>¥${fmtMoney(s)}</div><div style="font-size:11px;color:#6B7280;font-weight:500;">${(s / grandTotal * 100).toFixed(1)}%</div></td>`;
  }).join("");

  document.getElementById("pt-tbl-body").innerHTML = bodyHtml + `
    <tr class="row-strong">
      <td>${ptYear} 合计</td>
      ${sumCells}
      <td class="num"><div>¥${fmtMoney(grandTotal)}</div><div style="font-size:11px;color:#6B7280;font-weight:500;">100.0%</div></td>
    </tr>`;
}

init();
</script>
</body>
</html>
"""
