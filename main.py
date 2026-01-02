# main.py
from __future__ import annotations
import argparse
import asyncio
from core.schemas import InputPayload, Context
from core.orchestrator import run_pipeline
from core.io_utils import save_text, make_default_filename, make_backup_dir, save_json, copy_if_exists
from dotenv import load_dotenv
load_dotenv()



def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--stock_name", required=True)
    p.add_argument("--stock_code", required=True)
    p.add_argument("--end_date", required=True)  # YYYY-MM-DD
    

    # 图片路径（可选）
    p.add_argument("--day_Line", default=None)
    p.add_argument("--5days_Line", dest="five_days_Line", default=None)
    p.add_argument("--120days_KLine", dest="one_twenty_days_KLine", default=None)
    p.add_argument("--K_Lines", default=None)
    
    # 阶段二数据抓取时间长度
    p.add_argument("--news_lookback_days", type=int, default=30)
    p.add_argument("--tushare_lookback_trading_days", type=int, default=1)


    return p.parse_args()


async def main_async():
    args = parse_args()

    payload = InputPayload(
        stock_name=args.stock_name,
        stock_code=args.stock_code,
        end_date=args.end_date,
        K_Lines=args.K_Lines,
        day_Line=args.day_Line,
        five_days_Line=args.five_days_Line,
        one_twenty_days_KLine=args.one_twenty_days_KLine,
        news_lookback_days=args.news_lookback_days,
        tushare_lookback_trading_days=args.tushare_lookback_trading_days,

    )

    ctx = Context(input=payload)
    ctx = await run_pipeline(ctx)

    filename = make_default_filename(payload.stock_code, payload.end_date)
    content = ctx.Market_Analysis or "(empty)"
    
       # ===== 把 dict 转成 str 再写文件 =====
    # main.py 里，在 save_text 前加入：
    # 优先写对外发布版本（合规后）
    final_text = None
    if getattr(ctx, "Market_Analysis", None):
        # ctx.Market_Analysis 可能是 dict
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

    # 1) 新闻
    if ctx.Raw_News is not None:
        save_json(f"{backup_dir}/Raw_News.json", ctx.Raw_News)

    # 2) Tushare 数据
    if ctx.Raw_Tushare_Daily_Data is not None:
        save_json(f"{backup_dir}/Raw_Tushare_Daily_Data.json", ctx.Raw_Tushare_Daily_Data)

    # 3) K线关键点分析
    if ctx.Raw_KeyPoint_Analysis is not None:
        save_json(f"{backup_dir}/Raw_KeyPoint_Analysis.json", ctx.Raw_KeyPoint_Analysis)

    # 4) 原始K线图文件拷贝
    copy_if_exists(payload.day_Line, backup_dir)
    copy_if_exists(payload.five_days_Line, backup_dir)
    copy_if_exists(payload.one_twenty_days_KLine, backup_dir)

        # ===== 第三阶段结果备份 =====
    # 5) 分析师原始输出 (Raw_Market_Analysis)
    if getattr(ctx, "Raw_Market_Analysis", None) is not None:
        save_json(f"{backup_dir}/Raw_Market_Analysis.json", ctx.Raw_Market_Analysis)

    # 6) 合规后最终输出 (Market_Analysis)
    if getattr(ctx, "Market_Analysis", None) is not None:
        # 如果是 dict 直接存；如果是 str 则包装成 dict 存，保持 JSON 格式统一
        data = ctx.Market_Analysis
        if not isinstance(data, (dict, list)):
            data = {"final_text": str(data)}
        save_json(f"{backup_dir}/Market_Analysis.json", data)

         # === 新增：保存为带元数据的 Markdown ===
        if "final_text" in data and data["final_text"]:
            # 1. 提取元数据
            model_name = data.get("model", "unknown-model")
            gen_time = data.get("generated_at", "unknown-time")
             # 2. 构造 Markdown 内容（带元数据头）
            md_content = f"""---
            model: {model_name}
            generated_at: {gen_time}
            ---

            {data["final_text"]}
            """
            # 3. 保存文件
            save_text(backup_dir, "Market_Analysis.md", md_content)


    print("🗂 Backup saved to:", backup_dir)
    print("✅ Pipeline finished.")
    print("Output:", out_path)

    if ctx.errors:
        print("\n⚠️ Errors:")
        for e in ctx.errors:
            print("-", e)


if __name__ == "__main__":
    asyncio.run(main_async())
