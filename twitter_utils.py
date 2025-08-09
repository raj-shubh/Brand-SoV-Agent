import os
import pandas as pd
import tweepy

def get_twitter_client(bearer_token=None):
    token = bearer_token or os.getenv("TWITTER_BEARER_TOKEN")
    if not token:
        raise RuntimeError("TWITTER_BEARER_TOKEN not set in environment")
    client = tweepy.Client(bearer_token=token, wait_on_rate_limit=True)
    return client

def scrape_tweets_v2(keyword, max_tweets=50, bearer_token=None):
    client = get_twitter_client(bearer_token)
    tweets = []
    query = f"{keyword} lang:en -is:retweet -is:reply"
    paginator = tweepy.Paginator(
        client.search_recent_tweets,
        query=query,
        tweet_fields=["created_at", "public_metrics", "text", "author_id", "lang"],
        user_fields=["username"],
        expansions=["author_id"],
        max_results=100,
    )
    users = {}
    count = 0
    for response in paginator:
        if not hasattr(response, 'data') or response.data is None:
            continue
        if response.includes and "users" in response.includes:
            for user in response.includes["users"]:
                users[user.id] = user.username
        for tweet in response.data:
            if tweet.lang != "en":
                continue
            tweets.append({
                "post_id": tweet.id,
                "date": tweet.created_at,
                "username": users.get(tweet.author_id, None),
                "comment": tweet.text,
                "likes": tweet.public_metrics.get("like_count", 0),
                "retweets": tweet.public_metrics.get("retweet_count", 0),
                "replies": tweet.public_metrics.get("reply_count", 0)
            })
            count += 1
            if count >= max_tweets:
                break
        if count >= max_tweets:
            break
    return pd.DataFrame(tweets)
