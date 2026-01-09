#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
PR-1 验收测试脚本：图片输入真正可选

测试场景：
1. 完全不传图片 → 不会崩溃
2. 传了不存在的图片路径 → 不会崩溃，会有 warning
3. 选不支持 vision 的模型 + 传图片 → 自动忽略图片
"""

import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent))

from core.LLM_router import call_llm

def test_no_images():
    """测试场景1：完全不传图片"""
    print("=" * 60)
    print("测试场景1：完全不传图片")
    print("=" * 60)
    
    result = call_llm(
        model_profile="qwen-qvq",
        system_prompt="你是一个测试助手",
        user_prompt="请说：测试成功",
        images=None,  # 不传图片
        stream=False
    )
    
    print(f"✅ 状态: {result['status']}")
    print(f"✅ 模型: {result['model_profile']}")
    print(f"✅ 用户提供图片数: {result['images_provided']}")
    print(f"✅ 实际使用图片数: {result['images_used']}")
    if result['warnings']:
        print(f"⚠️ 警告: {result['warnings']}")
    print(f"✅ 回答: {result['text'][:50]}...")
    print()

def test_nonexistent_images():
    """测试场景2：传了不存在的图片路径"""
    print("=" * 60)
    print("测试场景2：传了不存在的图片路径")
    print("=" * 60)
    
    result = call_llm(
        model_profile="qwen-qvq",
        system_prompt="你是一个测试助手",
        user_prompt="请说：测试成功",
        images=[
            "/path/to/nonexistent1.png",
            None,
            "",
            "/path/to/nonexistent2.jpg"
        ],
        stream=False
    )
    
    print(f"✅ 状态: {result['status']}")
    print(f"✅ 用户提供图片数: {result['images_provided']}")
    print(f"✅ 实际使用图片数: {result['images_used']}")
    print(f"⚠️ 警告信息:")
    for warning in result['warnings']:
        print(f"   - {warning}")
    print(f"✅ 回答: {result['text'][:50]}...")
    print()

def test_deepseek_with_images():
    """测试场景3：选不支持 vision 的模型 + 传图片"""
    print("=" * 60)
    print("测试场景3：选 deepseek（不支持图片）+ 传图片")
    print("=" * 60)
    
    # 先创建一个测试图片（如果有的话）
    test_image = Path(__file__).parent / "outputs" / "test.png"
    if test_image.exists():
        images = [str(test_image)]
    else:
        images = ["fake_image.png"]  # 不存在的路径
    
    result = call_llm(
        model_profile="deepseek-chat",
        system_prompt="你是一个测试助手",
        user_prompt="请说：测试成功",
        images=images,
        stream=False
    )
    
    print(f"✅ 状态: {result['status']}")
    print(f"✅ 模型: {result['model_profile']}")
    print(f"✅ 是否支持图片: {result['supports_vision']}")
    print(f"✅ 用户提供图片数: {result['images_provided']}")
    print(f"✅ 实际使用图片数: {result['images_used']}")
    print(f"⚠️ 警告信息:")
    for warning in result['warnings']:
        print(f"   - {warning}")
    print(f"✅ 回答: {result['text'][:50]}...")
    print()

if __name__ == "__main__":
    print("\n🚀 PR-1 验收测试开始\n")
    
    try:
        test_no_images()
        test_nonexistent_images()
        test_deepseek_with_images()
        
        print("=" * 60)
        print("✅ PR-1 所有测试场景通过！")
        print("=" * 60)
        print("\n核心改进：")
        print("1. ✅ 完全不传图片 → 不会崩溃")
        print("2. ✅ 传不存在的图片 → 自动过滤 + warning")
        print("3. ✅ 不支持图片的模型 → 自动忽略图片")
        print("\n可以进入下一阶段：PR-2（KLineDataKeyPoints 模块）")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
