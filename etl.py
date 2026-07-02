"""채널 데이터 + 앱스플라이어 데이터 전처리/조인 모듈.

data/channel/*.csv, data/appsflyer/*.csv 폴더의 모든 파일을 읽어
날짜/캠페인/그룹/소재 기준으로 조인한다.
새 날짜의 CSV 파일이 폴더에 추가되면 다음 실행 시 자동으로 반영된다.
"""
import glob
import os

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHANNEL_DIR = os.path.join(BASE_DIR, "data", "channel")
APPSFLYER_DIR = os.path.join(BASE_DIR, "data", "appsflyer")

# 채널 데이터의 채널명 <-> 앱스플라이어 미디어소스명 매핑
MEDIA_SOURCE_MAP = {
    "googleadwords_int": "구글",
    "Facebook Ads": "메타",
    "naver_search": "네이버",
}

CHANNEL_COLUMNS = {
    "일": "date",
    "채널": "channel",
    "채널분류": "channel_type",
    "캠페인": "campaign",
    "캠페인목적": "campaign_goal",
    "그룹": "group",
    "소재": "creative",
    "노출": "impressions",
    "클릭": "clicks",
    "비용": "cost",
    "회원가입": "signup",
    "구매": "purchase",
    "구매매출": "revenue",
}

APPSFLYER_COLUMNS = {
    "일": "date",
    "미디어소스": "media_source",
    "캠페인": "campaign",
    "그룹": "group",
    "소재": "creative",
    "클릭": "af_clicks",
    "회원가입": "af_signup",
    "구매": "af_purchase",
    "구매매출": "af_revenue",
}

JOIN_KEYS = ["date", "campaign", "group", "creative"]


def _load_csvs(folder, rename_map, include_demo=False):
    pattern = os.path.join(folder, "**", "*.csv") if include_demo else os.path.join(folder, "*.csv")
    files = sorted(glob.glob(pattern, recursive=include_demo))
    if not include_demo:
        files = [f for f in files if os.path.dirname(f) == folder.rstrip("/\\")]
    if not files:
        return pd.DataFrame(columns=list(rename_map.values()))
    frames = [pd.read_csv(f, encoding="utf-8") for f in files]
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns=rename_map)
    df["date"] = pd.to_datetime(df["date"])
    return df


def load_channel(include_demo=False):
    return _load_csvs(CHANNEL_DIR, CHANNEL_COLUMNS, include_demo)


def load_appsflyer(include_demo=False):
    df = _load_csvs(APPSFLYER_DIR, APPSFLYER_COLUMNS, include_demo)
    if not df.empty:
        df["channel"] = df["media_source"].map(MEDIA_SOURCE_MAP).fillna(df["media_source"])
    return df


def load_merged(include_demo=False):
    channel = load_channel(include_demo)
    appsflyer = load_appsflyer(include_demo)

    merged = pd.merge(
        channel,
        appsflyer.drop(columns=["channel"], errors="ignore"),
        on=JOIN_KEYS,
        how="outer",
        indicator=True,
    )

    merged["match_status"] = merged["_merge"].map(
        {"both": "매칭", "left_only": "채널데이터만", "right_only": "앱스플라이어만"}
    )
    merged = merged.drop(columns=["_merge"])

    # 파생 지표 (0 나눗셈 방지)
    merged["ctr"] = (merged["clicks"] / merged["impressions"]).where(merged["impressions"] > 0)
    merged["cpc"] = (merged["cost"] / merged["clicks"]).where(merged["clicks"] > 0)
    merged["cpa_signup"] = (merged["cost"] / merged["signup"]).where(merged["signup"] > 0)
    merged["cpa_purchase"] = (merged["cost"] / merged["purchase"]).where(merged["purchase"] > 0)
    merged["roas"] = (merged["revenue"] / merged["cost"]).where(merged["cost"] > 0)
    merged["click_discrepancy"] = merged["af_clicks"] - merged["clicks"]
    merged["purchase_discrepancy"] = merged["af_purchase"] - merged["purchase"]

    return merged.sort_values("date").reset_index(drop=True)


if __name__ == "__main__":
    result = load_merged()
    out_path = os.path.join(BASE_DIR, "data", "merged.csv")
    result.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"{len(result)}행 저장 -> {out_path}")
    print(f"매칭 상태: {result['match_status'].value_counts().to_dict()}")
