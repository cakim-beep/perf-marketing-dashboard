"""데모용 합성 데이터 생성 스크립트.

data/channel, data/appsflyer 의 2025-01-01 데이터를 기준으로
2025-01-02 ~ 2025-01-14 (13일치)를 랜덤 변동 + 완만한 상승 추세로 생성한다.
실제 데이터가 아니라 대시보드 그래프 모양을 미리 보기 위한 용도.
"""
import os
import random

import pandas as pd

random.seed(42)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHANNEL_DIR = os.path.join(BASE_DIR, "data", "channel")
APPSFLYER_DIR = os.path.join(BASE_DIR, "data", "appsflyer")
CHANNEL_DEMO_DIR = os.path.join(CHANNEL_DIR, "demo")
APPSFLYER_DEMO_DIR = os.path.join(APPSFLYER_DIR, "demo")

NUM_EXTRA_DAYS = 13
NUMERIC_COLS_CHANNEL = ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"]
NUMERIC_COLS_AF = ["클릭", "회원가입", "구매", "구매매출"]


def synthesize(base_df, numeric_cols, day_idx):
    df = base_df.copy()
    trend = 1 + 0.02 * day_idx  # 완만한 상승 추세
    noise = [random.uniform(0.85, 1.15) for _ in range(len(df))]
    for col in numeric_cols:
        df[col] = (df[col] * trend * pd.Series(noise, index=df.index)).round().astype(int)
    return df


def main():
    os.makedirs(CHANNEL_DEMO_DIR, exist_ok=True)
    os.makedirs(APPSFLYER_DEMO_DIR, exist_ok=True)

    ch_base = pd.read_csv(os.path.join(CHANNEL_DIR, "2025-01-01_channel.csv"))
    af_base = pd.read_csv(os.path.join(APPSFLYER_DIR, "2025-01-01_appsflyer.csv"))

    for day_idx in range(1, NUM_EXTRA_DAYS + 1):
        date_str = (pd.Timestamp("2025-01-01") + pd.Timedelta(days=day_idx)).strftime("%Y-%m-%d")

        ch = synthesize(ch_base, NUMERIC_COLS_CHANNEL, day_idx)
        ch["일"] = date_str
        ch.to_csv(os.path.join(CHANNEL_DEMO_DIR, f"{date_str}_channel.csv"), index=False, encoding="utf-8")

        af = synthesize(af_base, NUMERIC_COLS_AF, day_idx)
        af["일"] = date_str
        af.to_csv(os.path.join(APPSFLYER_DEMO_DIR, f"{date_str}_appsflyer.csv"), index=False, encoding="utf-8")

    print(f"{NUM_EXTRA_DAYS}일치 데모 데이터 생성 완료 -> data/*/demo/ (2025-01-02 ~ {date_str})")


if __name__ == "__main__":
    main()
