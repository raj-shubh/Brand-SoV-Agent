# app.py
import os
import time
import streamlit as st
import pandas as pd
import plotly.express as px

from youtube_utils import search_youtube_videos, get_video_comments, get_video_stats
from google_utils import search_google
from analysis import process_comments, calculate_sov
from twitter_utils import scrape_tweets_v2


from dotenv import load_dotenv
load_dotenv() 

st.set_page_config(page_title="AI Agent", layout="wide")
st.title("Atomberg AI Agent")

# SIDEBAR CONTROLS
st.sidebar.header("Configuration")
platform = st.sidebar.selectbox("Platform", ["YouTube", "Google", "Twitter"])
keywords_input = st.sidebar.text_input("Keywords", "smart fan")
num_results = st.sidebar.slider("Number of results per keyword", 5, 100, 20)
multi_keyword = st.sidebar.checkbox("Run multi-keyword sweep", value=False)
max_comments_per_video = st.sidebar.slider("Max comments per video (YouTube)", 10, 100, 30)

# API keys via env or streamlit secrets
YOUTUBE_KEY = os.getenv("YOUTUBE_API_KEY") or st.secrets.get("YOUTUBE_API_KEY") if "YOUTUBE_API_KEY" in st.secrets else None
SERPAPI_KEY = os.getenv("SERPAPI_API_KEY") or st.secrets.get("SERPAPI_API_KEY") if "SERPAPI_API_KEY" in st.secrets else None

# Helper cached wrappers to avoid rerun overhead
@st.cache_data(ttl=600)
def fetch_youtube_for_keyword(q, n, max_comments):
    videos = search_youtube_videos(q, max_results=n, api_key=YOUTUBE_KEY)
    # stats
    if not videos.empty:
        stats = get_video_stats(videos["video_id"].tolist(), api_key=YOUTUBE_KEY)
    else:
        stats = pd.DataFrame(columns=["video_id","viewCount","likeCount","commentCount"])
    comments_rows = []
    for vid in videos["video_id"].tolist():
        comments = get_video_comments(vid, max_comments=max_comments, api_key=YOUTUBE_KEY)
        comments_rows.extend(comments)
        time.sleep(0.1)
    comments_df = pd.DataFrame(comments_rows)
    return videos, stats, comments_df

@st.cache_data(ttl=600)
def fetch_google_for_keyword(q, n):
    df = search_google(q, max_results=n, api_key=SERPAPI_KEY)
    return df



@st.cache_data(ttl=600)
def fetch_twitter_for_keyword(q, n):
    df = scrape_tweets_v2(q, max_tweets=n)
    return df

def analyze_single_keyword(q):
    st.write(f"### Results for: `{q}`")
    if platform == "YouTube":
        videos, stats_df, comments_df = fetch_youtube_for_keyword(q, num_results, max_comments_per_video)
        st.write("Top videos fetched:", len(videos))
        st.dataframe(videos[["video_id","title"]].head(), use_container_width=True)
        if comments_df.empty:
            st.info("No comments fetched for these videos.")
        processed = process_comments(comments_df, text_col="comment")
        sov_df = calculate_sov(processed)
        return processed, sov_df, stats_df

    elif platform == "Google":
        google_df = fetch_google_for_keyword(q, num_results)
        if google_df.empty:
            st.info("No google results returned.")
            return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        st.dataframe(google_df[["title","snippet","link"]].head(), use_container_width=True)
        processed = process_comments(google_df.rename(columns={"snippet":"comment"}), text_col="comment")
        sov_df = calculate_sov(processed)
        return processed, sov_df, google_df

    elif platform == "Twitter":
        tweets_df = fetch_twitter_for_keyword(q, num_results)
        if tweets_df.empty:
            st.info("No tweets returned.")
            return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        st.dataframe(tweets_df.head(), use_container_width=True)
        processed = process_comments(tweets_df, text_col="comment")
        sov_df = calculate_sov(processed)
        return processed, sov_df, tweets_df

# RUN
if st.button("🚀 Run Analysis"):
    raw_keywords = [k.strip() for k in keywords_input.split(",") if k.strip()]
    if not raw_keywords:
        st.error("Please provide at least one keyword.")
        st.stop()

    all_processed = []
    per_keyword_sov = []

    # run for each keyword (single or multi)
    kws = raw_keywords if multi_keyword else [raw_keywords[0]]
    with st.spinner("Running analysis — this may take a few moments..."):
        for kw in kws:
            processed, sov_df, stats_like = analyze_single_keyword(kw)
            processed["keyword"] = kw
            all_processed.append(processed)
            sov_df["keyword"] = kw
            per_keyword_sov.append(sov_df)
            time.sleep(0.2)

    # Concatenate results
    combined_processed = pd.concat(all_processed, ignore_index=True) if all_processed else pd.DataFrame()
    combined_sov = pd.concat(per_keyword_sov, ignore_index=True) if per_keyword_sov else pd.DataFrame()

    # === Show consolidated SoV first ===
    st.header("Consolidated Share of Voice (SoV)")
    if combined_sov.empty:
        st.info("No SoV data to display.")
    else:
        # aggregate across keywords to show overall presence
        agg = combined_sov.groupby("Brand").agg({
            "Total Mentions":"sum",
            "Positive Mentions":"sum"
        }).reset_index()
        total = agg["Total Mentions"].sum()
        agg["Share of Voice (%)"] = agg["Total Mentions"] / (total if total>0 else 1) * 100
        total_pos = agg["Positive Mentions"].sum()
        agg["Share of Positive Voice (%)"] = agg["Positive Mentions"] / (total_pos if total_pos>0 else 1) * 100
        agg = agg.sort_values(by="Share of Voice (%)", ascending=False).reset_index(drop=True)
        st.dataframe(agg.style.format({
            "Share of Voice (%)":"{:.2f}",
            "Share of Positive Voice (%)":"{:.2f}"
        }), use_container_width=True)

        # CSV downloads

        csv_sov = agg.to_csv(index=False).encode("utf-8")
        st.download_button("📥 Download SoV summary (CSV)", csv_sov, file_name="sov_summary.csv", mime="text/csv")

        # === Charts: SoV and Positive SoV ===
        st.subheader("Share of Voice (Overall)")
        fig = px.bar(agg, x="Brand", y="Share of Voice (%)", text="Share of Voice (%)")
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Share of Positive Voice (Overall)")
        figp = px.bar(agg, x="Brand", y="Share of Positive Voice (%)", text="Share of Positive Voice (%)", color="Brand")
        st.plotly_chart(figp, use_container_width=True)

    # === Multi-keyword heatmap / insights ===
    if multi_keyword and not combined_sov.empty:
        st.header("Multi-keyword Insights")
        # pivot: Brand x keyword -> Share of Voice (%)
        pivot = combined_sov.pivot_table(index="Brand", columns="keyword", values="Share of Voice (%)", fill_value=0)
        st.subheader("Heatmap — Brand Share of Voice across Keywords")
        # plot heatmap
        fig_heat = px.imshow(pivot, text_auto=True, aspect="auto", title="Brand SoV by Keyword (%)")
        st.plotly_chart(fig_heat, use_container_width=True)

        # Pie chart for positive mentions distribution across brands (combined)
        pos_agg = combined_sov.groupby("Brand")["Positive Mentions"].sum().reset_index()
        if pos_agg["Positive Mentions"].sum() > 0:
            st.subheader("Positive Mentions Distribution (combined)")
            fig_pie = px.pie(pos_agg, names="Brand", values="Positive Mentions", title="Positive Mentions Share")
            st.plotly_chart(fig_pie, use_container_width=True)

        # Auto-generated recommendations
        st.subheader("💡 Recommendations (auto-generated)")
        # find where Atomberg underperforms per keyword (threshold)
        recommendations = []
        for kw in pivot.columns:
            atom = pivot.loc["atomberg", kw] if "atomberg" in pivot.index else 0.0
            top_brand = pivot[kw].idxmax()
            top_share = pivot[kw].max()
            if atom < 15.0:
                recommendations.append(f"- For keyword **{kw}** Atomberg has low SoV ({atom:.1f}%). Consider targeted content/SEO for '{kw}' and compare {top_brand}'s approach (top at {top_share:.1f}%).")
            elif atom >= 40.0:
                recommendations.append(f"- For keyword **{kw}** Atomberg is strong ({atom:.1f}% SoV). Keep investing in content for this keyword.")
            else:
                recommendations.append(f"- For keyword **{kw}** Atomberg has moderate presence ({atom:.1f}% SoV). Consider boosting video content or paid promotions to push higher.")

        # general recs based on positive voice ratio
        pos_ratio = (agg.loc[agg["Brand"]=="atomberg","Share of Positive Voice (%)"].iloc[0] if ("atomberg" in agg["Brand"].values) else 0.0)
        if pos_ratio < 25:
            recommendations.append(f"- Atomberg's share of *positive* voice is {pos_ratio:.1f}%. Focus on content highlighting product benefits, energy savings, and customer testimonials to improve sentiment.")
        else:
            recommendations.append(f"- Atomberg has healthy positive voice ({pos_ratio:.1f}%). Continue current strategy and amplify top-performing content.")

        for r in recommendations:
            st.markdown(r)
    st.success("✅ Analysis complete.")
