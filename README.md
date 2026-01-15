# STOCK_MULTI_AGENT（StockAgent）

一个面向 A 股个股“复盘 / 研究摘要”的多 Agent 流水线。

## 复制即跑（打开就能用）

Windows PowerShell：

```powershell
cd "C:\Users\luowe\Desktop\GenAI\stock_multi_agent_V3 Beta"
pip install -r requirements.txt

# 二选一：推荐用 .env；或临时在当前终端设置环境变量
# $env:TUSHARE_TOKEN = "你的token"
# $env:DASHSCOPE_API_KEY = "你的key"

# 单票（最小可运行，不传图）
python main.py --stock_name "润泽科技" --stock_code "300442.SZ" --end_date "20260108" --model_profile deepseek-chat
# 传图
 python main.py --stock_name "金房能源" --stock_code "001210.SZ" --end_date "20260108" --model_profile qwen-qvq

# 批量（CSV）
# python main.py --create-template
# python main.py --batch "inputs\batch_config_260105.csv" --max-concurrent 3
```

macOS/Linux bash：

```bash
pip install -r requirements.txt

# 单票（最小可运行，不传图）
python main.py --stock_name "润泽科技" --stock_code "300442.SZ" --end_date "20260108" --model_profile deepseek-chat

# 批量（CSV）
# python main.py --create-template
# python main.py --batch inputs/batch_config_260105.csv --max-concurrent 3
```

- 并行采集（Phase A）：Tushare 7 类 Raw（区间数据/K线/快讯/研报）+ RSS Raw 新闻
- 并行加工（Phase B）：把 Raw 加工成分析师可用的 `Analyst_Aligned_10D`、`KLine_Fitting_Data`、`Collected_News`、`Collected_Other_Data`
- 硬证据提取：用纯 Python 从 `KLine_Fitting_Data` 提炼 `KLineDataKeyPoints`
- 多模态/文本研判：KeyPoint Agent（可用图也可缺图）输出 `Raw_KeyPoint_Analysis`；极简聚合器打包输入后，Analyst Agent 输出内部复盘稿 `Raw_Market_Analysis`
- 合规发布：合规 Agent 输出可公开发布版本 `Market_Analysis.final_text`（带免责声明）

当前端到端流程（编排器逻辑）：
`Phase A: Tushare + RSS(并行)` → `Phase B: core/kline/news/other(并行)` → `DataKeyPointExtractor` → `KeyPointAgent` → `DataAggregator` → `AnalystAgent` → `ComplianceAgent`

项目的核心是共享上下文 `Context`（相当于共享内存）：各模块只读写 `ctx`，最终将对外版本写入 `outputs/`，并把全量中间产物备份到 `Backup/`。

---

## 输入指南（最常用）

### 单票输入（命令行）

最小可运行（不传图；如 `inputs/` 中存在符合命名规范的图片，会自动查找使用）：

```bash
python main.py \
	--stock_name "润泽科技" \
	--stock_code "300442.SZ" \
	--end_date "20260108" \
	--model_profile deepseek-chat
```

显式传入三张图（更稳定；适合使用支持 vision 的 `model_profile`）：

```bash
python main.py \
	--stock_name "贵州茅台" \
	--stock_code "600519.SH" \
	--end_date "2025-12-29" \
	--model_profile qwen-qvq \
	--day_Line inputs/600519_20251229_day.png \
	--5days_Line inputs/600519_20251229_5days.png \
	--120days_KLine inputs/600519_20251229_120days.png
```

### CSV 批量输入

生成模板：

```bash
python main.py --create-template
```

批量运行（按行处理；可通过 `--max-concurrent` 控制并发）：

```bash
python main.py --batch inputs/batch_config_260105.csv --max-concurrent 3
```

CSV 列（示例见 `core/batch_utils.py`）：

```text
stock_code,stock_name,end_date,news_lookback_days,tushare_lookback_trading_days,tushare_flash_news_lookback_days
600519.SH,贵州茅台,20251230,30,14,30
```

### 参数说明（必填 / 可选）

必填参数（单票模式）：

- `--stock_name`：股票中文名（用于新闻查询、备份目录命名）
- `--stock_code`：如 `600519.SH` / `300442.SZ`（Tushare 的 `ts_code`）
- `--end_date`：复盘日期，支持 `YYYY-MM-DD` 或 `YYYYMMDD`

可选参数（单票/批量通用，若 CSV 中提供则优先使用 CSV）：

- `--model_profile`：模型配置名（默认 `qwen-qvq`）
	- 常用：`qwen-qvq`（支持图片）、`deepseek-chat`（纯文本）
- `--news_lookback_days`：新闻回看天数（默认 30）
- `--tushare_lookback_trading_days`：对齐输出保留最近 N 个交易日（默认 14）
- `--tushare_flash_news_lookback_days`：Tushare 快讯回看天数（默认 30）

可选参数（批量模式）：

- `--batch`：批量 CSV 路径
- `--max-concurrent`：批量最大并发（默认 3）

可选参数（图片输入，单票模式）：

- `--day_Line`：分时图路径
- `--5days_Line`：5 日图路径
- `--120days_KLine`：120 日图路径

图片自动查找规则与命名规范见下文“2.3 单只股票运行”。

---

## 1. 项目结构

```text
main.py
README.md
requirements.txt

agents/
	analyst_agent.py            # 多模态：综合研判（内部稿 Raw_Market_Analysis）
	compliance_agent.py         # 文本：合规改写（对外稿 Market_Analysis）
	kline_keypoints_agent.py    # 多模态：识别K线关键点（Raw_KeyPoint_Analysis）

clients/
	qwen_vl_client.py           # DashScope/Qwen 多模态调用封装
	rss_client.py               # Google News RSS 解析与清洗
	tushare_client.py           # Tushare Pro API 调用封装

collectors/
	rss_news_collector.py       # RSS 抓取 + 去重 + 过滤
	tushare_collector.py        # Tushare：7 类 Raw 输出（两类 range + 三类 Raw_Kline + Raw_Flash_News + Raw_Other_Data）
	core_data_collector.py      # Pure：Raw_Tushare_*_Range → Analyst_Aligned_10D
	kline_data_collector.py     # Pure：Raw_Kline_* → KLine_Fitting_Data
	news_collector.py           # Pure：RSS_Raw_News + Raw_Flash_News → Collected_News
	other_data_collector.py     # Pure：Raw_Other_Data → Collected_Other_Data

core/
	batch_utils.py              # CSV批量配置加载/模板生成
	aggregator.py               # 数据聚合器：标准化三路输入（输出 AggregatedData）
	io_utils.py                 # 输出/备份/命名工具
	LLM_router.py               # LLM 路由层：按 model_profile 自动选择供应商/是否使用图片
	orchestrator.py             # 编排器：并行/串行调度各模块
	schemas.py                  # InputPayload / Context 数据结构（字段权威来源）

extractors/
	data_keypoint_extractor.py  # 纯 Python：提取硬证据（KLineDataKeyPoints/KLine_Fitting_Data）

inputs/                       # 可选：K线图片（支持自动命名查找）
outputs/                      # 对外发布稿（Markdown，来自 Market_Analysis.final_text）
Backup/                       # 每次运行的全量备份（JSON + 图片 + Markdown）

tests/
	test_kline_keypoints.py     # 仅跑K线关键点Agent的快速测试
	tushare_json_output_smoke.py# Tushare range + 对齐输出的 smoke script
```

---

## 2. 快速开始

### 2.1 安装依赖

```bash
pip install -r requirements.txt
```

### 2.2 配置环境变量（.env）

在项目根目录创建 `.env`：

```ini
# DashScope / 通义千问（多模态）
DASHSCOPE_API_KEY=你的key

# Tushare Pro
TUSHARE_TOKEN=你的token
```

说明：

- 程序入口 `main.py` 会 `load_dotenv()` 自动读取根目录 `.env`。
- LLM 调用统一走 `core/LLM_router.py`：会根据 `--model_profile` 选择 deepseek/qwen 等，并根据模型能力自动决定是否使用图片。

### 2.3 单只股票运行

方式 A：显式传入三张图（推荐，最稳定）

```bash
python main.py \
	--stock_name "贵州茅台" \
	--stock_code "600519.SH" \
	--end_date "2025-12-29" \
	--model_profile qwen-qvq \
	--day_Line inputs/600519_20251229_day.png \
	--5days_Line inputs/600519_20251229_5days.png \
	--120days_KLine inputs/600519_20251229_120days.png
```

方式 B：不传图，依赖自动查找（文件命名必须符合规范）

- 自动查找逻辑在 `core/schemas.py: InputPayload.auto_find_images()`
- 命名规范：`inputs/{股票纯代码}_{YYYYMMDD}_{周期}.{png|jpg}`
	- `{股票纯代码}`：`600519.SH` → `600519`
	- `{周期}`：`day` / `5days` / `120days`
	- 日期会把 `YYYY-MM-DD` 标准化为 `YYYYMMDD`

```bash
python main.py \
	--stock_name "贵州茅台" \
	--stock_code "600519.SH" \
	--end_date "2025-12-29" \
	--model_profile deepseek-chat
```

可选参数：

- `--model_profile`：模型配置名（默认 `qwen-qvq`）
	- 常用：`qwen-qvq`（支持图片，适合 KeyPoint/Analyst 多模态）、`deepseek-chat`（纯文本，缺图也能跑通）
	- 系统会根据模型能力自动决定是否使用图片：非 vision 模型会忽略图片；vision 模型在缺图时会自动降级为纯文本
- `--news_lookback_days`：新闻回看天数（默认 30）
- `--tushare_lookback_trading_days`：保留多少个“最近交易日”的对齐数据（默认 10，上限由数据实际返回决定）
- `--max-concurrent`：批量模式最大并发（默认 3）

### 2.4 批量运行（CSV）

创建模板：

```bash
python main.py --create-template
```

批量处理：

```bash
python main.py --batch inputs/batch_config_260105.csv --max-concurrent 3
```

CSV 格式（见 `core/batch_utils.py`）：

```text
stock_code,stock_name,end_date,model_profile,news_lookback_days,tushare_lookback_trading_days,tushare_flash_news_lookback_days
600519.SH,贵州茅台,20251230,qwen-qvq,30,14,30
```

---

## 3. 端到端流程（输入 → 中间态 → 输出）

编排器入口：`core/orchestrator.py: run_pipeline(ctx)`

### 3.1 流程顺序

1) Phase A（并行，外部 IO，`asyncio.gather`）
	 - `collectors/tushare_collector.py` → 各类 Raw（Range/K线/Flash/研报等）
	 - `collectors/rss_news_collector.py` → `ctx.RSS_Raw_News`
2) Phase B（并行，纯加工，`asyncio.gather`）
	 - `collectors/core_data_collector.py` → `ctx.Analyst_Aligned_10D`
	 - `collectors/kline_data_collector.py` → `ctx.KLine_Fitting_Data`
	 - `collectors/news_collector.py` → `ctx.Collected_News`
	 - `collectors/other_data_collector.py` → `ctx.Collected_Other_Data`
3) Phase C（串行，依赖链 + LLM）
	 - `extractors/data_keypoint_extractor.py` → `ctx.KLineDataKeyPoints`
	 - `agents/kline_keypoints_agent.py` → `ctx.Raw_KeyPoint_Analysis`（同时会记录 KeyPoint Agent 的输入备份）
	 - `core/aggregator.py` → `ctx.AggregatedData`（极简打包）
	 - `agents/analyst_agent.py` → `ctx.Raw_Market_Analysis`
	 - `agents/compliance_agent.py` → `ctx.Market_Analysis`

### 3.2 错误处理策略

- 并行与串行每一步都通过 `_safe_run()` 包裹：异常会写入 `ctx.errors`，尽量不中断整条流水线。
- 但要注意：若多模态阶段图片缺失/不可用，相关输出可能为空或带 `error`（详见 `ctx.errors` 与备份文件）。

---

## 4. 核心字段与数据契约（以源码为准）

字段权威来源：`core/schemas.py`。

### 4.1 输入：InputPayload

- `stock_name`：中文名（用于新闻查询、备份目录命名）
- `stock_code`：如 `600519.SH`（Tushare 的 `ts_code`；RSS 也会取纯代码 `600519`）
- `end_date`：复盘日期（支持 `YYYY-MM-DD` / `YYYYMMDD`）
- 图片（可为空，但多模态阶段需要真实存在的文件路径）：
	- `day_Line`
	- `5days_Line`：对外字段名；内部属性名为 `five_days_Line`
	- `120days_KLine`：对外字段名；内部属性名为 `one_twenty_days_KLine`
- `news_lookback_days`：新闻回看天数，默认 30
- `tushare_lookback_trading_days`：对齐输出保留最近 N 个交易日，默认 14
- `tushare_flash_news_lookback_days`：Tushare 快讯回看天数（自然日），默认 30

### 4.2 输出：Context（按阶段）

`Context` 是整个系统的数据总线，核心字段如下：

#### A) K线关键点（多模态）→ `ctx.Raw_KeyPoint_Analysis`

来源：`agents/kline_keypoints_agent.py`

顶层结构（dict）：

- `schema_version`: "1.0"
- `agent`: "KeyPointAnalyst"
- `model`: "qvq-max-latest"
- `inputs`: `{ stock_name, stock_code, end_date, images: {day_Line, 5days_Line, 120days_KLine} }`
- `generated_at`: "YYYY-MM-DD HH:MM:SS"
- `raw_text`: 模型返回的原始文本（按 prompt 期望为“严格 JSON 字符串”）
- `meta`: `{ region, stream, images_count, parse_error }`
- `error`: 异常字符串或 `None`

说明：本项目目前“保留原文，不强制 parse JSON”；如果你后续需要稳定结构化消费，建议新增“去代码块 + JSON parse + 校验”。

#### B) 新闻（RSS 原始）→ `ctx.RSS_Raw_News`

来源：`collectors/rss_news_collector.py`（底层解析见 `clients/rss_client.py`）

顶层结构（dict）：

- `schema_version`: "1.0"
- `queries`: `[stock_name, stock_code纯数字]`
- `lookback_days`: int
- `count`: int
- `items`: list[news]

`items[]` 单条新闻字段（固定 4 个）：

- `news_time`: "YYYY-MM-DD HH:MM:SS"
- `title`: str
- `summary`: str（去 HTML + 截断）
- `source`: str

去重规则：`title + source + news_time`。同时会过滤雪球来源（`source` 包含 “雪球/xueqiu”）。

#### C) 新闻（Collected）→ `ctx.Collected_News`

来源：`collectors/news_collector.py`

顶层结构（dict）：

- `schema_version`: "1.0"
- `lookback_days`: int
- `count`: int
- `items`: list[news]
- `warnings`: list[str]

说明：下游（聚合器/分析师 Agent）只读取 `Collected_News`，不回退旧字段。

#### D) Tushare（区间拉取 + 对齐）

来源：`collectors/tushare_collector.py`（底层 API 调用见 `clients/tushare_client.py`）

这个 collector 会在“自然日回看 25 天”的区间内拉取两类数据，并裁剪保留“最近 N 个交易日”的 records：

1) `ctx.Raw_Tushare_Daily_Basic_Range`
	 - `api_name`: "daily_basic"
	 - `request_params`: `{ start_date, end_date, lookback_calendar_days: 25, max_trading_days: N }`
	 - `fields`: 固定字段串（见 `collectors/tushare_collector.py: DAILY_BASIC_FIELDS`）
	 - `records`: list[dict]（trade_date 升序，长度 <= N）

2) `ctx.Raw_Tushare_Stk_Factor_Pro_Range`
	 - `api_name`: "stk_factor_pro"
	 - 其余结构类似（字段串见 `STK_FACTOR_PRO_FIELDS`）


3) K线 Raw（用于后续拟合/硬证据/复现；分钟线可能因权限缺失为空）：
	 - `ctx.Raw_Kline_Intraday_30min`
	 - `ctx.Raw_Kline_5days_1hour`
	 - `ctx.Raw_Kline_120days_daily`

4) 快讯 Raw（best-effort，可能为空）：`ctx.Raw_Flash_News`

5) 给分析师使用的对齐数据：`ctx.Analyst_Aligned_10D`（由 `collectors/core_data_collector.py` 从 Raw range 生成）
	 - `trade_dates`: list[str]（YYYYMMDD）
	 - `rows`: list[{ trade_date, daily_basic, stk_factor_pro }]
		 - `daily_basic`：来自 daily_basic 的裁剪版（去掉 `ts_code/turnover_rate/turnover_rate_f`）
		 - `stk_factor_pro`：可为 `null`（缺失时），并去掉 `ts_code`
	 - `warnings`: 例如 `获取信息不足10条`

#### D) 分析师内部复盘（多模态）→ `ctx.Raw_Market_Analysis`

来源：`agents/analyst_agent.py`

顶层结构（dict）：

- `schema_version`: "1.0"
- `agent`: "AnalystAgent"
- `model`: "qvq-max-latest"
- `inputs.used_sources`: `[
		"AggregatedData"
	]`（默认）
- `generated_at`: "YYYY-MM-DD HH:MM:SS"
- `raw_text`: 模型返回原文（内部稿）
- `error`: 异常字符串或 `None`

#### E) 合规对外稿（文本）→ `ctx.Market_Analysis`

来源：`agents/compliance_agent.py`

顶层结构（dict）：

- `schema_version`: "1.0"
- `agent`: "ComplianceAgent"
- `model`: "qvq-max-latest"
- `generated_at`: "YYYY-MM-DD HH:MM:SS"
- `final_text`: 对外文本（按 prompt 要求末尾应含免责声明）
- `error`: 异常字符串或 `None`

---

## 5. 输出文件（outputs/ 与 Backup/）

### 5.1 对外输出（outputs/）

由 `main.py` 写入 Markdown 文件，内容取值顺序为：

1) `ctx.Market_Analysis.final_text`（优先）
2) 若无，则回退 `ctx.Raw_Market_Analysis.raw_text`
3) 若仍无，则写入兜底文本：`No final text generated...`

文件名规则（`core/io_utils.py: make_default_filename`）：

`{YYYYMMDD}_{stock_code}_{HHMMSS}.md`

### 5.2 全量备份（Backup/）

每次运行会创建目录（`core/io_utils.py: make_backup_dir`）：

`Backup/{YYMMDD-HHMM}_{stock_name}/`

备份文件统一带前缀（`core/io_utils.py: save_json_with_prefix/copy_with_prefix`）：

`{股票纯代码}_{YYMMDD-HHMM}_{原始文件名}`

会写入（视阶段是否产出而定）：

- `{code}_{ts}_RSS_Raw_News.json`
- `{code}_{ts}_Collected_News.json`
- `{code}_{ts}_Raw_Flash_News.json`
- `{code}_{ts}_Raw_Tushare_Daily_Basic_Range.json`
- `{code}_{ts}_Raw_Tushare_Stk_Factor_Pro_Range.json`
- `{code}_{ts}_Raw_Kline_Intraday_30min.json`
- `{code}_{ts}_Raw_Kline_5days_1hour.json`
- `{code}_{ts}_Raw_Kline_120days_daily.json`
- `{code}_{ts}_Raw_Other_Data.json`
- `{code}_{ts}_Collected_Other_Data.json`
- `{code}_{ts}_Analyst_Aligned_10D.json`
- `{code}_{ts}_KLine_Fitting_Data.json`
- `{code}_{ts}_KLineDataKeyPoints.json`
- `{code}_{ts}_AggregatedData.json`
- `{code}_{ts}_Raw_KeyPoint_Analysis.json` + `{code}_{ts}_Raw_KeyPoint_Analysis.md`
- `{code}_{ts}_InputContent_kline_keypoints_agent.json`
- `{code}_{ts}_Raw_Market_Analysis.json` + `{code}_{ts}_Raw_Market_Analysis.md`
- `{code}_{ts}_Market_Analysis.json` + `{code}_{ts}_Market_Analysis.md`
- 若存在输入图片，也会复制为：`{code}_{ts}_{原图片文件名}`

Markdown 备份格式：带 YAML 头（`model` / `generated_at`）+ 正文（默认优先 `final_text`，其次 `raw_text`）。

---

## 6. 开发建议（基于当前代码最重要的约束）

- 你后续若要“强结构化”关键点输出：在 `agents/kline_keypoints_agent.py` 内对 `result["text"]` 做清洗与 JSON parse，并把 parse 结果单独写入字段（例如 `parsed_json`），同时保留 `raw_text` 便于回溯。
- 你后续若要“缺图也能跑并产出可用结果”：需要在 `agents/kline_keypoints_agent.py` / `agents/analyst_agent.py` 中过滤掉 `None`/不存在的图片路径，并在 prompt 中声明“缺失图像”。

---

## 7. 常用自检脚本

- 仅测试 K 线关键点 Agent：

```bash
python tests/test_kline_keypoints.py
```

说明：该脚本默认读取 `inputs/day.png`、`inputs/5days.png`、`inputs/120days.png`（可按你的本地图片路径自行修改）。

- Tushare 输出 smoke（写入 `outputs/tushare_test/`）：

```bash
python tests/tushare_json_output_smoke.py \
	--stock_name "贵州茅台" \
	--stock_code "600519.SH" \
	--end_date "2025-12-30" \
	--lookback_days 10
```

- 备份工具函数自检（会在 `Backup/` 下生成测试目录与文件）：

```bash
python tests/test_backup_utils.py
```

