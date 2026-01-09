"""临时测试脚本：验证 DeepSeek 集成是否成功"""

from core.LLM_router import list_available_models, call_llm

print("=" * 60)
print("【测试1】检查可用模型列表")
print("=" * 60)

models = list_available_models()
for m in models:
    print(f"  - {m['name']}: vision={m['supports_vision']}, provider={m['provider']}")

print("\n" + "=" * 60)
print("【测试2】测试 DeepSeek 路由（需要有效的 API KEY）")
print("=" * 60)

try:
    result = call_llm(
        model_profile="deepseek-chat",
        system_prompt="你是一个友好的助手",
        user_prompt="1+1等于几？",
        images=[],  # DeepSeek 不需要图片
        stream=True,
    )
    
    print(f"\n状态: {result['status']}")
    print(f"使用的模型: {result.get('model_profile', 'N/A')}")
    print(f"Provider: {result.get('provider', 'N/A')}")
    print(f"是否使用图片: {result.get('images_used', False)}")
    print(f"回答: {result.get('text', '')[:200]}...")  # 只显示前200字符
    
    if result.get('error'):
        print(f"错误信息: {result['error']}")
    
    if result.get('warnings'):
        print(f"警告: {result['warnings']}")

except Exception as e:
    print(f"❌ 调用失败: {type(e).__name__}: {e}")

print("\n" + "=" * 60)
print("测试完成")
print("=" * 60)
