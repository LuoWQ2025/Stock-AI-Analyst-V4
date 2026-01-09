User: 审核我们现在的程序内容，帮我把README文件更新，注意说清楚项目结构、核心字段，内容输入、输出的流程
我后续会基于Readme的内容做进一步开发，请务必确保内容（特别是逻辑流程、字段）的准确性

GitHub Copilot: 我会先通读关键代码（入口 main.py、编排器 orchestrator.py、数据结构 schemas.py、采集器/客户端/agents），把“项目结构 + 核心字段 + 输入输出流程”从源码里还原出来；然后再一次性用 `apply_patch` 精准更新 README，确保字段名、文件命名和流程顺序都与代码一致。

已创建 5 个待办事项

我先并行抓取入口、编排器、schema 与I/O工具的源码内容，用于还原“真实流程与字段”。

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/main.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/orchestrator.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/schemas.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/io_utils.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/batch_utils.py)

已确认整体编排：第二阶段三路并行→分析师→合规；接下来我会把各 Agent/采集器实际产物与字段从源码里核对出来，再回填到 README。

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/agents/kline_keypoints_agent.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/collectors/tushare_collector.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/collectors/rss_news_collector.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/agents/analyst_agent.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/agents/compliance_agent.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/README.md#1-1)，行 1 到 260

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/README.md#260-260)，行 260 到 263

正在启动: *核对采集与Agent职责边界* (3/5)

下一步我会把 `clients/*` 的调用细节（尤其是新闻字段、Qwen返回结构、Tushare字段与token读取）核对清楚，然后开始按“源码真实行为”重写 README 的流程与字段说明。

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/clients/qwen_vl_client.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/clients/rss_client.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/clients/tushare_client.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/requirements.txt)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/tests/test_kline_keypoints.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/tests/tushare_json_output_smoke.py)

正在启动: *更新README并保持可执行性* (4/5)

我现在开始按“源码真实行为”重写 README：会同步更新项目结构、CLI参数、端到端流程，以及每个核心 JSON 的字段定义与文件命名规则。

正在使用 "应用修补程序"


```

```


搜索正则表达式 `YYMMDD-HH-MM|day.png|5days.png|120days.png|只抓|预留参数（当前实现只抓` (`**/README.md`)，3 个结果

正在使用 "应用修补程序"


```

```


搜索正则表达式 `Raw_Tushare_Daily_Basic_Range|Raw_Tushare_Stk_Factor_Pro_Range|Analyst_Aligned_10D|save_json_with_prefix|make_backup_dir|make_default_filename` (`**/README.md`)，12 个结果

已完成: *更新README并保持可执行性* (4/5)

**已完成**
- 按源码现状重写了 README：项目结构、运行方式（单只/批量）、并发策略、端到端流程（并行三路→分析师→合规）、以及 `Context`/各阶段产物的核心字段与契约。
- 修正了旧 README 中与当前实现不一致的部分（尤其是 Tushare 不再仅抓单日、备份目录与文件前缀命名规则、图片自动查找命名规范、输出回退逻辑等）。

**更新位置**
- README.md

如果你希望我再加一段“最小可复用的数据接口说明”（例如把 `Context` 视为稳定 API、哪些字段允许扩展、哪些字段必须保持兼容），我也可以基于当前代码约束补一节，方便你后续开发不踩坑。

已进行更改。

User: 我对现有的架构做了优化设计，流程图如图所示，标黄的内容时我们需要新添加或者更新的内容，我需要跟你先设计开发安排，然后在慢慢补全细节，然后再执行。
需要做的内容包括但不限于如下内容：
包括但不限于： 1、将图片输入修改为可选 2、增加DataKeyPointExtractor模块儿，该模块可以从原来的KLine-Point Analysis Agent 修改而来，与之前不一样的是：① 图片输入为可选项，②调用了Tushare的历史数据，并试用Python完成Hard Evidence处理，输出基于历史数据的DataKeyPoints，然后输出给KLine-Point Analysis Agent 3、新增加了数据聚合器，用于整理来自KLine-Point Analysis Agent、ctx.Raw_News、ctx.Raw_Tushare_Daily_Data 的结果数据，另外，因为我们的图片是可选输入，所以我想，是否要在数据聚合器里面，额外输入来自Tushare的历史数据（考虑文本的规模，是否可以直接输入DataKeyPoints“作为没有图片输入的补充） 4、数据聚合后，输出给AI分析师Agent进行分析
我想分阶段执行这件事情，在当前阶段，我们先处理： 1、将图片输入修改为可选 2、增加DataKeyPointExtractor模块儿，该模块可以从原来的KLine-Point Analysis Agent 修改而来，与之前不一样的是：① 图片输入为可选项，②调用了Tushare的历史数据，并试用Python完成Hard Evidence处理，输出关键历史数据的DataKeyPoints，然后输出给KLine-Point Analysis Agent。③KLine-Point Analysis Agent基于DataKeyPoints、图片（如果有）进行关键点的分析、整理，输出Raw_KeyPoint_Analysis
请基于我们的现有情况，以及我的需求，梳理开发节奏和内容及注意事项


GitHub Copilot: 我先快速核对当前代码里“图片输入/KeyPoint Agent/Tushare采集”的真实实现与字段（避免设计偏离现状）；然后给你一份分阶段的开发节奏（本阶段只做：图片可选 + 新增 `DataKeyPointExtractor` + 改造 `kline_keypoints_agent` 消费 `DataKeyPoints`），包含改动点、接口契约、验收标准和注意事项。接下来我会并行打开相关核心文件做对齐。

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/schemas.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/orchestrator.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/agents/kline_keypoints_agent.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/collectors/tushare_collector.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/clients/tushare_client.py)

已把现状代码对齐清楚：目前 `kline_keypoints_agent` 强依赖 3 张图（`None` 会直接报错），而 Tushare collector 已经能拉取“25自然日范围→裁剪成最近N交易日”的结构化数据。下一步我会再看一下多模态客户端如何处理 `image_paths`，再给你一个“本阶段可落地”的开发节奏与字段契约（避免后面重构）。

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/clients/qwen_vl_client.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/agents/analyst_agent.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/main.py#1-1)，行 1 到 260

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/core/io_utils.py)

读取 [](file:///c%3A/Users/luowe/Desktop/GenAI/stock_multi_agent_V2%20Beta/tests/test_kline_keypoints.py)

基于你这张新流程图 + 当前代码现状（尤其是：kline_keypoints_agent.py、qwen_vl_client.py、tushare_collector.py、orchestrator.py、schemas.py），我建议把“本阶段（Phase-1）”拆成 **两条主线 + 一个集成点**，这样节奏清晰、后续加“数据聚合器”也不返工。

---

## **现状对齐（避免设计偏差）**
- 图片字段在 `InputPayload` 已经是 `Optional[str]`（可空），但**业务逻辑并未真正支持“无图运行”**：  
  - qwen_vl_client.py 会对 `image_paths` 逐个 `_img_to_data_url(img)`，`img=None` 会直接报错。  
  - kline_keypoints_agent.py 和 analyst_agent.py 都默认把 3 张图塞进去调用多模态，因此无图会崩。
- Tushare 已有“区间拉取+裁剪对齐”：  
  - tushare_collector.py 会在 `end_date` 往前 25 个自然日里抓 `daily_basic` 和 `stk_factor_pro`，裁剪成最近 `N=10` 个交易日，并产出 `ctx.Analyst_Aligned_10D`（非常适合给你做 Hard Evidence 的基础输入）。

---

## **Phase-1 开发节奏（你当前阶段要做的两件事）**

### 1) 主线A：图片输入真正“可选”（全链路不崩）
**目标**：不传任何图片，流水线仍能跑完（至少能产出：Tushare / News / DataKeyPoints / Raw_KeyPoint_Analysis；至于 Analyst/Compliance 是否也无图运行，你可选本阶段顺带一起做，推荐一起做否则仍会在 Analyst 阶段崩）。

**改动点（建议最小改动、最高收益）**
1. **多模态客户端容错**（关键）：  
   - 在 qwen_vl_client.py 中对 `image_paths` 做预过滤：只对“非空且文件存在”的路径转 data_url；允许 `0 张图` 时只发 text。  
   - `images_count` 用过滤后的数量。
2. **两处 Agent 生成 image_paths 时过滤 None**：  
   - kline_keypoints_agent.py  
   - analyst_agent.py（强烈建议一并做，否则你“图片可选”只解决了一半）
3. **Prompt 适配“0~3 张图”**：  
   - KeyPoint Agent：当无图时，明确告诉模型“没有图片，只能依据 DataKeyPoints（硬证据）产出结论；图像相关的 timeframe 标记 detected=false 或 uncertain”。  
   - Analyst Agent：当无图时，不要再宣称“你会收到三张K线图”，避免模型产生幻觉式引用。

**验收标准**
- `python main.py --stock_name ... --stock_code ... --end_date ...`（不传图）不会抛异常；`ctx.errors` 允许有“模型输出为空/无图不确定”等软错误，但不能因 `None` 图片路径硬崩。
- Backup 里不再出现“Image not found: None”这类错误。

---

### 2) 主线B：新增 DataKeyPointExtractor（Hard Evidence → DataKeyPoints）
**目标**：新增一个“纯 Python、可复用、可测试”的模块，从 Tushare 历史（你现有的 10D/25D 范围）提炼 Hard Evidence，产出 `DataKeyPoints`，供 KeyPoint Agent 使用。

**推荐落点与命名**
- 新增目录：`extractors/`  
- 新文件：`extractors/data_keypoint_extractor.py`  
- 在 schemas.py 的 `Context` 增加字段：`DataKeyPoints: Optional[Any] = None`  
  - 说明：本阶段先用 `Any` 快速落地；等你确认 schema 后再收紧为 Pydantic model。

**DataKeyPoints（建议的最小稳定契约）**
> 核心原则：**LLM 可读、体积可控、确定性强、证据可追溯**（每条 keypoint 要能定位到来源字段/日期）。

建议结构（示例，不是最终强制）：
- `schema_version`: `"1.0"`
- `basis`: `{ end_date_yyyymmdd, max_trading_days, lookback_calendar_days, source_fields: [...] }`
- `latest_snapshot`: `{ trade_date, close, volume_ratio, pe_ttm, pb, total_mv, ... }`（来自 daily_basic）
- `derived_metrics`:  
  - `returns`: `ret_1d/ret_3d/ret_5d/ret_10d`（用 close 计算）  
  - `trend`: `ma20_vs_ma60`（来自 stk_factor_pro 的 `ma_qfq_20/60`）  
  - `momentum`: `macd/rsi`（来自 stk_factor_pro）  
  - `volatility`: `atr/boll_width`（来自 stk_factor_pro）  
- `key_points`: list（每条包含 `type / trade_date / value / evidence`）

**Hard Evidence 计算建议（本阶段“够用且不膨胀”）**
- 只基于你已经有的字段（`daily_basic.close` + `stk_factor_pro.*`），不要引入新的 Tushare API，避免范围和字段暴涨。
- 每类最多 3 条 keypoint：例如“近10日最大单日跌幅/涨幅”“volume_ratio 异常放大”“MA20/MA60 状态”“MACD金叉/死叉（若能判断）”。

**验收标准**
- 在仅运行 `tushare_collector` 的情况下（或全 pipeline），`ctx.DataKeyPoints` 始终能产出（即使 tushare 空也要给出 `error/warnings` 字段，而不是抛异常）。
- `DataKeyPoints` 的文本规模控制在一个可喂模型的量级（建议 < 3KB 的 JSON/文本片段）。

---

### 3) 集成点：KeyPoint Agent 接入 DataKeyPoints（并兼容“有图/无图”）
**目标**：`kline_keypoints_agent` 的输入从“只看图”升级为“DataKeyPoints +（可选）图”，输出仍然是 `ctx.Raw_KeyPoint_Analysis`。

**你有两种集成方式（我建议选 A）**
- **A（推荐）**：`DataKeyPointExtractor` 依赖现有 tushare collector 的输出，不重复调用 Tushare  
  - 编排上：orchestrator.py 调整为：  
    1) 并行：tushare + rss  
    2) 串行：data_keypoint_extractor（纯 python，很快）  
    3) 串行：kline_keypoints_agent（消费 DataKeyPoints + optional images）  
  - 优点：Tushare 只打一次；DataKeyPoints 与 Analyst_Aligned_10D 的口径天然一致。
- **B**：DataKeyPointExtractor 自己再去 call Tushare（并行保持原样）  
  - 优点：改 orchestrator 更少  
  - 缺点：重复 API、口径可能漂移、成本和失败点翻倍

**Prompt 适配要点**
- 当有图：强调“图像证据 + DataKeyPoints 的一致性/矛盾点”
- 当无图：明确“仅基于 DataKeyPoints 输出；timeframes 的 detected=false；重点输出 data-driven keypoints 与不确定性”

**验收标准**
- 无图运行：`Raw_KeyPoint_Analysis.raw_text` 仍能生成（即使结论偏保守/不确定）
- 有图运行：输出与当前版本一致或更好（不出现“凭空价格/凭空形态”）

---

## **本阶段注意事项（很关键，避免后续返工）**
- **不要把 DataKeyPoints 做成“全量历史数据 dump”**：它应该是“提炼后的证据”，否则后面“数据聚合器/分析师 Agent”会被上下文长度拖垮。
- **字段稳定性优先**：建议先把 `DataKeyPoints.schema_version` 固定下来；未来你扩展（比如加入 120日/分钟线）只新增字段，不改现有字段语义。
- **无图时的行为要一致**：最好定义清楚“无图时 detected=false 还是 uncertain”，并在 KeyPoint Agent 输出里保持一致，后面聚合器才能可靠消费。
- **你流程图里提到的分钟线/小时线**：当前代码并没有对应 Tushare 拉取（也没有分钟K数据结构）。本阶段先不做，避免 scope creep；等 Phase-2 再选用合适的 Tushare 接口扩展。

---

## **我需要你确认的 3 个小决策（确认后我们再进入执行阶段）**
1) `DataKeyPoints` 是否要写入 `Context` 的哪个字段名？我建议用 `ctx.DataKeyPoints`（新字段），避免与 `Raw_*` 混淆。你是否同意？  
2) 本阶段“图片可选”是否要覆盖 Analyst/Compliance？我建议 **至少覆盖 Analyst**（否则无图仍会在 analyst_agent.py 崩）。  
3) 无图时 KeyPoint Agent 的输出策略：  
   - 方案A：timeframes 全部 `detected=false`，但在 `notes_for_analyst`/新增 `data_keypoints_summary` 里给出数据结论  
   - 方案B：允许在 timeframes 里写 data-driven keypoints（但 evidence 改成 “数据证据”）  
你更偏向哪种？

你确认这 3 点后，我可以把 Phase-1 的实现拆成具体 PR 级别的改动清单（精确到文件/函数/字段），再按你说的“慢慢补全细节→再执行”。

User: 1、DataKeyPoints 采用你的建议，但命名为 ctx.KLineDataKeyPoints（新字段）
2、“图片可选”是否要覆盖 Analyst。你要注意Compliance从来没有图片的输入，所以不需要更新
3、无图时 KeyPoint Agent 的输出策略，我们选择方案A，timeframes 全部 detected=false，但在 notes_for_analyst/新增 data_KLinekeypoints_summary 里给出数据结论。（注意我们的新增字段注意命名，你可以跟我确认一下命名以匹配我的习惯，比如我们的这个部分都是聊Kline分析，所以字段匹配有这样的字眼会比较一眼能看懂是什么数据）
我们在去把 Phase-1 的实现拆成具体 PR 级别的改动清单（精确到文件/函数/字段），再按我说的“慢慢补全细节→再执行”。



GitHub Copilot: 下面把 Phase-1 拆成 **PR 级别**（精确到文件/函数/字段）的改动清单；我会按“先打底不崩 → 再加模块 → 再接入 KeyPoint Agent”的节奏拆，确保每个 PR 都可独立验证、可回滚。

另外先跟你确认一个命名点：你说“新增 data_KLinekeypoints_summary”，我建议统一成 **`kline_data_keypoints_summary`**（更贴近 `ctx.KLineDataKeyPoints`、也符合现有 snake_case 风格），你看是否就用这个？（如果你更偏好驼峰或带 KLine 前缀的其它形式，我也可以按你的习惯来。）

---

**PR-1：图片输入真正可选（KeyPoint + Analyst 全链路不崩）**
- **目标**
  - `day_Line / 5days_Line / 120days_KLine` 任意缺失（甚至全缺失）时，不因 `None`/文件不存在而硬崩。
  - 覆盖范围：KeyPoint Agent + Analyst Agent（Compliance 本身无图输入，不改）。
- **改动点**
  1) 多模态客户端过滤无效图片路径  
     - 文件：qwen_vl_client.py  
     - 函数：`call_kline_keypoints_qvq(...)`  
     - 具体：对 `image_paths` 做过滤：仅保留 “非空字符串 且 Path.exists()” 的路径；`images_count` 使用过滤后的长度；允许 `0` 张图只发送 `{"text": user_prompt}`。
  2) KeyPoint Agent 构造图片列表时过滤 None  
     - 文件：kline_keypoints_agent.py  
     - 函数：`run_kline_keypoints_agent(ctx)`  
     - 具体：`image_paths` 由“固定三项”改为“存在才加入”；同时 `inputs.images` 的 bool 逻辑保留（已是 bool）。
  3) Analyst Agent 同步过滤图片（否则无图仍会在 Analyst 阶段崩）  
     - 文件：analyst_agent.py  
     - 函数：`run_analyst_agent(ctx)`  
     - 具体：`image_paths` 同样过滤；并且当 `images_count==0` 时，user/system prompt 不要再声称“你会收到三张图”（避免模型幻觉引用）。
- **接口/字段变化**
  - 无新增 ctx 字段；但 `call_kline_keypoints_qvq` 的行为从“必须有图片”变成“图片可选”。
- **验证方式**
  - 本地跑一次：`python main.py --stock_name xxx --stock_code yyy --end_date 20251230`（不传图），确保不会出现 `Image not found: None` 或直接异常中断。
  - 有图跑一次确保不退化（逻辑回归）。

---

**PR-2：新增 DataKeyPointExtractor（Hard Evidence → ctx.KLineDataKeyPoints）**
- **目标**
  - 新增模块从现有 Tushare 历史（建议基于 `ctx.Analyst_Aligned_10D` 或 `Raw_Tushare_*_Range`）提炼 Hard Evidence，输出结构化 `KLineDataKeyPoints` 写入 `ctx.KLineDataKeyPoints`。
  - 本 PR 只负责“产出”，不改 KeyPoint Agent 的 prompt/输出。
- **改动点**
  1) 新增 ctx 字段  
     - 文件：schemas.py  
     - 类：`Context`  
     - 新字段：`KLineDataKeyPoints: Optional[Any] = None`
  2) 新增模块文件  
     - 新目录/文件：`extractors/data_keypoint_extractor.py`（新增）  
     - 函数：建议命名为 `run_data_keypoint_extractor(ctx: Context) -> Context`（async/非async均可；为了跟 orchestrator 一致建议 async）
     - 输入来源建议：优先用 `ctx.Analyst_Aligned_10D`（已经是按日对齐后的“可喂模型 JSON”，且包含 daily_basic + stk_factor_pro），避免重复读两个 Range 再自己对齐。
     - 输出结构（建议最小稳定契约，后续可扩展）：
       - `schema_version`
       - `end_date_yyyymmdd`
       - `trade_dates`
       - `latest_snapshot`（来自最后一个交易日的 daily_basic + 可选 factor）
       - `derived_metrics`（例如：`ret_1d/3d/5d/10d`、`ma20_vs_ma60`、`rsi`、`macd`、`boll_width`、`atr` 等——仅用你们现有字段）
       - `key_points`（每条包含：`type`、`trade_date`、`value`、`evidence_fields`）
       - `warnings` / `error`
  3) 编排器接入（只让它“跑起来并写 ctx”，但不改变 KeyPoint 依赖）  
     - 文件：orchestrator.py  
     - 函数：`run_pipeline(ctx)`  
     - 调整：把 extractor 放在 tushare 之后执行（因为它依赖 tushare 产物）。  
       - 最小改动做法：仍保持当前三路并行（kline_keypoints/tushare/rss），`gather` 后再串行跑 `run_data_keypoint_extractor`。  
       - 注意：这一版 extractor 只产出，不影响 KeyPoint，所以即便 keypoint 并行先跑了也不冲突（Phase-1 后半段再改顺序）。
- **验证方式**
  - 不需要 DashScope；只要有 `TUSHARE_TOKEN` 以及 tushare 能返回，跑 `python main.py ...` 后检查 backup 里是否出现 `KLineDataKeyPoints` 对应 JSON（Phase-1 是否要备份该文件，我们可放到 PR-3 再做或本 PR 顺手加）。

---

**PR-3：KeyPoint Agent 基于 KLineDataKeyPoints +（可选）图片输出 Raw_KeyPoint_Analysis（无图走方案A）**
- **目标**
  - KeyPoint Agent 消费 `ctx.KLineDataKeyPoints`；图片为可选输入。
  - **无图时执行你选的方案A**：`timeframes.*.detected=false`，但在 `notes_for_analyst` + “新增总结字段”里给出数据结论。
- **改动点**
  1) 编排顺序调整（关键依赖：KeyPoint 需要 KLineDataKeyPoints）  
     - 文件：orchestrator.py  
     - 函数：`run_pipeline(ctx)`  
     - 新顺序建议（Phase-1 内最合理）：  
       - 并行：`tushare` + `rss_news`  
       - 串行：`run_data_keypoint_extractor`（产出 `ctx.KLineDataKeyPoints`）  
       - 串行：`run_kline_keypoints_agent`（消费 `ctx.KLineDataKeyPoints` + optional images）  
       - 串行：`run_analyst_agent`（本 PR 不一定要动 analyst prompt 内容，但要保证无图也能跑，PR-1 已处理）
  2) KeyPoint Agent prompt/输出契约更新  
     - 文件：kline_keypoints_agent.py  
     - 函数：`run_kline_keypoints_agent(ctx)`  
     - 具体：
       - 将 `ctx.KLineDataKeyPoints` 作为文本上下文附加到 prompt（建议以 JSON pretty string 方式附加，且控制长度）
       - 无图分支：明确要求模型把 `timeframes.intraday/5d_intraday/120d_daily.detected=false`  
       - 同时要求输出新增字段（命名待你确认）：我建议 `kline_data_keypoints_summary`，内容是“基于硬证据的数据结论摘要”
       - 有图分支：仍输出原有结构，但鼓励“图像证据与数据证据互相印证/指出冲突”
  3) Backup 增补（可选，但推荐同 PR-3 一并做）  
     - 文件：main.py  
     - 函数：`process_single_stock(...)`  
     - 具体：像备份 `Analyst_Aligned_10D.json` 一样，增加 `KLineDataKeyPoints.json` 的备份（文件名建议：`KLineDataKeyPoints.json`，前缀逻辑沿用）。
  4) README 同步更新（Phase-1 完成后再写最准确）  
     - 文件：README.md  
     - 内容：更新端到端流程顺序 + 新增字段 `ctx.KLineDataKeyPoints` + KeyPoint Agent 无图策略说明。
- **验证方式**
  - 无图：跑 `python main.py ...`，检查 `Raw_KeyPoint_Analysis` 是否产出，并且 `timeframes.*.detected == false`，且 `kline_data_keypoints_summary`/`notes_for_analyst` 有内容。
  - 有图：跑一只带图样例，确保仍能输出 timeframes keypoints。

---

**你需要确认的仅 1 个命名点（确认后我就能把 PR-3 的字段定死）**
- KeyPoint Agent 输出新增字段名：你希望是
  - A) `kline_data_keypoints_summary`（我推荐）
  - B) `data_kline_keypoints_summary`
  - C) 其它你习惯的形式（例如 `KLineDataKeyPointsSummary` 之类）

你回复选项（A/B/C+具体名字）后，我就可以把每个 PR 再细化到“函数内具体插入点、输出 JSON 样例（含无图/有图两种）以及验收 checklist”，然后按你说的节奏逐步补细节再执行。

User: 我想补充个问题，因为我们后面还会更换调用的模型，比如我打算后面做可以选择的模式，在前期输入的时候，我可以选择deepseek或者通义千问或者GPT，这种选择如果也放入我们的此次更新中，又改如何把框架优化好？
另外，我想如果采用我们现在图片是可选输入的，那如果我选了deepseek，同时我也放了图片，那是否会造成执行错误，如何在流程规则上优化？

GitHub Copilot: 可以把“可选模型（DeepSeek/通义/GPT）”这件事**现在就纳入 Phase-1 的框架设计**，但实现上先做“能力校验 + 路由”，不急着把所有 Provider 都接全；这样后面换模型不会牵一发动全身。

**一、框架怎么优化：引入“Provider 抽象 + 能力矩阵”**
- 做一个统一的 `LLMClient` 接口（或轻量函数路由）：  
  - `generate_text(...)`（纯文本）  
  - `generate_multimodal(text, images=[])`（多模态；images 允许为空）
- 每个可选模型都配置一份 `ModelSpec`（建议字段）：  
  - `provider`（qwen/deepseek/openai 等）、`model`（具体型号）、`supports_vision: bool`、`supports_stream: bool`、`max_input_chars`（可选）
- KeyPoint/Analyst 这类“可能用图”的阶段，不再直接调用某个固定客户端，而是：  
  1) 先看 `ModelSpec.supports_vision`  
  2) 决定走 `generate_multimodal` 还是 `generate_text`（或强制降级）

**二、流程规则怎么定：避免“选了 deepseek + 传了图片”导致错误**
你担心的本质是：**用户输入包含图片，但所选模型/接口不支持多模态**。建议把规则做成两档（最好默认宽松，必要时可严格）：

- **默认（推荐）宽松模式：自动降级，不报错**
  - 如果 `images` 非空 且 `supports_vision=false`：  
    - 记录一个 warning（写入 `ctx.errors` 或 `ctx.meta.warnings`）  
    - **忽略图片继续跑**：KeyPoint 阶段走“无图策略A”（timeframes 全 detected=false + 输出 `kline_data_keypoints_summary`），Analyst 阶段走纯文本（基于新闻 + 对齐数据 + Raw_KeyPoint_Analysis）
  - 这样不会执行错误，但你能在输出/备份里明确看到“图片未被使用”。

- **严格模式：直接拒绝，提前失败（更可控）**
  - 如果用户传了图片但模型不支持 vision：在 pipeline 开始前做 preflight 校验，直接抛一个清晰错误：  
    “所选模型不支持图片输入，请更换支持 vision 的模型或不传图”。  
  - 适合你们后期要做“可重复、可控的实验对比”。

**三、放到这次更新里，最小增量应该做哪些（不超 scope）**
- 在输入层加一个轻量字段（例如 `--model_provider` / `--model_name` 或合并成 `--model_profile`），存入 `ctx.meta` 或 `InputPayload`（不破坏现有字段）。
- 加一个“能力校验函数”在 pipeline 开头（preflight）：判断本次运行每个阶段需要的能力（是否需要 vision、是否允许 stream）。
- 把 KeyPoint/Analyst 的“调用模型”改成走统一路由：同一份 prompt + 可选 images，根据能力决定是否带图。

**四、关于你举例：DeepSeek + 图片会不会报错？**
- 只要我们按上面做了“能力矩阵 + 预过滤/降级”，就不会出现“因为传了 None/图片而硬崩”的情况。  
- 真正会崩的只有一种：代码仍然**无条件把图片塞进多模态调用**；这正是 Phase-1 PR-1 要解决的点。

如果你同意“默认宽松 + 可选严格”这套规则，我可以把它补充进 Phase-1 的 PR 清单里（新增 `ModelSpec`、能力校验点、CLI 参数位置、以及 KeyPoint/Analyst 的路由改动范围），并把“deepseek 不支持 vision 时如何表现”写成明确的验收用例。你更偏向默认宽松还是默认严格？

User: 我觉得你这套方案可以，输入端选择模型名字输入，决定后续模型的API KEY调用，同时决定输入时，是否把图片也输入，对于不具备Vision能力的模型，自动不进行图片输入（不管有没有图片），而有vision能力的模型，默认输入（图片+data），不过如果没有图片文件时，也不影响正常执行（因为我们的流程逻辑，图片是个可选的输入项）
请基于我们的讨论，在此整合一个开发节奏，并尽量通俗易懂的介绍开发内容和注意事项，然后我们在分段完善细节执行开发

GitHub Copilot: 下面是把“图片可选 + KLineDataKeyPoints + 可选模型（自动按 vision 能力决定是否喂图）”整合后的开发节奏。按这个节奏走，你们可以先把框架打稳、跑通，再逐段补细节与 Prompt，而不会反复返工。

---

**整体目标（通俗版）**
- 输入端只需要选一个“模型名字”（比如 qwen / deepseek / gpt 的某个 profile）。
- 系统根据这个模型的能力自动决定：
  - **不具备 vision**：无论你有没有给图片，都**不喂图片**，只喂文本（其中包含 KLineDataKeyPoints 等硬证据）。
  - **具备 vision**：默认喂 **图片 + data**；但如果图片缺失/不存在，也不会崩（因为图片是可选输入）。
- 新增一个纯 Python 的硬证据模块：把 Tushare 的历史数据提炼成 `ctx.KLineDataKeyPoints`，供后续 K 线关键点分析使用。
- KLine-Point Analysis Agent：基于 `KLineDataKeyPoints` +（可选）图片输出 `ctx.Raw_KeyPoint_Analysis`；无图时按你定的方案 A：`timeframes.*.detected=false`，但给出“数据结论摘要”。

---

## 开发节奏（建议按 PR 切分，保证每一步都可验收）

### PR-0：模型选择框架（先把“怎么选模型/喂不喂图”定死）
**做什么**
- 增加“模型 profile”的概念（输入传一个名字即可），内部维护一张表：  
  `model_name -> provider + model_id + supports_vision + key_env_name + supports_stream(可选)`
- 增加一个统一的 LLM 调用入口（路由层），KeyPoint/Analyst 以后都走这个入口，而不是直接绑死某一家 SDK。
- 增加统一规则：
  - `supports_vision=false` → 强制 `images=[]`（忽略图片）
  - `supports_vision=true` → `images=存在且可读的图片列表`（没有也没关系）

**验收**
- 选不同模型 profile 跑起来不会报“图片/接口类型不匹配”的错误。
- 日志/ctx 里能看出本次到底用的哪个模型、是否使用了图片（便于排错与复现）。

**注意事项**
- 这一 PR 不需要把 deepseek/gpt 的 SDK 都接完整：先把“路由与能力矩阵”建好，后续接入只是补实现。

---

### PR-1：图片输入真正可选（把“None/缺文件”导致的硬崩彻底干掉）
**做什么**
- 多模态客户端/路由层：过滤 `None`、空字符串、文件不存在的图片路径；允许 0 张图也能正常发请求（纯文本）。
- KeyPoint Agent、Analyst Agent：构造 image list 时也做过滤（双保险）。

**验收**
- 不传任何图片也能跑完整 pipeline（至少到 Analyst；Compliance 本身无图，不需要改）。
- 传了图片但文件不存在：不会崩，最多给 warning。

**注意事项**
- 这是“图片可选”的地基；不做这个，后面加任何模型选择都容易踩坑。

---

### PR-2：新增 Hard Evidence 模块 → `ctx.KLineDataKeyPoints`
**做什么**
- 在 `Context` 新增字段：`KLineDataKeyPoints`
- 新增模块（建议单独目录）：从现有 Tushare 输出（优先用已对齐的 10 日数据）计算：
  - 近 1/3/5/10 日收益、波动/量能异常、均线关系、动量指标摘要等
  - 输出“可给模型直接读”的小 JSON（**不是历史全量 dump**）

**验收**
- 只要 tushare 有数据，`ctx.KLineDataKeyPoints` 必定产出；没数据也要产出带 `error/warnings` 的结构（不抛异常）。
- 结构体积可控（建议几 KB 内，后面喂模型不会爆上下文）。

**注意事项**
- 你们后面还要加“数据聚合器”，所以这个模块要保持“硬证据、可复用、确定性强”，不要混入大段自然语言。

---

### PR-3：KLine-Point Analysis Agent 接入 `KLineDataKeyPoints`（无图走方案A）
**做什么**
- KeyPoint Agent prompt 增加 `KLineDataKeyPoints` 文本上下文：
  - **有图且模型具备 vision**：图像证据 + 数据证据联合分析
  - **无图或模型不具备 vision**：严格执行方案A  
    - `timeframes.*.detected=false`  
    - 输出 `notes_for_analyst` + 新增“数据结论摘要字段”
- 编排顺序调整：确保 KeyPoint Agent 运行前 `KLineDataKeyPoints` 已经生成（通常是 tushare → extractor → keypoint）。

**验收**
- 无图：`Raw_KeyPoint_Analysis` 仍可产出，且 detected=false 符合约定，同时能看到数据摘要。
- 有图：行为不退化，仍能产出原来的 timeframes 结构化 keypoints。

**注意事项**
- “新增数据摘要字段”的命名建议固定成一个一眼能懂的名字；我建议：`kline_data_keypoints_summary`（与 `KLineDataKeyPoints` 语义一致，也符合现有 snake_case 习惯）。

---

### PR-4：Analyst 侧的模型选择规则落地（确保 deepseek/gpt 也不会因图片策略出错）
**做什么**
- Analyst Agent 也走同一套路由：  
  - vision 模型：图片+文本  
  - 非 vision：仅文本（新闻 + 对齐数据 + Raw_KeyPoint_Analysis + KLineDataKeyPoints 摘要/原文）
- Prompt 文案避免在“无图/非 vision”时声称“你会收到三张图”。

**验收**
- 选 deepseek（假设无 vision）+ 给了图片：不会报错，且有明确 warning “图片被忽略”。

---

### PR-5：备份/README/自检脚本同步（把新能力写清楚，便于你后续开发）
**做什么**
- Backup 增补保存：`KLineDataKeyPoints.json`（可选再生成 md）
- README 更新流程图对应的文字流程与字段说明（尤其是：模型选择规则、图片可选规则、无图策略A、`ctx.KLineDataKeyPoints` 的结构）
- 自检脚本补一个：不依赖图片也能跑的 smoke（至少跑到 KeyPoint/Analyst 的文本模式）

---

## 你这次定下的“流程规则”（我会写进 README 与代码契约）
- 输入端选模型名字 → 决定 API KEY env + 是否支持 vision
- 非 vision 模型：**永远不喂图片**（即使提供了图片）
- vision 模型：默认喂 **图片 + data**；但图片缺失不影响执行
- KeyPoint 无图：`timeframes.*.detected=false` + 给出“数据结论摘要”

---

## 需要你最后确认的 1 个命名点（确认后我们就能进入逐段补细节）
KeyPoint 输出里“数据结论摘要字段”，你是否确认用：
- `kline_data_keypoints_summary`（我推荐，和 `ctx.KLineDataKeyPoints` 一致、可读性强）

你确认这个字段名后，我就能把 PR-0～PR-5 再进一步细化成“每个 PR 改哪些文件/哪些函数/新增哪些字段样例/验收用例”，然后按你说的节奏一段段开始落地实现。

User: 我决定你的上述方案很合适，请你给我整理一个方便喂给AI的文档，以方便后续我唤醒你的记忆，在后续开发过程中能分阶段的开发，同时每个阶段你能通过读取该文档快速知道我们整体在干什么，以方便开发的一致性

GitHub Copilot: 下面是一份“可直接喂给 AI 的项目记忆文档”（Markdown）。内容尽量自洽、可执行、可作为后续迭代的唯一事实来源（Single Source of Truth）。  
我当前无法直接在你工作区里新建文件（此会话未提供写文件工具），你可以把下面内容保存为 `AI_MEMORY.md`（或你喜欢的名字），后续每次开发前先把它发给我即可。

---

# AI_MEMORY.md — StockAgent 架构升级记忆文档（2026-01-08）

## 0. 文档目的
- 让 AI 在后续多轮开发中快速“恢复上下文”，保持实现一致性。
- 约定：本文件优先于口头描述；如与代码不一致，以“最新代码 + 本文件更新版”为准。

---

## 1. 当前代码现状（已对齐）
### 1.1 现有流水线（当前实现）
入口：main.py → `core/orchestrator.py: run_pipeline(ctx)`

当前编排顺序（旧）：
1) 并行三路（`asyncio.gather`）
- kline_keypoints_agent.py 写 `ctx.Raw_KeyPoint_Analysis`
- tushare_collector.py 写 `ctx.Raw_Tushare_*` + `ctx.Analyst_Aligned_10D`
- rss_news_collector.py 写 `ctx.Raw_News`
2) 串行：
- analyst_agent.py 写 `ctx.Raw_Market_Analysis`
3) 串行：
- compliance_agent.py 写 `ctx.Market_Analysis`

### 1.2 现有关键约束（问题点）
- 图片字段在 `core/schemas.py: InputPayload` 已是可选（Optional），但：
  - qwen_vl_client.py 会对 `image_paths` 逐个 `_img_to_data_url(img)`，`img=None` 或文件不存在会抛错。
  - kline_keypoints_agent.py / analyst_agent.py 目前固定传 3 张图，导致无图会硬崩。
- tushare_collector.py 已实现：
  - 25 个自然日 lookback 拉取 `daily_basic` 与 `stk_factor_pro`
  - 裁剪为最近 N 个交易日（默认 10）
  - 生成给分析师的对齐数据 `ctx.Analyst_Aligned_10D`

---

## 2. 本次架构升级的目标（新设计）
### 2.1 两个核心升级
1) 图片输入改为真正可选：无图/缺图不崩；有图也可跑。
2) 引入“硬证据”模块：
- 新增 `DataKeyPointExtractor`（纯 Python）
- 读取 Tushare 历史对齐数据（优先 `ctx.Analyst_Aligned_10D`）
- 生成 `ctx.KLineDataKeyPoints`
- KeyPoint Agent 使用 `KLineDataKeyPoints +（可选）图片` 输出 `ctx.Raw_KeyPoint_Analysis`

### 2.2 未来模型可切换（本次纳入框架）
输入端选择“模型名字”（model profile），系统自动决定：
- 使用哪个 API KEY（env var）
- 是否支持 vision
- 是否喂图片

规则（确定版）：
- 不具备 vision 的模型：无论是否提供图片，**都不喂图片**（images 强制为空），只喂文本/数据
- 具备 vision 的模型：默认喂 “图片 + data”；但若图片缺失/不存在，也不影响执行（图片可选）

### 2.3 KeyPoint Agent 无图策略（确定版：方案A）
- 无图（或模型不支持 vision）时：
  - `timeframes.*.detected = false`（intraday / 5d_intraday / 120d_daily 全部）
  - 仍需输出结论摘要：
    - 写入 `notes_for_analyst`
    - 新增字段：`kline_data_keypoints_summary`（命名确定）

---

## 3. 核心字段与契约（新增/变更）
### 3.1 Context 新增字段（确定）
- `ctx.KLineDataKeyPoints: Optional[Any]`
  - 由 DataKeyPointExtractor 生成
  - 作为“Hard Evidence（硬证据）”的结构化摘要
  - 体积必须可控：目标 < 几 KB（避免后续聚合器/分析师上下文爆炸）

### 3.2 KLineDataKeyPoints 建议结构（v1.0 最小可用）
（可以先用 Any 落地，后续再用 Pydantic 收紧）
- `schema_version`: `"1.0"`
- `end_date_yyyymmdd`: `"YYYYMMDD"`
- `trade_dates`: `list[str]`（升序）
- `latest_snapshot`: `dict`
  - 来自最后一个交易日的 `daily_basic` +（可选）`stk_factor_pro` 关键字段
- `derived_metrics`: `dict`
  - 基于 close/指标计算的摘要，例如：
    - `ret_1d`, `ret_3d`, `ret_5d`, `ret_10d`
    - `ma20_vs_ma60`（使用 `ma_qfq_20/60`）
    - `rsi_6`, `macd_dif/dea`, `atr`, `boll_upper/mid/lower` 等（只用现有字段）
- `key_points`: `list[dict]`
  - 每条包含：`type`, `trade_date`, `value`, `evidence_fields`（指向来源字段名）
- `warnings`: `list[str]`
- `error`: `str | null`

原则：
- 不新增新的 Tushare API（先基于当前 collector 已取到的数据）
- 不 dump 全量历史，输出必须“摘要化、可复用、可审计（带 evidence_fields）”

### 3.3 KeyPoint Agent 输出新增字段（确定）
在 `Raw_KeyPoint_Analysis.raw_text` 里要求模型输出 JSON 时，新增：
- `kline_data_keypoints_summary`: `str`
  - 无图时：必须填
  - 有图时：可填（用于融合“数据证据+图像证据”）

---

## 4. 模型选择框架（Model Profile + 能力矩阵）
### 4.1 输入端（CLI/配置）策略
- 新增一个输入：`model_profile`（字符串）
- `model_profile` 用于决定：
  - provider（qwen/deepseek/openai…）
  - model_id（具体模型）
  - key_env（使用哪个 env var）
  - supports_vision（是否支持图片）
  - supports_stream（可选）

### 4.2 路由规则（确定）
- 如果 `supports_vision == false`：
  - 无论用户是否提供图片：`images=[]`
  - 记录 warning（建议写 `ctx.errors` 或 `ctx.meta.warnings`）
- 如果 `supports_vision == true`：
  - `images = 过滤后的可用图片路径列表`
  - 允许 0 张图也执行（纯文本）

备注：
- Compliance Agent 本身无图输入，不需要改动以适配“图片可选”。

---

## 5. Phase-1 开发节奏（按 PR 切分，逐段完善后执行）
### PR-0：模型选择框架打底（路由层 + 能力矩阵）
目标：输入选模型名字即可；后续所有 Agent 调用统一走路由层。

改动范围（建议）：
- 新增：`core/model_registry.py`（或 `core/llm_router.py`）
  - `ModelSpec`：`provider/model_id/key_env/supports_vision/supports_stream`
  - `MODEL_PROFILES` 字典
  - 统一调用函数：
    - `generate_text(...)`
    - `generate_multimodal(text, images=[])`（内部按 supports_vision 决定是否忽略 images）
- main.py：新增 CLI 参数 `--model_profile`（写入 `ctx.meta` 或 InputPayload）
- KeyPoint/Analyst：后续改为调用路由函数（PR-3/PR-4 再接）

验收：
- 更换 profile 不会引入“图片/接口不匹配”报错
- 输出/ctx 里能看到本次运行用哪个 profile，是否实际使用图片

### PR-1：图片真正可选（先彻底解决“None/缺图硬崩”）
目标：无图/缺图不崩。

改动范围：
- qwen_vl_client.py：过滤无效图片路径；允许 0 图纯文本请求；`images_count` 以过滤后为准
- kline_keypoints_agent.py：构造 `image_paths` 时过滤 None
- analyst_agent.py：构造 `image_paths` 时过滤 None；prompt 不要在无图时强行声称“收到三张图”

验收：
- 不传图跑主流程不硬崩（至少能到 Analyst）
- 图片文件不存在不会硬崩（最多 warning）

### PR-2：新增 DataKeyPointExtractor → 产出 `ctx.KLineDataKeyPoints`
目标：用纯 Python 提炼 Hard Evidence。

改动范围：
- schemas.py：新增 `Context.KLineDataKeyPoints`
- 新增：`extractors/data_keypoint_extractor.py`
  - `run_data_keypoint_extractor(ctx) -> ctx`
  - 输入优先使用 `ctx.Analyst_Aligned_10D`（已对齐且结构化）
  - 产出 `ctx.KLineDataKeyPoints`

验收：
- tushare 有数据时：必定产出结构化 `KLineDataKeyPoints`
- tushare 无数据时：输出带 error/warnings，不抛异常

### PR-3：KeyPoint Agent 接入 `KLineDataKeyPoints`（无图方案A）
目标：KeyPoint 分析基于 data +（可选）图，且无图策略符合约定。

改动范围：
- orchestrator.py：调整执行顺序，确保 keypoint 前已有 data keypoints  
  建议新顺序（Phase-1 目标顺序）：
  1) 并行：tushare + rss_news
  2) 串行：data_keypoint_extractor（写 `ctx.KLineDataKeyPoints`）
  3) 串行：kline_keypoints_agent（消费 `KLineDataKeyPoints` + optional images）
  4) 串行：analyst_agent
  5) 串行：compliance_agent
- kline_keypoints_agent.py：
  - prompt 增加 `ctx.KLineDataKeyPoints`
  - 无图/非 vision：强制 `timeframes.*.detected=false` + 输出 `kline_data_keypoints_summary`

验收：
- 无图也能生成 `Raw_KeyPoint_Analysis.raw_text`，且 detected=false 符合约定
- 有图不退化

### PR-4：Analyst Agent 全面走“模型选择 + vision 规则”
目标：选 deepseek（非 vision）也不报错，自动不喂图。

改动范围：
- analyst_agent.py 改为调用统一路由层
- prompt 根据是否有图/是否支持 vision 做轻微调整（避免幻觉引用）

验收：
- deepseek profile + 提供图片：不会报错，图片被忽略且有 warning
- qwen vision profile + 提供图片：图片 + data 正常输入

### PR-5：备份/README/自检脚本同步（保证可维护）
目标：可追溯、可复现、文档与行为一致。

改动范围：
- main.py：备份 `KLineDataKeyPoints.json`（可选再生成 md）
- README.md：更新流程图对应的新流程与字段
- tests：新增一个不依赖图片的 smoke（可选）

---

## 6. 关键注意事项（避免后续返工）
- `KLineDataKeyPoints` 必须是“摘要”，不要 dump 全量历史。
- 非 vision 模型必须强制忽略图片：不要让用户输入导致执行错误。
- 无图策略必须一致：KeyPoint 输出里 timeframes 全 detected=false，但必须给 `kline_data_keypoints_summary`。
- 先搭框架再补细节：prompt 优化与结构化 parsing 可以放 Phase-2/Phase-3，不要阻塞 Phase-1 跑通。

---

## 7. 术语对照（便于沟通）
- “Hard Evidence”：纯 Python 计算出的数据证据（`ctx.KLineDataKeyPoints`）
- “KeyPoint Agent”：KLine-Point Analysis Agent（输出 `ctx.Raw_KeyPoint_Analysis`）
- “vision 模型”：支持图片输入的模型（例如 Qwen 多模态）
- “非 vision 模型”：不支持图片输入（例如 deepseek 的纯文本模型）

---

如果你愿意，我也可以再给这份文档加一个“模型 profile 示例表”（比如 `qwen-qvq-vision`、`deepseek-chat`、`gpt-4o-mini` 这种占位名），以及明确每个 profile 需要的 env key 名称规则，便于你后续落 CLI 与 .env 的一致性。