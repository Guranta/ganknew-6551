import csv
import io
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Request, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Tweet, MonitoredAccount, AppSetting
from app.api.auth import require_auth
from app.services.twitter_client import Twitter6551Client

router = APIRouter()
logger = logging.getLogger(__name__)


async def _get_twitter_token(db: AsyncSession) -> str | None:
    result = await db.execute(
        select(AppSetting.value).where(AppSetting.key == "twitter_token")
    )
    return result.scalar_one_or_none()


@router.get("/api/tweets/history")
async def get_history(
    request: Request,
    username: str = Query(...),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    result = await db.execute(
        select(Tweet)
        .where(Tweet.username == username)
        .order_by(Tweet.received_at.desc())
        .limit(limit)
    )
    tweets = result.scalars().all()
    return [_tweet_to_dict(t) for t in tweets]


@router.get("/api/tweets/feed")
async def get_cached_feed(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    result = await db.execute(
        select(Tweet).order_by(Tweet.received_at.desc()).limit(limit)
    )
    tweets = result.scalars().all()
    return [_tweet_to_dict(t) for t in tweets]


@router.get("/api/tweets/remote/{username}")
async def get_remote_tweets(
    username: str,
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    token = await _get_twitter_token(db)
    if not token:
        raise HTTPException(status_code=400, detail="请先配置 6551 API Token")

    client = Twitter6551Client(token)
    try:
        tweets = await client.get_user_tweets(username, max_results=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"6551 API 错误: {e}")
    finally:
        await client.close()

    return tweets


@router.post("/api/tweets/export")
async def export_tweets(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    body = await request.json()
    usernames = body.get("usernames", [])
    fmt = body.get("format", "csv")
    limit = body.get("limit", 500)

    if not usernames:
        raise HTTPException(status_code=400, detail="请选择至少一个账户")

    query = select(Tweet).where(Tweet.username.in_(usernames))
    query = query.order_by(Tweet.received_at.desc()).limit(limit)
    result = await db.execute(query)
    tweets = result.scalars().all()

    rows = [_tweet_to_dict(t) for t in tweets]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"ganknews_export_{timestamp}"

    if fmt == "json":
        content = json.dumps(rows, ensure_ascii=False, indent=2)
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}.json"},
        )
    else:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "tweet_id", "username", "display_name", "content", "event_type",
            "retweet_count", "favorite_count", "reply_count", "quote_count",
            "view_count", "is_reply", "is_quote", "is_retweet",
            "hashtags", "media_urls", "tweet_created_at", "received_at",
        ])
        for r in rows:
            writer.writerow([
                r.get("tweet_id", ""),
                r.get("username", ""),
                r.get("display_name", ""),
                r.get("content", ""),
                r.get("event_type", ""),
                r.get("retweet_count", 0),
                r.get("favorite_count", 0),
                r.get("reply_count", 0),
                r.get("quote_count", 0),
                r.get("view_count", 0),
                r.get("is_reply", False),
                r.get("is_quote", False),
                r.get("is_retweet", False),
                "|".join(r.get("hashtags") or []),
                "|".join(r.get("media_urls") or []),
                r.get("tweet_created_at", ""),
                r.get("received_at", ""),
            ])

        content = output.getvalue()
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8-sig")),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}.csv"},
        )


def _tweet_to_dict(t: Tweet) -> dict:
    return {
        "id": t.id,
        "tweet_id": t.tweet_id,
        "username": t.username,
        "display_name": t.display_name,
        "avatar_url": t.avatar_url,
        "content": t.content,
        "language": t.language,
        "retweet_count": t.retweet_count,
        "favorite_count": t.favorite_count,
        "reply_count": t.reply_count,
        "quote_count": t.quote_count,
        "view_count": t.view_count,
        "is_reply": t.is_reply,
        "is_quote": t.is_quote,
        "is_retweet": t.is_retweet,
        "hashtags": t.hashtags,
        "media_urls": t.media_urls,
        "mention_users": t.mention_users,
        "tweet_created_at": t.tweet_created_at.isoformat() if t.tweet_created_at else None,
        "received_at": t.received_at.isoformat() if t.received_at else None,
        "event_type": t.event_type,
    }
