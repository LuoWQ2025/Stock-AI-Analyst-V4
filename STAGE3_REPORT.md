# 阶段3 开发报告：新闻链路重构（RSS_Raw_News + Collected_News，不回退）

日期：2026-01-13

## 1. 阶段目标回顾
阶段3目标是将新闻链路从旧字段 `Raw_News` 迁移到 **`RSS_Raw_News`（原始RSS结果）+ `Collected_News`（统一口径可消费新闻）**，并按计划要求 **不回退**：下游只能读取 `Collected_News`，即使为空也必须输出标准结构。

**Definition of Done（计划要求）**
- ✅ `RSS_Raw_Collector` 输出字段改为 `RSS_Raw_News`。
- ✅ 新增 `News_Collector` 输出 `Collected_News`，且 items 固定 schema：`news_time/title/summary/source` + 可选 `channels/url`。
- ✅ `Collected_News` 允许为空，但必须是标准结构（`count=0/items=[]/warnings/error?`）。

## 2. 变更摘要
### 2.1 契约收敛：移除旧字段，强制“不回退”
- `Context`：移除旧字段 `Raw_News`，保留并使用：
	- `RSS_Raw_News`（RSS 原始采集输出）
	- `Collected_News`（新闻统一结构输出）

对应文件：
- [core/schemas.py](core/schemas.py)

### 2.2 RSS Raw Collector：输出字段迁移到 `RSS_Raw_News`
- 将 RSS 采集器的输出从 `ctx.Raw_News` 调整为 `ctx.RSS_Raw_News`。
- 保持“标准 JSON”输出风格：`schema_version/queries/lookback_days/count/items/warnings/error?`。

对应文件：
- [collectors/rss_news_collector.py](collectors/rss_news_collector.py)

### 2.3 新增 News_Collector：汇总/清洗为 `Collected_News`
新增文件：
- [collectors/news_collector.py](collectors/news_collector.py)

**输入（从 Context 读取）**
- `RSS_Raw_News`（必选输入源，缺失视为空输入）
- `Raw_Flash_News`（可选输入源，当前未接入/None 也必须兼容）

**输出（写入 Context）**
- `Collected_News`

**固定 schema（items[*]）**
- 必选：`news_time/title/summary/source`
- 可选：`channels/url`

**关键实现点**
- 统一字段：支持从多种可能字段名归一（例如 `time/datetime/pub_time/headline/content/description/publisher`）。
- 去重：按 `title + source + news_time` 去重。
- 排序：按 `news_time` 倒序（尽量解析常见时间格式；解析失败保持稳定排序）。
- 空值容错：无输入/输入异常时也输出标准结构（`count=0/items=[]`），错误信息写入 `error`，并将异常摘要追加到 `ctx.errors`。

### 2.4 编排接入：Phase A 后串行调用 `news_collector`
- Phase A 并行 IO：保持 `tushare` + `rss_news` 并行。
- Phase A 结束后串行接入：`core_data_collector` → `kline_data_collector` → `news_collector`（阶段3仍先串行，降低排错难度）。

对应文件：
- [core/orchestrator.py](core/orchestrator.py)

### 2.5 下游消费迁移：聚合器/分析师/备份/文档全量迁移
- 聚合器：新闻输入从 `Raw_News` 迁移为 `Collected_News`（不回退）。
	- 对应文件：[core/aggregator.py](core/aggregator.py)
- 分析师 Agent：prompt 文案与降级拼接逻辑从 `Raw_News` 迁移为 `Collected_News`；元信息 `used_sources` 同步更新。
	- 对应文件：[agents/analyst_agent.py](agents/analyst_agent.py)
- 备份产物：备份文件从 `Raw_News.json` 迁移为 `RSS_Raw_News.json` + `Collected_News.json`。
	- 对应文件：[main.py](main.py)
- README：同步流程与字段说明，明确“下游只读 Collected_News，不回退旧字段”，并同步备份清单。
	- 对应文件：[README.md](README.md)

## 3. 验收与测试结果
### 3.1 静态检查
- 关键修改文件无 VS Code Problems（已在实现过程中完成问题扫描与修复）。

### 3.2 单元测试（pytest）
新增文件：
- [tests/test_stage3_news_collector.py](tests/test_stage3_news_collector.py)

覆盖点：
- `Collected_News` 在“无 RSS/无 Flash 输入”时仍输出标准结构（`count=0/items=[]`）。
- `Collected_News` 对 RSS items 进行归一化 + 去重。

最终结果：
- `pytest -q`：`13 passed`（存在 2 个历史 warning，与阶段3功能目标无关）。

## 4. 兼容性与风险评估
### 4.1 兼容性
- “不回退”通过契约收敛实现：`Context` 移除 `Raw_News`，避免出现隐式旧字段读取。
- `Collected_News` 允许为空结构，确保下游（聚合器/分析师 Agent）在“无权限/无数据/网络失败”情况下不崩溃。

### 4.2 风险点
- RSS 来源的时间字段格式多样：当前 `news_collector` 使用“尽力解析 + 稳定排序”策略；后续如需要更强一致性，可在 `rss_client` 侧统一格式化为 `YYYY-MM-DD HH:MM:SS`。
- Flash News 尚未正式接入：目前 `Raw_Flash_News` 作为可选输入源处理，后续接入时应确保其 items 字段能够映射到 `news_time/title/summary/source`。

## 5. 回滚策略
- 回滚到阶段2（恢复旧字段与消费逻辑）需要撤销本阶段的字段迁移与接入：
	- 修改：
		- [core/schemas.py](core/schemas.py)
		- [collectors/rss_news_collector.py](collectors/rss_news_collector.py)
		- [core/orchestrator.py](core/orchestrator.py)
		- [core/aggregator.py](core/aggregator.py)
		- [agents/analyst_agent.py](agents/analyst_agent.py)
		- [main.py](main.py)
		- [README.md](README.md)
	- 新增（可直接删除或不接入）：
		- [collectors/news_collector.py](collectors/news_collector.py)
		- [tests/test_stage3_news_collector.py](tests/test_stage3_news_collector.py)

备注：本阶段按“不回退”要求移除了 `Raw_News`，因此若要回滚到旧链路，必须同时恢复 `Context.Raw_News` 字段并恢复对应消费者读取点。

## 6. 下一步建议（进入阶段4/5）
- 阶段4：接入研报 Other Data（`Raw_Other_Data` → `Collected_Other_Data`），同样要求“允许空结构、不中断流水线”。
- 阶段5：收口到最终形态（Phase B 并行 + Aggregator 极简），并同步 smoke/README/备份清单。
