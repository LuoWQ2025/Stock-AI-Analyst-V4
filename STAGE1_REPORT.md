# 阶段1 开发报告：契约与入口参数（最小改动，先跑通）

日期：2026-01-13

## 1. 阶段目标回顾
阶段1目标是“只改契约与入口参数透传”，不引入新业务逻辑、尽量不改变现有流水线执行路径。

**Definition of Done（计划要求）**
- ✅ `InputPayload` 默认值生效：未传参时 `tushare_lookback_trading_days=14`、`tushare_flash_news_lookback_days=30`。
- ✅ `Context` 能包含新增字段（即使暂时一直为 `None`），并且不再包含 `Raw_Tushare_Daily_Data`。
- ✅ CLI 与 CSV 入口能传入 `tushare_flash_news_lookback_days`。

## 2. 变更摘要（最小改动清单）
### 2.1 契约（schemas）
- 更新 `InputPayload.tushare_lookback_trading_days` 默认值：`10 → 14`
- 新增 `InputPayload.tushare_flash_news_lookback_days: int = 30`
- `Context`：
  - 删除字段：`Raw_Tushare_Daily_Data`
  - 新增“最终形态”字段占位（阶段1先允许为 `None`，避免影响现有链路）
    - Raw：`Raw_Kline_Intraday_30min` / `Raw_Kline_5days_1hour` / `Raw_Kline_120days_daily` / `Raw_Flash_News` / `Raw_Other_Data` / `RSS_Raw_News`
    - Collector：`Collected_News` / `Collected_Other_Data`

对应文件：
- [core/schemas.py](core/schemas.py)

### 2.2 CLI 入口（单票）
- 新增参数：`--tushare_flash_news_lookback_days`（默认 30）
- 同步参数默认值：`--tushare_lookback_trading_days` 默认 14
- 透传至 `InputPayload(..., tushare_flash_news_lookback_days=...)`

对应文件：
- [main.py](main.py)

### 2.3 CSV 入口（批量）
- CSV 支持新增列：`tushare_flash_news_lookback_days`
- 同步默认值：`tushare_lookback_trading_days=14`、`tushare_flash_news_lookback_days=30`
- 更新 CSV 模板表头、示例行、说明文字

对应文件：
- [core/batch_utils.py](core/batch_utils.py)

### 2.4 删除旧字段的全链路收敛
- `collectors/tushare_collector.py`：
  - 移除 `ctx.Raw_Tushare_Daily_Data` 旧字段生成与异常兜底
  - 同步 collector 内默认 lookback 读取：缺省回退 `14`

对应文件：
- [collectors/tushare_collector.py](collectors/tushare_collector.py)

### 2.5 文档与 Smoke 同步
- README：移除 `Raw_Tushare_Daily_Data` 的兼容字段说明
- smoke 脚本：`--lookback_days` 默认 `10 → 14`

对应文件：
- [README.md](README.md)
- [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)

## 3. 验收与测试结果
### 3.1 静态检查
- 关键文件无 VS Code Problems：`core/schemas.py`、`main.py`、`core/batch_utils.py`、`collectors/tushare_collector.py`、`tests/tushare_json_output_smoke.py`

### 3.2 单元测试（pytest）
- 安装依赖：补装 `pytest`
- 解决测试基建问题：为 `tests/test_backup_utils.py` 增加缺失的 `backup_dir` fixture
- 最终结果：`9 passed`（有 2 个 warning，见下）

新增文件：
- [tests/conftest.py](tests/conftest.py)

**已知 warnings（不影响阶段1目标）**
- Pydantic v2：`class Config` 方式已被标记 deprecated（后续可在非本阶段统一迁移到 `ConfigDict`）。
- `test_make_backup_dir` 返回值非 None：pytest 建议用 `assert`，后续可清理。

## 4. 兼容性与风险评估
### 4.1 兼容性
- `Context` 新增字段均为 `Optional[Any] = None`，阶段1不会强制下游使用，确保现有 pipeline 不因缺字段崩溃。
- 删除 `Raw_Tushare_Daily_Data`：已同步移除其生成点与文档引用；当前仓库内无其他 Python 引用点。

### 4.2 可能影响点
- 旧 prompt / 旧备份若曾依赖 `Raw_Tushare_Daily_Data`，在阶段1后不再产生该字段；需要通过 `Raw_Tushare_Daily_Basic_Range` 的 records 来替代。

## 5. 回滚策略
本阶段仅涉及 schema/入口参数/旧字段删除：
- 回滚文件集合：
  - [core/schemas.py](core/schemas.py)
  - [main.py](main.py)
  - [core/batch_utils.py](core/batch_utils.py)
  - [collectors/tushare_collector.py](collectors/tushare_collector.py)
  - [tests/tushare_json_output_smoke.py](tests/tushare_json_output_smoke.py)
  - [README.md](README.md)
  - [tests/conftest.py](tests/conftest.py)（仅测试基建，回滚不影响运行）

## 6. 下一步建议（进入阶段2）
- 按计划进入“阶段2：拆分加工 Collector（先串行接入）”
  - 新增 `collectors/core_data_collector.py`、`collectors/kline_data_collector.py`
  - 在 [core/orchestrator.py](core/orchestrator.py) Phase A 后串行调用两者（先降低排错难度）
  - 保持输出结构与现有消费者兼容（优先保证字段名/层级/类型一致）。
