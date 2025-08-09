# google_utils.py
import os
import pandas as pd
from serpapi import GoogleSearch

def search_google(keyword, max_results=10, api_key=None):
    key = api_key or os.getenv("SERPAPI_API_KEY")
    if not key:
        raise RuntimeError("SERPAPI_API_KEY not set in environment")

    params = {
        "engine": "google",
        "q": keyword,
        "num": max_results,
        "api_key": key
    }

    search = GoogleSearch(params)
    results = search.get_dict()
    rows = []
    for item in results.get("organic_results", [])[:max_results]:
        rows.append({
            "post_id": item.get("link") or item.get("cached_page_link") or item.get("title"),
            "title": item.get("title", ""),
            "snippet": item.get("snippet", ""),
            "link": item.get("link", "")
        })
    return pd.DataFrame(rows)
