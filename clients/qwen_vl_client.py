# clients/qwen_vl_client.py
from __future__ import annotations

import base64
import mimetypes
import os
from pathlib import Path
from typing import List, Dict, Any

import dashscope
from http import HTTPStatus


def _img_to_data_url(image_path: str) -> str:
    p = Path(image_path)
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    mime, _ = mimetypes.guess_type(str(p))
    if not mime:
        mime = "image/png"

    b64 = base64.b64encode(p.read_bytes()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def call_kline_keypoints_qvq(
    model: str,
    api_key_env: str,
    image_paths: List[str],
    system_prompt: str,
    user_prompt: str,
    region: str = "cn",
    stream: bool = True,  # ✅ 默认就用流式（QVQ需要）
) -> Dict[str, Any]:
    api_key = os.getenv(api_key_env)
    if not api_key:
        raise RuntimeError(f"Missing env {api_key_env}. Please set it in .env")

    # 域名选择：默认走北京（cn）；仅当 region=sg/intL 时走国际站
    if region.lower() in ("sg", "intl", "singapore"):
        dashscope.base_http_api_url = "https://dashscope-intl.aliyuncs.com/api/v1"
    else:
        dashscope.base_http_api_url = "https://dashscope.aliyuncs.com/api/v1"

    contents: List[Dict[str, str]] = []
    for img in image_paths:
        contents.append({"image": _img_to_data_url(img)})
    contents.append({"text": user_prompt})

    messages = [
        {"role": "system", "content": [{"text": system_prompt}]},
        {"role": "user", "content": contents},
    ]

    out: Dict[str, Any] = {
        "request": {"model": model, "region": region, "stream": stream, "images_count": len(image_paths)},
        "status": {},
        "text": None,
    }

    # ====== 流式：resp 是一个可迭代对象，每次 yield 一个 chunk ======
    if stream:
        chunks = dashscope.MultiModalConversation.call(
            api_key=api_key,
            model=model,
            messages=messages,
            stream=True,
        )

        texts = []
        last_status = None

        for resp in chunks:
            # 保存最后一次状态，便于调试
            last_status = resp

            # 如果这次 chunk 里有错误信息，记录下来
            try:
                out["status"] = {
                    "status_code": getattr(resp, "status_code", None),
                    "code": getattr(resp, "code", None),
                    "message": getattr(resp, "message", None),
                    "request_id": getattr(resp, "request_id", None),
                }
            except Exception:
                pass

            # 取这次增量的文本
            try:
                content = resp.output.choices[0].message.content
                if isinstance(content, list):
                    for blk in content:
                        if isinstance(blk, dict) and "text" in blk:
                            texts.append(blk["text"])
            except Exception:
                # 某些 chunk 可能没有 output，不要在这里崩掉
                continue

        # 结束后做一次最终校验
        if last_status is not None and getattr(last_status, "status_code", None) not in (None, HTTPStatus.OK):
            raise RuntimeError(
                f"DashScope request failed: status_code={getattr(last_status,'status_code',None)}, "
                f"code={getattr(last_status,'code',None)}, message={getattr(last_status,'message',None)}"
            )

        out["text"] = "".join(texts).strip() if texts else None
        return out

    # ====== 非流式（给 qwen-vl 等可非流式模型用） ======
    resp = dashscope.MultiModalConversation.call(
        api_key=api_key,
        model=model,
        messages=messages,
        stream=False,
    )

    out["status"] = {
        "status_code": getattr(resp, "status_code", None),
        "code": getattr(resp, "code", None),
        "message": getattr(resp, "message", None),
        "request_id": getattr(resp, "request_id", None),
    }

    if getattr(resp, "status_code", None) not in (None, HTTPStatus.OK):
        raise RuntimeError(
            f"DashScope request failed: status_code={getattr(resp,'status_code',None)}, "
            f"code={getattr(resp,'code',None)}, message={getattr(resp,'message',None)}"
        )

    try:
        content = resp.output.choices[0].message.content
        texts = []
        if isinstance(content, list):
            for blk in content:
                if isinstance(blk, dict) and "text" in blk:
                    texts.append(blk["text"])
        out["text"] = "\n".join(texts).strip() if texts else str(content)
    except Exception as e:
        out["text"] = None
        out["parse_error"] = f"{type(e).__name__}: {e}"

    return out
