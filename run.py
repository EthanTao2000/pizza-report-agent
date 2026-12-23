"""至尊比萨 · 月度 / 年度报表 Agent

用法：
    .venv/bin/python run.py 2026-10                     # 生成 2026 年 10 月三件套（Excel + PDF + 仪表盘）
    .venv/bin/python run.py 2026                        # 生成 2026 年度经营总结三件套（Excel + PDF + 仪表盘）
    .venv/bin/python run.py 2026-10 --check             # 同时附上与手工利润表的核对
    .venv/bin/python run.py 2026-10 --format excel,html # 仅生成指定格式（excel / pdf / html）
"""
import argparse
import re
from pathlib import Path

import yaml

from agent.engine import Engine
from agent.loader import load
from agent.reconcile import reconcile
from agent.report_data import build_year_snapshot, list_pl_months
from agent.report_excel import build as build_excel
from agent.report_excel import build_year as build_year_excel
from agent.report_html import build_html
from agent.report_pdf import build_pdf, build_year_pdf
from agent.report_pwa import build_pwa

ROOT = Path(__file__).parent
ALL_FORMATS = ("excel", "pdf", "html", "pwa")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("period", help="月份（如 2026-10）或年份（如 2026）")
    ap.add_argument("--check", action="store_true", help="附加与手工利润表的核对")
    ap.add_argument(
        "--format",
        default="excel,pdf,html,pwa",
        help="输出格式，逗号分隔：excel,pdf,html,pwa（默认全部生成）",
    )
    args = ap.parse_args()
    formats = [f.strip().lower() for f in args.format.split(",") if f.strip()]
    invalid = [f for f in formats if f not in ALL_FORMATS]
    if invalid:
        ap.error(f"不支持的格式：{', '.join(invalid)}（可选：excel, pdf, html, pwa）")

    is_year = bool(re.match(r"^\d{4}$", args.period))
    is_month = bool(re.match(r"^\d{4}-\d{2}$", args.period))
    if not (is_year or is_month):
        ap.error("周期格式不正确：请输入月份（如 2026-10）或年份（如 2026）")

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    wb = load(ROOT / cfg["source_file"], cfg)
    eng = Engine(wb, cfg)

    if is_year:
        year = args.period
        yr_months = list_pl_months(eng, year=year)
        if not yr_months:
            ap.error(f"未找到 {year} 年完整可核算的月度数据（请检查营业额表与 config.yaml 房租摊销）")
        latest = yr_months[-1]
        rec = None
        if args.check:
            rec_months = sorted(k for k in wb.manual_pl if k.startswith(f"{year}-") and k <= latest)
            rec = reconcile(eng, rec_months)

        prefix = ROOT / "output" / f"{cfg['store_name']}_{year}年度"
        snap = build_year_snapshot(eng, year, yr_months)

        if "excel" in formats:
            out_xlsx = Path(f"{prefix}经营报告.xlsx")
            build_year_excel(eng, year, yr_months, out_xlsx, rec)
            print(f"已生成 Excel：{out_xlsx}")

        if "html" in formats:
            out_html = Path(f"{prefix}经营仪表盘.html")
            build_html(eng, latest, out_html, rec, default_key=f"{year}-ALL")
            print(f"已生成 仪表盘：{out_html}")

        if "pdf" in formats:
            out_pdf = Path(f"{prefix}经营报告.pdf")
            build_year_pdf(eng, year, yr_months, out_pdf)
            print(f"已生成 PDF  ：{out_pdf}")

        if "pwa" in formats:
            out_pwa = ROOT / "pwa"
            pwa_res = build_pwa(eng, latest, out_pwa, rec, default_key=f"{year}-ALL")
            mode = "AES-256 加密" if pwa_res.get("_pwa_encrypted") else "未加密"
            print(f"已更新 PWA  ：{out_pwa}（{mode}）")

        print(
            f"{snap['period_label']}（{snap['period_range']}）｜营业额 {snap['revenue_total']:,.0f}｜"
            f"毛利率 {snap['gross_margin']:.1%}｜净利润 {snap['net']:,.0f}｜净利率 {snap['net_margin']:.1%}"
        )
        for chk in snap["checks"]:
            print(f"  [{chk['level']}] {chk['msg']}")
        return

    # 单月模式
    rec = None
    if args.check:
        months = sorted(k for k in wb.manual_pl if k <= args.period)
        rec = reconcile(eng, months)

    y, m = args.period.split("-")
    prefix = ROOT / "output" / f"{cfg['store_name']}_{y}年{int(m)}月"
    res = eng.pl(args.period)

    if "excel" in formats:
        out_xlsx = Path(f"{prefix}经营月报.xlsx")
        build_excel(eng, args.period, out_xlsx, rec)
        print(f"已生成 Excel：{out_xlsx}")

    if "html" in formats:
        out_html = Path(f"{prefix}经营仪表盘.html")
        build_html(eng, args.period, out_html, rec)
        print(f"已生成 仪表盘：{out_html}")

    if "pdf" in formats:
        out_pdf = Path(f"{prefix}经营月报.pdf")
        build_pdf(eng, args.period, out_pdf)
        print(f"已生成 PDF  ：{out_pdf}")

    if "pwa" in formats:
        out_pwa = ROOT / "pwa"
        pwa_res = build_pwa(eng, args.period, out_pwa, rec)
        mode = "AES-256 加密" if pwa_res.get("_pwa_encrypted") else "未加密"
        print(f"已更新 PWA  ：{out_pwa}（{mode}）")

    print(
        f"营业额 {res['revenue_total']:,.0f}｜毛利率 {res['gross_margin']:.1%}｜"
        f"净利润 {res['net']:,.0f}｜净利率 {res['net_margin']:.1%}"
    )
    for level, msg in res["checks"]:
        print(f"  [{level}] {msg}")


if __name__ == "__main__":
    main()
