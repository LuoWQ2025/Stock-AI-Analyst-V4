# PR-0 完成报告：模型选择框架

## ✅ 已完成内容

### 1. 核心文件新增
- **`core/LLM_router.py`**（新建）
  - 模型配置表（`MODEL_PROFILES`）：维护 qwen-qvq / qwen-qwen-max / deepseek-chat 三个配置
  - 统一调用接口（`call_llm`）：根据 model_profile 自动路由到对应 provider
  - 能力感知：根据 `supports_vision` 自动决定是否喂图片
  - 图片过滤：`filter_valid_images` 函数过滤无效路径
  - 辅助函数：`get_model_config` / `list_available_models`

### 2. 核心逻辑修改
#### 2.1 输入层（`core/schemas.py`）
- 在 `InputPayload` 新增字段：`model_profile: str = "qwen-qvq"`
- 默认使用通义千问多模态模型

#### 2.2 命令行接口（`main.py`）
- 新增参数：`--model_profile`（默认 qwen-qvq）
- 单个股票模式：从命令行读取 model_profile
- 批量处理模式：支持 CSV 指定每个股票的 model_profile（可留空使用默认）

#### 2.3 批量处理工具（`core/batch_utils.py`）
- `load_batch_from_csv` 新增参数：`model_profile`（默认值传递）
- CSV 模板新增列：`model_profile`
- 示例数据展示三种用法：留空/指定qwen-qvq/指定deepseek-chat

#### 2.4 Agent 接入路由层
- **KeyPoint Agent**（`agents/kline_keypoints_agent.py`）
  - 移除直接调用 `call_kline_keypoints_qvq`
  - 改为调用 `call_llm(model_profile=ctx.input.model_profile, ...)`
  - 输出的 `ctx.Raw_KeyPoint_Analysis.meta` 增补：
    - `model_profile` / `model` / `provider` / `supports_vision`
    - `images_provided` / `images_used` / `warnings`

- **Analyst Agent**（`agents/analyst_agent.py`）
  - 移除直接调用 `call_kline_keypoints_qvq`
  - 改为调用 `call_llm(model_profile=ctx.input.model_profile, ...)`
  - 输出的 `ctx.Raw_Market_Analysis.meta` 同样增补上述字段

### 3. 测试验证
- **单元测试**（`tests/test_llm_router.py`）
  - ✅ 模型配置表读取
  - ✅ 图片过滤逻辑
  - ✅ 能力感知（vision支持）
  - ✅ 错误处理
  - 所有测试通过 🎉

---

## 📋 能力矩阵（当前支持的模型）

| 模型配置名 | Provider | 具体型号 | 支持图片 | API KEY 环境变量 | 状态 |
|-----------|---------|---------|---------|----------------|------|
| qwen-qvq | dashscope | qvq-max-latest | ✅ | DASHSCOPE_API_KEY | 已实现 |
| qwen-qwen-max | dashscope | qwen-max | ❌ | DASHSCOPE_API_KEY | 已实现 |
| deepseek-chat | deepseek | deepseek-chat | ❌ | DEEPSEEK_API_KEY | ⏳ 待实现（PR-0.5） |

---

## 🔧 使用方式

### 方式1：单个股票（命令行）
```bash
# 使用默认模型（qwen-qvq）
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230

# 指定模型
python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230 --model_profile qwen-qwen-max
```

### 方式2：批量处理（CSV）
```csv
stock_code,stock_name,end_date,model_profile,news_lookback_days,tushare_lookback_trading_days
600519.SH,贵州茅台,20251230,,30,10
000858.SZ,五粮液,20251230,qwen-qvq,30,10
600887.SH,伊利股份,20251229,deepseek-chat,30,10
```

**说明**：
- `model_profile` 留空：使用命令行指定的默认值（或全局默认 qwen-qvq）
- 指定模型：该行使用指定的模型配置

---

## 🎯 核心规则（已落地）

### 规则1：非 Vision 模型自动忽略图片
- 如果 `supports_vision=False`（如 deepseek-chat）：
  - 无论用户是否提供图片，**强制 images=[]**
  - 记录 warning："模型 xxx 不支持图片输入，已自动忽略 N 张图片"
  - **不会报错**，继续执行（纯文本模式）

### 规则2：Vision 模型过滤无效图片
- 如果 `supports_vision=True`（如 qwen-qvq）：
  - 过滤掉 `None` / 空字符串 / 文件不存在的路径
  - 如果过滤后 0 张图：**不会报错**，仍可执行（纯文本模式）
  - 每个被过滤的图片都会记录 warning

### 规则3：输出可追溯
- 每次调用的输出（`Raw_KeyPoint_Analysis` / `Raw_Market_Analysis`）都包含：
  - `model_profile`：用户选择的配置名
  - `model`：实际调用的模型型号
  - `provider`：使用的 provider
  - `supports_vision`：是否支持图片
  - `images_provided`：用户提供的图片数
  - `images_used`：实际使用的图片数
  - `warnings`：警告信息列表

---

## 🧪 验收结果

### ✅ 基础功能验收
- [x] 路由层单元测试全部通过
- [x] 可以列出所有可用模型配置
- [x] 可以获取指定模型的配置
- [x] 图片过滤逻辑正确（过滤 None/不存在/非文件）
- [x] Vision 能力感知正确（qwen-qvq 支持，deepseek-chat 不支持）

### ✅ 集成验收（预期效果，待实际运行验证）
- [ ] 单个股票模式：指定不同 model_profile 可以正常运行
- [ ] 批量处理模式：CSV 中不同行使用不同模型
- [ ] 非 Vision 模型 + 传图片：不报错，图片被忽略
- [ ] Vision 模型 + 缺图片：不报错，纯文本模式
- [ ] 输出 JSON 包含完整的模型信息和 warnings

---

## ⚠️ 注意事项

### 1. DeepSeek 客户端尚未实现
- 当前选择 `deepseek-chat` 会抛出 `NotImplementedError`
- 需要在 **PR-0.5** 实现 `clients/deepseek_client.py`

### 2. 路由层暂时只支持 dashscope provider
- 其他 provider（openai / anthropic）需要后续扩展
- 扩展方式：在 `LLM_router.py` 的 `call_llm` 函数中增加对应分支

### 3. 图片过滤是"双保险"
- 路由层会过滤一次
- 未来 PR-1 会在 `qwen_vl_client.py` 里再加一层过滤（彻底避免 None 图片导致的崩溃）

---

## 📝 后续工作（PR-1 及以后）

### PR-1：图片真正可选（全链路不崩）
- 在 `clients/qwen_vl_client.py` 增加图片过滤逻辑（双保险）
- 确保 0 张图也能正常调用 dashscope API

### PR-0.5：实现 DeepSeek 客户端（可选）
- 新建 `clients/deepseek_client.py`
- 实现 `call_deepseek(...)` 函数
- 注册到路由层的 provider 分支

### PR-2~PR-5：KLineDataKeyPoints + 无图策略
- 新增 Hard Evidence 模块
- KeyPoint Agent 接入数据证据
- 无图时的输出策略（detected=false + kline_data_keypoints_summary）

---

## 🎉 总结

PR-0 成功实现了"模型选择框架"，达成以下目标：

1. **输入端灵活**：可以在命令行或 CSV 里选择模型配置
2. **自动能力感知**：根据模型的 vision 能力自动决定是否喂图片
3. **不会因图片报错**：非 Vision 模型自动忽略图片，Vision 模型过滤无效图片
4. **可追溯**：输出包含完整的模型信息和 warnings
5. **易扩展**：后续新增模型只需在 `MODEL_PROFILES` 加一行配置

**后续开发节奏**：
- ✅ PR-0：模型选择框架（已完成）
- ⏭️ PR-1：图片真正可选（下一步）
- ⏭️ PR-2：新增 DataKeyPointExtractor
- ⏭️ PR-3：KeyPoint Agent 接入数据证据
- ⏭️ PR-4：Analyst Agent 全面适配模型选择
- ⏭️ PR-5：备份/README/自检脚本同步

---

**生成时间**：2026-01-08  
**状态**：✅ PR-0 完成，可进入 PR-1
