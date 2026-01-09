"""
测试 LLM 路由层功能

验证内容：
1. 模型配置表读取
2. 图片过滤逻辑
3. 能力感知（vision支持）
4. 错误处理
"""
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from core.LLM_router import (
    get_model_config, 
    filter_valid_images, 
    list_available_models,
    MODEL_PROFILES
)


def test_list_models():
    """测试：列出所有可用模型"""
    print("\n=== 测试1：列出所有可用模型 ===")
    models = list_available_models()
    
    print(f"\n共有 {len(models)} 个可用模型配置：")
    for model in models:
        vision_mark = "✅ 支持图片" if model["supports_vision"] else "❌ 仅文本"
        print(f"\n  [{model['name']}] {vision_mark}")
        print(f"    Provider: {model['provider']}")
        print(f"    Model: {model['model']}")
        print(f"    描述: {model['description']}")
    
    assert len(models) > 0, "至少应该有一个模型配置"
    print("\n✅ 测试1通过")


def test_get_model_config():
    """测试：获取模型配置"""
    print("\n=== 测试2：获取模型配置 ===")
    
    # 测试已存在的配置
    config = get_model_config("qwen-qvq")
    print(f"\nqwen-qvq 配置：")
    print(f"  Provider: {config['provider']}")
    print(f"  Model: {config['model']}")
    print(f"  支持 Vision: {config['supports_vision']}")
    print(f"  API KEY 环境变量: {config['key_env']}")
    
    assert config["provider"] == "dashscope", "qwen-qvq 应该使用 dashscope"
    assert config["supports_vision"] == True, "qwen-qvq 应该支持 vision"
    
    # 测试不存在的配置
    try:
        get_model_config("non-existent-model")
        assert False, "应该抛出 ValueError"
    except ValueError as e:
        print(f"\n✅ 正确捕获错误：{e}")
    
    print("\n✅ 测试2通过")


def test_filter_images():
    """测试：图片过滤逻辑"""
    print("\n=== 测试3：图片过滤逻辑 ===")
    
    # 创建测试文件
    test_dir = project_root / "tests" / "temp"
    test_dir.mkdir(exist_ok=True)
    
    valid_img = test_dir / "test_valid.png"
    valid_img.write_text("fake image")
    
    # 测试用例
    test_paths = [
        str(valid_img),           # 存在的文件 ✅
        None,                     # None ❌
        "",                       # 空字符串 ❌
        "non_existent.png",       # 不存在的文件 ❌
        str(test_dir),            # 目录（不是文件）❌
    ]
    
    valid, warnings = filter_valid_images(test_paths)
    
    print(f"\n输入路径数：{len(test_paths)}")
    print(f"有效路径数：{len(valid)}")
    print(f"警告数量：{len(warnings)}")
    
    print(f"\n有效路径：")
    for img in valid:
        print(f"  - {img}")
    
    print(f"\n警告信息：")
    for warn in warnings:
        print(f"  ⚠️ {warn}")
    
    assert len(valid) == 1, "应该只有1个有效路径"
    assert str(valid_img) in valid, "有效路径应该包含测试文件"
    assert len(warnings) == 4, "应该有4个警告"
    
    # 清理
    valid_img.unlink()
    test_dir.rmdir()
    
    print("\n✅ 测试3通过")


def test_vision_capability():
    """测试：vision 能力感知"""
    print("\n=== 测试4：Vision 能力感知 ===")
    
    # 测试不同模型的 vision 支持
    vision_models = []
    text_only_models = []
    
    for name, config in MODEL_PROFILES.items():
        if config["supports_vision"]:
            vision_models.append(name)
        else:
            text_only_models.append(name)
    
    print(f"\n✅ 支持 Vision 的模型（{len(vision_models)}个）：")
    for name in vision_models:
        print(f"  - {name}")
    
    print(f"\n❌ 仅支持文本的模型（{len(text_only_models)}个）：")
    for name in text_only_models:
        print(f"  - {name}")
    
    assert len(vision_models) > 0, "至少应该有一个支持 vision 的模型"
    assert "qwen-qvq" in vision_models, "qwen-qvq 应该支持 vision"
    assert "deepseek-chat" in text_only_models, "deepseek-chat 不应该支持 vision"
    
    print("\n✅ 测试4通过")


def main():
    """运行所有测试"""
    print("=" * 60)
    print("LLM 路由层单元测试")
    print("=" * 60)
    
    try:
        test_list_models()
        test_get_model_config()
        test_filter_images()
        test_vision_capability()
        
        print("\n" + "=" * 60)
        print("🎉 所有测试通过！")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n❌ 测试失败：{e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试出错：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
