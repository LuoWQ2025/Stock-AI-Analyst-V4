# PR-2 完成报告：新增 Hard Evidence 模块

**完成时间**：2026年1月8日  
**状态**：✅ 开发完成，待测试验证

---

## 一、本次升级目标

在 `Context` 新增 `KLineDataKeyPoints` 字段，从 Tushare 获取的 K 线数据中提取"硬证据"（价格涨跌、成交量异常、均线状态等），为后续 AI 分析提供精准的数据支撑。

---

## 二、改动文件清单

### 1. 新增文件（3个）
| 文件 | 作用 |
|------|------|
| `extractors/__init__.py` | 数据特征提取器模块声明 |
| `extractors/data_keypoint_extractor.py` | 核心逻辑：从 K 线数据提取硬证据 |
| `PR-2_完成报告.md` | 本报告 |

### 2. 修改文件（5个）
| 文件 | 改动内容 |
|------|---------|
| `clients/tushare_client.py` | 新增 3 个函数：`fetch_intraday_30min`、`fetch_5days_1hour`、`fetch_120days_daily` |
| `collectors/tushare_collector.py` | 新增生成 `ctx.KLine_Fitting_Data` 的逻辑 |
| `core/schemas.py` | `Context` 类新增 2 个字段：`KLine_Fitting_Data`、`KLineDataKeyPoints` |
| `core/orchestrator.py` | 调整执行顺序：tushare/news 并行 → extractor 串行 → keypoint 串行 |
| `main.py` | 备份逻辑新增保存 `KLine_Fitting_Data.json` 和 `KLineDataKeyPoints.json` |

---

## 三、数据流向设计

```
Tushare API
    ├─ 路径1（原有）：daily_basic + stk_factor_pro（10日）
    │   → ctx.Analyst_Aligned_10D
    │   → Analyst Agent（用于感知市场趋势）
    │
    └─ 路径2（PR-2 新增）：分钟线 + 日K
        ├─ 日内 30 分钟 K 线（end_date 当天）
        ├─ 5 日 1 小时 K 线（最近 5 个交易日）
        ├─ 120 日日 K 线（最近 120 个交易日）
        → ctx.KLine_Fitting_Data
        → data_keypoint_extractor（纯 Python 提取硬证据）
        → ctx.KLineDataKeyPoints
        → kline_keypoints_agent（消费硬证据 + 可选图片）
```

---

## 四、关键技术实现

### 4.1 Tushare API 调用

**新增 3 个分钟线/日K 获取函数**：

1. **`fetch_intraday_30min(ts_code, trade_date)`**  
   - API：`pro.stk_mins`  
   - 参数：`freq='30min'`  
   - 返回：当天所有 30 分钟 K 线（大约 8 根）
   - ✨ **容错：数据为空时控制台打印提醒**

2. **`fetch_5days_1hour(ts_code, start_date, end_date)`**  
   - API：`pro.stk_mins`  
   - 参数：`freq='60min'`  
   - 返回：最近 5 个交易日的 1 小时 K 线（大约 20 根）
   - ✨ **容错：数据为空时控制台打印提醒**

3. **`fetch_120days_daily(ts_code, start_date, end_date)`**  
   - API：`pro.daily`（注意不是 `daily_basic`）  
   - 返回：最近 120 个交易日的日 K（OHLC + 成交量）
   - ✨ **容错：数据为空时控制台打印提醒**

### 4.2 硬证据提取算法（简单版）

在 `extractors/data_keypoint_extractor.py` 中实现三类分析：

#### 日内 30 分钟 K 线分析
- **快速拉升**：单根 K 线涨幅 > 3%
- **快速下跌**：单根 K 线跌幅 < -3%
- **成交量异常**：成交量 > 平均成交量的 2 倍

#### 5 日 1 小时 K 线分析
- **突破前期高点**：最新 K 线最高价 > 前期所有 K 线最高价

#### 120 日日 K 线分析
- **高位运行**：当前价格百分位 > 80%（处于 120 日价格区间的高位）
- **低位运行**：当前价格百分位 < 20%（处于 120 日价格区间的低位）

**注意**：这些是简单规则，目的是跑通流程。后续可优化为更复杂的技术指标（MACD金叉、布林带突破、形态识别等）。

### 4.3 空数据容错处理

✨ **重要特性：extractor 对空数据完全容错**

每个分析函数都有独立的空数据检查：

```python
if not records or len(records) < 2:
    return {
        "detected": False,
        "key_points": [],
        "summary": "数据不足",
    }
```

**处理逻辑**：
- 🟢 日内 30min 为空 → 跳过，`detected=false`，只分析 5日和120日
- 🟢 5日 1h 为空 → 跳过，`detected=false`，只分析日内和120日
- 🟢 120日为空 → 跳过，`detected=false`，只分析日内周5日
- 🟢 全空 → 三个都是 `detected=false`，不会崩溃

**优点**：
- 无需全量数据，有多少分析多少
- 分钟线权限不足时，仍可提取 120 日的硬证据
- 避免因单个数据源失败导致整个流程崩溃

---

## 五、输出数据结构

### 5.1 `ctx.KLine_Fitting_Data`（三类 K 线原始数据）

```json
{
  "schema_version": "1.0",
  "ts_code": "600519.SH",
  "end_date_yyyymmdd": "20251230",
  "intraday_30min": {
    "trade_date": "20251230",
    "freq": "30min",
    "count": 8,
    "records": [
      {"ts_code": "600519.SH", "trade_time": "20251230 09:30:00", "open": 1200, "high": 1210, "low": 1195, "close": 1205, "vol": 12345}
    ]
  },
  "5days_1hour": {
    "start_date": "20251220",
    "end_date": "20251230",
    "freq": "60min",
    "count": 20,
    "records": [...]
  },
  "120days_daily": {
    "start_date": "20250701",
    "end_date": "20251230",
    "freq": "daily",
    "count": 120,
    "records": [...]
  },
  "warnings": []
}
```

### 5.2 `ctx.KLineDataKeyPoints`（硬证据摘要）

```json
{
  "schema_version": "1.0",
  "end_date_yyyymmdd": "20251230",
  "timeframes": {
    "intraday_30min": {
      "detected": true,
      "key_points": [
        {
          "type": "快速拉升",
          "position": "20251230 10:00:00",
          "value": "+5.8%",
          "evidence": "30min K线：开盘 1200 → 收盘 1270"
        }
      ],
      "summary": "日内共 8 根 30min K线，识别到 2 个关键点"
    },
    "5days_1hour": {
      "detected": true,
      "key_points": [
        {
          "type": "突破前期高点",
          "position": "20251230 14:00:00",
          "value": "最高 1280（前期高点 1260）",
          "evidence": "当前K线最高价突破前期 19 根K线的最高点"
        }
      ],
      "summary": "5日共 20 根 1h K线"
    },
    "120days_daily": {
      "detected": true,
      "key_points": [
        {
          "type": "高位运行",
          "position": "20251230",
          "value": "百分位 85.3%",
          "evidence": "当前价格 1250 处于 120日区间的高位（最高 1300，最低 900）"
        }
      ],
      "summary": "120日共 120 根日K"
    }
  },
  "warnings": []
}
```

---

## 六、验收标准

### 1. 代码无错误 ✅
- 所有文件通过语法检查
- 无导入错误、类型错误

### 2. 功能完整性（待测试）
运行命令：
```bash
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile qwen-qvq
```

**预期结果**：
- ✅ 在 `Backup` 目录生成 `600519_..._KLine_Fitting_Data.json`
- ✅ 在 `Backup` 目录生成 `600519_..._KLineDataKeyPoints.json`
- ✅ 两个 JSON 文件结构符合设计规范
- ✅ 无异常崩溃，即使数据不足也能产出带 `error` 字段的结构化输出

### 3. 执行顺序正确（待验证）
查看控制台日志，执行顺序应为：
```
[tushare] + [rss_news] (并行)
    ↓
[data_keypoint_extractor] (串行)
    ↓
[kline_keypoints] (串行)
    ↓
[analyst] (串行)
    ↓
[compliance] (串行)
```

---

## 七、后续优化方向（PR-3 及以后）

### 短期（PR-3）
1. **kline_keypoints_agent 消费 KLineDataKeyPoints**  
   在 Prompt 中新增一段"硬证据"输入，让 AI 结合图片和数据进行分析。

2. **Analyst Agent 消费 KLineDataKeyPoints**  
   在市场分析 Prompt 中融入硬证据，提升分析准确性。

### 中期（PR-4/5）
1. **优化提取算法**  
   - 新增 MACD 金叉/死叉识别
   - 新增布林带突破/回落识别
   - 新增形态识别（头肩顶、双底等）

2. **新增周线数据**  
   在 `KLine_Fitting_Data` 中增加"周K线"维度。

3. **动态阈值**  
   当前"涨幅 > 3%"是固定阈值，后续可根据股票波动率动态调整。

### 长期（PR-6+）
1. **机器学习特征工程**  
   基于历史数据训练模型，自动识别"高概率反转信号"。

2. **实时数据流**  
   从"批量分析"升级为"实时监控"，秒级更新硬证据。

---

## 八、注意事项

1. **Tushare 权限要求**  
   分钟线接口（`pro.stk_mins`）需要 **积分 >= 2000** 或付费用户权限。如果没有权限，会返回空 DataFrame，但不会导致程序崩溃（已做容错处理）。
   
   ✨ **已优化：分离分钟线和日线K线采集逻辑**
   - 120 日K线使用 `pro.daily` 接口，**不受分钟线权限限制**
   - 分钟线（30min/1h）和日线（120日）**独立采集、独立容错**
   - 分钟线失败时，120日K线仍可正常获取
   - 控制台会打印友好提醒：`⚠️  [Tushare] 分钟线接口权限不足（需积分≥2000），已跳过日内周5日K线`

2. **数据采集失败提醒**  
   每个 Tushare 函数在数据为空时会主动打印提醒：
   - `⚠️  [Tushare] 日内30min K线数据未成功获取（600519.SH @ 20251230）`
   - `⚠️  [Tushare] 5日1h K线数据未成功获取（600519.SH 20251220~20251230）`
   - `⚠️  [Tushare] 120日K线数据未成功获取（600519.SH ...）`
   
   这样你就能清楚知道哪些数据获取成功、哪些失败。

3. **数据量控制**  
   - 日内 30min：约 8 条记录
   - 5日 1h：约 20 条记录
   - 120日日K：约 120 条记录
   - 总体积：< 50KB（符合"可直接喂模型"的要求）

3. **算法简单优先**  
   当前版本只实现最基础的特征提取，目的是**跑通流程、验证可行性**。后续你可以在 `extractors/data_keypoint_extractor.py` 中自由优化算法，不影响其他模块。

4. **PR-2 不改 KeyPoint Agent 逻辑**  
   本阶段只负责**产出** `KLineDataKeyPoints`，`kline_keypoints_agent` 还不会消费它（PR-3 才会修改 Agent 的 Prompt 让其读取硬证据）。

---

## 九、测试建议

### 测试用例 1：正常情况
```bash
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile qwen-qvq
```
**预期**：产出完整的 `KLine_Fitting_Data.json` 和 `KLineDataKeyPoints.json`。

### 测试用例 2：数据不足
选择一个新上市的股票（历史数据不足 120 天）。  
**预期**：`KLineDataKeyPoints.json` 中有 `warnings` 字段提示"120日日K不足"，但不崩溃。

### 测试用例 3：无分钟线权限
如果 Tushare 账号无分钟线权限。  
**预期**：`KLine_Fitting_Data.json` 中 `intraday_30min.count=0`，有 `error` 字段，但不影响其他模块运行。

---

## 十、技术文档

### 相关代码文件
- **数据获取**：[`clients/tushare_client.py`](clients/tushare_client.py#L80-L160)
- **数据整合**：[`collectors/tushare_collector.py`](collectors/tushare_collector.py#L180-L270)
- **特征提取**：[`extractors/data_keypoint_extractor.py`](extractors/data_keypoint_extractor.py#L1-L200)
- **数据流向**：[`core/orchestrator.py`](core/orchestrator.py#L20-L35)
- **Schema 定义**：[`core/schemas.py`](core/schemas.py#L95-L105)

### Tushare API 文档
- 分钟线数据：https://tushare.pro/document/2?doc_id=370
- 日K数据：https://tushare.pro/document/2?doc_id=27

---

**PR-2 开发完成！请运行测试验证功能正常性。** 🎉
