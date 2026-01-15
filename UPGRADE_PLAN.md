# 升级开发计划（分阶段、可回滚）

目标：把现有流水线升级为 **Raw采集（外部IO）** + **并行加工Collector（纯加工）** + **串行 LLM/合规** 的形态。

核心原则：
- **契约先行**：先把 `InputPayload/Context` 字段定义好，再动编排与实现。
- **单一职责**：采集模块只做调用/输出 Raw；加工模块只做数据加工/组装。
- **允许空值**：分钟线、快讯、研报可能无权限/无数据，必须输出“空结构 JSON”，下游不崩。
- **分阶段验证**：每阶段都有可执行的验收脚本/检查项，出错能快速定位。

---

## 0. 目标架构（最终形态）

### 0.1 Pipeline 编排
- Phase A（并行，外部 IO）
  - `Tushare_Raw_Collector`（7类调用，输出 Raw）
  - `RSS_Raw_Collector`（输出 `RSS_Raw_News`）
- Phase B（并行，纯加工）
  - `Core_Data_Collector` → `Analyst_Aligned_10D`
  - `KLine_Data_Collector` → `KLine_Fitting_Data`
  - `News_Collector` → `Collected_News`
  - `Other_Data_Collector` → `Collected_Other_Data`
- Phase C（串行，依赖链 + LLM）
  - `DataKeyPointExtractor` → `KLineDataKeyPoints`
  - `KeyPointAgent` → `Raw_KeyPoint_Analysis`
  - `Aggregator`（极简）→ `AggregatedData`
  - `AnalystAgent` → `Raw_Market_Analysis`
  - `ComplianceAgent` → `Market_Analysis`

### 0.2 关键字段契约（最终）

#### ctx.input（输入）
- `news_lookback_days: int = 30`
- `tushare_lookback_trading_days: int = 14`（默认从10改14）
- `tushare_flash_news_lookback_days: int = 30`（新增，与新闻一致）

#### ctx（总线 Context）核心字段
- Raw（采集输出）
  - `Raw_Tushare_Daily_Basic_Range`
  - `Raw_Tushare_Stk_Factor_Pro_Range`
  - `Raw_Kline_Intraday_30min`
  - `Raw_Kline_5days_1hour`
  - `Raw_Kline_120days_daily`
  - `Raw_Flash_News`
  - `Raw_Other_Data`
  - `RSS_Raw_News`
- 加工（Collector输出）
  - `Analyst_Aligned_10D`
  - `KLine_Fitting_Data`
  - `Collected_News`
  - `Collected_Other_Data`
- LLM/下游
  - `KLineDataKeyPoints`
  - `Raw_KeyPoint_Analysis`
  - `AggregatedData`
  - `Raw_Market_Analysis`
  - `Market_Analysis`

#### 删除字段
- `Raw_Tushare_Daily_Data`：删除（不生成、不在 Context 声明、不备份）。

---

## 1. 阶段化开发计划

> 说明：每个阶段都要求“可运行”，并且至少能在 `Backup/` 生成对应 JSON 产物（即使为空结构）。

监督建议（适用于所有阶段）：
- 每个阶段结束都要在 `Backup/` 里检查“新增/变更字段”是否存在且为标准 JSON（哪怕 `count=0/items=[]`）。
- 每次改动后优先跑一次“单票最小可运行”（不传图也可以），再决定是否跑批量。
- 不要跨阶段一次性合并太多改动；一旦验收失败，先回滚到阶段边界再定位。

### 阶段1：契约与入口参数（最小改动，先跑通）
**目标**：先把字段与默认值准备好，不引入新业务逻辑。

> 注释说明（监督/控制要点）
> - 这是“地基阶段”：只改字段定义与参数透传，不应改变流水线执行路径。
> - 重点关注“Pydantic 构造是否成功”“CLI/CSV 是否能把新字段正确传入 ctx.input”。
> - 任何业务逻辑变化都应推迟到阶段2之后，否则出错难定位。

**需要实现的结果（Definition of Done）**
- `InputPayload` 默认值生效：未传参时 `tushare_lookback_trading_days=14`、`tushare_flash_news_lookback_days=30`。
- `Context` 能包含新增字段（即使暂时一直为 `None`），并且不再包含 `Raw_Tushare_Daily_Data`。
- CLI 与 CSV 入口能传入 `tushare_flash_news_lookback_days`。

**注意事项（常见坑）**
- `InputPayload` 使用了 Pydantic alias（例如 `5days_Line`），新增字段不要引入冲突命名。
- 删除 `Raw_Tushare_Daily_Data` 后，要确保所有引用点都同步移除（collector/备份/tests/README）。
- 仅此阶段不要求新增备份字段；但不能因为 schema 改动导致现有备份/输出崩。

**改动范围**
- [core/schemas.py](core/schemas.py)
  - `InputPayload.tushare_lookback_trading_days` 默认 10 → 14
  - 新增 `InputPayload.tushare_flash_news_lookback_days` 默认 30
  - `Context`：新增字段（`RSS_Raw_News/Collected_News/Raw_Flash_News/.../Raw_Kline_*`）
  - 删除 `Context.Raw_Tushare_Daily_Data`
- [main.py](main.py)
  - CLI 新增 `--tushare_flash_news_lookback_days`（默认 30）
  - 透传给 `InputPayload`
- [core/batch_utils.py](core/batch_utils.py)
  - CSV 模板新增列：`tushare_flash_news_lookback_days`
  - 默认值同步（lookback 14 / flash 30）

**验收标准**
- `python main.py --stock_name ... --stock_code ... --end_date ...` 仍能启动并产出 outputs（即使中间为空）。
- `Context` 能正确构造（Pydantic不报错）。

**验收检查清单（建议逐条勾选）**
- 运行时打印/调试确认 `ctx.input.tushare_lookback_trading_days` 默认确为 14。
- `--tushare_flash_news_lookback_days 30` 能通过 CLI 进入 `InputPayload`。
- CSV 模板包含 `tushare_flash_news_lookback_days` 列，且缺省情况下不报错。

**回滚策略**
- 仅修改 schema/CLI；回滚只需撤销这些文件改动。

---

### 阶段2：拆分加工 Collector（先串行接入，降低排错难度）
**目标**：先把“对齐”和“K线拟合组装”从 `tushare_collector` 移出去，但先按串行编排接入，便于排错。

> 注释说明（监督/控制要点）
> - 本阶段的关键是“职责边界”开始形成：新 collector 负责加工，但整体仍保持串行，便于定位问题。
> - 允许暂时存在“旧字段/旧逻辑与新逻辑共存”，但要明确：最终以新 collector 的输出为准。

**需要实现的结果（Definition of Done）**
- 新增的 `Core_Data_Collector` 能稳定产出 `Analyst_Aligned_10D`（结构与现有一致）。
- 新增的 `KLine_Data_Collector` 能稳定产出 `KLine_Fitting_Data`（结构与现有一致）。
- `DataKeyPointExtractor` 输入不变（仍从 `KLine_Fitting_Data` 读取），整条链路可跑通。

**注意事项（常见坑）**
- 结构一致性比“算法一致性”更重要：先保证字段名/层级/类型与现有消费者兼容。
- 分钟线为空是常态：`KLine_Fitting_Data` 必须仍输出标准结构，并把原因写入 `warnings`。
- 若阶段2仍让新 collector 读取旧字段（过渡方案），要在计划里标注“阶段5要删除旧字段输入”。

**新增文件**
- `collectors/core_data_collector.py`
  - 输入：`Raw_Tushare_Daily_Basic_Range/Raw_Tushare_Stk_Factor_Pro_Range`
  - 输出：`Analyst_Aligned_10D`
- `collectors/kline_data_collector.py`
  - 输入：`Raw_Kline_*`
  - 输出：`KLine_Fitting_Data`（结构保持与现有一致）

**改动文件**
- [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - 仍临时保留旧逻辑，但逐步迁移“对齐/拟合组装”到新 collector（阶段2可以先让新 collector 从旧字段读，或先补齐 Raw_Kline_* 输出）。
- [core/orchestrator.py](core/orchestrator.py)
  - Phase A 后串行调用：`core_data_collector`、`kline_data_collector`

**验收标准**
- `Analyst_Aligned_10D` 与 `KLine_Fitting_Data` 在备份中存在且结构正确。
- `DataKeyPointExtractor` 与 `KeyPointAgent` 能继续跑（即使分钟线为空）。

**验收检查清单（建议逐条勾选）**
- `Analyst_Aligned_10D.rows` 长度不超过 14，且 `trade_dates` 升序。
- `KLine_Fitting_Data` 三个分段都存在（intraday/5days/120days），即使 `records` 为空也要有 `count=0`。
- `ctx.errors` 不应因为“分钟线为空/权限不足”大量堆积为致命错误（允许 warnings）。

**回滚策略**
- Orchestrator 恢复到旧顺序；新文件保留也不影响。

---

### 阶段3：新闻链路重构（RSS_Raw_News + Collected_News，不回退）
**目标**：新闻统一为 `Collected_News`，schema 固定；允许为空但必须是标准结构。

> 注释说明（监督/控制要点）
> - 这是“契约变更敏感阶段”：字段名从 `Raw_News` 迁移到 `RSS_Raw_News/Collected_News`。
> - 你已要求“不回退”：因此 `Collected_News` 就算为空也要输出标准 JSON，不能让下游去读旧字段。

**需要实现的结果（Definition of Done）**
- `RSS_Raw_Collector` 输出字段改为 `RSS_Raw_News`。
- `News_Collector` 输出 `Collected_News`，并且 schema 固定为 `news_time/title/summary/source` + 可选 `channels/url`。
- `Collected_News` 允许为空，但必须是标准结构（`count=0/items=[]/warnings/error?`）。

**注意事项（常见坑）**
- Flash News 未接入前，`Raw_Flash_News` 可能为 `None`：`News_Collector` 必须把它当作空输入处理。
- RSS 时间字段格式要统一（建议最终使用 `YYYY-MM-DD HH:MM:SS` 字符串，便于排序与展示）。
- 不要在本阶段引入“复杂新闻清洗策略”导致不确定性放大；先稳定 schema 与去重规则。

**新增文件**
- `collectors/news_collector.py`
  - 输入：`RSS_Raw_News` + `Raw_Flash_News`
  - 输出：`Collected_News`

**改动文件**
- [collectors/rss_news_collector.py](collectors/rss_news_collector.py)
  - 输出字段从 `Raw_News` 改为 `RSS_Raw_News`
- [core/orchestrator.py](core/orchestrator.py)
  - Phase A 并行包含 RSS Raw
  - Phase B（暂可串行）接入 `news_collector`

**Collected_News schema（固定）**
- 必选：`news_time/title/summary/source`
- 可选：`channels/url`
- 必须输出：`schema_version/lookback_days/count/items/warnings/error?`

**验收标准**
- 即使 Flash News 未接入或为空，`Collected_News` 仍输出标准结构（`count=0/items=[]`）。

**验收检查清单（建议逐条勾选）**
- `Collected_News.items[*]` 必须包含 4 个必选字段；可选字段存在时不影响必选字段。
- `Collected_News.count == len(items)`。
- `Collected_News.items` 按 `news_time` 倒序（或至少稳定排序）。

---

### 阶段4：Other Data 首期（券商研报，近半年，原始列表为主）
**目标**：先把“研报原始列表”拉通，不做复杂二次加工。

> 注释说明（监督/控制要点）
> - 这是“外部接口不确定性最高”的阶段：接口名称/权限/字段格式可能与预期不一致。
> - 优先目标是：无论成功与否，`Raw_Other_Data` 与 `Collected_Other_Data` 都要输出结构化 JSON，且流程不崩。

**需要实现的结果（Definition of Done）**
- `Tushare_Raw_Collector` 能拉取研报 raw（近半年窗口），写入 `Raw_Other_Data`。
- `Other_Data_Collector` 将 `Raw_Other_Data` 转为 `Collected_Other_Data`（原始列表为主，按 `report_date` 最新）。
- 无权限/无数据时：`Collected_Other_Data` 输出空结构并附带 `warnings/error`。

**注意事项（常见坑）**
- 日期字段命名与格式（`report_date`/`report_dt`/`date`）不确定：需要在 client 层做标准化或容错读取。
- 近半年窗口建议用“自然日 180 天”近似（先跑通），后续如需要可改为更精确的月减法。
- 避免在本阶段做“研报情绪/机构聚合”等二次加工，先把原始列表稳定输出。

**新增文件**
- `collectors/other_data_collector.py`
  - 输入：`Raw_Other_Data`
  - 输出：`Collected_Other_Data`（原始列表为主）

**改动文件**
- [clients/tushare_client.py](clients/tushare_client.py)
  - 新增研报接口封装（按 Tushare doc_id=292）
  - 新增工具：计算 `start_date = end_date - 6个月（约180天）`
- [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - 增加调用研报 raw，并写入 `Raw_Other_Data`

**验收标准**
- `Collected_Other_Data` 存在且结构稳定；无权限/无数据时输出空结构。

**验收检查清单（建议逐条勾选）**
- `Collected_Other_Data.records` 为 list（允许空）。
- 若 `records` 非空：按 `report_date` 倒序，且 `latest_report_date`（若你实现该字段）与第一条对齐。
- 近半年过滤生效：`report_date` 不应早于 `end_date-180天`（以实现为准）。

---

### 阶段5：收口（Tushare彻底Raw化 + Phase B 并行 + Aggregator 极简）
**目标**：完成最终架构：
- Tushare collector 仅输出 7类 Raw
- Phase B 四个加工 collector 并行
- Aggregator 极简
- 入口/备份/smoke/README 全同步

> 注释说明（监督/控制要点）
> - 这是“收口阶段”：删除过渡逻辑，强制所有模块按最终职责工作。
> - 这也是并行引入阶段：Phase B 四个 collector 并行写 ctx，必须严格遵守“各写各字段”。

**需要实现的结果（Definition of Done）**
- [collectors/tushare_collector.py](collectors/tushare_collector.py) 只负责输出 7 类 Raw（不再生成 aligned/fitting）。
- [core/orchestrator.py](core/orchestrator.py) 落地 A并行+B并行+C串行。
- [core/aggregator.py](core/aggregator.py) 极简输出：只按顺序组织 4 块 JSON，不做统计/解析/回退。
- 备份与 smoke/README 全同步（字段名、默认值、流程描述一致）。

**注意事项（常见坑）**
- 并行阶段不要让多个任务写 `Collected_News/Collected_Other_Data` 或覆盖 `Analyst_Aligned_10D/KLine_Fitting_Data`。
- `AnalystAgent` prompt 必须与新的 `AggregatedData` 一致（否则会出现“模型输入与描述不符”，输出质量波动）。
- smoke 测试要明确测哪一段（A 或 A+B），避免误判“缺字段”。

**改动文件**
- [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - 移除 `Analyst_Aligned_10D` 与 `KLine_Fitting_Data` 的生成
  - 移除 `Raw_Tushare_Daily_Data` 相关逻辑
  - 输出：两类 range + 三类 Raw_Kline + Raw_Flash_News + Raw_Other_Data
- [core/orchestrator.py](core/orchestrator.py)
  - Phase A 并行：tushare raw + rss raw
  - Phase B 并行：core/kline/news/other
  - Phase C 串行：extractor → keypoint → aggregator → analyst → compliance
- [core/aggregator.py](core/aggregator.py)
  - 极简输出 JSON：按顺序放 4 块：
    1) `Raw_KeyPoint_Analysis`
    2) `Analyst_Aligned_10D`
    3) `Collected_News`
    4) `Collected_Other_Data`
  - 不做统计/解析/回退
- [agents/analyst_agent.py](agents/analyst_agent.py)
  - 更新 prompt 描述：不要再假设 `AggregatedData` 含统计摘要
- [main.py](main.py)
  - 备份新增字段：`RSS_Raw_News/Collected_News/Raw_Flash_News/Raw_Other_Data/Collected_Other_Data/Raw_Kline_*`
  - 移除任何 `Raw_Tushare_Daily_Data` 相关处理
- [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)
  - 更新：不再期待 raw collector 直接产出 `Analyst_Aligned_10D`
  - 建议：
    - smoke(A)：只跑 Phase A，写 7 类 Raw
    - smoke(A+B)：额外跑四个加工 collector，写 aligned/collected
- [README.md](README.md)
  - 默认值、字段名、流程图描述同步

**验收标准**
- 单票：能生成 outputs + Backup 全量中间产物（缺权限时也能输出空结构）。
- 批量：并发运行稳定，无“字段缺失导致崩溃”。

**验收检查清单（建议逐条勾选）**
- Phase A 结束后：所有 Raw 字段要么为标准结构 dict，要么为 `None`（由下游 collector 负责转空结构）。
- Phase B 结束后：`Analyst_Aligned_10D/KLine_Fitting_Data/Collected_News/Collected_Other_Data` 都应为 dict（允许空结构）。
- Phase C：`Aggregator` 产出 `AggregatedData` 必须是标准 JSON 且包含四块（允许为 `null` 或空结构）。
- `main.py` 备份文件命名与内容与字段契约一致。

---

## 2. 关键实现规范（防止并行踩坑）

### 2.1 并行写 ctx 的规则（硬约束）
- Phase B 并行时，每个 collector **只写自己负责的 `ctx.<field>`**。
- 不允许两个任务写同一个字段（例如 `Collected_News` 只能由 `News_Collector` 写）。
- `ctx.errors.append(...)` 可以多任务并发追加（顺序不保证，但不影响正确性）。

### 2.2 空结构输出规范（建议统一）
对 `Collected_News/Collected_Other_Data/Raw_Flash_News/Raw_Other_Data`：
- 永远输出 dict
- 永远包含 `schema_version`、`count`、`items` 或 `records`
- 失败写 `error`（字符串）；允许 `count=0/items=[]`。

---

## 3. 需要你确认的接口细节（在进入阶段4/5前）
- Flash News 的 Tushare endpoint 与字段名（你已给了映射规则，仍需确认调用参数）。
- 研报（doc_id=292）具体 API 名称与返回字段（至少包含 `report_date` 或等价日期字段）。

---

## 4. 执行建议（每阶段如何跑）
- 每完成一个阶段：先跑一次单票（无图也行）观察 `Backup/` 的 JSON 是否完整。
- 阶段5后再跑批量（`--max-concurrent` 保持 2~3，确认稳定后再上调）。

---

## 5. 下一步
建议从“阶段1”开始落地：先改 schema + CLI + batch 模板，确保无破坏性；通过后进入阶段2。
