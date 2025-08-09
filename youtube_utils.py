# youtube_utils.py
import os
import time
import math
import pandas as pd
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

def _get_api_key():
    return os.getenv("YOUTUBE_API_KEY")  # set this in env or streamlit secrets

def get_youtube_service(api_key: str = None):
    key = api_key or _get_api_key()
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY not set in environment")
    return build("youtube", "v3", developerKey=key, cache_discovery=False)

def search_youtube_videos(query, max_results=20, api_key: str = None):
    """
    Return DataFrame with columns: video_id, title, description
    Will paginate if max_results > 50.
    """
    try:
        youtube = get_youtube_service(api_key)
    except Exception as e:
        raise e

    results = []
    remaining = max_results
    next_page_token = None
    while remaining > 0:
        to_fetch = 50 if remaining > 50 else remaining
        try:
            req = youtube.search().list(
                q=query,
                part="snippet",
                type="video",
                maxResults=to_fetch,
                pageToken=next_page_token
            )
            resp = req.execute()
        except HttpError as e:
            raise RuntimeError(f"YouTube API error: {e}")

        for item in resp.get("items", []):
            vid = item["id"].get("videoId")
            if not vid:
                continue
            results.append({
                "video_id": vid,
                "title": item["snippet"].get("title", ""),
                "description": item["snippet"].get("description", "")
            })
            remaining -= 1
            if remaining <= 0:
                break

        next_page_token = resp.get("nextPageToken")
        if not next_page_token:
            break
        time.sleep(0.1)

    return pd.DataFrame(results)

def get_video_stats(video_ids, api_key: str = None):
    """
    video_ids: list-like of video ids
    returns DataFrame with video_id, viewCount, likeCount, commentCount (ints)
    """
    if not video_ids:
        return pd.DataFrame(columns=["video_id","viewCount","likeCount","commentCount"])
    youtube = get_youtube_service(api_key)
    rows = []
    # chunk to 50
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i+50]
        try:
            resp = youtube.videos().list(part="statistics", id=",".join(chunk)).execute()
        except HttpError as e:
            raise RuntimeError(f"YouTube API error: {e}")
        items = resp.get("items", [])
        for it in items:
            vid = it.get("id")
            stats = it.get("statistics", {})
            rows.append({
                "video_id": vid,
                "viewCount": int(stats.get("viewCount", 0)),
                "likeCount": int(stats.get("likeCount", 0)),
                "commentCount": int(stats.get("commentCount", 0))
            })
    return pd.DataFrame(rows)

def get_video_comments(video_id, max_comments=100, api_key: str = None):
    """
    Returns list of dicts: video_id, comment, author, likeCount, publishedAt
    """
    youtube = get_youtube_service(api_key)
    results = []
    next_token = None
    collected = 0
    while collected < max_comments:
        try:
            req = youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=100,
                pageToken=next_token,
                textFormat="plainText"
            )
            resp = req.execute()
        except HttpError:
            break
        items = resp.get("items", [])
        for item in items:
            snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
            text = snippet.get("textDisplay", "")
            results.append({
                "video_id": video_id,
                "comment": text,
                "author": snippet.get("authorDisplayName"),
                "likeCount": int(snippet.get("likeCount", 0)),
                "publishedAt": snippet.get("publishedAt")
            })
            collected += 1
            if collected >= max_comments:
                break
        next_token = resp.get("nextPageToken")
        if not next_token:
            break
        time.sleep(0.1)
    return results
