你这个要求非常对：
**所有“结论”都必须显式带上“用到的量化依据”**，AI 才能判断“这个结论是强信号还是弱信号”，也更方便后续你自己 debug。

下面我帮你把上一版方案**整体升级一遍**，重点是：

* 结论标签（trend_regime / trend_phase / volume_health / volatility_level / risk_flag）
* 每个标签的**解释说明**里，都**必须**引用对应的量化数据
* 程序代码层面，所有说明统一用模板生成，数字和结论一一对应

你可以把这当成新版 `daily_trend_block` 设计 + 伪代码参考。

---

## 一、整体结构保持不变，只是更强调「证据 → 结论 → 解释」三层

结构建议（不变，只在内容上强化数字）：

```jsonc
"daily_trend_block": {
  "derived_signals": {
    "trend_regime": "Uptrend",
    "trend_phase":  "Mid",
    "volatility_level": "Normal",
    "volume_health": "Up_Dominant",
    "risk_flag": "Normal"
  },
  "core_metrics": {
    "n_days": 120,
    "close_last": 269.5,
    "high_120": 280.0,
    "low_120": 250.0,
    "close_pos_120d": 0.82,
    "dist_from_120d_high_pct": 9.5,
    "dist_from_120d_low_pct": 90.2,
    "ret_20d_pct": 6.3,
    "ret_60d_pct": 18.7,
    "ma20": 271.53,
    "ma60": 261.05,
    "above_ma20": true,
    "above_ma60": true,
    "atr20": 5.32,
    "atr20_pct": 2.1,
    "max_drawdown20_pct": -6.3,
    "avg_up_vol": 8200.0,
    "avg_down_vol": 6200.0,
    "up_vs_down_vol_ratio": 1.32,
    "vol_mean_120": 7000.0,
    "hi_vol_up_days_20": 4,
    "hi_vol_down_days_20": 1,
    "data_start_date": "20250718",
    "data_end_date":   "20260114"
  },
  "explanations": {
    "trend_explain_zh":  "... 一定带 ret_20d / ret_60d / close_pos / MA ...",
    "volume_explain_zh": "... 一定带 avg_up_vol / avg_down_vol / ratio / hi_vol_x_days ...",
    "risk_explain_zh":   "... 一定带 atr20_pct / max_drawdown20_pct / 标记原因 ...",
    "tags_zh": [ "…" ]
  },
  "data_warning": []
}
```

**原则：**

> 任何一句“判断型语句”（趋势偏多、量能健康、风险较高）
> **都必须同时出现：**
>
> * 使用了哪些数字（至少 1–2 个）
> * 数值大概多少
> * 与什么「阈值」或「比较对象」对比后得出的结论（可以用文字表示）

---

## 二、结论说明的统一模板设计（每一段都带数字）

下面我把三大块说明代码都重写一遍，保证“结论 + 数字证据”同步。

### 1️⃣ 趋势说明：trend_explain_zh（升级版）

**信息来源：**

* `ret_20d_pct`, `ret_60d_pct`
* `close_pos_120d`, `dist_from_120d_high_pct`
* `above_ma20`, `above_ma60`
* `trend_regime`, `trend_phase`

**目标效果：**

> * 明确告诉：
>
>   * 20/60 日涨跌各是多少
>   * 现在在 120 日空间中的位置（低/中/高 + 数值）
>   * 当前价格相对 MA20/MA60 的关系
>   * 最后再给出趋势 & 阶段结论

**伪代码：**

```python
# 基础数字部分（收益 + 空间）
pieces = []

if ret_20d_pct is not None:
    pieces.append(f"近20个交易日股价累计涨跌幅约为{ret_20d_pct:.1f}%。")
else:
    pieces.append("近20个交易日数据不足，无法计算20日涨跌幅。")

if ret_60d_pct is not None:
    pieces.append(f"近60个交易日累计涨跌幅约为{ret_60d_pct:.1f}%。")

if close_pos_120d is not None:
    pos_pct = close_pos_120d * 100
    pieces.append(
        f"当前收盘价约位于近120日价格区间的{pos_pct:.1f}%位置"
        f"（120日最高价约为{high_120:.2f}，最低价约为{low_120:.2f}）。"
    )

# 均线关系
if ma20 is not None and ma60 is not None:
    rel_ma = []
    rel_ma.append(
        "高于20日均线" if above_ma20 else "低于或接近20日均线"
    )
    rel_ma.append(
        "高于60日均线" if above_ma60 else "低于或接近60日均线"
    )
    pieces.append(
        f"当前收盘价{rel_ma[0]}（MA20≈{ma20:.2f}），{rel_ma[1]}（MA60≈{ma60:.2f}）。"
    )

# 趋势 & 阶段说明，明确它是“基于上面这些数字”得出的
if trend_regime == "Uptrend":
    if trend_phase == "Early":
        phase_sentence = (
            "综合上述涨幅表现、空间位置和均线关系，"
            "可将当前中期结构判断为“上升趋势的初始阶段”，"
            "属于刚从相对低位启动的多头格局。"
        )
    elif trend_phase == "Mid":
        phase_sentence = (
            "综合上述数据，股价在经历了一定涨幅且仍保持在主要均线上方，"
            "可将当前结构判断为“上升趋势的中段”，趋势延续性仍然存在。"
        )
    elif trend_phase == "Late":
        phase_sentence = (
            "由于股价已接近120日区间高位且短期涨幅较大，"
            "在上述数字支持下，可将当前阶段判断为“上升趋势的后期”，"
            "需警惕冲高回落的风险。"
        )
    else:
        phase_sentence = "中期趋势偏多，但所处阶段信号不够清晰。"

elif trend_regime == "Downtrend":
    # 类似写法：引用 ret_20d/60d 为负、position 偏低 等
    phase_sentence = "..."

elif trend_regime == "Range":
    phase_sentence = (
        "结合近20日涨跌幅绝对值不大、股价在120日区间中部附近震荡等特征，"
        "当前更偏向“区间震荡”格局，尚未形成明确单边趋势。"
    )

else:
    phase_sentence = (
        "由于相关指标信号不够统一，上述数据尚不足以支持明确的中期趋势判断，"
        "需结合更细粒度结构和基本面进一步观察。"
    )

trend_explain_zh = " ".join(pieces) + " " + phase_sentence
```

> ✅ 每一句“上升趋势 / 后期”等词，都**前面先报数字再给结论**。

---

### 2️⃣ 量能说明：volume_explain_zh（升级版）

**信息来源：**

* `avg_up_vol`, `avg_down_vol`, `up_vs_down_vol_ratio`
* `vol_mean_120`
* `hi_vol_up_days_20`, `hi_vol_down_days_20`
* `volume_health`

**目标效果：**

> * 报：上涨日平均量、下跌日平均量、比值
> * 报：整体平均量（可顺带说流动性）
> * 报：近20日放量上涨/放量下跌的次数
> * 最后给出：量能结构结论 + 哪边占优，明确说“基于以上数据”

**伪代码：**

```python
vol_pieces = []

# 基础量能统计
if avg_up_vol is not None and avg_down_vol is not None:
    vol_pieces.append(
        f"近120个交易日中，上涨日的平均成交量约为{avg_up_vol:.0f}手，"
        f"下跌日的平均成交量约为{avg_down_vol:.0f}手，"
        f"上涨日/下跌日成交量比值约为{up_vs_down_ratio:.2f}倍。"
    )

if vol_mean_120 is not None:
    vol_pieces.append(
        f"整体120日平均单日成交量约为{vol_mean_120:.0f}手。"
    )

# 放量天数
if hi_vol_up_days_20 is not None or hi_vol_down_days_20 is not None:
    sub_parts = []
    if hi_vol_up_days_20:
        sub_parts.append(f"其中近20日内约有{hi_vol_up_days_20}个交易日出现“放量上涨”")
    if hi_vol_down_days_20:
        sub_parts.append(f"约有{hi_vol_down_days_20}个交易日出现“放量下跌”")
    if sub_parts:
        vol_pieces.append("".join(sub_parts) + "（按 ≥120日均量1.5倍作为放量标准）。")

# 量能结构结论（显式指明“基于上述数字”）
if volume_health == "Up_Dominant":
    vol_pieces.append(
        "基于上涨日成交量明显高于下跌日、且放量上涨日多于放量下跌日的特征，"
        "可以认为中期量能结构偏多头，有助于价格维持或延续上行趋势。"
    )
elif volume_health == "Down_Dominant":
    vol_pieces.append(
        "由于下跌日平均成交量高于上涨日，且存在一定数量的放量回落，"
        "在上述数据支持下，量能结构更偏向抛压主导，"
        "需要警惕高位资金减仓对价格的压制。"
    )
elif volume_health == "Balanced":
    vol_pieces.append(
        "从上涨日与下跌日的平均成交量对比来看，二者差异不大，"
        "当前量能结构整体较为中性，对趋势的强化作用有限。"
    )
elif volume_health == "Low_Liquidity":
    vol_pieces.append(
        "整体成交量水平偏低，在上述统计下可以认为流动性有限，"
        "技术信号可能受到大单交易扰动，可靠性需谨慎评估。"
    )
else:
    vol_pieces.append(
        "量能数据存在一定噪音或样本不足，目前难以给出稳定的成交结构判断。"
    )

volume_explain_zh = " ".join(vol_pieces)
```

> ✅ 这里每一个“偏多头 / 偏抛压”的判断，前面都明确告知：
>
> * `avg_up_vol` vs `avg_down_vol`，以及 `up_vs_down_vol_ratio`
> * 放量天数的数量和放量标准（≥1.5×均量）

---

### 3️⃣ 风险说明：risk_explain_zh（升级版）

**信息来源：**

* `atr20_pct`
* `max_drawdown20_pct`
* `volatility_level`
* `risk_flag`

**目标效果：**

> * 报：ATR 占比 + 近期最大回撤
> * 再解释：这些数值意味着怎样的“典型日波动 / 极端回撤”
> * 再解释：为什么打上 High_Risk / Low_Liquidity_Warning 等标签（引用具体条件）

**伪代码：**

```python
risk_pieces = []

# 报出波动和回撤的数字
if atr20_pct is not None:
    risk_pieces.append(
        f"近20日平均真实波幅（ATR）约占当前股价的{atr20_pct:.1f}%，"
        "可视作日常单日正常波动区间的参考量级。"
    )

if max_drawdown20_pct is not None:
    risk_pieces.append(
        f"同一时间窗口内，最大一次从阶段高点到低点的回撤约为{max_drawdown20_pct:.1f}%，"
        "反映在当前波动环境下，短期一次踏空可能面临的极端回撤幅度。"
    )

# 根据 volatility_level 再解释一下波动等级
if volatility_level == "Low":
    risk_pieces.append(
        "相对于多数成长股和题材股而言，当前价格波动水平偏低，"
        "短线价格大幅偏离的概率相对较小。"
    )
elif volatility_level == "Normal":
    risk_pieces.append(
        "价格波动水平处于常见区间，既存在一定的短期浮动空间，"
        "但整体尚不算极端剧烈。"
    )
elif volatility_level == "High":
    risk_pieces.append(
        "当前价格波动已明显偏大，日内或数日内出现中等幅度波动的概率较高，"
        "仓位和止损需要适当放宽。"
    )
elif volatility_level == "Extreme":
    risk_pieces.append(
        "根据ATR占比指标，价格波动处于极高水平，短时间内出现大幅拉升或急跌的风险都较大。"
    )

# 解释 risk_flag 背后依据
if risk_flag == "High_Risk":
    risk_pieces.append(
        "结合股价已处于120日区间的高位区域"
        f"（当前位置约为{close_pos_120d*100:.1f}%）"
        "以及较高的波动/回撤指标，上述数字共同指向“短期风险水平偏高”，"
        "后续操作宜更加关注仓位控制和止盈纪律。"
    )
elif risk_flag == "Low_Liquidity_Warning":
    risk_pieces.append(
        f"由于120日平均成交量仅约为{vol_mean_120:.0f}手，"
        "从流动性角度看，大额资金进出可能对价格产生显著冲击，"
        "这一点在风险评估中需要单独考虑。"
    )
elif risk_flag == "Data_Insufficient":
    risk_pieces.append(
        f"当前仅有{n_days}个交易日的历史数据，在样本较少的前提下，"
        "波动与风险统计的稳定性有限，以上风险判断应结合更长周期数据和基本面进行交叉验证。"
    )

risk_explain_zh = " ".join(risk_pieces)
```

> ✅ 这里 High_Risk 也不是凭空喊：明确引用
>
> * 位置高：`close_pos_120d*100%`
> * 波动高：`atr20_pct`, `max_drawdown20_pct`

---

### 4️⃣ 标签 tags_zh（也加一点数字意识）

标签虽然是短语，但你也可以用来“提醒数字背景”，比如：

```python
tags_zh = []

if trend_regime == "Uptrend":
    tags_zh.append("中期上升趋势")
elif trend_regime == "Downtrend":
    tags_zh.append("中期下跌趋势")
elif trend_regime == "Range":
    tags_zh.append("中期区间震荡")

if close_pos_120d is not None:
    if close_pos_120d > 0.8:
        tags_zh.append("接近120日高位")
    elif close_pos_120d < 0.2:
        tags_zh.append("接近120日低位")

if ret_60d_pct is not None and ret_60d_pct > 30:
    tags_zh.append("60日累计涨幅较大")
elif ret_60d_pct is not None and ret_60d_pct < -30:
    tags_zh.append("60日累计跌幅较大")

if volatility_level in ["High", "Extreme"]:
    tags_zh.append("短期波动较大")
if volume_health == "Up_Dominant":
    tags_zh.append("上涨日放量明显")
elif volume_health == "Down_Dominant":
    tags_zh.append("下跌日放量明显")
```

---

## 三、开发上你需要做的事（总结）

1. **照旧计算 core_metrics（我们前面已经拆过 Step 1–7）**
2. **按规则打 derived_signals（trend_regime 等）**
3. **用上面这套模板代码生成 explanations：trend / volume / risk**

   * 每句说明都必须至少引用 1–2 个指标数值
   * 每个“高/低/偏多/偏空”的结论都明确说“基于上述数字”
4. 把所有东西打包成 `daily_trend_block` 返回

---

如果你愿意，下一步可以：

* 你先随便选一只股票，把你现有的 120 日数据丢进来，
* 按这个方案手工/半自动算出一份 `daily_trend_block`，
* 把结果贴给我，我帮你逐字段看：

  * 结论是否符合直觉
  * 说明里的数字描述有没有哪里不顺、需要改口径

你也可以直接说一句：

> “帮我写一个 daily_trend_block_extract(df_120d) 的函数框架”

我就给你一份结构化 Python 函数 skeleton（包含字段、步骤和 TODO 注释），方便你直接搬进 `data_keypoint_extractor` 里实现。
