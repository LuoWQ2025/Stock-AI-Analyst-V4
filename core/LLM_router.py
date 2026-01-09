"""
LLM 路由层（统一的模型调用入口）

功能：
1. 维护模型配置表（MODEL_PROFILES）：每个模型的能力、provider、API KEY 等
2. 统一调用接口：根据 model_profile 自动选择对应的 SDK
3. 能力感知：根据 supports_vision 自动决定是否喂图片
4. 图片过滤：过滤无效/不存在的图片路径，允许 0 张图也能正常执行

设计原则：
- KeyPoint/Analyst Agent 只需调用这个路由层，不需要知道具体用哪个 provider
- 后续新增模型只需在 MODEL_PROFILES 里加一行配置，不需要改业务代码
- 图片输入规则：
  - supports_vision=False：强制 images=[]（忽略用户传的图片）
  - supports_vision=True：过滤后喂图（允许 0 张图）
"""

import os
from pathlib import Path
from typing import List, Dict, Any, Optional


# ===== 模型配置表（后续扩展只需在这里加新模型） =====
MODEL_PROFILES = {
    "qwen-qvq": {
        "provider": "dashscope",
        "model": "qvq-max-latest",
        "key_env": "DASHSCOPE_API_KEY",
        "supports_vision": True,
        "supports_stream": True,
        "description": "通义千问多模态模型（QVQ-Max），支持图片+文本输入",
    },
    "qwen-qwen-max": {
        "provider": "dashscope",
        "model": "qwen-max",
        "key_env": "DASHSCOPE_API_KEY",
        "supports_vision": False,
        "supports_stream": True,
        "description": "通义千问纯文本模型（Qwen-Max），仅支持文本输入",
    },
    "deepseek-chat": {
        "provider": "deepseek",
        "model": "deepseek-chat",
        "key_env": "DEEPSEEK_API_KEY",
        "supports_vision": False,
        "supports_stream": True,
        "description": "DeepSeek 纯文本模型，仅支持文本输入（未来实现）",
    },
    # 后续可扩展：
    # "gpt-4o": {"provider": "openai", "model": "gpt-4o", ...},
    # "claude-3": {"provider": "anthropic", "model": "claude-3-opus", ...},
}


def get_model_config(model_profile: str) -> Dict[str, Any]:
    """
    获取模型配置
    
    Args:
        model_profile: 模型配置名（例如 "qwen-qvq"）
    
    Returns:
        模型配置字典
    
    Raises:
        ValueError: 如果 model_profile 不存在
    """
    if model_profile not in MODEL_PROFILES:
        supported = ", ".join(MODEL_PROFILES.keys())
        raise ValueError(
            f"未知的模型配置: {model_profile}\n"
            f"支持的配置：{supported}"
        )
    return MODEL_PROFILES[model_profile]


def filter_valid_images(image_paths: List[str]) -> tuple[List[str], List[str]]:
    """
    过滤有效的图片路径
    
    Args:
        image_paths: 原始图片路径列表
    
    Returns:
        (valid_images, warnings) 元组
        - valid_images: 有效的图片路径列表
        - warnings: 警告信息列表
    """
    valid_images = []
    warnings = []
    
    for img in image_paths:
        if not img:
            # 空字符串或 None
            warnings.append(f"图片路径为空，已跳过")
            continue
        
        img_path = Path(img)
        if not img_path.exists():
            warnings.append(f"图片不存在：{img}，已跳过")
            continue
        
        if not img_path.is_file():
            warnings.append(f"路径不是文件：{img}，已跳过")
            continue
        
        valid_images.append(img)
    
    return valid_images, warnings


def call_llm(
    model_profile: str,
    system_prompt: str,
    user_prompt: str,
    images: Optional[List[str]] = None,
    stream: bool = True,
) -> Dict[str, Any]:
    """
    统一的 LLM 调用入口（路由层）
    
    工作流程：
    1. 根据 model_profile 查配置表
    2. 根据 supports_vision 决定是否喂图片
    3. 调用对应 provider 的 SDK
    4. 返回统一格式的结果（包含 text / status / warnings）
    
    Args:
        model_profile: 模型配置名（例如 "qwen-qvq" 或 "deepseek-chat"）
        system_prompt: 系统提示词
        user_prompt: 用户提示词
        images: 图片路径列表（可选，允许为 None 或空列表）
        stream: 是否流式调用
    
    Returns:
        统一格式的结果字典，包含：
        {
            "text": str,              # 模型输出文本
            "status": str,            # 状态（success / error）
            "model_profile": str,     # 使用的模型配置名
            "provider": str,          # 使用的 provider
            "model": str,             # 具体模型型号
            "supports_vision": bool,  # 是否支持图片
            "images_provided": int,   # 用户提供的图片数量
            "images_used": int,       # 实际使用的图片数量
            "warnings": List[str],    # 警告信息
            "error": str | None,      # 错误信息
        }
    
    Raises:
        ValueError: 如果 model_profile 不存在
        NotImplementedError: 如果 provider 尚未实现
    """
    # 1️⃣ 查配置表
    config = get_model_config(model_profile)
    provider = config["provider"]
    model = config["model"]
    key_env = config["key_env"]
    supports_vision = config["supports_vision"]
    
    warnings = []
    
    # 2️⃣ 统一过滤图片路径（无论哪个 provider）
    images = images or []  # 如果用户没传图片，默认空列表
    images_provided = len(images)  # 用户提供的图片数量
    
    # 先过滤出有效的图片路径
    valid_images, filter_warnings = filter_valid_images(images)
    warnings.extend(filter_warnings)
    
    # 3️⃣ 根据模型能力决定是否使用图片
    if not supports_vision:
        # 不支持图片：强制清空
        if valid_images:
            warnings.append(
                f"模型 {model_profile} 不支持图片输入，"
                f"已自动忽略 {len(valid_images)} 张图片"
            )
        valid_images = []  # 强制清空
    
    images_used = len(valid_images)
    
    # 3️⃣ 调用对应 provider 的 SDK
    try:
        if provider == "dashscope":
            # 调用通义千问客户端
            from clients.qwen_vl_client import call_kline_keypoints_qvq
            
            result = call_kline_keypoints_qvq(
                model=model,
                api_key_env=key_env,
                image_paths=valid_images,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                stream=stream,
            )
            
            # 通义千问客户端返回的结构：
            # {"text": str, "status": str, "error": str}
            result["model_profile"] = model_profile
            result["provider"] = provider
            result["model"] = model
            result["supports_vision"] = supports_vision
            result["images_provided"] = images_provided
            result["images_used"] = images_used
            result["warnings"] = warnings
            
            return result
        
        elif provider == "deepseek":
            # DeepSeek 客户端（已实现）
            from clients.deepseek_client import call_deepseek
            
            result = call_deepseek(
                model=model,
                api_key_env=key_env,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                stream=stream,
            )
            
            # 补充统一字段
            result["model_profile"] = model_profile
            result["provider"] = provider
            result["model"] = model
            result["supports_vision"] = supports_vision
            result["images_provided"] = images_provided
            result["images_used"] = 0  # DeepSeek 不支持图片
            result["warnings"] = warnings
            
            return result
        
        elif provider == "openai":
            # OpenAI 客户端（未来实现）
            raise NotImplementedError(
                f"Provider '{provider}' 尚未实现\n"
                f"未来可实现 GPT-4o / GPT-4o-mini 等模型"
            )
        
        else:
            raise NotImplementedError(
                f"Provider '{provider}' 尚未实现"
            )
    
    except Exception as e:
        # 捕获所有异常，返回统一格式的错误
        return {
            "text": "",
            "status": "error",
            "model_profile": model_profile,
            "provider": provider,
            "model": model,
            "supports_vision": supports_vision,
            "images_provided": images_provided,
            "images_used": images_used,
            "warnings": warnings,
            "error": str(e),
        }


def list_available_models() -> List[Dict[str, Any]]:
    """
    列出所有可用的模型配置
    
    Returns:
        模型配置列表，每项包含：
        {
            "name": str,              # 模型配置名
            "provider": str,          # provider
            "model": str,             # 具体型号
            "supports_vision": bool,  # 是否支持图片
            "description": str,       # 描述
        }
    """
    models = []
    for name, config in MODEL_PROFILES.items():
        models.append({
            "name": name,
            "provider": config["provider"],
            "model": config["model"],
            "supports_vision": config["supports_vision"],
            "description": config.get("description", ""),
        })
    return models


if __name__ == "__main__":
    # 简单测试：列出所有可用模型
    print("=== 可用的模型配置 ===")
    for model in list_available_models():
        vision_mark = "✅ 支持图片" if model["supports_vision"] else "❌ 仅文本"
        print(f"\n[{model['name']}] {vision_mark}")
        print(f"  Provider: {model['provider']}")
        print(f"  Model: {model['model']}")
        print(f"  描述: {model['description']}")
