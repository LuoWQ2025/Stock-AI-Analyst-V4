# tests/test_backup_utils.py
"""测试备份工具函数"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.io_utils import (
    extract_pure_code,
    save_json_with_prefix,
    save_markdown_backup,
    copy_with_prefix,
    make_backup_dir
)


def test_extract_pure_code():
    """测试提取纯股票代码"""
    print("\n=== 测试 extract_pure_code() ===")
    
    test_cases = [
        ("600519.SH", "600519"),
        ("000858.SZ", "000858"),
        ("601318.SH", "601318"),
        ("300750.SZ", "300750"),
    ]
    
    for input_code, expected in test_cases:
        result = extract_pure_code(input_code)
        status = "✅" if result == expected else "❌"
        print(f"{status} {input_code} → {result} (期望: {expected})")


def test_make_backup_dir():
    """测试备份目录生成（新时间戳格式）"""
    print("\n=== 测试 make_backup_dir() 时间戳格式 ===")
    
    backup_dir = make_backup_dir("测试股票")
    folder_name = Path(backup_dir).name
    print(f"生成的目录名: {folder_name}")
    
    # 检查时间戳格式: YYMMDD-HHMM
    timestamp_part = folder_name.split('_')[0]
    print(f"时间戳部分: {timestamp_part}")
    
    # 验证格式
    if len(timestamp_part) == 11 and timestamp_part[6] == '-':
        print("✅ 时间戳格式正确: YYMMDD-HHMM")
    else:
        print(f"❌ 时间戳格式错误，应为 YYMMDD-HHMM，实际: {timestamp_part}")
    
    return backup_dir


def test_save_json_with_prefix(backup_dir):
    """测试带前缀的JSON保存"""
    print("\n=== 测试 save_json_with_prefix() ===")
    
    test_data = {
        "test": "测试数据",
        "items": [1, 2, 3],
        "nested": {"key": "value"}
    }
    
    file_path = save_json_with_prefix(
        backup_dir=backup_dir,
        filename="Test_Data.json",
        data=test_data,
        stock_code="600519.SH",
        timestamp="260105-1530"
    )
    
    print(f"保存路径: {file_path}")
    
    # 验证文件名格式
    filename = Path(file_path).name
    expected_format = "600519_260105-1530_Test_Data.json"
    if filename == expected_format:
        print(f"✅ 文件名格式正确: {filename}")
    else:
        print(f"❌ 文件名格式错误")
        print(f"   期望: {expected_format}")
        print(f"   实际: {filename}")
    
    # 验证文件是否存在
    if Path(file_path).exists():
        print("✅ 文件已创建")
    else:
        print("❌ 文件创建失败")


def test_save_markdown_backup(backup_dir):
    """测试Markdown备份生成"""
    print("\n=== 测试 save_markdown_backup() ===")
    
    # 测试用例1: Raw_Market_Analysis 格式
    test_data_1 = {
        "raw_text": "# 市场分析\n\n这是原始分析内容...",
        "model": "qwen-max",
        "generated_at": "2026-01-05 15:30:00",
        "prompt_tokens": 1500,
        "completion_tokens": 800
    }
    
    file_path_1 = save_markdown_backup(
        backup_dir=backup_dir,
        base_filename="Raw_Market_Analysis",
        data=test_data_1,
        stock_code="600519.SH",
        timestamp="260105-1530"
    )
    
    if file_path_1:
        print(f"✅ Raw_Market_Analysis.md 已生成")
        print(f"   路径: {file_path_1}")
        
        # 检查内容格式
        content = Path(file_path_1).read_text(encoding="utf-8")
        if content.startswith("---\nmodel:") and "raw_text" not in content:
            print("✅ Markdown格式正确（包含YAML头，不含raw_text字段名）")
        else:
            print("❌ Markdown格式可能有问题")
    else:
        print("❌ Markdown生成失败")
    
    # 测试用例2: Raw_KeyPoint_Analysis 格式
    test_data_2 = {
        "analysis": "## K线关键点分析\n\n关键点1：...",
        "model": "qwen-vl-max",
        "generated_at": "2026-01-05 15:28:00"
    }
    
    file_path_2 = save_markdown_backup(
        backup_dir=backup_dir,
        base_filename="Raw_KeyPoint_Analysis",
        data=test_data_2,
        stock_code="600519.SH",
        timestamp="260105-1530"
    )
    
    if file_path_2:
        print(f"✅ Raw_KeyPoint_Analysis.md 已生成")
    else:
        print("❌ Markdown生成失败")
    
    # 测试用例3: 不含文本字段（应跳过）
    test_data_3 = {
        "model": "test-model",
        "no_text_field": True
    }
    
    file_path_3 = save_markdown_backup(
        backup_dir=backup_dir,
        base_filename="Empty_Test",
        data=test_data_3,
        stock_code="600519.SH",
        timestamp="260105-1530"
    )
    
    if file_path_3 is None:
        print("✅ 正确跳过了无文本内容的数据")
    else:
        print("❌ 应该跳过无文本内容的数据")


def test_copy_with_prefix(backup_dir):
    """测试带前缀的文件复制"""
    print("\n=== 测试 copy_with_prefix() ===")
    
    # 创建一个临时测试文件
    test_file = Path("inputs/test_image.png")
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("fake image content", encoding="utf-8")
    
    if test_file.exists():
        copy_with_prefix(
            src=str(test_file),
            dst_dir=backup_dir,
            stock_code="600519.SH",
            timestamp="260105-1530"
        )
        
        # 验证复制后的文件
        expected_name = "600519_260105-1530_test_image.png"
        copied_file = Path(backup_dir) / expected_name
        
        if copied_file.exists():
            print(f"✅ 文件已复制，新文件名: {expected_name}")
        else:
            print(f"❌ 文件复制失败")
        
        # 清理测试文件
        test_file.unlink()
    else:
        print("❌ 无法创建测试文件")
    
    # 测试不存在的文件
    print("\n测试不存在的文件（应输出警告）：")
    copy_with_prefix(
        src="inputs/non_existent.png",
        dst_dir=backup_dir,
        stock_code="600519.SH",
        timestamp="260105-1530"
    )


def main():
    """运行所有测试"""
    print("="*60)
    print("备份工具函数测试")
    print("="*60)
    
    try:
        # 测试1: 提取股票代码
        test_extract_pure_code()
        
        # 测试2: 创建备份目录（新格式）
        backup_dir = test_make_backup_dir()
        
        # 测试3: 保存带前缀的JSON
        test_save_json_with_prefix(backup_dir)
        
        # 测试4: 保存Markdown备份
        test_save_markdown_backup(backup_dir)
        
        # 测试5: 复制带前缀的文件
        test_copy_with_prefix(backup_dir)
        
        print("\n" + "="*60)
        print("✅ 所有测试完成！")
        print(f"📁 测试文件位于: {backup_dir}")
        print("="*60)
        
    except Exception as e:
        print(f"\n❌ 测试过程中出现错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
