import logging
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import MonitoredAccount, AppSetting
from app.api.auth import require_auth
from app.services.twitter_client import Twitter6551Client
from sqlalchemy.dialects.postgresql import insert as pg_insert

router = APIRouter()
logger = logging.getLogger(__name__)


async def _get_twitter_token(db: AsyncSession) -> str | None:
    result = await db.execute(
        select(AppSetting.value).where(AppSetting.key == "twitter_token")
    )
    return result.scalar_one_or_none()


async def _sync_account_info(db: AsyncSession, client: Twitter6551Client, username: str):
    try:
        info = await client.get_user_info(username)
        if info and isinstance(info, dict):
            account = await db.execute(
                select(MonitoredAccount).where(MonitoredAccount.username == username)
            )
            account = account.scalar_one_or_none()
            if account:
                account.display_name = info.get("name") or info.get("userName")
                account.avatar_url = info.get("profileImageUrl") or info.get("avatar")
                account.follower_count = info.get("followersCount") or info.get("followerCount")
                account.bio = info.get("description")
                await db.commit()
    except Exception as e:
        logger.warning(f"Failed to sync account info for @{username}: {e}")


@router.get("/api/accounts")
async def list_accounts(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    result = await db.execute(
        select(MonitoredAccount).order_by(MonitoredAccount.added_at.desc())
    )
    accounts = result.scalars().all()
    return [
        {
            "id": a.id,
            "username": a.username,
            "display_name": a.display_name,
            "avatar_url": a.avatar_url,
            "follower_count": a.follower_count,
            "bio": a.bio,
            "watch_new_tweet": a.watch_new_tweet,
            "watch_reply": a.watch_reply,
            "watch_quote": a.watch_quote,
            "watch_retweet": a.watch_retweet,
            "watch_new_follower": a.watch_new_follower,
            "watch_unfollower": a.watch_unfollower,
            "watch_ca": a.watch_ca,
            "watch_profile_update": a.watch_profile_update,
            "is_active": a.is_active,
            "added_at": a.added_at.isoformat() if a.added_at else None,
        }
        for a in accounts
    ]


@router.post("/api/accounts/add")
async def add_account(
    request: Request,
    username: str = Form(...),
    watch_new_tweet: bool = Form(True),
    watch_reply: bool = Form(True),
    watch_quote: bool = Form(True),
    watch_retweet: bool = Form(True),
    watch_new_follower: bool = Form(False),
    watch_unfollower: bool = Form(False),
    watch_ca: bool = Form(False),
    watch_profile_update: bool = Form(True),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    username = username.strip().lstrip("@")
    if not username:
        raise HTTPException(status_code=400, detail="用户名不能为空")

    token = await _get_twitter_token(db)
    if not token:
        raise HTTPException(status_code=400, detail="请先在设置页配置 6551 API Token")

    client = Twitter6551Client(token)
    try:
        await client.add_watch(
            username,
            new_tweet=watch_new_tweet,
            new_tweet_reply=watch_reply,
            new_tweet_quote=watch_quote,
            new_retweet=watch_retweet,
            new_follow=watch_new_follower,
            new_unfollow=watch_unfollower,
            new_ca=watch_ca,
            update_name=watch_profile_update,
            update_desc=watch_profile_update,
            update_avatar=watch_profile_update,
            update_banner=watch_profile_update,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"6551 API 错误: {e}")
    finally:
        await client.close()

    stmt = pg_insert(MonitoredAccount).values(
        username=username,
        watch_new_tweet=watch_new_tweet,
        watch_reply=watch_reply,
        watch_quote=watch_quote,
        watch_retweet=watch_retweet,
        watch_new_follower=watch_new_follower,
        watch_unfollower=watch_unfollower,
        watch_ca=watch_ca,
        watch_profile_update=watch_profile_update,
        is_active=True,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["username"],
        set_={
            "watch_new_tweet": stmt.excluded.watch_new_tweet,
            "watch_reply": stmt.excluded.watch_reply,
            "watch_quote": stmt.excluded.watch_quote,
            "watch_retweet": stmt.excluded.watch_retweet,
            "watch_new_follower": stmt.excluded.watch_new_follower,
            "watch_unfollower": stmt.excluded.watch_unfollower,
            "watch_ca": stmt.excluded.watch_ca,
            "watch_profile_update": stmt.excluded.watch_profile_update,
            "is_active": True,
        },
    )
    await db.execute(stmt)
    await db.commit()

    sync_client = Twitter6551Client(token)
    try:
        await _sync_account_info(db, sync_client, username)
    finally:
        await sync_client.close()

    return {"success": True, "username": username}


@router.post("/api/accounts/batch-import")
async def batch_import(
    request: Request,
    usernames: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    names = [n.strip().lstrip("@") for n in usernames.strip().split("\n") if n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="没有有效的用户名")

    token = await _get_twitter_token(db)
    if not token:
        raise HTTPException(status_code=400, detail="请先在设置页配置 6551 API Token")

    client = Twitter6551Client(token)
    success = []
    failed = []

    try:
        for name in names:
            try:
                await client.add_watch(name, new_tweet=True, new_tweet_reply=True,
                                       new_tweet_quote=True, new_retweet=True,
                                       update_name=True, update_desc=True,
                                       update_avatar=True, update_banner=True)

                stmt = pg_insert(MonitoredAccount).values(
                    username=name,
                    is_active=True,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["username"],
                    set_={"is_active": True},
                )
                await db.execute(stmt)
                await db.commit()
                success.append(name)
            except Exception as e:
                failed.append({"username": name, "error": str(e)})
    finally:
        await client.close()

    sync_client = Twitter6551Client(token)
    try:
        for name in success:
            await _sync_account_info(db, sync_client, name)
    finally:
        await sync_client.close()

    return {"success": success, "failed": failed, "total": len(names)}


@router.post("/api/accounts/delete/{username}")
async def delete_account(
    username: str,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    token = await _get_twitter_token(db)
    if token:
        client = Twitter6551Client(token)
        try:
            await client.delete_watch(username)
        except Exception as e:
            logger.warning(f"Failed to delete watch for @{username}: {e}")
        finally:
            await client.close()

    await db.execute(
        delete(MonitoredAccount).where(MonitoredAccount.username == username)
    )
    await db.commit()

    return {"success": True, "username": username}


@router.post("/api/accounts/update/{username}")
async def update_account_settings(
    username: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    body = await request.json()

    result = await db.execute(
        select(MonitoredAccount).where(MonitoredAccount.username == username)
    )
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="账户不存在")

    fields = [
        "watch_new_tweet", "watch_reply", "watch_quote", "watch_retweet",
        "watch_new_follower", "watch_unfollower", "watch_ca", "watch_profile_update",
    ]
    for field in fields:
        if field in body:
            setattr(account, field, body[field])

    await db.commit()

    token = await _get_twitter_token(db)
    if token:
        client = Twitter6551Client(token)
        try:
            await client.delete_watch(username)
            await client.add_watch(
                username,
                new_tweet=account.watch_new_tweet,
                new_tweet_reply=account.watch_reply,
                new_tweet_quote=account.watch_quote,
                new_retweet=account.watch_retweet,
                new_follow=account.watch_new_follower,
                new_unfollow=account.watch_unfollower,
                new_ca=account.watch_ca,
                update_name=account.watch_profile_update,
                update_desc=account.watch_profile_update,
                update_avatar=account.watch_profile_update,
                update_banner=account.watch_profile_update,
            )
        except Exception as e:
            logger.warning(f"Failed to update watch settings for @{username}: {e}")
        finally:
            await client.close()

    return {"success": True}
