# 至尊比萨 · 月度报表 Agent

## 每月使用流程
### 方式一：双击快捷运行（最省事）
1. 照常在记账 Excel 里录入：「营业额」表（平台数据）、「出账」流水、「26年库存」盘点，并复制到 `data/raw/`
2. 如果本月付了新房租或有特殊收支，更新 `config.yaml` 里的 `rent_schedule` / `adjustments`
3. 直接双击项目根目录的 **`生成月报.command`**，按提示解密并输入月份（如 `2026-11`），自动生成三件套并打开 `output/` 与网页仪表盘

### 方式二：命令行 / 在 Antigravity 新对话里直接说
- 已注册全局 Skill `pizza-report`，在任意新对话中直接说「帮我生成至尊比萨 2026-11 经营月报」即可自动调用。
- 或手动在终端运行：
  - 解密：`.venv/bin/python decrypt.py`
  - 一键生成月报三件套（Excel 月报 + PDF 报告 + 网页仪表盘）：`.venv/bin/python run.py 2026-11`（加 `--check` 附带手工利润表核对；加 `--format excel,html` 可按需只出部分格式）
  - 一键生成年度报告三件套（如 2026 年度汇总 Excel + PDF + 仪表盘）：`.venv/bin/python run.py 2026`
- 打开 `output/` 里的报表，先看「提醒与异常预警」

## 工资口径（已在 `config.yaml` 固化）
- 老板娘工资每月固定计入 `5,000` 元（流水里备注「娟秀」的转账不重复计入人工）
- 员工工资按实付统计；月初（1–10 号，涵盖张阿姨当月 28 日至次月 5 日及历史员工次月发薪）支付的整月工资自动归入上个月人工成本
- 无备注且金额 ≥ `5,000` 的工资类支出自动按「老板自取」统计（不计入人工）

## 目录
- `config.yaml`：渠道、科目映射、房租摊销、工资规则、预警线
- `agent/loader.py`：读取 Excel；`agent/engine.py`：计算；`agent/insights.py`：经营解读；`agent/report_data.py`：报表公共数据；`agent/charts_svg.py`：矢量图表
- `agent/report_excel.py`：Excel 月报；`agent/report_pdf.py`：A4 PDF 报告；`agent/report_html.py`：离线交互网页仪表盘
- `data/decrypted/`：解密后的副本（无密码，注意保管）
