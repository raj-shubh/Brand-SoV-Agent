import pandas as pd
from textblob import TextBlob

BRANDS = ["atomberg", "orient", "crompton", "usha", "havells"]

def process_comments(df, text_col="comment"):
    if df.empty:
        return df
    df = df.copy()
    df[text_col] = df[text_col].astype(str).str.lower()

    # Detect brand mentions (simple substring match)
    for brand in BRANDS:
        df[brand] = df[text_col].apply(lambda x: brand in x)

    # Aggregate brand mentions per row
    def brands_mentioned(row):
        return [b for b in BRANDS if row[b]]
    df["brands_mentioned"] = df.apply(brands_mentioned, axis=1)

    # Sentiment polarity via TextBlob
    def get_sentiment(text):
        return TextBlob(text).sentiment.polarity
    df["sentiment"] = df[text_col].apply(get_sentiment)

    # Mark positive mentions per brand (sentiment > 0.1 threshold)
    for brand in BRANDS:
        df[f"{brand}_positive"] = df.apply(lambda row: row[brand] and row["sentiment"] > 0.1, axis=1)

    return df

def calculate_sov(df):
    if df.empty or "brands_mentioned" not in df.columns:
        return pd.DataFrame(columns=["Brand", "Total Mentions", "Positive Mentions", "Share of Voice (%)"])

    rows = []
    for brand in BRANDS:
        total = df[brand].sum()
        positive = df[f"{brand}_positive"].sum() if f"{brand}_positive" in df.columns else 0
        rows.append({
            "Brand": brand,
            "Total Mentions": total,
            "Positive Mentions": positive,
            "Share of Voice (%)": 0
        })
    sov_df = pd.DataFrame(rows)
    total_mentions = sov_df["Total Mentions"].sum()
    if total_mentions > 0:
        sov_df["Share of Voice (%)"] = sov_df["Total Mentions"] / total_mentions * 100
    else:
        sov_df["Share of Voice (%)"] = 0

    return sov_df
