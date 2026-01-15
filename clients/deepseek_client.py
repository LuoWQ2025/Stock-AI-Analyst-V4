"""
DeepSeek 客户端（纯文本模型）

功能：
- 调用 DeepSeek 的 chat API（deepseek-chat 模型）
- 仅支持文本输入（不支持图片）
- 兼容 OpenAI SDK（DeepSeek API 与 OpenAI 兼容）

使用方式：
    from clients.deepseek_client import call_deepseek
    
    result = call_deepseek(
        model="deepseek-chat",
        api_key_env="DEEPSEEK_API_KEY",
        system_prompt="你是一个股票分析专家",
        user_prompt="分析贵州茅台的投资价值",
        stream=True,
    )
    
    print(result["text"])  # 模型输出
"""

import os
from typing import Dict, Any
from openai import OpenAI


def call_deepseek(
    model: str,
    api_key_env: str,
    system_prompt: str,
    user_prompt: str,
    stream: bool = True,
) -> Dict[str, Any]:
    """
    调用 DeepSeek API（纯文本模型）
    
    Args:
        model: 模型名称（例如 "deepseek-chat"）
        api_key_env: 环境变量名（例如 "DEEPSEEK_API_KEY"）
        system_prompt: 系统提示词（定义 AI 角色）
        user_prompt: 用户提示词（实际问题）
        stream: 是否流式调用（默认 True）
    
    Returns:
        统一格式的结果字典：
        {
            "text": str,           # 模型输出文本
            "status": str,         # 状态（success / error）
            "error": str | None,   # 错误信息
            "request": dict,       # 请求参数（调试用）
        }
    
    Raises:
        RuntimeError: 如果缺少 API Key
    """
    # 读取 API Key（由 main.py 统一加载环境变量）
    api_key = os.getenv(api_key_env)
    if not api_key:
        raise RuntimeError(
            f"Missing env {api_key_env}. Please set it in .env"
        )
    
    # 初始化客户端（DeepSeek API 与 OpenAI 兼容）
    client = OpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com"
    )
    
    # 准备消息格式
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    
    # 初始化返回结构
    out: Dict[str, Any] = {
        "request": {
            "model": model,
            "stream": stream,
            "messages_count": len(messages),
        },
        "text": None,
        "status": "pending",
        "error": None,
    }
    
    try:
        if stream:
            # 流式调用
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                stream=True,
            )
            
            chunks = []
            for chunk in response:
                delta = chunk.choices[0].delta
                # DeepSeek 可能将输出拆分到 content / reasoning_content
                content = getattr(delta, "content", None)
                reasoning = getattr(delta, "reasoning_content", None)
                if content:
                    chunks.append(content)
                elif reasoning:
                    chunks.append(reasoning)
            
            out["text"] = "".join(chunks).strip() if chunks else ""
            out["status"] = "success"
        
        else:
            # 非流式调用
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                stream=False,
            )
            
            out["text"] = response.choices[0].message.content.strip()
            out["status"] = "success"
    
    except Exception as e:
        out["text"] = ""
        out["status"] = "error"
        out["error"] = f"{type(e).__name__}: {e}"
    
    return out