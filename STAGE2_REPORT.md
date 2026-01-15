# 阶段2 开发报告：拆分加工 Collector（先串行接入，降低排错难度）

日期：2026-01-13

## 1. 阶段目标回顾
阶段2目标是把“对齐数据（Analyst_Aligned_10D）”和“K线拟合组装（KLine_Fitting_Data）”从 `tushare_collector` 拆出去，形成 **Raw 采集（外部IO）** + **纯加工 Collector（无外部IO）** 的职责边界，并先采用串行接入以降低排错难度。

**Definition of Done（计划要求）**
- ✅ 新增 `Core_Data_Collector` 能稳定产出 `Analyst_Aligned_10D`（结构与现有一致）。
- ✅ 新增 `KLine_Data_Collector` 能稳定产出 `KLine_Fitting_Data`（结构与现有一致）。
- ✅ `DataKeyPointExtractor` 输入不变（仍从 `KLine_Fitting_Data` 读取），整条链路可跑通。

## 2. 变更摘要
### 2.1 新增纯加工 Collector
#### A) Core_Data_Collector → Analyst_Aligned_10D
新增文件：
- [collectors/core_data_collector.py](collectors/core_data_collector.py)

**输入（从 Context 读取）**
- `Raw_Tushare_Daily_Basic_Range`
- `Raw_Tushare_Stk_Factor_Pro_Range`

**输出（写入 Context）**
- `Analyst_Aligned_10D`

**关键实现点**
- 输出结构保持与原实现一致：`schema_version/end_date_yyyymmdd/lookback_calendar_days/max_trading_days/basis/trade_dates/rows/warnings`。
- 对齐规则：以 `daily_basic.records[*].trade_date` 为主键对齐 `stk_factor_pro`（缺失允许 `null`）。
- 清洗：`daily_basic` 去掉 `ts_code/turnover_rate/turnover_rate_f`；`stk_factor_pro` 去掉 `ts_code`。
- 空值容错：raw 缺失/返回 error 时不崩溃，写入 `warnings` 说明。

#### B) KLine_Data_Collector → KLine_Fitting_Data
新增文件：
- [collectors/kline_data_collector.py](collectors/kline_data_collector.py)

**输入（从 Context 读取）**
- `Raw_Kline_Intraday_30min`
- `Raw_Kline_5days_1hour`
- `Raw_Kline_120days_daily`

**输出（写入 Context）**
- `KLine_Fitting_Data`

**关键实现点**
- 输出结构保持与原实现一致：包含 `intraday_30min / 5days_1hour / 120days_daily / warnings`。
- 空值容错：Raw 缺失时也输出三段结构（`count=0/records=[]`），并在 `warnings` 写明缺失原因。
- 过渡兼容：若 Raw_Kline_* 尚未产出、但旧链路已有 `KLine_Fitting_Data`，则不覆盖（避免阶段边界前后混用时回归）。

### 2.2 收敛 Tushare Collector 输出边界（Raw 化）
修改文件：
- [collectors/tushare_collector.py](collectors/tushare_collector.py)

**变化**
- 移除：`Analyst_Aligned_10D` 与 `KLine_Fitting_Data` 的生成（职责迁移至新 collector）。
- 新增/输出：
  - `Raw_Kline_Intraday_30min`
  - `Raw_Kline_5days_1hour`
  - `Raw_Kline_120days_daily`
- 保留：
  - `Raw_Tushare_Daily_Basic_Range`
  - `Raw_Tushare_Stk_Factor_Pro_Range`

**Raw_Kline_* 结构约定**
- 每个 Raw 都是 dict，并包含：`schema_version/ts_code/end_date_yyyymmdd/freq/count/records/warnings`，失败时附加 `error`。

### 2.3 编排调整：Phase A 后串行接入纯加工 Collector
修改文件：
- [core/orchestrator.py](core/orchestrator.py)

**变化**
- Phase A 并行 IO：保持 `tushare` + `rss_news` 并行。
- Phase A 结束后串行新增两步：
  1) `core_data_collector`（产出 `Analyst_Aligned_10D`）
  2) `kline_data_collector`（产出 `KLine_Fitting_Data`）
- 下游链路保持不变：`DataKeyPointExtractor` 继续从 `KLine_Fitting_Data` 读取。

### 2.4 Smoke 与测试同步
修改文件：
- [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)

新增文件：
- [tests/test_stage2_collectors.py](tests/test_stage2_collectors.py)

**变化**
- smoke 脚本在执行 `run_tushare_collector` 后，追加执行 `run_core_data_collector`、`run_kline_data_collector`。
- smoke 输出新增落盘：`Raw_Kline_*` 和 `KLine_Fitting_Data`。
- 新增单测验证两个新 collector 的输出结构稳定性与关键字段清洗。

## 3. 验收与测试结果
- `pytest -q`：`11 passed`（存在 2 个历史 warning，与阶段2变更无关）。

## 4. 兼容性与风险评估
### 4.1 兼容性
- `DataKeyPointExtractor` 不改动、输入字段仍为 `KLine_Fitting_Data`。
- `Core_Data_Collector` 输出结构与旧版 `Analyst_Aligned_10D` 保持一致，尽量减少 prompt/下游依赖波动。

### 4.2 风险点
- 当前 `Raw_Kline_*` 的字段命名与 Phase A/B 最终契约一致，但其 records 的字段内容仍由 Tushare API 决定；后续阶段若对 records 做字段标准化，需要在 collector 或 client 层统一。
- `kline_data_collector` 的“过渡不覆盖”逻辑是为阶段2兼容而加，阶段5（彻底 Raw 化）后应可移除。

## 5. 回滚策略
- 回滚编排：将 [core/orchestrator.py](core/orchestrator.py) 恢复为旧顺序即可。
- 新增文件可保留：不接入 orchestrator 时不会影响运行。

涉及文件列表：
- 新增：
  - [collectors/core_data_collector.py](collectors/core_data_collector.py)
  - [collectors/kline_data_collector.py](collectors/kline_data_collector.py)
  - [tests/test_stage2_collectors.py](tests/test_stage2_collectors.py)
- 修改：
  - [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - [core/orchestrator.py](core/orchestrator.py)
  - [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)

## 6. 下一步建议（进入阶段3）
- 实施新闻链路重构：将 `rss_news_collector` 输出字段从 `Raw_News` 迁移至 `RSS_Raw_News`，新增 `news_collector` 产出 `Collected_News`（空结构可用，且“不回退”）。
