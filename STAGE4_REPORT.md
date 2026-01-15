# 阶段4 开发报告：Other Data 首期（券商研报，近半年，原始列表为主）

日期：2026-01-13

## 1. 阶段目标回顾
阶段4目标是把“券商研报（近半年）”链路打通，形成 **Raw_Other_Data（采集）→ Collected_Other_Data（纯加工）** 的职责边界。

核心要求：
- **原始列表为主**：尽量保留原始字段，不做复杂二次加工。
- **允许空结构**：无权限/无数据/接口不稳定时，仍输出标准 JSON，不让下游崩。

**Definition of Done（计划要求）**
- ✅ `Tushare_Raw_Collector` 能拉取研报 raw（近半年窗口），写入 `Raw_Other_Data`。
- ✅ `Other_Data_Collector` 将 `Raw_Other_Data` 转为 `Collected_Other_Data`（原始列表为主，按 `report_date` 最新）。
- ✅ 无权限/无数据时：`Collected_Other_Data` 输出空结构并附带 `warnings/error`。

## 2. 变更摘要
### 2.1 Tushare Client：新增研报接口封装 + 近半年窗口计算
修改文件：
- [clients/tushare_client.py](clients/tushare_client.py)

新增能力：
- `calc_start_date_by_days(end_date, days=180)`：计算 `start_date = end_date - 180天`（自然日近似）。
- `fetch_broker_reports_range(ts_code, start_date, end_date, fields=None)`：调用研报接口拉取区间数据，并做“尽力排序”。
- `_query_pro_with_fallbacks(...)`：对日期参数命名差异做兜底（例如 `start_date` vs `begin_date`），减少因接口细节差异导致的崩溃。

说明：研报接口在不同账号/版本下字段可能不完全一致，因此本阶段以“best-effort 拉通链路 + 空结构兜底”为主，后续再逐步收紧字段契约。

### 2.2 Tushare Raw Collector：产出 `Raw_Other_Data`
修改文件：
- [collectors/tushare_collector.py](collectors/tushare_collector.py)

新增输出（写入 Context）：
- `ctx.Raw_Other_Data`

结构约定（标准 JSON）：
- `schema_version/api_name/ts_code/end_date_input/end_date_yyyymmdd/request_params/fields/count/records/warnings/error?`

容错策略：
- 接口返回空：仍输出结构，并写 `error="... empty ..."`。
- 异常（无权限/参数不匹配/网络等）：输出空结构并写 `error`，同时追加 `ctx.errors` 便于定位。

### 2.3 新增纯加工 Collector：`Other_Data_Collector` → `Collected_Other_Data`
新增文件：
- [collectors/other_data_collector.py](collectors/other_data_collector.py)

输入：
- `ctx.Raw_Other_Data`

输出：
- `ctx.Collected_Other_Data`

关键实现点：
- **原始列表为主**：records 尽量保留原字段，仅补充/归一 `report_date` 用于排序。
- **字段归一**：兼容多个可能字段名（`report_date/rpt_date/ann_date/pub_date/date`），尽最大努力抽取 `report_date`。
- **排序规则**：按 `report_date` 倒序。
- **标准空结构**：raw 缺失/无效时也输出：`count=0/records=[]/warnings`，不中断流水线。

### 2.4 编排与备份/Smoke 接入
修改文件：
- [core/orchestrator.py](core/orchestrator.py)
- [main.py](main.py)
- [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)

变化：
- 编排：在 Phase A 后（当前仍为串行接入以降低排错难度）新增 `other_data_collector`。
- 备份：新增备份文件：`Raw_Other_Data.json`、`Collected_Other_Data.json`。
- smoke：落盘新增 `Raw_Other_Data_*` 与 `Collected_Other_Data_*`，便于快速人工核对。

## 3. 验收与测试结果
新增测试文件：
- [tests/test_stage4_other_data_collector.py](tests/test_stage4_other_data_collector.py)

覆盖点：
- 无 raw 输入时仍输出标准结构（空 records）。
- 多种日期字段混用时，`Collected_Other_Data.records` 能按 report_date 倒序排序。

测试结果：
- `pytest -q`：`15 passed`（存在 2 个历史 warning，与阶段4功能目标无关）。

## 4. 兼容性与风险评估
### 4.1 兼容性
- `Raw_Other_Data` / `Collected_Other_Data` 均为 dict 结构，且允许空结构输出，能被后续阶段（聚合器/分析师）安全消费。
- 本阶段不改变既有下游依赖字段（除新增字段外）。

### 4.2 风险点
- 研报接口的字段名与参数在 Tushare 侧可能存在差异：
  - 本阶段用 `_query_pro_with_fallbacks` 做了参数名兜底，但仍建议你在进入阶段5收口前确认“最终采用的接口名与关键字段”（计划里也标注需确认）。
- 当前排序策略以字符串比较为主：
  - 对 `YYYYMMDD` / `YYYY-MM-DD` 都能稳定排序；若未来出现其他格式可再增强解析。

## 5. 回滚策略
- 回滚编排：将 [core/orchestrator.py](core/orchestrator.py) 去掉 `other_data_collector` 接入即可。
- 回滚采集：撤销 [collectors/tushare_collector.py](collectors/tushare_collector.py) 中 Stage4 段落即可。
- 新增文件可保留：不接入 orchestrator 时不会影响运行。

涉及文件列表：
- 新增：
  - [collectors/other_data_collector.py](collectors/other_data_collector.py)
  - [tests/test_stage4_other_data_collector.py](tests/test_stage4_other_data_collector.py)
- 修改：
  - [clients/tushare_client.py](clients/tushare_client.py)
  - [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - [core/orchestrator.py](core/orchestrator.py)
  - [main.py](main.py)
  - [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)

## 6. 下一步建议（进入阶段5）
- 阶段5重点是“收口到最终形态”：Phase B 并行化、Aggregator 极简化、以及 smoke/README/备份清单全同步。
- 进入阶段5前建议先确认：研报接口最终字段（至少稳定 `report_date` 或等价字段）与接口命名是否需要从 `report_rc` 调整为其他接口。