好，我们来把 **“节奏 3：当日 30 分钟结构 —— 日内情绪 & 关键事件”** 也做成一份可以直接落地开发的规格文档，跟前面日线 / 5 日小时线的设计保持同一风格：

* 明确定义 `intraday_block` 的 **输出结构（schema）**
* 给出可实现的 **计算步骤**
* 所有“结论型”字段，都有 **量化依据 + 中文解释模板**

---

## 1. 输入 & 目标

### 输入（来自 KLine_Fitting_Date）

* `intraday_30m`：end_date 当日 30 分钟 K 线，按时间顺序排列，字段类似：

```jsonc
"intraday_30m": {
  "date": "20260114",
  "freq": "30min",
  "records": [
    {
      "ts_code": "688027.SH",
      "datetime": "2026-01-14 09:30:00",
      "open":  xxx,
      "high":  xxx,
      "low":   xxx,
      "close": xxx,
      "vol":   xxx
    },
    ...
  ]
}
```

* 可选：从 `120days_daily` 中拿到：

  * 前一交易日收盘价 `prev_close`
  * 当日 `daily_trend_block`（如果你已经先跑完了节奏 1）

### 目标：`intraday_block` 需要回答什么问题？

1. 今天是 **高开砸盘 / 低开拉升 / 震荡 / 一气呵成单边**？
2. 日内有无明显 **爆量急涨/急跌 bar（关键事件）**？
3. **收盘位置** 相对全日区间 & VWAP 在哪里？尾盘是有资金抢筹还是砸盘？
4. 综合成一个 **“日内情绪” 标签**：强买、强卖、双边激烈、平淡等。

---

## 2. intraday_block 结构设计（schema 建议）

```jsonc
"intraday_block": {
  "derived_signals": {
    "intraday_pattern": "LowOpen_HighClose",    // 盘形：见下面分类
    "intraday_mood": "Strong_Buying",          // Strong_Buying / Strong_Selling / Two_Way_Volatile / Calm_Neutral / News_Driven_Spikes / Unclear
    "tail_behavior": "Tail_Buying",            // Tail_Buying / Tail_Selling / Tail_Flat / Unclear
    "gap_type": "Small_Up_Gap"                 // No_Gap / Small_Up_Gap / Small_Down_Gap / Large_Up_Gap / Large_Down_Gap
  },

  "core_metrics": {
    "date": "20260114",
    "n_bars": 9,                                // 当日30min bar数量

    "prev_close":  265.0,                       // 昨日收盘
    "open_first":  266.5,                       // 今日首个30min收盘 or 开盘价
    "close_last":  269.5,

    "gap_pct": 0.6,                             // (open_first - prev_close)/prev_close*100
    "day_return_pct": 1.7,                      // (close_last - prev_close)/prev_close*100

    "high_intraday": 271.0,
    "low_intraday":  263.5,
    "intraday_range_pct": 2.9,                  // (high - low)/low*100

    "vwap": 267.8,
    "close_vs_vwap_pct": 0.6,                   // (close_last - vwap)/vwap*100

    "up_bar_count":  5,
    "down_bar_count":4,
    "large_up_bar_count": 2,                    // 单bar涨幅 > 阈值
    "large_down_bar_count":1,                   // 单bar跌幅 > 阈值

    "avg_bar_return_pct": 0.2,                  // 平均每bar涨跌幅
    "avg_bar_return_abs_pct": 0.7,              // 每bar涨跌绝对值的平均，用于衡量“日内波动强度”

    "avg_vol":  8000.0,
    "tail_vol": 12000.0,                        // 最后1-2个bar平均量
    "tail_vol_ratio": 1.5,                      // tail_vol / avg_vol
    "tail_return_pct": 0.9,                     // 最后1-2个bar 从开到收的涨跌幅（合并）

    "spike_events": [
      {
        "index": 2,
        "time_window": "10:30-11:00",
        "type": "SurgeUp",                      // SurgeUp / SurgeDown
        "bar_return_pct": 1.8,
        "vol_ratio": 2.1                        // 当前bar量 / avg_vol
      },
      ...
    ],
    "spike_event_count": 3,
    "spike_up_count":   2,
    "spike_down_count": 1
  },

  "explanations": {
    "summary_explain_zh":   "... 全局日内概括 + 数字",
    "pattern_explain_zh":   "... intraday_pattern 由哪些数字支撑",
    "spike_explain_zh":     "... spike_events 的数量、方向、阈值",
    "tail_explain_zh":      "... 尾盘量价数据及 Tail_Buying/Selling 判断依据",
    "mood_explain_zh":      "... 用 net return + up/down bar + VWAP 等综合说明日内情绪",
    "tags_zh": [
      "日内低开高走",
      "收盘价高于VWAP",
      "尾盘有放量拉升"
    ]
  },

  "data_warning": [
    // 例如 "less_than_4_bars", "missing_prev_close" 等
  ]
}
```

---

## 3. 开发步骤详解

### Step 0：数据整理 & 引入参考信息

**输入整理**

```python
bars = sorted(intraday_30m["records"], key=lambda x: x["datetime"])
n_bars = len(bars)

opens  = [b["open"]  for b in bars]
highs  = [b["high"]  for b in bars]
lows   = [b["low"]   for b in bars]
closes = [b["close"] for b in bars]
vols   = [b["vol"]   for b in bars]

open_first  = opens[0]
close_last  = closes[-1]
high_intraday = max(highs)
low_intraday  = min(lows)
```

**从日线中取前一日收盘（可选但强烈建议）：**

```python
# 从 120days_daily 中按日期找到上一日 trade_date 对应的收盘价
prev_close = ...  # 如果找不到，设为 None 并记录 data_warning
```

---

### Step 1：基础日内指标计算

1. **跳空 & 日收益**

```python
gap_pct = None
day_return_pct = None

if prev_close:
    gap_pct = (open_first - prev_close) / prev_close * 100
    day_return_pct = (close_last - prev_close) / prev_close * 100
```

2. **日内波动区间**

```python
intraday_range_pct = (high_intraday - low_intraday) / max(low_intraday, 1e-6) * 100
```

3. **VWAP 计算**

```python
# 简单用 每bar的 (high+low+close)/3 * vol 加权
import numpy as np

typical_prices = [(highs[i] + lows[i] + closes[i]) / 3 for i in range(n_bars)]
total_turnover = sum(tp * vols[i] for i, tp in enumerate(typical_prices))
total_volume   = sum(vols)

vwap = total_turnover / total_volume if total_volume > 0 else None

close_vs_vwap_pct = None
if vwap:
    close_vs_vwap_pct = (close_last - vwap) / vwap * 100
```

4. **bar 级别涨跌统计**

```python
bar_returns_pct = []
for i in range(n_bars):
    bar_return = (closes[i] - opens[i]) / opens[i] * 100 if opens[i] else 0.0
    bar_returns_pct.append(bar_return)

avg_bar_return_pct      = sum(bar_returns_pct) / n_bars
avg_bar_return_abs_pct  = sum(abs(r) for r in bar_returns_pct) / n_bars

up_bar_count   = sum(1 for r in bar_returns_pct if r > 0)
down_bar_count = sum(1 for r in bar_returns_pct if r < 0)
```

**这些数字会支撑后面所有“日内情绪/强弱”的判断和说明。**

---

### Step 2：Gap 类型 & 基本盘形 intraday_pattern

#### 2.1 gap_type 分类

```python
gap_type = "No_Gap"
if gap_pct is not None:
    if abs(gap_pct) < 0.3:
        gap_type = "No_Gap"
    elif 0.3 <= gap_pct < 2.0:
        gap_type = "Small_Up_Gap"
    elif -2.0 < gap_pct <= -0.3:
        gap_type = "Small_Down_Gap"
    elif gap_pct >= 2.0:
        gap_type = "Large_Up_Gap"
    elif gap_pct <= -2.0:
        gap_type = "Large_Down_Gap"
```

#### 2.2 intraday_pattern 分类（盘形标签）

我们用：

* `gap_pct`（今开 vs 昨收）
* `day_return_pct`（今收 vs 昨收）
* `intraday_range_pct`（日内振幅）
* `close_last` vs 当日 high/low（收盘靠高/中/低）
* 以及 bar_returns_pct 在上午/下午的表现，粗分几类：

例如：

* `LowOpen_HighClose`：低开高走
* `HighOpen_LowClose`：高开低走
* `Open_High_Close_In_Upper`：平开 / 小幅波动但收在上半区
* `Open_Low_Close_In_Lower`：平开 / 小幅波动但收在下半区
* `GapUp_Selloff`：明显高开 + 当日下跌
* `GapDown_Rebound`：明显低开 + 当日回升
* `Flat_Range`：几乎原地小震荡

示例规则（可逐步调优）：

```python
intraday_pattern = "Unclear"

# 需要 prev_close 才能看 gap / day_return
if prev_close and gap_pct is not None and day_return_pct is not None:
    # 收盘在日内区间的位置
    if high_intraday > low_intraday:
        close_pos_intraday = (close_last - low_intraday) / (high_intraday - low_intraday)
    else:
        close_pos_intraday = 0.5

    # 高开低走 / 低开高走 典型型
    if gap_pct > 0.5 and day_return_pct < 0:
        intraday_pattern = "GapUp_Selloff"
    elif gap_pct < -0.5 and day_return_pct > 0:
        intraday_pattern = "GapDown_Rebound"
    elif day_return_pct > 0.8 and close_pos_intraday > 0.7:
        intraday_pattern = "LowOpen_HighClose"  # 实际低开视 gap 而定，这里语义是“开盘后一路走强”
    elif day_return_pct < -0.8 and close_pos_intraday < 0.3:
        intraday_pattern = "HighOpen_LowClose"
    else:
        # 震荡: 看日内振幅和收盘位置
        if intraday_range_pct < 1.0 and abs(day_return_pct) < 0.5:
            intraday_pattern = "Flat_Range"
        else:
            if close_pos_intraday > 0.6:
                intraday_pattern = "Open_High_Close_In_Upper"
            elif close_pos_intraday < 0.4:
                intraday_pattern = "Open_Low_Close_In_Lower"
            else:
                intraday_pattern = "Range_Mid"
else:
    intraday_pattern = "Unclear"
```

#### pattern_explain_zh —— 用数字解释盘形

```python
pattern_pieces = []

if prev_close and gap_pct is not None and day_return_pct is not None:
    pattern_pieces.append(
        f"前一交易日收盘价约为{prev_close:.2f}元，"
        f"今日首个30分钟开盘价约为{open_first:.2f}元，"
        f"对应跳空幅度约为{gap_pct:.1f}%。"
    )
    pattern_pieces.append(
        f"当日盘中最高价约{high_intraday:.2f}元、最低价约{low_intraday:.2f}元，"
        f"收盘价为{close_last:.2f}元，相对于前收盘的日内涨跌幅约为{day_return_pct:.1f}%。"
    )

    pattern_pieces.append(
        f"从日内区间看，今天的振幅约为{intraday_range_pct:.1f}%，"
        f"收盘价大致处于全日区间的{(close_last - low_intraday) / max(high_intraday - low_intraday, 1e-6) * 100:.1f}%位置。"
    )

    # 根据 intraday_pattern 填一句结论
    if intraday_pattern == "LowOpen_HighClose":
        pattern_pieces.append(
            "在“开盘不高、收盘明显走强且接近全日高位”的组合下，"
            "今日整体可以视作“低位启动、震荡上行”的盘型。"
        )
    elif intraday_pattern == "HighOpen_LowClose":
        pattern_pieces.append(
            "在“早盘不弱但收盘回落至区间下部”的组合下，"
            "今日整体偏向“高开（或冲高）后回落”的盘型，盘中有明显抛压。"
        )
    elif intraday_pattern == "GapUp_Selloff":
        pattern_pieces.append(
            "由于存在明显高开且全天收跌，"
            "日内交易更偏向“高位获利/减仓”为主的情绪。"
        )
    elif intraday_pattern == "GapDown_Rebound":
        pattern_pieces.append(
            "由于早盘明显低开但尾盘收盘高于前收，"
            "盘中体现出一定的低吸和修复力量。"
        )
    elif intraday_pattern == "Flat_Range":
        pattern_pieces.append(
            "日内振幅和涨跌幅均较小，整体以窄幅震荡为主。"
        )
    else:
        pattern_pieces.append(
            "综合跳空幅度、日内振幅与收盘位置，今日盘中走势偏向震荡，尚不构成极端单边行情。"
        )

else:
    pattern_pieces.append("由于缺少前一交易日收盘价，无法完整评价今日的跳空和日内相对涨跌。")

pattern_explain_zh = " ".join(pattern_pieces)
```

---

### Step 3：关键事件 —— spike_events 检测与说明

**检测规则**

* 单 bar 涨跌幅绝对值大于某个阈值（比如 `bar_return_abs > 1.5%`）
* 且当前 bar 成交量相对于当日均量放大 ≥ 某阈值（比如 `≥ 1.8 倍`）

```python
avg_vol = sum(vols)/n_bars if n_bars > 0 else None

spike_events = []
large_up_bar_count = 0
large_down_bar_count = 0

for i in range(n_bars):
    r = bar_returns_pct[i]
    v = vols[i]
    vol_ratio = v / avg_vol if avg_vol else None

    if abs(r) > 1.5 and vol_ratio is not None and vol_ratio >= 1.8:
        ev_type = "SurgeUp" if r > 0 else "SurgeDown"
        if r > 0:
            large_up_bar_count += 1
        else:
            large_down_bar_count += 1

        spike_events.append({
            "index": i,
            "time_window": f"{bars[i]['datetime'][11:16]}-{  # 简单格式化
                           ''}",  # 结束时间可按 +30min 算
            "type": ev_type,
            "bar_return_pct": r,
            "vol_ratio": vol_ratio
        })
```

统计：

```python
spike_event_count = len(spike_events)
spike_up_count    = large_up_bar_count
spike_down_count  = large_down_bar_count
```

**spike_explain_zh：用数字说明“关键事件”的数量和性质**

```python
spike_pieces = []

if avg_vol is not None:
    spike_pieces.append(
        f"以全日平均每30分钟成交量约{avg_vol:.0f}手作为基准，"
        "将“单bar涨跌幅绝对值大于1.5%，且成交量不低于平均量1.8倍”的区段视为“关键放量波动”。"
    )

if spike_event_count > 0:
    spike_pieces.append(
        f"当日共识别出{spike_event_count}个此类关键事件，"
        f"其中上涨方向{spike_up_count}个，下跌方向{spike_down_count}个。"
    )
    # 可选：列举前1~2个典型事件
    for ev in spike_events[:2]:
        dir_txt = "放量急涨" if ev["type"] == "SurgeUp" else "放量急跌"
        spike_pieces.append(
            f"{ev['time_window']} 区间出现一次{dir_txt}，"
            f"单bar涨跌幅约为{ev['bar_return_pct']:.1f}%，"
            f"成交量约为全日平均的{ev['vol_ratio']:.2f}倍。"
        )
else:
    spike_pieces.append(
        "在上述标准下，今日未出现特别突出的单根放量急涨或急跌K线，"
        "整体波动较为平滑。"
    )

spike_explain_zh = " ".join(spike_pieces)
```

---

### Step 4：尾盘行为 —— tail_behavior & 尾盘说明

**计算尾盘量价**

假设尾盘取最后 1–2 个 30min bar：

```python
TAIL_N = min(2, n_bars)

tail_vols   = vols[-TAIL_N:]
tail_opens  = opens[-TAIL_N:]
tail_closes = closes[-TAIL_N:]

tail_vol = sum(tail_vols) / TAIL_N
tail_vol_ratio = tail_vol / avg_vol if avg_vol else None

tail_return_pct = (tail_closes[-1] - tail_opens[0]) / tail_opens[0] * 100 if tail_opens[0] else None
```

**tail_behavior 分类**

```python
tail_behavior = "Unclear"

if tail_return_pct is not None and tail_vol_ratio is not None:
    if tail_return_pct > 0.5 and tail_vol_ratio > 1.2:
        tail_behavior = "Tail_Buying"
    elif tail_return_pct < -0.5 and tail_vol_ratio > 1.2:
        tail_behavior = "Tail_Selling"
    elif abs(tail_return_pct) < 0.3 and tail_vol_ratio < 1.0:
        tail_behavior = "Tail_Flat"
    else:
        tail_behavior = "Unclear"
```

**tail_explain_zh：用数字说明“尾盘抢筹 / 砸盘 / 平淡”**

```python
tail_pieces = []

if tail_return_pct is not None and tail_vol_ratio is not None:
    tail_pieces.append(
        f"以最后{TAIL_N}根30分钟K线为尾盘窗口，"
        f"该窗口内价格从约{tail_opens[0]:.2f}元变动至{tail_closes[-1]:.2f}元，"
        f"累计涨跌幅约为{tail_return_pct:.1f}%。"
    )
    tail_pieces.append(
        f"尾盘平均每bar成交量约为{tail_vol:.0f}手，"
        f"约为全天平均每bar成交量的{tail_vol_ratio:.2f}倍。"
    )

    if tail_behavior == "Tail_Buying":
        tail_pieces.append(
            "在“尾盘放量且价格走高”的组合下，"
            "可以认为收盘前有一定主动性买盘介入，尾盘情绪偏多。"
        )
    elif tail_behavior == "Tail_Selling":
        tail_pieces.append(
            "在“尾盘放量且价格走弱”的组合下，"
            "可以认为收盘前有一定抛压释放或资金减仓，尾盘情绪偏空。"
        )
    elif tail_behavior == "Tail_Flat":
        tail_pieces.append(
            "尾盘价格变化有限且成交量并未显著放大，"
            "整体以观望情绪为主。"
        )
    else:
        tail_pieces.append(
            "尾盘价格和成交量的组合并不极端，难以归类为典型的抢筹或砸盘行为。"
        )
else:
    tail_pieces.append("由于数据不足或异常，尾盘行为暂无法进行可靠评价。")

tail_explain_zh = " ".join(tail_pieces)
```

---

### Step 5：综合日内情绪 intraday_mood

**目标：**

> 用一个标签概括：今天整体是“买盘主动”、“抛压主导”、“双向拉锯”还是“平淡观望”。

参考信息：

* `day_return_pct`
* `avg_bar_return_abs_pct`（每bar平均波动）
* `up_bar_count` vs `down_bar_count`
* `spike_up_count` vs `spike_down_count`
* `close_vs_vwap_pct`
* `tail_behavior`

**分类规则示例：**

```python
intraday_mood = "Unclear"

if day_return_pct is not None:
    # 强买情绪：收涨+高于VWAP+上涨bar多+放量急涨更多
    if day_return_pct > 1.0 and close_vs_vwap_pct is not None and close_vs_vwap_pct > 0 \
       and up_bar_count > down_bar_count and spike_up_count >= spike_down_count:
        if avg_bar_return_abs_pct > 0.7:
            intraday_mood = "Strong_Buying"
        else:
            intraday_mood = "Calm_Buying"  # 若你想细分也可以
    # 强卖情绪：相反
    elif day_return_pct < -1.0 and close_vs_vwap_pct is not None and close_vs_vwap_pct < 0 \
         and down_bar_count > up_bar_count and spike_down_count >= spike_up_count:
        if avg_bar_return_abs_pct > 0.7:
            intraday_mood = "Strong_Selling"
        else:
            intraday_mood = "Calm_Selling"  # 如不想增加标签可并入 Strong_Selling

    # 日内波动很大 + 上下方向都有放量
    elif avg_bar_return_abs_pct > 1.0 and spike_up_count > 0 and spike_down_count > 0:
        intraday_mood = "Two_Way_Volatile"

    # 基本没什么事
    elif avg_bar_return_abs_pct < 0.5 and abs(day_return_pct) < 0.5 and spike_event_count == 0:
        intraday_mood = "Calm_Neutral"
    # 有少量大幅波动但方向不持续，可视为“事件驱动型”日内
    elif spike_event_count >= 2 and avg_bar_return_abs_pct > 0.8:
        intraday_mood = "News_Driven_Spikes"
```

**mood_explain_zh：解释“为什么说今日情绪偏多/偏空/拉锯”**

```python
mood_pieces = []

if day_return_pct is not None:
    mood_pieces.append(
        f"从整体涨跌看，今日相对前收盘的日内涨跌幅约为{day_return_pct:.1f}%，"
        f"全日共有{up_bar_count}根上涨30分钟K线、{down_bar_count}根下跌K线。"
    )

mood_pieces.append(
    f"每根30分钟K线的平均绝对涨跌幅约为{avg_bar_return_abs_pct:.1f}%，"
    "可视作日内短线波动强度的参考。"
)

if close_vs_vwap_pct is not None:
    mood_pieces.append(
        f"收盘价相对于全日VWAP偏离约为{close_vs_vwap_pct:.1f}%，"
        f"{'收盘略高于VWAP' if close_vs_vwap_pct > 0 else '收盘略低于VWAP' if close_vs_vwap_pct < 0 else '收盘接近VWAP附近'}。"
    )

mood_pieces.append(
    f"结合放量急涨/急跌事件共{spike_event_count}次，"
    f"其中上涨方向{spike_up_count}次、下跌方向{spike_down_count}次。"
)

# 根据 intraday_mood 给出综合判断
if intraday_mood == "Strong_Buying":
    mood_pieces.append(
        "在“整体收涨、上涨bar占优、收盘高于VWAP且有多次放量上涨”的组合下，"
        "今日日内情绪偏向主动性买盘主导。"
    )
elif intraday_mood == "Strong_Selling":
    mood_pieces.append(
        "在“整体收跌、下跌bar占优、收盘低于VWAP且有多次放量下跌”的组合下，"
        "今日日内情绪偏向抛压主导，风险偏空。"
    )
elif intraday_mood == "Two_Way_Volatile":
    mood_pieces.append(
        "由于日内波动幅度较大且上下方向均出现放量波动，"
        "今日交易更偏向多空双方频繁博弈、短线波动剧烈的格局。"
    )
elif intraday_mood == "Calm_Neutral":
    mood_pieces.append(
        "日内波动和涨跌幅均有限，缺乏大幅放量波动，整体情绪偏中性观望。"
    )
elif intraday_mood == "News_Driven_Spikes":
    mood_pieces.append(
        "尽管全天趋势不算极端，但存在多次明显放量急涨或急跌，"
        "更像是由局部消息或盘中事件驱动的波动。"
    )
else:
    mood_pieces.append(
        "多项短线指标信号交织，日内情绪难以明确归类为单一方向。"
    )

mood_explain_zh = " ".join(mood_pieces)
```

---

### Step 6：组装 intraday_block & 标签 tags_zh

**derived_signals** 按上面分类结果填入：

```python
derived_signals = {
    "intraday_pattern": intraday_pattern,
    "intraday_mood": intraday_mood,
    "tail_behavior": tail_behavior,
    "gap_type": gap_type
}
```

**core_metrics** 填前面计算过的所有数值。

**tags_zh** 简短标签，例如：

```python
tags_zh = []

if intraday_pattern == "LowOpen_HighClose":
    tags_zh.append("日内低开高走")
elif intraday_pattern == "HighOpen_LowClose":
    tags_zh.append("日内高开回落")

if gap_type in ["Large_Up_Gap", "Large_Down_Gap"]:
    tags_zh.append("存在较明显跳空")

if intraday_mood == "Strong_Buying":
    tags_zh.append("日内买盘主导")
elif intraday_mood == "Strong_Selling":
    tags_zh.append("日内抛压主导")
elif intraday_mood == "Two_Way_Volatile":
    tags_zh.append("日内多空拉锯")

if tail_behavior == "Tail_Buying":
    tags_zh.append("尾盘有放量拉升")
elif tail_behavior == "Tail_Selling":
    tags_zh.append("尾盘有放量回落")
```

**最终组装：**

```python
intraday_block = {
    "derived_signals": derived_signals,
    "core_metrics": core_metrics,
    "explanations": {
        "summary_explain_zh":   ""  # 可以简单拼 trend_explain + mood_explain 的缩写版
        "pattern_explain_zh":   pattern_explain_zh,
        "spike_explain_zh":     spike_explain_zh,
        "tail_explain_zh":      tail_explain_zh,
        "mood_explain_zh":      mood_explain_zh,
        "tags_zh":              tags_zh
    },
    "data_warning": data_warning
}
```

---

如果你愿意，下一步可以：

* 用一只真实股票当日的 30 分钟数据，按这套方案先实现一个简化版 `intraday_block`，
* 把结果（特别是 core_metrics + explanations）贴给我，我帮你一起看：

  * 量化依据是否合理；
  * 文字解释是否跟你想要的“盘后复盘口径”一致。

或者你可以让我下一步直接帮你写一个函数框架，比如：

```python
def extract_intraday_block(intraday_30m, prev_close=None, daily_trend_block=None) -> dict:
    ...
```

我就给你一个带 TODO 注释的 skeleton，方便你直接丢进 `data_keypoint_extractor` 里补实现。
