# PR-5 完成报告：备份优化 + README 同步 + 自检入口补齐

## 一、任务目标

PR-5 的目标是把“可复现 + 可回溯”的关键产物保留下来，同时减少无意义的备份体积，并把文档与自检入口同步到最新实现。

- **备份优化**：减少冗余/中间态文件（尤其是体积较大的 Tushare Range 原始输出），但不影响问题定位与复现
- **README 更新**：让流程顺序、备份清单与当前代码一致
- **自检脚本同步**：明确可运行的自检入口

---

## 二、最终落地策略（与最初方案的差异）

最初方案里曾建议进一步删除 `KLine_Fitting_Data.json`、`InputContent_kline_keypoints_agent.json` 等中间信息。

但你后续明确要求：
- ✅ **必须保留** `KLine_Fitting_Data.json`
- ✅ **必须保留** `InputContent_kline_keypoints_agent.json`

因此 PR-5 的最终策略是：
- 只删除 3 份“高体积且对回溯价值有限”的 Tushare 原始 Range/快照备份
- 保留 K 线拟合数据与 KeyPoint Agent 输入内容，以保证“硬证据复现链路”完整

---

## 三、核心改动内容

### 3.1 备份清单优化（main.py）

在单次运行的备份阶段，**不再备份**：
- `Raw_Tushare_Daily_Data.json`
- `Raw_Tushare_Daily_Basic_Range.json`
- `Raw_Tushare_Stk_Factor_Pro_Range.json`

**继续备份并明确为关键产物**：
- 输入层：`Raw_News.json`、`Analyst_Aligned_10D.json`、K 线图片
- 硬证据与复现：`KLine_Fitting_Data.json`、`KLineDataKeyPoints.json`、`InputContent_kline_keypoints_agent.json`
- Agent 输出：`Raw_KeyPoint_Analysis.json/.md`、`Raw_Market_Analysis.json/.md`、`Market_Analysis.json/.md`

另外，随着“数据聚合器”节点加入分析师前置链路：
- ✅ 新增备份：`AggregatedData.json`（标准化后的统一输入）

### 3.2 README 同步（README.md）

同步内容：
- 更新“端到端流程顺序”，与 `core/orchestrator.py` 当前编排一致（并行抓取 → 硬证据提取 → KeyPoint → 聚合 → Analyst → Compliance）
- 更新“Backup 全量备份清单”，与 `main.py` 实际写入一致
- 在“常用自检脚本”里补齐 `tests/test_backup_utils.py`

---

## 四、代码变更清单

- 备份策略调整与新增聚合数据备份：[main.py](main.py)
- README：流程/备份/自检入口同步：[README.md](README.md)

（注：聚合数据本身的生成与流水线接入属于同一轮调整的配套能力，相关实现位于 `core/aggregator.py`、`core/orchestrator.py`、`core/schemas.py`、`agents/analyst_agent.py`。）

---

## 五、验收方式（建议按顺序）

1) 跑一次端到端（可用非 vision 模型验证“无图也能跑通”）：
```bash
python main.py --stock_name 润泽科技 --stock_code 300442.SZ --end_date 20260108 --model_profile deepseek-chat
```

2) 检查备份目录 `Backup/{YYMMDD-HHMM}_{stock_name}/` 中：
- 不应再出现 `Raw_Tushare_Daily_Data.json / Raw_Tushare_Daily_Basic_Range.json / Raw_Tushare_Stk_Factor_Pro_Range.json`
- 应能看到 `AggregatedData.json`、`KLine_Fitting_Data.json`、`InputContent_kline_keypoints_agent.json`

3) 跑备份工具自检：
```bash
python tests/test_backup_utils.py
```

---

## 六、风险与回滚

- 风险：删除 Tushare Range/快照备份后，如果需要追溯“更长区间的原始数据”，将无法直接从备份还原，只能依赖再次调用 Tushare 拉取。
- 回滚：如果你希望恢复旧备份策略，只需在 `main.py` 备份段落重新加回 3 个 `save_json_with_prefix(...)` 分支即可。

---

## 七、结论

PR-5 已落地：
- 备份更精简但仍可复现关键链路（且按你的要求保留了拟合数据与 KeyPoint 输入）
- README 已与当前实现保持一致
- 自检入口已补齐，便于快速验证备份与核心能力
