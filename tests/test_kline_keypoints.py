# test_kline_keypoints.py
import asyncio
from dotenv import load_dotenv

load_dotenv()

from core.schemas import InputPayload, Context
from agents.kline_keypoints_agent import run_kline_keypoints_agent


async def main():
    # ====== 手动构造输入（只放 Kline Agent 需要的） ======
    payload = InputPayload(
        stock_name="贵州茅台",
        stock_code="600519.SH",
        end_date="2025-12-29",
        day_Line="inputs/day.png",
        five_days_Line="inputs/5days.png",
        one_twenty_days_KLine="inputs/120days.png",
    )

    ctx = Context(input=payload)

    # ====== 只跑 Kline Keypoints Agent ======
    ctx = await run_kline_keypoints_agent(ctx)

    print("\n====== Raw_KeyPoint_Analysis ======")
    print(ctx.Raw_KeyPoint_Analysis)

    print("\n====== Errors ======")
    print(ctx.errors)


if __name__ == "__main__":
    asyncio.run(main())
