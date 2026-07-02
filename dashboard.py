"""마케팅 채널/앱스플라이어 데이터 EDA 대시보드.

실행: streamlit run dashboard.py
data/channel, data/appsflyer 폴더에 새 날짜의 CSV를 추가하고 새로고침하면
자동으로 반영된다. (data/*/demo 하위 폴더는 기본적으로 제외되는 합성 미리보기 데이터)
"""
import glob
import os

import pandas as pd
import plotly.express as px
import streamlit as st

from etl import CHANNEL_DIR, load_merged

st.set_page_config(page_title="마케팅 성과 대시보드", layout="wide")

st.title("📊 채널 × 앱스플라이어 성과 대시보드")

# ---------------- 사이드바 필터 ----------------
st.sidebar.header("필터")
_has_real_channel = bool(glob.glob(os.path.join(CHANNEL_DIR, "*.csv")))
include_demo = st.sidebar.toggle(
    "데모(합성) 데이터 포함", value=not _has_real_channel,
    help="data/channel/demo, data/appsflyer/demo 폴더의 미리보기용 합성 데이터를 함께 표시합니다.",
)

df = load_merged(include_demo=include_demo)

if include_demo:
    st.caption("⚠️ 데모 데이터 포함 상태입니다. 실제 데이터만 보려면 사이드바에서 토글을 끄세요.")

if df.empty:
    st.warning("data/channel, data/appsflyer 폴더에 CSV 파일이 없습니다.")
    st.stop()

min_date, max_date = df["date"].min(), df["date"].max()
date_range = st.sidebar.date_input(
    "기간", value=(min_date, max_date), min_value=min_date, max_value=max_date
)
channels = st.sidebar.multiselect(
    "채널", sorted(df["channel"].dropna().unique()), default=sorted(df["channel"].dropna().unique())
)
campaigns = st.sidebar.multiselect(
    "캠페인", sorted(df["campaign"].dropna().unique()), default=sorted(df["campaign"].dropna().unique())
)

if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    df = df[(df["date"] >= start) & (df["date"] <= end)]
df = df[df["channel"].isin(channels) & df["campaign"].isin(campaigns)]

st.sidebar.caption(f"데이터 기준: {min_date.date()} ~ {max_date.date()} / 총 {len(df)}행")

# ---------------- 매칭 정합성 경고 ----------------
mismatch = df[df["match_status"] != "매칭"]
if not mismatch.empty:
    st.warning(
        f"⚠️ 채널 데이터와 앱스플라이어 데이터가 매칭되지 않는 행이 {len(mismatch)}건 있습니다 "
        "(날짜/캠페인/그룹/소재 키 불일치). 아래 '데이터 정합성' 탭에서 확인하세요."
    )

# ---------------- KPI 카드 ----------------
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("노출", f"{df['impressions'].sum():,.0f}")
c2.metric("클릭", f"{df['clicks'].sum():,.0f}")
c3.metric("비용", f"{df['cost'].sum():,.0f}")
total_cost, total_rev = df["cost"].sum(), df["revenue"].sum()
c4.metric("구매매출", f"{total_rev:,.0f}")
c5.metric("ROAS", f"{(total_rev/total_cost*100):.0f}%" if total_cost else "-")

st.divider()

tab0, tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    ["오늘의 요약", "추이", "매체별", "캠페인 우선순위", "타겟그룹별", "소재별", "정합성 알림"]
)

with tab0:
    dates_sorted = sorted(df["date"].unique())
    if len(dates_sorted) < 2:
        st.info("📅 전일 대비 비교는 날짜가 2개 이상 쌓여야 표시됩니다. 사이드바에서 데모 데이터를 켜면 미리 볼 수 있습니다.")
        latest = dates_sorted[-1]
        today_df = df[df["date"] == latest]
        st.caption(f"기준일: {pd.Timestamp(latest).date()}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("비용", f"{today_df['cost'].sum():,.0f}")
        c2.metric("클릭", f"{today_df['clicks'].sum():,.0f}")
        c3.metric("구매매출", f"{today_df['revenue'].sum():,.0f}")
        roas_today = today_df["revenue"].sum() / today_df["cost"].sum() * 100 if today_df["cost"].sum() else 0
        c4.metric("ROAS", f"{roas_today:.0f}%")
    else:
        latest, prev = dates_sorted[-1], dates_sorted[-2]
        today_df = df[df["date"] == latest]
        prev_df = df[df["date"] == prev]

        def _delta(col, is_pct=False):
            t = today_df[col].sum()
            p = prev_df[col].sum()
            if p == 0:
                return t, None
            return t, (t - p) / p * 100

        st.caption(f"기준일: {pd.Timestamp(latest).date()} (전일: {pd.Timestamp(prev).date()})")
        c1, c2, c3, c4 = st.columns(4)
        for col_widget, label, key in [(c1, "비용", "cost"), (c2, "클릭", "clicks"), (c3, "구매매출", "revenue")]:
            val, pct = _delta(key)
            col_widget.metric(label, f"{val:,.0f}", f"{pct:+.1f}%" if pct is not None else None,
                               delta_color="inverse" if key == "cost" else "normal")
        t_cost, p_cost = today_df["cost"].sum(), prev_df["cost"].sum()
        t_rev, p_rev = today_df["revenue"].sum(), prev_df["revenue"].sum()
        roas_t = t_rev / t_cost * 100 if t_cost else 0
        roas_p = p_rev / p_cost * 100 if p_cost else 0
        c4.metric("ROAS", f"{roas_t:.0f}%", f"{(roas_t - roas_p):+.1f}%p" if p_cost else None)

        st.divider()
        st.subheader("⚠️ 이상 신호 (전일 대비 급변 캠페인)")
        camp_today = today_df.groupby("campaign", as_index=False)[["cost", "revenue"]].sum()
        camp_prev = prev_df.groupby("campaign", as_index=False)[["cost", "revenue"]].sum()
        camp_cmp = camp_today.merge(camp_prev, on="campaign", how="outer", suffixes=("_today", "_prev")).fillna(0)
        camp_cmp["cost_change_pct"] = ((camp_cmp["cost_today"] - camp_cmp["cost_prev"]) / camp_cmp["cost_prev"].replace(0, pd.NA) * 100)
        camp_cmp["roas_today"] = (camp_cmp["revenue_today"] / camp_cmp["cost_today"].replace(0, pd.NA) * 100)
        camp_cmp["roas_prev"] = (camp_cmp["revenue_prev"] / camp_cmp["cost_prev"].replace(0, pd.NA) * 100)
        camp_cmp["roas_change_pt"] = camp_cmp["roas_today"] - camp_cmp["roas_prev"]

        alerts = camp_cmp[(camp_cmp["cost_change_pct"].abs() >= 20) | (camp_cmp["roas_change_pt"].abs() >= 15)]
        if alerts.empty:
            st.success("전일 대비 비용 ±20% 또는 ROAS ±15%p 이상 급변한 캠페인이 없습니다.")
        else:
            st.dataframe(
                alerts[["campaign", "cost_today", "cost_change_pct", "roas_today", "roas_change_pt"]]
                .sort_values("cost_change_pct", key=abs, ascending=False)
                .style.format({"cost_today": "{:,.0f}", "cost_change_pct": "{:+.1f}%", "roas_today": "{:.1f}%", "roas_change_pt": "{:+.1f}%p"}),
                use_container_width=True,
            )

with tab1:
    daily = df.groupby("date", as_index=False)[["impressions", "clicks", "cost", "revenue"]].sum()
    daily["ctr"] = daily["clicks"] / daily["impressions"]
    daily["roas"] = daily["revenue"] / daily["cost"]

    if len(daily) < 2:
        st.info("📅 현재 1일치 데이터만 있어 추이선 대신 막대그래프로 표시합니다. 날짜가 늘어나면 자동으로 선그래프로 바뀝니다.")

    col1, col2 = st.columns(2)
    with col1:
        if len(daily) < 2:
            fig1 = px.bar(daily, x="date", y=["cost", "revenue"], barmode="group", title="일별 비용 vs 매출", text_auto=".2s")
        else:
            fig1 = px.line(daily, x="date", y=["cost", "revenue"], title="일별 비용 vs 매출", markers=True)
        fig1.update_layout(yaxis_title="금액", legend_title="", hovermode="x unified")
        st.plotly_chart(fig1, use_container_width=True)
    with col2:
        if len(daily) < 2:
            fig2 = px.bar(daily, x="date", y="roas", title="일별 ROAS", text_auto=".2f")
        else:
            fig2 = px.line(daily, x="date", y="roas", title="일별 ROAS", markers=True)
        fig2.update_layout(yaxis_title="ROAS", hovermode="x unified")
        st.plotly_chart(fig2, use_container_width=True)

with tab2:
    by_channel = df.groupby("channel", as_index=False).agg(
        impressions=("impressions", "sum"), clicks=("clicks", "sum"),
        cost=("cost", "sum"), revenue=("revenue", "sum"),
    )
    by_channel["ctr"] = (by_channel["clicks"] / by_channel["impressions"]).round(4)
    by_channel["roas"] = (by_channel["revenue"] / by_channel["cost"]).round(2)

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(px.pie(by_channel, names="channel", values="cost", title="매체별 비용 비중"), use_container_width=True)
    with col2:
        st.plotly_chart(px.bar(by_channel, x="channel", y="roas", title="매체별 ROAS", text_auto=".2f"), use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.plotly_chart(px.bar(by_channel, x="channel", y="ctr", title="매체별 CTR", text_auto=".2%"), use_container_width=True)
    with col4:
        daily_channel = df.groupby(["date", "channel"], as_index=False)["cost"].sum()
        st.plotly_chart(px.line(daily_channel, x="date", y="cost", color="channel", title="매체별 일별 비용 추이"), use_container_width=True)

    st.dataframe(by_channel.sort_values("cost", ascending=False), use_container_width=True)

with tab3:
    st.caption("ROAS 기준 정렬 — 상위(예산 확대 후보) / 하위(예산 축소·점검 후보)를 함께 봅니다.")
    by_campaign = df.groupby("campaign", as_index=False).agg(
        cost=("cost", "sum"), revenue=("revenue", "sum"), clicks=("clicks", "sum"), purchase=("purchase", "sum"),
    )
    by_campaign["roas"] = (by_campaign["revenue"] / by_campaign["cost"]).round(2)
    by_campaign["cpa"] = (by_campaign["cost"] / by_campaign["purchase"]).round(0)
    by_campaign = by_campaign.sort_values("roas", ascending=False)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**🔼 예산 확대 후보 (ROAS 상위)**")
        st.dataframe(by_campaign.head(5)[["campaign", "cost", "revenue", "roas", "cpa"]], use_container_width=True)
    with col2:
        st.markdown("**🔽 점검 필요 (ROAS 하위)**")
        st.dataframe(by_campaign.tail(5)[["campaign", "cost", "revenue", "roas", "cpa"]], use_container_width=True)

    st.plotly_chart(px.bar(by_campaign, x="campaign", y="roas", title="캠페인별 ROAS", text_auto=".2f"), use_container_width=True)
    st.dataframe(by_campaign, use_container_width=True)

with tab4:
    st.caption("타겟 유형(신규 확보 vs 재구매/리텐션)별 성과를 비교합니다.")
    by_group = df.groupby("group", as_index=False).agg(
        cost=("cost", "sum"), revenue=("revenue", "sum"), clicks=("clicks", "sum"),
        signup=("signup", "sum"), purchase=("purchase", "sum"),
    )
    by_group["roas"] = (by_group["revenue"] / by_group["cost"]).round(2)
    by_group["cpa_signup"] = (by_group["cost"] / by_group["signup"]).round(0)

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(px.bar(by_group, x="group", y=["cost", "revenue"], barmode="group", title="그룹별 비용/매출"), use_container_width=True)
    with col2:
        st.plotly_chart(px.bar(by_group, x="group", y="roas", title="그룹별 ROAS", text_auto=".2f"), use_container_width=True)
    st.dataframe(by_group.sort_values("roas", ascending=False), use_container_width=True)

with tab5:
    by_creative = df.groupby(["creative"], as_index=False).agg(
        impressions=("impressions", "sum"), clicks=("clicks", "sum"),
        cost=("cost", "sum"), revenue=("revenue", "sum"), purchase=("purchase", "sum"),
    )
    by_creative["roas"] = (by_creative["revenue"] / by_creative["cost"]).round(2)
    by_creative["ctr"] = (by_creative["clicks"] / by_creative["impressions"]).round(4)
    st.dataframe(by_creative.sort_values("roas", ascending=False), use_container_width=True)
    st.plotly_chart(px.bar(by_creative.sort_values("roas", ascending=False), x="creative", y="roas", title="소재별 ROAS"), use_container_width=True)

with tab6:
    st.subheader("⚠️ 매칭 실패 알림")
    mismatch_rows = df[df["match_status"] != "매칭"]
    mismatch_rate = len(mismatch_rows) / len(df) * 100 if len(df) else 0
    if mismatch_rows.empty:
        st.success("모든 행이 채널 데이터 ↔ 앱스플라이어 데이터와 정상 매칭되었습니다.")
    else:
        if mismatch_rate >= 5:
            st.error(f"매칭 실패율 {mismatch_rate:.1f}% — CLAUDE.md 기준(5%) 초과. 소재 네이밍/매체 매핑 확인 필요.")
        else:
            st.warning(f"매칭 실패율 {mismatch_rate:.1f}% (허용 기준 5% 이내)")
        st.dataframe(
            mismatch_rows[["date", "channel", "campaign", "group", "creative", "match_status"]],
            use_container_width=True,
        )

    st.divider()
    st.subheader("채널 vs 앱스플라이어 수치 괴리")
    st.dataframe(df[["date", "channel", "campaign", "group", "creative", "match_status", "click_discrepancy", "purchase_discrepancy"]], use_container_width=True)

st.divider()
with st.expander("원본(조인) 데이터 전체 보기"):
    st.dataframe(df, use_container_width=True)
