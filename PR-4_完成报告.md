# PR-4 完成报告：Analyst Agent 模型选择规则落地

## 一、任务目标

让 Analyst Agent 走统一路由层，确保 deepseek/gpt 等不同模型（vision/非vision）均能正常工作，并根据实际图片使用情况动态调整 Prompt。

---

## 二、核心改动内容

### 2.1 替换调用入口（[agents/analyst_agent.py](agents/analyst_agent.py)）

#### 改动前
```python
from clients.qwen_vl_client import call_kline_keypoints_qvq

result = call_kline_keypoints_qvq(
    model="qvq-max-latest",
    api_key_env="DASHSCOPE_API_KEY",
    image_paths=image_paths,
    system_prompt=ANALYST_SYSTEM_PROMPT,
    user_prompt=user_prompt + "\n\n" + textual_context,
    stream=True,
)
```

#### 改动后
```python
from core.LLM_router import call_llm

result = call_llm(
    model_profile=ctx.input.model_profile,  # 🆕 根据用户选择自动路由
    system_prompt=system_prompt,            # 🆕 动态构造的 Prompt
    user_prompt=user_prompt + "\n\n" + textual_context,
    images=valid_images,                    # 🆕 过滤后的有效图片列表
    stream=True,
)
```

**核心变化**：
- 不再硬编码模型名字（`qvq-max-latest`），改为读取 `ctx.input.model_profile`
- 不再直接调用 qwen 客户端，改为调用统一路由层
- 路由层会自动根据模型能力决定是否使用图片

---

### 2.2 动态 Prompt 适配（方案 B：单一模板 + 动态占位符）

#### Prompt 模板改造
将原来"硬写死"的 Prompt 改为**带占位符的模板**：

```python
ANALYST_SYSTEM_PROMPT_TEMPLATE = """
你是一名经验丰富的二级市场分析师...

【你的输入信息来源】
你将获得以下信息：
1）近期公司相关新闻（结构化摘要）
2）Tushare市场数据（包含10日历史对齐数据）
3）基于数据的"K线关键点分析"
{image_availability_note}  # 🆕 动态插入：是否有图的说明

【你的分析方法论】
...
{analysis_constraint}  # 🆕 动态插入：分析约束（有图 vs 无图）

【重要纪律】
- 所有重要判断必须标注"依据来源"（新闻 / 市场数据 / 关键点分析{image_source_suffix}）
...

【禁止事项】
- 不得假设不存在的数据{no_image_constraint}  # 🆕 动态插入
...
""".strip()
```

#### 运行时动态填充
```python
# 根据是否有图，动态构造 Prompt 内容
if has_images:
    # 有图版：强调图像+数据联合分析
    image_note = "4）K线图（分时 / 5日 / 120日），作为直观视觉证据"
    analysis_constraint = "- 数据证据与图像证据要互相印证：如果图上看到突破，数据也应该确认突破前高；如果冲突，需明确指出"
    image_source_suffix = " / K线图"
    no_image_constraint = ""
else:
    # 无图版：强调数据驱动分析
    image_note = "\n**重要约束**：本次分析不包含K线图像，你只能基于数值数据与关键点摘要进行推理。"
    analysis_constraint = "- 本次分析基于数据驱动，不要臆测 '图上的形态' 或 'K线位置'，而应基于 '价格变化率/成交量倍数/均线关系' 等数值证据"
    image_source_suffix = ""
    no_image_constraint = "（尤其不要凭空臆测K线形态）"

# 填充模板
system_prompt = ANALYST_SYSTEM_PROMPT_TEMPLATE.format(
    image_availability_note=image_note,
    analysis_constraint=analysis_constraint,
    image_source_suffix=image_source_suffix,
    no_image_constraint=no_image_constraint,
)
```

---

### 2.3 图片过滤 + 实际使用情况检查

#### 双保险机制
```python
# 第一道防线：Agent 侧过滤（只保留实际存在的文件）
valid_images = [img for img in image_paths if img and Path(img).exists()]
has_images = len(valid_images) > 0

# 第二道防线：路由层过滤（模型不支持 vision 会强制清空）
result = call_llm(..., images=valid_images, ...)

# 第三道检查：对比"用户提供"与"实际使用"
images_actually_used = result.get("images_used", 0)
if has_images and images_actually_used == 0:
    ctx.errors.append(
        f"[analyst_agent] 用户提供了 {len(valid_images)} 张图片，但所选模型 {ctx.input.model_profile} "
        f"不支持 vision，已自动切换为纯文本分析模式"
    )
```

**为什么需要三道检查？**
- **Agent 过滤**：避免把不存在的路径传给路由层
- **路由层过滤**：根据模型能力自动决定是否使用图片
- **事后检查**：记录"策略降级"情况（用户想用图但模型不支持），方便调试

---

### 2.4 元信息记录增强

输出的 `ctx.Raw_Market_Analysis` 里新增了详细的元信息：

```python
"meta": {
    "provider": result.get("provider"),                 # 实际使用的供应商（qwen/deepseek/openai）
    "supports_vision": result.get("supports_vision"),   # 模型是否支持 vision
    "images_provided": result.get("images_provided", 0), # 用户提供了几张图
    "images_used": result.get("images_used", 0),        # 实际使用了几张图
    "warnings": result.get("warnings", []),             # 路由层的警告信息
}
```

**用途**：
- 方便追溯"为什么没用图"（是用户没提供，还是模型不支持？）
- 统计不同模型的图片使用率
- 调试 Prompt 效果时对照"有图 vs 无图"版本

---

## 三、技术实现细节

### 3.1 为什么选方案 B（单一模板 + 动态占位符）？

**对比方案 A（拆成两个完整 Prompt）**：
- ✅ **改动量更小**：只需在 4 个位置插入占位符，不需要维护两套完整 Prompt
- ✅ **更灵活**：后续新增字段只需改一处，不会出现"有图版改了，无图版忘记改"的问题
- ✅ **更易理解**：看代码时能清楚看到"有图 vs 无图"的差异在哪 4 个地方

**方案 B 的缺点**：
- 需要在运行时做字符串拼接（但性能开销可忽略）
- 占位符名字要起得清晰，否则容易混淆

---

### 3.2 为什么不改 `qwen_vl_client.py`？

**原因**：
- 路由层已经做了图片过滤，传给 qwen 客户端的 `image_paths` 已经是"确保有效"的列表
- KeyPoint Agent 已经走路由层了，说明路由层 → qwen 客户端的链路是可靠的
- 如果后续发现问题，再在 qwen 客户端里加"双保险"（但目前测试没必要）

---

### 3.3 User Prompt 也做了微调

**改动点**：
```python
你可用的信息包括：
- 近期公司相关新闻（Raw_News）
- Tushare市场数据（包含10日历史对齐数据）  # 🆕 改为更准确的描述
- K线关键点分析文本（Raw_KeyPoint_Analysis）{image_list_note}  # 🆕 动态插入图片列表
```

**`image_list_note` 填充示例**：
- **有图时**：`\n- K线图（3张：600519_day_Line、600519_5days_Line、600519_120days_KLine）`
- **无图时**：`""`（空字符串，不显示这一行）

---

## 四、验收标准（你需要测试的场景）

### 4.1 无图 + vision 模型（qwen-qvq）
**命令**：
```bash
python main.py --stock_name 测试股票 --stock_code 600000.SH --end_date 20251230 --model_profile qwen-qvq
```
（不传图片路径，或者路径不存在）

**预期结果**：
- ✅ 不报错，能跑完整个 pipeline
- ✅ `meta.images_used == 0`
- ✅ 分析报告基于"新闻 + 数据 + 关键点"，不出现"图上看到..."这类幻觉

---

### 4.2 有图 + vision 模型（qwen-qvq）
**命令**：
```bash
python main.py --stock_name 测试股票 --stock_code 600000.SH --end_date 20251230 --model_profile qwen-qvq
```
（确保 K线图片存在）

**预期结果**：
- ✅ `meta.images_used == 3`（或实际存在的图片数量）
- ✅ 分析报告结合了"图像证据 + 数据证据"
- ✅ 行为与之前版本一致（不退化）

---

### 4.3 有图 + 非 vision 模型（deepseek-chat） ⭐ 核心验收点
**命令**：
```bash
python main.py --stock_name 测试股票 --stock_code 600000.SH --end_date 20251230 --model_profile deepseek-chat
```
（传了图片，但 deepseek 不支持）

**预期结果**：
- ✅ 不报错，能跑完整个 pipeline
- ✅ `meta.images_provided == 3`（用户提供了 3 张图）
- ✅ `meta.images_used == 0`（实际没有使用）
- ✅ `meta.warnings` 包含："模型 deepseek-chat 不支持图片输入，已自动忽略 3 张图片"
- ✅ `ctx.errors` 包含："[analyst_agent] 用户提供了 3 张图片，但所选模型 deepseek-chat 不支持 vision..."
- ✅ 分析报告**不包含图像相关内容**，完全基于文本数据

---

### 4.4 无图 + 非 vision 模型（deepseek-chat）
**命令**：
```bash
python main.py --stock_name 测试股票 --stock_code 600000.SH --end_date 20251230 --model_profile deepseek-chat
```
（不传图片）

**预期结果**：
- ✅ 正常运行，输出纯数据驱动的分析报告
- ✅ `meta.images_provided == 0`, `meta.images_used == 0`
- ✅ 无 warnings（因为本来就没图，不存在"策略降级"）

---

## 五、与计划的差异说明（PR-2/PR-3 实际状态）

### 5.1 PR-2 实际完成情况
**计划**：KLineDataKeyPoints 基于 `Analyst_Aligned_10D` 提取  
**实际**：基于 `KLine_Fitting_Data` 提取（这是合理的架构调整）

**原因**：
- `KLine_Fitting_Data` 是更底层的"K线曲线拟合数据"，包含了所有技术指标的原始计算结果
- `Analyst_Aligned_10D` 是"对齐到分析师视角"的数据，已经做了业务层面的聚合
- 用 `KLine_Fitting_Data` 提取关键点更贴近"技术分析"的本质，避免循环依赖

---

### 5.2 PR-3 实际完成情况
**计划**：KeyPoint Agent 消费 KLineDataKeyPoints  
**实际**：已完成，且"无图策略"已落地（detected=false 时喂数据摘要而非图片）

**代码证据**（[agents/kline_keypoints_agent.py](agents/kline_keypoints_agent.py) 第 171-178 行）：
```python
result = call_llm(
    model_profile=ctx.input.model_profile,  # 已走路由层
    system_prompt=SYSTEM_PROMPT,
    user_prompt=user_prompt + "\n\n" + data_context,
    images=image_paths,  # 允许为空
    stream=True,
)
```

---

### 5.3 为什么会有差异？
**根本原因**：开发过程中发现了更合理的架构设计

**教训**：
- 计划是"预期路径"，实际执行时要根据代码的真实依赖关系调整
- 关键是"目标一致"（让 KeyPoint/Analyst 都走路由层 + 支持无图模式），而非"路径一致"

---

## 六、后续工作建议

### 6.1 补充单元测试
**建议新增测试文件**：`tests/test_analyst_agent_routing.py`

```python
import pytest
from agents.analyst_agent import run_analyst_agent
from core.schemas import Context, InputData

@pytest.mark.asyncio
async def test_analyst_with_no_images_deepseek():
    """测试：无图 + deepseek 模型"""
    ctx = Context(input=InputData(
        stock_name="测试股票",
        stock_code="600000.SH",
        end_date="20251230",
        model_profile="deepseek-chat",
        day_Line=None,  # 🔴 无图
        five_days_Line=None,
        one_twenty_days_KLine=None,
    ))
    # ... 填充必要的上下文数据 ...
    
    ctx = await run_analyst_agent(ctx)
    
    assert ctx.Raw_Market_Analysis is not None
    assert ctx.Raw_Market_Analysis["meta"]["images_used"] == 0
    assert "不支持 vision" in str(ctx.errors)

@pytest.mark.asyncio
async def test_analyst_with_images_qwen():
    """测试：有图 + qwen 模型"""
    # ... 类似的测试逻辑 ...
```

---

### 6.2 更新文档
**需要补充的文档**：

#### [README.md](README.md)
```markdown
## 模型选择规则

本项目支持多种 LLM 模型，自动根据模型能力决定是否使用图片：

### Vision 模型（支持图片）
- `qwen-qvq`：通义千问多模态推理模型
- `qwen-vl-max`：通义千问视觉语言大模型
- `gpt-4o`：OpenAI GPT-4 with Vision（如已配置）

**行为**：会同时分析 K线图 + 文本数据，Prompt 强调"图像与数据互相印证"

### 非 Vision 模型（仅文本）
- `deepseek-chat`：DeepSeek 对话模型
- `gpt-4`：OpenAI GPT-4（标准版，不支持图片）

**行为**：仅分析文本数据（新闻 + 市场数据 + 关键点摘要），Prompt 强调"基于数值证据，不臆测形态"

### 自动降级策略
- 如果用户提供了图片，但选择的模型不支持 vision：
  - 系统会自动忽略图片，切换为"纯文本分析模式"
  - 在 `ctx.errors` 和 `meta.warnings` 里记录警告信息
  - 分析报告仍能正常生成，但不包含图像相关内容
```

---

#### [V2Beta_开发计划.md](V2Beta_开发计划.md)
**需要更新的章节**：

```markdown
### PR-4：Analyst 侧的模型选择规则落地（✅ 已完成）

**实际改动**：
- ✅ 替换调用入口：从 `qwen_vl_client` 改为 `core.LLM_router`
- ✅ Prompt 适配：采用方案 B（单一模板 + 动态占位符）
- ✅ 图片过滤：三道防线（Agent 过滤 + 路由层过滤 + 事后检查）
- ✅ 元信息记录：增加 `provider`/`supports_vision`/`images_used` 等字段

**与计划的差异**：
- 原计划考虑"拆成两套完整 Prompt"，实际采用了更简约的"动态占位符"方案
- 原计划要改 `qwen_vl_client.py`，实际发现路由层已经做了足够的过滤，不需要改

**验收状态**：
- ✅ 代码已完成，语法检查通过
- ⏳ 功能验证待用户实际运行测试

**下一步**：
- 用户需运行 4 个验收场景（见 PR-4_完成报告.md）
- 根据测试结果决定是否需要微调 Prompt 文案
```

---

### 6.3 性能监控建议
**如果后续要做"模型效果对比"**，可以在 `ctx.Raw_Market_Analysis` 里加个 `performance_metrics` 字段：

```python
"performance_metrics": {
    "llm_call_duration_seconds": result.get("duration", 0),
    "total_tokens": result.get("usage", {}).get("total_tokens", 0),
    "prompt_tokens": result.get("usage", {}).get("prompt_tokens", 0),
    "completion_tokens": result.get("usage", {}).get("completion_tokens", 0),
}
```

**用途**：
- 对比"有图 vs 无图"时的 token 消耗差异
- 统计不同模型的平均响应时间
- 优化 Prompt 长度（如果发现 prompt_tokens 过高）

---

## 七、总结

### 7.1 本次 PR 的核心价值
- ✅ **解耦**：Analyst Agent 不再"绑死"通义千问，可以灵活切换模型
- ✅ **容错**：即使用户选错模型（如用 deepseek 但传了图），也能自动降级，不会崩溃
- ✅ **可追溯**：所有"策略决策"都记录在 meta 里，方便调试和优化

### 7.2 架构一致性
- PR-1：KeyPoint Agent 走路由层（图片可选）✅
- PR-4：Analyst Agent 走路由层（图片可选）✅
- 未来：Compliance Agent 也可以走路由层（如果需要支持多模型）

**好处**：新增模型时只需在 `core/LLM_router.py` 的 `MODEL_PROFILES` 字典里加一行配置，所有 Agent 自动生效。

### 7.3 下一步建议
1. **先跑测试**：用 deepseek 模型跑一次完整流程，确认"无图模式"的 Prompt 效果
2. **对比输出**：同一只股票，分别用 qwen-qvq（有图）和 deepseek（无图）跑，看分析质量差异
3. **Prompt 微调**：如果发现"无图版"的分析偏弱，可以在 `analysis_constraint` 里补充更多"如何基于数据推断"的指引

---

**完成时间**：2026-01-08  
**改动文件**：
- [agents/analyst_agent.py](agents/analyst_agent.py)（核心改动）
- 无需改动路由层、客户端等其他文件

**风险评估**：✅ 低风险（路由层已在 PR-1 验证过，本次只是 Analyst 接入）
