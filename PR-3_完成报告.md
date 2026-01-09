# PR-3 完成报告：KeyPoint Agent 接入数据证据（支持纯数据分析）

**完成时间**：2026年1月8日  
**状态**：✅ 开发完成，待测试验证

---

## 一、本次升级目标

让 KeyPoint Agent 变成"数据 + 图片双证据分析专家"，支持在无图情况下基于数据进行K线关键点分析。

### 核心功能
1. **有图且模型具备 vision**：图像证据 + 数据证据联合分析
   - `timeframes.*.detected = true`
   - `evidence` 描述图像特征并用数据验证
   
2. **无图或模型不具备 vision**：严格基于数据证据分析（方案A）
   - `timeframes.*.detected = false`（因为没有图像证据）
   - 但 `timeframes.*.key_points` 不能为空！必须填写基于数据的关键点
   - `evidence` 改为"数据证据：..."（给出具体数值和计算依据）
   - `notes_for_analyst` 说明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"

---

## 二、改动文件清单

### 1. 修改文件（3个）

| 文件 | 改动内容 | 行数变化 |
|------|---------|---------|
| `agents/kline_keypoints_agent.py` | 核心逻辑改造：增加数据上下文、动态 Prompt、InputContent 备份 | +120 行 |
| `core/schemas.py` | 新增字段：`InputContent_kline_keypoints_agent` | +2 行 |
| `main.py` | 备份逻辑：保存 InputContent 到 Backup 目录 | +4 行 |

---

## 三、详细改动内容

### 3.1 agents/kline_keypoints_agent.py（主要改动）

#### 改动 1：增加数据证据使用规则到 SYSTEM_PROMPT（第 43-52 行）

**新增内容**：
```python
【数据证据使用规则】
- 你会收到"数据硬证据（自动提取）"和"精简K线数据"：
  - 如果同时有图片：优先看图，用数据验证（如"图上突破+数据确认突破1280"）
  - 如果没有图片：严格基于数据进行分析，不要臆测图像内容
- 无图时，你的输出规则：
  - timeframes.*.detected 必须为 false（因为没有图像证据）
  - **但 timeframes.*.key_points 不能为空！必须填写基于数据的关键点**
  - evidence 字段改为"数据证据：..."（不再说"图上看到"），给出具体数值和计算依据
  - confidence 通常为 0.8-1.0（数据精确度高于图像）
  - notes_for_analyst 写明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"

**重要**：detected=false 不等于"什么都不写"，而是"用数据证据替代图像证据"
```

**作用**：让 AI 明确知道"有数据就可以工作，不一定需要图"，并强调无图时必须在 `timeframes.*.key_points` 里填写基于数据的关键点。

---

#### 改动 2：修改 USER_PROMPT_TEMPLATE 支持动态判断有图/无图（第 52-58 行）

**原来的内容**：
```python
你会收到 3 张图（按顺序）：
1) 日内分时
2) 5日分时
3) 120日K线
```

**改成**：
```python
图片情况：{image_hint}

{task_description}
```

**作用**：根据是否有图片，动态调整 Prompt 内容。

---

#### 改动 3：更新输出格式说明，明确有图/无图时的规则（第 95-106 行）

**更新后的说明**：
```
说明：
- timeframes：每个周期的关键点分析
  - 有图时：detected=true，基于图像的关键点，evidence 描述图像特征并用数据验证
  - 无图时：detected=false，但 key_points 仍需填写基于数据的关键点，evidence 改为"数据证据：..."并给出具体数值
- notes_for_analyst：给分析师的重要备注
  - 无图时必须说明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"
```

**作用**：明确告诉 AI，无图时 `timeframes.*.key_points` 不能为空，必须填写基于数据的关键点。

---

#### 改动 4：run_kline_keypoints_agent 函数完全重构（第 107-184 行）

**新增逻辑**：

1. **动态判断有图/无图**（第 115-143 行）：
```python
has_images = bool(image_paths)

if has_images:
    image_hint = "你会收到 3 张图（按顺序）：1) 日内分时 2) 5日分时 3) 120日K线"
    task_description = "任务：结合图像证据和数据证据..."
else:
    image_hint = "注意：本次无图片输入，仅基于数据证据分析"
    task_description = (
        "任务：基于数据硬证据和精简K线数据进行分析。\n"
        "**关键规则（请严格遵守）**：\n"
        "1. timeframes.*.detected 必须为 false（因为缺少图像证据）\n"
        "2. 但 timeframes.*.key_points 不能为空！必须填写基于数据的关键点：\n"
        "   - position: 具体时间点（如'10:30'、'最新'、'当前'）\n"
        "   - type: 从数据识别的类型（如'快速拉升'、'突破前高'、'放量下跌'、'高位运行'）\n"
        "   - evidence: 必须以'数据证据：'开头，给出具体数值和计算依据\n"
        "   - confidence: 0.8-1.0（数据的可信度，通常高于图像因为数值精确）\n"
        "3. notes_for_analyst: 说明'本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态'"
    )
```

2. **拼接数据证据上下文**（第 145-148 行）：
```python
data_context = _build_data_context(ctx)
if data_context:
    user_prompt += "\n\n" + data_context
```

3. **备份 InputContent（用于风控审查）**（第 160-176 行）：
```python
ctx.InputContent_kline_keypoints_agent = {
    "schema_version": "1.0",
    "agent": "KeyPointAnalyst",
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "system_prompt": SYSTEM_PROMPT,
    "user_prompt": user_prompt,  # 包含动态生成的所有文本（含数据上下文）
    "meta": {
        "stock_name": stock_name,
        "stock_code": stock_code,
        "end_date": end_date,
        "has_images": has_images,
        "images_count": len(image_paths),
        "data_sources": {
            "kline_data_keypoints": bool(ctx.KLineDataKeyPoints),
            "kline_fitting_data": bool(ctx.KLine_Fitting_Data),
        },
    },
}
```

---

#### 改动 5：ctx.Raw_KeyPoint_Analysis 增加 data_sources 和更多 meta 字段（第 186-219 行）

**新增字段**：
```python
"inputs": {
    ...
    # 新增：数据来源标记
    "data_sources": {
        "kline_data_keypoints": bool(ctx.KLineDataKeyPoints),
        "kline_fitting_data": bool(ctx.KLine_Fitting_Data),
    },
},
"meta": {
    ...
    # 新增：从路由层获取的元信息
    "model_profile": result.get("model_profile"),
    "provider": result.get("provider"),
    "supports_vision": result.get("supports_vision"),
    "images_provided": len(image_paths),
    "images_used": result.get("images_used"),
    "warnings": result.get("warnings", []),
},
```

**作用**：记录"用了哪些数据源"、"模型能力"，方便后续调试。

---

#### 改动 6：新增 _build_data_context 函数（第 240-320 行）

**函数作用**：把数据证据变成"人类可读的文本"喂给 AI。

**分两层**：
1. **摘要层**（来自 KLineDataKeyPoints）：
   - 日内 30min 摘要：快速拉升、快速下跌、放量等
   - 5日 1h 摘要：突破前期高点等
   - 120日摘要：高位运行、低位运行等

2. **数据层**（来自 KLine_Fitting_Data）：
   - 日内 30min：最近 5 根 K 线
   - 5日 1h：最近 10 根 K 线
   - **120日日K：最近 20 根 K 线**（用户要求从10根改为20根）

**为什么不全喂**：120 根 K 线全喂会占用 3000+ tokens，太浪费。

**示例输出**：
```
===== 数据硬证据（自动提取）=====

【日内30分钟】检测到快速拉升和放量
  - 快速拉升: 第3根K线涨幅 +5.8%
  - 成交量异常: 第3根K线成交量 2.5倍于平均

【5日1小时】检测到突破前期高点
  - 突破前期高点: 最新价格 1280 > 前期最高 1250

【120日日K】当前价格处于高位区间
  - 高位运行: 当前价格百分位 85%

===== 精简K线数据（数值参考）=====

【日内30min K线（最近5根）】
  10:00 | 开:1200 高:1210 低:1195 收:1205 量:5000
  10:30 | 开:1205 高:1220 低:1200 收:1215 量:6000
  ...

【5日1h K线（最近10根）】
  2025-01-03 10:00 | 开:1180 高:1190 低:1175 收:1185
  2025-01-03 11:00 | 开:1185 高:1200 低:1180 收:1195
  ...

【120日日K（最近20根）】
  2024-12-15 | 开:1150 高:1160 低:1140 收:1155
  2024-12-16 | 开:1155 高:1165 低:1150 收:1160
  ...
```

---

### 3.2 core/schemas.py

**新增字段**（第 106 行）：
```python
# PR-3 新增：KeyPoint Agent 的输入内容备份（用于风控审查）
InputContent_kline_keypoints_agent: Optional[Any] = None
```

**作用**：在 Context 中增加一个字段来存储 KeyPoint Agent 的输入内容。

---

### 3.3 main.py

**新增备份逻辑**（第 159-161 行）：
```python
# PR-3 新增：KeyPoint Agent 输入内容备份（用于风控审查）
if ctx.InputContent_kline_keypoints_agent is not None:
    save_json_with_prefix(backup_dir, "InputContent_kline_keypoints_agent.json",
                        ctx.InputContent_kline_keypoints_agent, payload.stock_code, timestamp)
```

**作用**：把喂给 KeyPoint Agent 的所有输入内容（System Prompt、User Prompt、数据）保存到 Backup 目录，方便风控审查。

---

## 四、数据流向设计

```
┌──────────────────────────────────────────────────┐
│  输入：stock_code + end_date + 图片（可选）       │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  Tushare 获取数据：                                │
│  ├─ 日内 30min K线                                │
│  ├─ 5日 1h K线                                    │
│  └─ 120日日K                                      │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  Extractor 提取硬证据：                            │
│  └─ KLineDataKeyPoints（摘要）                    │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  _build_data_context 构造文本：                   │
│  ├─ 摘要层（KLineDataKeyPoints）                  │
│  └─ 数据层（KLine_Fitting_Data 精简）             │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  动态构造 Prompt：                                 │
│  ├─ 有图：image_hint + task_description（联合）  │
│  └─ 无图：image_hint + task_description（纯数据）│
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  拼接数据上下文：                                  │
│  user_prompt += "\n\n" + data_context              │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  备份 InputContent：                               │
│  ctx.InputContent_kline_keypoints_agent            │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  调用模型：                                        │
│  call_llm(system_prompt, user_prompt, images)      │
└──────────────────┬───────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────┐
│  输出：                                            │
│  ├─ ctx.Raw_KeyPoint_Analysis（模型输出）         │
│  └─ ctx.InputContent_kline_keypoints_agent（输入） │
└──────────────────────────────────────────────────┘
```

---

## 五、输出数据结构（简化版）

### 5.1 无图时的完整输出示例

```json
{
  "timeframes": {
    "intraday": {
      "detected": false,  // 没有图像证据
      "key_points": [     // 但有数据关键点
        {
          "position": "10:30",
          "type": "fast_rise",
          "price_action": "+5.8% (1200→1270)",
          "volume_action": "放量2.5倍",
          "evidence": "数据证据：10:30 K线收盘1270，较开盘1200涨幅+5.8%（计算：(1270-1200)/1200=5.83%），成交量5000手是日内平均2000手的2.5倍",
          "implication": "短期动能强劲",
          "confidence": 0.95
        }
      ],
      "structure_summary": "日内呈现快速拉升特征，动能强劲",
      "trend_state": "上涨"
    },
    "5d_intraday": {
      "detected": false,
      "key_points": [
        {
          "position": "最新",
          "type": "breakout",
          "price_action": "突破前高1280",
          "evidence": "数据证据：当前收盘1285，突破前5日最高价1280（依据前5日K线high字段）",
          "implication": "突破关键阻力，进入新高区间",
          "confidence": 0.90
        }
      ],
      "structure_summary": "突破前期压力位，确认上升趋势",
      "trend_state": "突破"
    },
    "120d_daily": {
      "detected": false,
      "key_points": [
        {
          "position": "当前",
          "type": "high_position",
          "price_action": "百分位85%",
          "evidence": "数据证据：当前价格1285处于120日区间（最低900，最高1300）的高位，百分位=(1285-900)/(1300-900)=85.4%",
          "implication": "高位风险区，需警惕回调",
          "confidence": 0.92
        }
      ],
      "structure_summary": "处于120日高位区间，技术面存在回调压力",
      "trend_state": "高位震荡"
    }
  },
  "overall_trend": {
    "bias": "bullish",
    "confidence": 0.75,
    "reason": "日内和5日显示上涨动能，但120日处于高位需警惕回调风险"
  },
  "uncertainties": [
    "缺少图像验证，无法判断K线形态（如锤子线、十字星、吞没形态等）",
    "120日高位可能面临技术性回调"
  ],
  "notes_for_analyst": "本次分析完全基于数据，缺少图像验证。数据可信度高（精确数值），但无法判断K线形态。建议结合 Tushare 原始数据验证关键价格点和成交量变化。"
}
```

**关键点**：
- ✅ `timeframes.*.detected = false`（无图像证据）
- ✅ `timeframes.*.key_points` 有完整的数据关键点（不是空数组）
- ✅ `evidence` 以"数据证据："开头，给出具体数值和计算依据
- ✅ `confidence` 为 0.8-1.0（数据精确度高）
- ✅ Analyst Agent 能看到完整的结构化关键点列表

---

### 5.2 ctx.InputContent_kline_keypoints_agent（新增，用于风控审查）

```json
{
  "schema_version": "1.0",
  "agent": "KeyPointAnalyst",
  "generated_at": "2026-01-08 17:25:30",
  "system_prompt": "你是一名拥有多年实战经验的A股趋势交易专家...",
  "user_prompt": "股票名称：贵州茅台\n股票代码：600519.SH\n\n图片情况：注意：本次无图片输入...\n\n===== 数据硬证据（自动提取）=====\n...",
  "meta": {
    "stock_name": "贵州茅台",
    "stock_code": "600519.SH",
    "end_date": "20251230",
    "has_images": false,
    "images_count": 0,
    "data_sources": {
      "kline_data_keypoints": true,
      "kline_fitting_data": true
    }
  }
}
```

**用途**：
- 风控审查：看到底喂给 AI 的 prompt 是什么
- 调试：如果分析质量不好，能回溯输入内容
- 复现：完全一样的输入可以复现结果

---

### 5.2 ctx.Raw_KeyPoint_Analysis（增强版）

**新增字段**：
```json
{
  "inputs": {
    ...
    "data_sources": {
      "kline_data_keypoints": true,
      "kline_fitting_data": true
    }
  },
  "meta": {
    ...
    "model_profile": "qwen-qvq",
    "provider": "qwen",
    "supports_vision": true,
    "images_provided": 0,
    "images_used": 0,
    "warnings": ["模型 deepseek-chat 不支持图片输入，已自动忽略 1 张图片"]
  }
}
```

---

## 六、验收标准

### 测试场景 1：有图 + 有数据（最理想）
```bash
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile qwen-qvq \
  --day_Line ./images/day.png \
  --five_days_Line ./images/5d.png \
  --one_twenty_days_KLine ./images/120d.png
```

**预期结果**：
- ✅ `Raw_KeyPoint_Analysis.json` 的 `raw_text` 包含：
  - `timeframes.*.detected = true`（有图像证据）
  - `timeframes.*.key_points` 有完整的关键点（图像 + 数据验证）
  - `evidence` 同时包含图像描述和数据验证
- ✅ `meta.images_used = 3`
- ✅ `meta.data_sources.kline_data_keypoints = true`
- ✅ `InputContent_kline_keypoints_agent.json` 包含完整的 system_prompt 和 user_prompt（含数据上下文）

---

### 测试场景 2：无图 + 有数据（核心场景）
```bash
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile qwen-qvq
# 不传任何图片参数
```

**预期结果**：
- ✅ 程序正常运行，不崩溃
- ✅ `Raw_KeyPoint_Analysis.json` 的 `raw_text` 包含：
  - `timeframes.*.detected = false`（无图像证据）
  - **`timeframes.*.key_points` 不是空数组！有完整的数据关键点**
  - `evidence` 以"数据证据："开头，给出具体数值和计算依据
  - `notes_for_analyst` 写明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"
- ✅ `meta.images_used = 0`
- ✅ `meta.data_sources.kline_data_keypoints = true`
- ✅ `InputContent_kline_keypoints_agent.json` 中：
  - `user_prompt` 包含"注意：本次无图片输入，仅基于数据证据分析"
  - `user_prompt` 包含完整的数据上下文（摘要 + 精简K线）
  - `meta.has_images = false`

---

### 测试场景 3：DeepSeek + 有图（自动忽略图）
```bash
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile deepseek-chat \
  --day_Line ./images/day.png
```

**预期结果**：
- ✅ 程序正常运行
- ✅ `meta.images_provided = 1`（用户提供了 1 张图）
- ✅ `meta.images_used = 0`（DeepSeek 不支持 vision，图片被自动忽略）
- ✅ `meta.warnings` 包含："模型 deepseek-chat 不支持图片输入，已自动忽略 1 张图片"
- ✅ 输出符合"无图场景"规则（`detected=false`）

---

## 七、关键技术细节

### 7.1 数据量控制策略

| 数据源 | 总量 | 喂给模型的量 | 原因 |
|--------|------|------------|------|
| 日内 30min | 8 根 | 最近 5 根 | 够看趋势，不浪费 tokens |
| 5日 1h | 40 根 | 最近 10 根 | 够看突破，不浪费 tokens |
| 120日日K | 120 根 | **最近 20 根**（用户要求） | 平衡：看趋势 + 控制 tokens |

**估算 tokens 占用**：
- 摘要层：~500 tokens
- 数据层：~1500 tokens（5 + 10 + 20 根）
- 总计：~2000 tokens（在可控范围内）

---

### 7.2 方案 A 的输出规则

**无图时的强制规则**：
1. `timeframes.*.detected = false`（因为没有图像证据）
2. **`timeframes.*.key_points` 不能为空！必须填写基于数据的关键点**
3. `evidence` 字段改为"数据证据：..."（给出具体数值和计算依据）
4. `confidence` 通常为 0.8-1.0（数据精确度高于图像）
5. `notes_for_analyst` 必填（说明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"）

**为什么这样设计**：
- `detected = false` 表示"没有图像证据"（语义清晰）
- 但不代表"什么都不写"，而是"用数据证据替代图像证据"
- `timeframes.*.key_points` 保留完整的结构化关键点，Analyst Agent 能直接读取详细信息
- 避免信息丢失，确保 Analyst 能看到完整的分析依据

---

### 7.3 InputContent 备份的作用

**风控审查场景**：
- 用户质疑："你怎么分析出来的？"
- 查看 `InputContent_kline_keypoints_agent.json`
- 可以看到完整的 system_prompt、user_prompt（含数据）
- 复现：把同样的 prompt 喂给模型，能得到相同结果

**调试场景**：
- 发现某次分析质量不好
- 查看 `InputContent_kline_keypoints_agent.json`
- 发现数据上下文有问题（如"120日K线只有3根"）
- 定位问题：Tushare 数据不足

---

## 八、开发注意事项

### 注意点 1：数据量控制
❌ **错误做法**：把 120 条完整日K全喂给模型
```python
# 不要这样做！
for r in days120_records:  # 120 条全喂
    parts.append(f"  {r}")
```

✅ **正确做法**：只喂最近 20 根（用户要求）
```python
for r in days120_records[-20:]:  # 只取最近 20 根
    parts.append(f"  {r.get('trade_date')} | ...")
```

---

### 注意点 2：无图时的 Prompt 要明确
❌ **错误做法**：无图时仍说"你会收到 3 张图"
```python
# 错误：AI 会幻觉出图片内容
user_prompt = "你会收到 3 张图..."
```

✅ **正确做法**：明确告诉 AI"没有图"
```python
if not has_images:
    image_hint = "注意：本次无图片输入，仅基于数据证据分析"
```

---

### 注意点 3：方案 A 的输出规则要严格执行
方案 A 要求：**无图时 `timeframes.*.detected = false`**

在 Prompt 里反复强调：
```
- 无图时：timeframes.*.detected 必须为 false（缺少图像证据）
- 但你要在 kline_data_keypoints_summary 总结数据发现
```

---

## 九、后续优化方向（PR-4 及以后）

### 短期（PR-4）：Analyst Agent 也接入数据证据
让 Analyst Agent 也能消费 `KLineDataKeyPoints`，提升市场分析准确性。

### 中期（PR-5）：优化硬证据提取算法
当前的 extractor 很简单（涨幅 > 3%、放量 > 2 倍），后续可以加入：
- MACD 金叉/死叉
- 布林带突破
- 形态识别（头肩顶、双底）

### 长期（PR-6+）：动态阈值
根据股票波动率调整阈值（茅台和创业板的"快速拉升"定义不同）。

---

## 十、技术文档

### 相关代码文件
- **KeyPoint Agent**：[agents/kline_keypoints_agent.py](agents/kline_keypoints_agent.py#L1-L320)
- **数据证据构造**：[agents/kline_keypoints_agent.py](agents/kline_keypoints_agent.py#L240-L320)（`_build_data_context` 函数）
- **Schema 定义**：[core/schemas.py](core/schemas.py#L106)
- **备份逻辑**：[main.py](main.py#L159-L161)

---

## 十一、与 PR-2 的差异对比

| 项目 | PR-2 | PR-3 | 说明 |
|------|------|------|------|
| 数据获取 | ✅ 完成 | - | 120日K线取20根（PR-3新增） |
| 硬证据提取 | ✅ 完成 | - | 无改动 |
| KeyPoint Agent | ❌ 不会用数据 | ✅ 会用数据 | PR-3 核心升级 |
| 无图支持 | ❌ 可能崩溃 | ✅ 完全支持 | 方案A：timeframes 基于数据 |
| InputContent 备份 | ❌ 无 | ✅ 有 | 风控审查用 |
| 输出结构 | - | ✅ 简化直接 | 删除冗余 summary 字段 |

---

## 十二、备份文件示例

运行后，在 `Backup/` 目录会看到：

```
Backup/
  260108-1830_贵州茅台/
    600519_260108-1830_KLine_Fitting_Data.json          # PR-2 产出
    600519_260108-1830_KLineDataKeyPoints.json          # PR-2 产出
    600519_260108-1830_InputContent_kline_keypoints_agent.json  # PR-3 新增
    600519_260108-1830_Raw_KeyPoint_Analysis.json       # PR-3 增强
    600519_260108-1830_Raw_KeyPoint_Analysis.md
    ...
```

**重点关注**：
- `InputContent_kline_keypoints_agent.json`：喂给 AI 的完整输入（含 system_prompt、user_prompt、数据上下文）
- `Raw_KeyPoint_Analysis.json`：AI 的输出（新增 `data_sources`、`model_profile` 等字段）

---

## 十三、FAQ

### Q1：为什么不把 120 条日K全喂给模型？
**A**：120 条完整数据约 3000+ tokens，AI 看不完这么多，还会被前面的数据"洗掉"。只要最近 20 根就足够判断趋势。

### Q2：无图时为什么 `detected=false` 但 `key_points` 不为空？
**A**：
- `detected = false` 表示"没有图像证据"（语义清晰）
- 但不代表"什么都不知道"，数据证据仍然有效
- `key_points` 里填写的是基于数据的关键点（如"数据证据：10:30涨幅+5.8%"）
- 这样 Analyst Agent 能看到完整的结构化分析，不会丢失信息

### Q3：InputContent 备份有什么用？
**A**：
- 风控审查：看到底喂给 AI 的 prompt 是什么
- 调试：如果分析质量不好，能回溯输入内容
- 复现：完全一样的输入可以复现结果

### Q4：如果 Tushare 数据为空怎么办？
**A**：`_build_data_context` 函数会检查数据是否存在，如果为空就跳过该部分。不会导致程序崩溃。

---

**开发完成，准备进入测试阶段！** 🎉
