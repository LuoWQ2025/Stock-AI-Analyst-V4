好，那我们把这件事当成一个**正式的开发项目拆解**来做，把 data_keypoint_extractor 这一块按“节奏（阶段）”拆开，一步步填满。

> 你可以先实现第 1 节奏 → 跑几个股票看看感觉 → 再和我一起细化下一节奏。
> 全程我们只用你说的三段 K 线数据 + 已有的日级技术指标。

---

## 总体目标再强调一次（给 data_keypoint_extractor 的任务定义）

**输入（KLine_Fitting_Date）**：

* end_date 当日每 30 分钟 K 线（开高低收量）
* end_date 往前 5 个交易日的每小时 K 线（开高低收量）
* end_date 往前 120 个交易日的日 K 线（开高低收量）
* （可选）日级技术指标：MACD/RSI/BOLL/MA 等（由外部模块提供）

**输出（Raw_KeyPoint_Analysis 里和 K 线相关的部分）**：
一份结构化的 **“价量状态摘要”**，大致包括：

* 大级别趋势 + 空间位置
* 量能健康度
* 短期结构（5 日）
* 日内结构（当日）
* 风险–收益结构（简单 RR）
* 多周期是否共振/冲突

下面我按 **7 个开发节奏**拆开，每一节都写清楚：

* 用到哪些数据
* 需要做哪些处理
* 预期输出长什么样
* 预期效果
* 模糊点 / 难点 / 注意事项

---

## 节奏 0：打底工作——输入规范 & 时间轴校验

**目的**：保证后面所有计算的前提不出错。

### 数据 & 内容

* 接收 KLine_Fitting_Date：

  * `intraday_30m`：end_date 当日 30 分钟 K 线
  * `hourly_5d`：近 5 交易日每小时 K 线
  * `daily_120d`：近 120 交易日日 K 线
* 确保：

  * 时间顺序统一（升序）
  * 时间粒度一致（30m / 60m / 1d）
  * 不重不漏

### 预期处理结果

* 一个标准化的内部结构，例如：

```python
{
  "daily_120d": DataFrame[date, open, high, low, close, volume, ...],
  "hourly_5d": DataFrame[datetime, open, high, low, close, volume],
  "intraday_30m": DataFrame[datetime, open, high, low, close, volume]
}
```

* 检查 & 报告：

  * 缺失天数 / 缺失 bar 数
  * 是否少于预期长度（比如还没满 120 日）

### 预期效果

* 之后任何奇怪结果，可以先看这一步是不是数据不完整/不对齐。

### 难点 & 注意

* A 股节假日 / 停牌导致的“自然缺失”不要当错误；可以标记 `trading_days_count`。
* 盘中如果有意外停牌，30m 或 60m 可能缺 bar：建议记录到 `data_quality_log`，后续 LLM 可参考。

---

## 节奏 1：120 日日线特征——大级别趋势 + 空间 + 量能健康度

**目的**：回答：

> “这票在 120 日维度上，是多头/空头/震荡？现在位置高还是低？量能健康吗？”

### 用到的数据

* `daily_120d`：日线 K
* 外部提供的日级技术指标（如果有）：MA 系列、MACD、RSI、BOLL 等

### 处理内容

1. **趋势方向 & 阶段**

   * 计算 / 调用：

     * MA20, MA60, MA120（由外部提供就直接用）
     * 近 20 日 / 60 日涨跌幅
   * 简单规则划分：

     * `trend_regime`：Uptrend / Downtrend / Range
     * `trend_phase`：Start / Mid / Late（基于斜率+空间）

2. **价格空间位置**

   * 计算：

     * 当前收盘相对近 20/60/120 日最高/最低的分位数（0–1）
     * 当前价距离 120 日高点/低点的百分比

3. **波动 & 风险粗估**

   * 20d ATR / 收盘价
   * 近 20 日最大单日跌幅 / 最大回撤（从最近高点回落）

4. **量能健康度**

   * 把 120d 分为上涨日/下跌日：

     * 上涨日平均成交量 / 下跌日平均成交量
     * 最近 20 日放量日比例（> 1.5×20 日均量）

### 预期输出（示例）

```json
"daily_trend_block": {
  "trend_regime": "Uptrend",
  "trend_phase": "Mid",
  "pos_120d": 0.82,
  "dist_from_120d_high_pct": 9.5,
  "atr20_pct": 2.1,
  "max_drawdown20_pct": -6.3,
  "volume_health": "Up_days_volume > Down_days_volume; recent 20d: 30% days with >1.5x avg volume"
}
```

### 预期效果

* 直接给 LLM 一句话：

  > “中期明显上升趋势，位置偏高但未到极端高位，量能配合尚可。”

### 模糊点 / 难点 / 注意

* 趋势阶段“Start/Mid/Late”的划分标准可以后期再细化，目前可先写死规则：

  * 比如：`pos_120d < 0.4` 且 `MA20斜率>0` → Start
* 放量阈值（1.5×？2×？）需要后续实盘观察调整。
* 不要过度依赖 MACD 等指标，容易对 LLM 输入产生噪音，先偏向“直观价量特征”。

---

## 节奏 2：近 5 日小时线特征——短期结构 & 平台/回调质量

**目的**：回答：

> “短期这几天是在上攻、回调，还是震荡？整理是健康整理还是有出货嫌疑？”

### 用到的数据

* `hourly_5d`：近 5 交易日每小时 K 线

### 处理内容

1. **短期趋势**

   * 近 5 日小时收盘价拟合简单线性趋势：

     * 斜率 > 阈值 → Hourly_Trend=Up
     * 斜率 < -阈值 → Down
     * 其他 → Range

2. **平台/区间识别**

   * 用最高/最低做一个粗区间：

     * `short_term_high` = 5 日小时高点
     * `short_term_low` = 5 日小时低点
     * 当前价在该区间的分位数

3. **回调/整理质量**

   * 找出近 5 日内明显的回落段（连续几个小时阴线、或高点→低点回撤超过阈值），比较：

     * 回调时量能 vs 上涨时量能
     * 如果回调缩量显著 → “健康回调”
     * 回调放量且收盘接近低点 → 出货/抛压嫌疑

4. **成交密集区**

   * 把价格区间分成 N 桶（例如 10 桶），统计每桶的成交量：

     * 找出 volume 最大的 1~2 个价格带 → 短期筹码密集位

### 预期输出（示例）

```json
"short_term_block": {
  "hourly_trend": "Range",
  "short_term_high": 17.45,
  "short_term_low": 16.10,
  "close_pos_5d_range": 0.62,
  "pullback_quality": "Pullbacks_on_lower_volume",
  "volume_nodes": [16.4, 16.8], 
  "comment": "5D in consolidation above previous breakout, pullbacks mostly on reduced volume."
}
```

### 预期效果

* 让 LLM 能说出类似话：

  > “短期 5 日来看，股价在 16.1–17.45 区间内震荡整理，回调以缩量为主，属于多头趋势中的整固。”

### 模糊点 / 难点 / 注意

* “回调段”的界定：

  * 初期可以简单：高点 → 低点跌幅 > 3% 就视作一段回调。
* 成交密集区拍桶法非常粗糙，但先足够用，后续可用更精细的 TPO/Volume Profile。
* 小时线样本只有 5 日，太短，尽量别过拟合，输出描述要克制一些（避免让 LLM 误以为这是强信号）。

---

## 节奏 3：当日 30 分钟结构——日内情绪 & 关键事件

**目的**：回答：

> “今天是抢筹日？出货日？还是无聊的磨人震荡？尾盘有没有资金异动？”

### 用到的数据

* `intraday_30m`：end_date 当日 30 分钟 K 线

### 处理内容

1. **日内节奏模式标签**

   * 根据首尾 bar 的相对位置、大致走势形态识别：

     * GapUp_Then_Selloff
     * GapDown_Then_Rebound
     * LowOpen_HighClose（低开高走）
     * HighOpen_LowClose（高开低走）
     * Intraday_Range（围绕开盘价/前收小震荡）

2. **急涨急跌事件**

   * 标记任何单一 30min bar：

     * 涨跌幅 > X%（比如 > 2% 或相对 ATR 的多少）
     * 成交量 > Y× 当日 30min 均量
   * 输出这些时间点的列表（type: SurgeUp / SurgeDown + 是否放量）

3. **尾盘行为**

   * 统计最后 1 或 2 个 30min bar 的：

     * 成交量 vs 当日其他 bar 的平均
     * 收盘价 vs 当日 VWAP
   * 输出标签：

     * Tail_Buying / Tail_Selling / Neutral

### 预期输出（示例）

```json
"intraday_block": {
  "pattern": "GapUp_then_Midday_Selloff_then_Late_Rebound",
  "spike_events": [
    {"time": "10:00-10:30", "type": "SurgeUp", "volume_spike": true},
    {"time": "13:00-13:30", "type": "SurgeDown", "volume_spike": true}
  ],
  "tail_behavior": "Tail_Buying",
  "vwap_close_relation": "Close_Above_VWAP"
}
```

### 预期效果

* LLM 能输出：

  > “今日高开后午盘出现一轮放量回落，但尾盘再次放量拉升，收盘价站在 VWAP 之上，显示有承接资金。”

### 模糊点 / 难点 / 注意

* 阈值设定（什么是急涨/急跌、放量）的数值，初期可以写死参数，后面通过观察调。
* 某些特殊日（涨停/跌停、巨量换手）在 30min 结构上会比较极端，注意不要让代码崩；但可以在输出里标记 `special_intraday_flag`。

---

## 节奏 4：Regime / 状态归类——把市场简化成“几种天气”

**目的**：把前面散落的特征，压缩成几个**易懂的状态标签**，方便 LLM 建立“场景感”。

### 用到的数据

* 节奏 1–3 的中间结果：

  * `daily_trend_block`
  * `short_term_block`
  * `intraday_block`

### 处理内容

1. **大级别趋势 Regime**

   * 基于日线趋势方向、斜率、空间位置：

     * `trend_regime`: Uptrend / Downtrend / Range
     * `trend_phase`: Early / Mid / Late

2. **波动 Regime**

   * 基于 ATR20 / 收盘价、近 20 日波动：

     * `vol_regime`: Low / Normal / High

3. **量能 Regime**

   * 综合：

     * 日线量能健康度（上涨日 vs 下跌日）
     * 5 日小时放量/缩量特征
     * 当日是否异常放量
   * 输出：

     * `volume_regime`: Low_Liquidity / Normal / High_Activity / Climax

4. **日内情绪标签**

   * 简化 intraday_block：

     * `intraday_mood`:

       * Strong_Buying / Strong_Selling
       * Mixed / Boring / News_Driven_Spikes

### 预期输出（示例）

```json
"regime_block": {
  "trend_regime": "Uptrend",
  "trend_phase": "Mid",
  "vol_regime": "Normal",
  "volume_regime": "High_Activity",
  "intraday_mood": "Strong_Buying"
}
```

### 预期效果

* 后续 LLM 在开头就能说：

  > “整体处于中期上升趋势 + 正常波动 + 量能活跃 + 今日日内偏强买盘。”

### 模糊点 / 难点 / 注意

* 各 Regime 边界的设定（比如 ATR 多大算 High Vol）需要一定回测/肉眼观察，但初期可以用经验值起步。
* 注意不要让 Regime 太多，越多越难学；尽量控制在 3–4 类。

---

## 节奏 5：风险–收益结构——给出粗略 RR

**目的**：为趋势交易的“机会/风险建议”提供硬核支撑。

### 用到的数据

* `daily_120d`
* `hourly_5d`
* 前面提取的区间高低、成交密集位等

### 处理内容

1. **上方潜在目标位**

   * 候选：

     * 近期明显阻力：120 日高点 / 5 日区间高点 / 成交密集上沿 / 整数关口
   * 取保守一点的最“近”的阻力作为 `upside_target`

2. **下方风险位**

   * 候选：

     * 最近低点 / 5 日区间低点 / 重要 MA 支撑（如 MA20）
   * 取“最近且被多次验证”的位置作为 `downside_stop_hint`

3. **计算简单 RR**

   * `upside_pct = (upside_target - close) / close`
   * `downside_pct = (close - downside_stop_hint) / close`
   * `rr_ratio = upside_pct / downside_pct`

### 预期输出（示例）

```json
"risk_reward_block": {
  "upside_target": 18.80,
  "downside_hint": 16.20,
  "upside_pct": 8.7,
  "downside_pct": 3.1,
  "rr_ratio": 2.8
}
```

### 预期效果

* LLM 可以说：

  > “在当前价位附近，向上的潜在空间约 +8.7%，下方技术性止损空间约 -3.1%，风险收益比约 2.8 倍，适合在控制仓位前提下参与中短线趋势。”

### 模糊点 / 难点 / 注意

* 阻力/支撑选择逻辑初期可写得简单，不要试图“拟合所有技法”（趋势线、斐波那契之类先别碰）。
* RR 是**粗估**，一定要在后面给 LLM 的说明里强调“仅作技术结构参考，不构成收益保证”。

---

## 节奏 6：多周期对齐度 & 冲突说明

**目的**：让 AI 明白：

> “日线看多、短线在回调、日内拉升”这种多周期结构到底是 **共振** 还是 **打架**。

### 用到的数据

* `daily_trend_block`
* `short_term_block`
* `intraday_block`
* `regime_block`

### 处理内容

1. **简单打分（0–100）**

   * 若：

     * 日线 Uptrend
     * 5 日小时线整体也是向上 / 整理在高位
     * 当日 intraday 偏强 → 对齐度高（>80）
   * 若：

     * 日线 Uptrend 但 5 日明显下跌，且今天继续砸 → 对齐度低（<40）
   * 其他情况在中间。

2. **生成一条“对齐解释”**

   * 不用 LLM，用 if/else 模板：

     * 例如：

       > “中期多头，短线处于缩量回调，今日有初步止跌迹象”
       > “中期震荡，短线和日内都偏空，整体没有明确方向优势”

### 预期输出（示例）

```json
"multi_tf_alignment_block": {
  "alignment_score": 78,
  "summary": "Daily uptrend, 5D consolidation above prior breakout, intraday shows buying interest.",
  "risk_comment": "Trend direction and short-term structure基本一致，但位置偏高，需要关注短期回调风险。"
}
```

### 预期效果

* 这块会极大提升 LLM“解释行情”的条理性，它不再是拆碎讲日线/小时/日内，而是先给一个总 判断：

  > “多周期总体偏多，只是节奏问题。”

### 模糊点 / 难点 / 注意

* 打分逻辑一开始可以粗糙（if/else），后面如有需要可以用简单 ML/Voting 来替代。
* 不建议在这一层就引入 LLM 参与判断，保持可控、可调。

---

## 节奏 7：对外输出结构——机器层 JSON + 文本摘要

**目的**：把上面所有 block 组织成统一输出结构，便于后续 Analyst Agent 使用。

### 用到的数据

* 节奏 1–6 所有 block

### 处理内容

1. **统一包装为一个 dict / JSON**

   * 建议顶层结构：

```json
{
  "schema_version": "1.0",
  "source": "data_keypoint_extractor",
  "daily_trend_block": {...},
  "short_term_block": {...},
  "intraday_block": {...},
  "regime_block": {...},
  "risk_reward_block": {...},
  "multi_tf_alignment_block": {...},
  "data_quality_log": {...}
}
```

2. **可选：自动生成一小段“结构化文字摘要”**

   * 这里先不用 LLM，用模板字符串：

     * 例如：

> “从 120 日来看，标的处于[Uptrend / Mid Phase]，当前价格位于 120 日区间的[82%]，相对高位。
> 近 5 日股价在[16.1–17.45] 区间内震荡，回调以缩量为主。
> 今日走势为[高开震荡后尾盘回升]，收盘价高于 VWAP。
> 技术上上方参考压力位[18.8]，下方关键支撑[16.2]，对应风险收益比约[2.8]。
> 多周期整体偏[偏多]，但由于位置偏高，应关注短期回调风险。”

* 作为单独字段，比如：

  * `"kline_summary_text_zh": "..."`

### 预期效果

* 分析 Agent 直接用 JSON 拆字段 + 读中文 summary，就能写出有依据、有结构的复盘，不会只会喊“放量上涨、趋势良好”这种废话。

### 模糊点 / 难点 / 注意

* 模板里的中文表达以后可以再和我一起润色，让风格更贴近你想要的“研报口径”。
* 这一层坚决不要调用 LLM，保证数据流水线可重复、可回溯。
