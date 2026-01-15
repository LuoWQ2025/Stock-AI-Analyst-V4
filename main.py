# main.py
from __future__ import annotations
import argparse
import asyncio
from pathlib import Path
from typing import List
from core.schemas import InputPayload, Context
from core.orchestrator import run_pipeline
from core.io_utils import (
    save_text, 
    make_default_filename, 
    make_backup_dir, 
    save_json, 
    save_json_with_prefix,
    save_markdown_backup,
    copy_with_prefix,
    extract_pure_code
)
from core.batch_utils import load_batch_from_csv, create_template_csv
from dotenv import load_dotenv
load_dotenv()



def parse_args():
    p = argparse.ArgumentParser(
        description="股票多Agent分析系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  1. 创建CSV模板:
     python main.py --create-template
     
  2. 批量处理（从CSV）:
     python main.py --batch inputs/batch_config_260105.csv
     python main.py --batch inputs/batch_config_260105.csv --max-concurrent 5
     
  3. 单个股票处理:
     python main.py --stock_name 贵州茅台 --stock_code 600519.SH --end_date 20251230
        """
    )
    
    # 模式选择
    p.add_argument("--batch", type=str, help="批量模式：指定CSV配置文件路径")
    p.add_argument("--create-template", action="store_true", help="创建CSV模板文件")
    p.add_argument("--max-concurrent", type=int, default=3, help="最大并发数（默认3）")
    
    # 单个股票模式
    p.add_argument("--stock_name")
    p.add_argument("--stock_code")
    p.add_argument("--end_date")  # YYYY-MM-DD 或 YYYYMMDD
    p.add_argument("--model_profile", default="qwen-qvq",
                   help="模型配置名（qwen-qvq / qwen-qwen-max / deepseek-chat 等，默认 qwen-qvq）")
    
    # 图片路径（可选）
    p.add_argument("--day_Line", default=None)
    p.add_argument("--5days_Line", dest="five_days_Line", default=None)
    p.add_argument("--120days_KLine", dest="one_twenty_days_KLine", default=None)
    p.add_argument("--K_Lines", default=None)
    
    # 阶段二数据抓取时间长度
    p.add_argument("--news_lookback_days", type=int, default=30)
    p.add_argument("--tushare_lookback_trading_days", type=int, default=14)
    p.add_argument("--tushare_flash_news_lookback_days", type=int, default=30)

    return p.parse_args()


async def process_single_stock(payload: InputPayload, stock_idx: int = None) -> Context:
    """
    处理单个股票
    
    Args:
        payload: 输入配置
        stock_idx: 批量处理时的序号（用于显示）
    """
    prefix = f"[{stock_idx}] " if stock_idx else ""
    print(f"\n{'='*60}")
    print(f"{prefix}📊 开始处理: {payload.stock_name} ({payload.stock_code})")
    print(f"{'='*60}")
    
    try:
        ctx = Context(input=payload)
        ctx = await run_pipeline(ctx)

        filename = make_default_filename(payload.stock_code, payload.end_date)
        content = ctx.Market_Analysis or "(empty)"
        
        # ===== 把 dict 转成 str 再写文件 =====
        # 优先写对外发布版本（合规后）
        final_text = None
        if getattr(ctx, "Market_Analysis", None):
            if isinstance(ctx.Market_Analysis, dict):
                final_text = ctx.Market_Analysis.get("final_text")
        # 如果合规没跑出文本，就退回内部复盘原文
        if not final_text and getattr(ctx, "Raw_Market_Analysis", None):
            if isinstance(ctx.Raw_Market_Analysis, dict):
                final_text = ctx.Raw_Market_Analysis.get("raw_text")

        # 再不行就给个兜底，避免 TypeError
        if not final_text:
            final_text = "No final text generated. Please check ctx.errors / backup files."

        content = final_text  # ✅ 确保是 str
        out_path = save_text("outputs", filename, content)

        # ===== 第二阶段结果备份 =====
        backup_dir = make_backup_dir(payload.stock_name)
        
        # 从 backup_dir 解析时间戳（确保所有文件使用统一时间戳）
        backup_folder_name = Path(backup_dir).name
        timestamp = backup_folder_name.split('_')[0]
        
        print(f"\n🗂 开始备份到: {backup_dir}")
        print(f"📌 文件前缀: {extract_pure_code(payload.stock_code)}_{timestamp}_")

        # 1) 新闻（阶段3：不回退）
        if getattr(ctx, "RSS_Raw_News", None) is not None:
            save_json_with_prefix(backup_dir, "RSS_Raw_News.json",
                                ctx.RSS_Raw_News, payload.stock_code, timestamp)

        if getattr(ctx, "Collected_News", None) is not None:
            save_json_with_prefix(backup_dir, "Collected_News.json",
                                ctx.Collected_News, payload.stock_code, timestamp)

        # 1.1) 研报/Other Data（阶段4）
        if getattr(ctx, "Raw_Other_Data", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Other_Data.json",
                                ctx.Raw_Other_Data, payload.stock_code, timestamp)

        if getattr(ctx, "Collected_Other_Data", None) is not None:
            save_json_with_prefix(backup_dir, "Collected_Other_Data.json",
                                ctx.Collected_Other_Data, payload.stock_code, timestamp)

        # 1.2) Flash News Raw（阶段5 best-effort）
        if getattr(ctx, "Raw_Flash_News", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Flash_News.json",
                                ctx.Raw_Flash_News, payload.stock_code, timestamp)

        # 2) Tushare Raw（Range + K线 Raw，全量可复盘）
        if getattr(ctx, "Raw_Tushare_Daily_Basic_Range", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Tushare_Daily_Basic_Range.json",
                                ctx.Raw_Tushare_Daily_Basic_Range, payload.stock_code, timestamp)

        if getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Tushare_Stk_Factor_Pro_Range.json",
                                ctx.Raw_Tushare_Stk_Factor_Pro_Range, payload.stock_code, timestamp)

        if getattr(ctx, "Raw_Kline_Intraday_30min", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Kline_Intraday_30min.json",
                                ctx.Raw_Kline_Intraday_30min, payload.stock_code, timestamp)

        if getattr(ctx, "Raw_Kline_5days_1hour", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Kline_5days_1hour.json",
                                ctx.Raw_Kline_5days_1hour, payload.stock_code, timestamp)

        if getattr(ctx, "Raw_Kline_120days_daily", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Kline_120days_daily.json",
                                ctx.Raw_Kline_120days_daily, payload.stock_code, timestamp)

        # 2) Tushare 对齐数据（给分析师Agent用，10日历史对齐数据）
        if getattr(ctx, "Analyst_Aligned_10D", None) is not None:
            save_json_with_prefix(backup_dir, "Analyst_Aligned_10D.json",
                                ctx.Analyst_Aligned_10D, payload.stock_code, timestamp)

        # 3) KLine Fitting Data（三类K线原始数据，用于复现硬证据计算）
        if getattr(ctx, "KLine_Fitting_Data", None) is not None:
            save_json_with_prefix(backup_dir, "KLine_Fitting_Data.json",
                                ctx.KLine_Fitting_Data, payload.stock_code, timestamp)

        # 4) KLineDataKeyPoints（硬证据摘要，PR-2 新增）
        if getattr(ctx, "KLineDataKeyPoints", None) is not None:
            save_json_with_prefix(backup_dir, "KLineDataKeyPoints.json",
                                ctx.KLineDataKeyPoints, payload.stock_code, timestamp)

        # 4.5) AggregatedData（聚合数据，PR-5 新增）
        if getattr(ctx, "AggregatedData", None) is not None:
            save_json_with_prefix(backup_dir, "AggregatedData.json",
                                ctx.AggregatedData, payload.stock_code, timestamp)

        # 5) （已移除）K线关键点分析 Agent：不再备份 Raw_KeyPoint_Analysis / InputContent_kline_keypoints_agent

        # 7) 原始K线图文件拷贝（带前缀）
        copy_with_prefix(payload.day_Line, backup_dir, payload.stock_code, timestamp)
        copy_with_prefix(payload.five_days_Line, backup_dir, payload.stock_code, timestamp)
        copy_with_prefix(payload.one_twenty_days_KLine, backup_dir, payload.stock_code, timestamp)

        # ===== 第三阶段结果备份 =====
        # 8) 分析师原始输出 (Raw_Market_Analysis) - JSON + Markdown
        if getattr(ctx, "Raw_Market_Analysis", None) is not None:
            save_json_with_prefix(backup_dir, "Raw_Market_Analysis.json",
                                ctx.Raw_Market_Analysis, payload.stock_code, timestamp)
            save_markdown_backup(backup_dir, "Raw_Market_Analysis",
                               ctx.Raw_Market_Analysis, payload.stock_code, timestamp)

        # 9) 合规后最终输出 (Market_Analysis) - JSON + Markdown
        if getattr(ctx, "Market_Analysis", None) is not None:
            data = ctx.Market_Analysis
            if not isinstance(data, (dict, list)):
                data = {"final_text": str(data)}
            
            save_json_with_prefix(backup_dir, "Market_Analysis.json", data,
                                payload.stock_code, timestamp)
            
            # 生成 Markdown 版本（使用统一的工具函数）
            save_markdown_backup(backup_dir, "Market_Analysis", data,
                               payload.stock_code, timestamp)

        print(f"✅ 备份完成: {backup_dir}")
        print("✅ Pipeline finished.")
        print("Output:", out_path)

        if ctx.errors:
            print(f"{prefix}⚠️  {payload.stock_name} 完成，但有 {len(ctx.errors)} 个错误:")
            for e in ctx.errors:
                print(f"     {e}")
        else:
            print(f"{prefix}✅ {payload.stock_name} 处理完成")
        
        return ctx
        
    except Exception as e:
        print(f"{prefix}❌ {payload.stock_name} 处理失败: {e}")
        import traceback
        traceback.print_exc()
        ctx = Context(input=payload)
        ctx.errors.append(f"Pipeline failed: {e}")
        return ctx


async def process_batch(payloads: List[InputPayload], max_concurrent: int = 3):
    """
    批量处理股票（带并发控制）
    
    并发逻辑说明:
    - 使用 asyncio.Semaphore 控制最大并发数
    - 例如 max_concurrent=3:
      * 前3个股票(1-3号)立即开始执行
      * 当第1个完成时，第4个立即开始
      * 当第2个完成时，第5个立即开始
      * ...以此类推
    
    Args:
        payloads: 股票配置列表
        max_concurrent: 最大并发数
    """
    total = len(payloads)
    print(f"\n{'='*60}")
    print(f"🚀 批量处理模式")
    print(f"{'='*60}")
    print(f"📊 总股票数: {total}")
    print(f"⚡ 并发数: {max_concurrent}")
    print(f"💡 执行逻辑: 同时最多{max_concurrent}个股票并行，完成一个立即启动下一个")
    print(f"{'='*60}\n")
    
    # 信号量：限制同时执行的任务数
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def limited_process(payload: InputPayload, idx: int):
        """带并发控制的处理函数"""
        async with semaphore:
            # 进入此处时，说明获得了执行权（同时最多max_concurrent个）
            print(f"\n🎯 启动第 {idx}/{total} 个股票: {payload.stock_name}")
            return await process_single_stock(payload, stock_idx=idx)
    
    # 并发执行所有任务（自动调度）
    results = await asyncio.gather(
        *[limited_process(p, i+1) for i, p in enumerate(payloads)],
        return_exceptions=True
    )
    
    # 统计结果
    success = sum(1 for r in results if isinstance(r, Context) and not r.errors)
    has_errors = sum(1 for r in results if isinstance(r, Context) and r.errors)
    failed = sum(1 for r in results if not isinstance(r, Context))
    
    print(f"\n{'='*60}")
    print(f"📈 批量处理完成")
    print(f"{'='*60}")
    print(f"✅ 完全成功: {success}/{total}")
    print(f"⚠️  部分错误: {has_errors}/{total}")
    print(f"❌ 完全失败: {failed}/{total}")
    print(f"{'='*60}\n")


async def main_async():
    args = parse_args()
    
    # 模式1: 创建模板
    if args.create_template:
        create_template_csv()
        return
    
    # 模式2: 批量处理
    if args.batch:
        try:
            batch_config = load_batch_from_csv(
                args.batch, 
                max_concurrent=args.max_concurrent,
                model_profile=args.model_profile  # 🆕 传递默认模型配置
            )
            await process_batch(batch_config.stocks, batch_config.max_concurrent)
        except Exception as e:
            print(f"❌ 批量处理失败: {e}")
            import traceback
            traceback.print_exc()
        return
    
    # 模式3: 单个股票（保持向后兼容）
    if not (args.stock_name and args.stock_code and args.end_date):
        print("❌ 错误: 请使用以下方式之一:")
        print("   1. 批量处理: --batch <csv文件路径>")
        print("   2. 单个股票: --stock_name <名称> --stock_code <代码> --end_date <日期>")
        print("   3. 创建模板: --create-template")
        return

    payload = InputPayload(
        stock_name=args.stock_name,
        stock_code=args.stock_code,
        end_date=args.end_date,
        model_profile=args.model_profile,  # 🆕 传递模型配置
        K_Lines=args.K_Lines,
        day_Line=args.day_Line,
        five_days_Line=args.five_days_Line,
        one_twenty_days_KLine=args.one_twenty_days_KLine,
        news_lookback_days=args.news_lookback_days,
        tushare_lookback_trading_days=args.tushare_lookback_trading_days,
        tushare_flash_news_lookback_days=args.tushare_flash_news_lookback_days,
    )
    
    # 如果没有手动指定图片，自动查找
    if not payload.day_Line:
        payload.auto_find_images()
    
    await process_single_stock(payload)


if __name__ == "__main__":
    asyncio.run(main_async())
