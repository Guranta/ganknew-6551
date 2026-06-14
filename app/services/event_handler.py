import asyncio
import json
import logging
from datetime import datetime
from collections import deque

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database import async_session
from app.models import Tweet, MonitoredAccount
from app.services.telegram_bot import send_telegram_notification

logger = logging.getLogger(__name__)

_sse_queues: deque = deque(maxlen=100)


def add_sse_queue(q: asyncio.Queue):
    _sse_queues.append(q)


def remove_sse_queue(q: asyncio.Queue):
    try:
        _sse_queues.remove(q)
    except ValueError:
        pass


async def _broadcast_sse(event_data: dict):
    for q in list(_sse_queues):
        try:
            q.put_nowait(event_data)
        except asyncio.QueueFull:
            pass


EVENT_TYPE_LABELS = {
    "NEW_TWEET": "新推文",
    "NEW_TWEET_REPLY": "回复",
    "NEW_TWEET_QUOTE": "引用",
    "NEW_RETWEET": "转发",
    "NEW_FOLLOWER": "新关注者",
    "NEW_UNFOLLOWER": "取关",
    "UPDATE_NAME": "改名",
    "UPDATE_DESCRIPTION": "改简介",
    "UPDATE_AVATAR": "换头像",
    "UPDATE_BANNER": "换横幅",
    "DELETE": "删推",
    "TWEET_TOPPING": "置顶",
    "CA": "CA地址",
    "CA_CREATE": "新CA",
}


async def handle_event(params: dict):
    event_type = params.get("eventType", "")
    tw_account = params.get("twAccount", "")
    tw_user_name = params.get("twUserName", "")
    profile_url = params.get("profileUrl", "")
    content = params.get("content")
    created_at_str = params.get("createdAt", "")

    logger.info(f"Event: {event_type} from @{tw_account}")

    sse_data = {
        "eventType": event_type,
        "eventLabel": EVENT_TYPE_LABELS.get(event_type, event_type),
        "twAccount": tw_account,
        "twUserName": tw_user_name,
        "profileUrl": profile_url,
        "ca": params.get("ca", ""),
        "remark": params.get("remark", ""),
        "createdAt": created_at_str,
        "content": content,
    }

    if isinstance(content, dict):
        await _store_tweet(content, event_type, tw_account, tw_user_name)

    await _broadcast_sse(sse_data)

    asyncio.create_task(_safe_telegram(sse_data))


async def _store_tweet(content: dict, event_type: str, username: str, display_name: str):
    tweet_id = content.get("id", "")
    if not tweet_id:
        return

    tweet_created_at = None
    raw_ts = content.get("createdAt")
    if raw_ts:
        try:
            tweet_created_at = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            pass

    media = content.get("media", [])
    media_urls = [m.get("url", "") for m in media if isinstance(m, dict)] if media else None

    mentions = content.get("mentions", [])
    mention_users = [m.get("username", "") for m in mentions if isinstance(m, dict)] if mentions else None

    values = {
        "tweet_id": str(tweet_id),
        "username": username,
        "display_name": display_name,
        "avatar_url": None,
        "content": content.get("text", ""),
        "language": content.get("language"),
        "retweet_count": content.get("retweetCount", 0),
        "favorite_count": content.get("favoriteCount", 0),
        "reply_count": content.get("replyCount", 0),
        "quote_count": content.get("quoteCount", 0),
        "view_count": content.get("viewCount", 0),
        "is_reply": content.get("isReply", False),
        "is_quote": content.get("isQuote", False),
        "is_retweet": event_type == "NEW_RETWEET",
        "hashtags": content.get("hashtags"),
        "media_urls": media_urls,
        "mention_users": mention_users,
        "tweet_created_at": tweet_created_at,
        "event_type": event_type,
    }

    async with async_session() as session:
        stmt = pg_insert(Tweet).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=["tweet_id"],
            set_={
                "content": stmt.excluded.content,
                "retweet_count": stmt.excluded.retweet_count,
                "favorite_count": stmt.excluded.favorite_count,
                "reply_count": stmt.excluded.reply_count,
                "view_count": stmt.excluded.view_count,
            },
        )
        await session.execute(stmt)
        await session.commit()


async def _safe_telegram(sse_data: dict):
    try:
        await send_telegram_notification(sse_data)
    except Exception as e:
        logger.error(f"Telegram push failed: {e}")
