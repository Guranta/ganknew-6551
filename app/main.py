import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.database import engine, Base, get_db, async_session
from app.api.auth import router as auth_router, verify_session, COOKIE_NAME
from app.api.accounts import router as accounts_router
from app.api.tweets import router as tweets_router
from app.api.feed import router as feed_router
from app.api.settings_api import router as settings_router
from app.services.ws_manager import ensure_ws_running
from app.models import AppSetting, MonitoredAccount, Tweet

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Ganknews...")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await ensure_ws_running()

    yield

    from app.services.ws_client import ws_client
    await ws_client.stop()
    await engine.dispose()
    logger.info("Ganknews stopped.")


app = FastAPI(title="Ganknews", lifespan=lifespan)

templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(tweets_router)
app.include_router(feed_router)
app.include_router(settings_router)


async def _get_setting(db, key: str) -> str | None:
    result = await db.execute(select(AppSetting.value).where(AppSetting.key == key))
    return result.scalar_one_or_none()


async def _check_auth_and_setup(request: Request):
    """Returns (redirect_response_or_None, is_authed, has_token)"""
    async with async_session() as db:
        password = await _get_setting(db, "access_password")
        if not password:
            return RedirectResponse("/setup", status_code=303), False, False

        token = await _get_setting(db, "twitter_token")

        if not verify_session(request):
            return RedirectResponse("/login", status_code=303), False, bool(token)

        return None, True, bool(token)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    redirect, authed, has_token = await _check_auth_and_setup(request)
    if redirect:
        return redirect

    async with async_session() as db:
        result = await db.execute(
            select(Tweet).order_by(Tweet.received_at.desc()).limit(50)
        )
        tweets = result.scalars().all()

        acct_result = await db.execute(
            select(MonitoredAccount).order_by(MonitoredAccount.added_at.desc())
        )
        accounts = acct_result.scalars().all()

    tweet_list = []
    for t in tweets:
        tweet_list.append({
            "tweet_id": t.tweet_id,
            "username": t.username,
            "display_name": t.display_name,
            "content": t.content,
            "favorite_count": t.favorite_count,
            "retweet_count": t.retweet_count,
            "reply_count": t.reply_count,
            "event_type": t.event_type,
            "received_at": t.received_at.strftime("%H:%M:%S") if t.received_at else "",
            "media_urls": t.media_urls,
        })

    acct_list = [
        {
            "username": a.username,
            "display_name": a.display_name,
            "avatar_url": a.avatar_url,
        }
        for a in accounts
    ]

    return templates.TemplateResponse("index.html", {
        "request": request,
        "tweets": tweet_list,
        "accounts": acct_list,
        "has_token": has_token,
        "account_count": len(acct_list),
        "today_count": len(tweet_list),
        "active_page": "feed",
    })


@app.get("/accounts", response_class=HTMLResponse)
async def accounts_page(request: Request):
    redirect, authed, has_token = await _check_auth_and_setup(request)
    if redirect:
        return redirect

    async with async_session() as db:
        result = await db.execute(
            select(MonitoredAccount).order_by(MonitoredAccount.added_at.desc())
        )
        accounts = result.scalars().all()

    acct_list = [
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
            "added_at": a.added_at.strftime("%Y-%m-%d %H:%M") if a.added_at else "",
        }
        for a in accounts
    ]

    return templates.TemplateResponse("accounts.html", {
        "request": request,
        "accounts": acct_list,
        "has_token": has_token,
        "active_page": "accounts",
    })


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request):
    redirect, authed, has_token = await _check_auth_and_setup(request)
    if redirect:
        return redirect

    async with async_session() as db:
        result = await db.execute(
            select(MonitoredAccount).order_by(MonitoredAccount.added_at.desc())
        )
        accounts = result.scalars().all()

    acct_list = [
        {"username": a.username, "display_name": a.display_name or a.username}
        for a in accounts
    ]

    return templates.TemplateResponse("history.html", {
        "request": request,
        "accounts": acct_list,
        "has_token": has_token,
        "active_page": "history",
    })


@app.get("/export", response_class=HTMLResponse)
async def export_page(request: Request):
    redirect, authed, has_token = await _check_auth_and_setup(request)
    if redirect:
        return redirect

    async with async_session() as db:
        result = await db.execute(
            select(MonitoredAccount).order_by(MonitoredAccount.added_at.desc())
        )
        accounts = result.scalars().all()

    acct_list = [
        {"username": a.username, "display_name": a.display_name or a.username}
        for a in accounts
    ]

    return templates.TemplateResponse("export.html", {
        "request": request,
        "accounts": acct_list,
        "has_token": has_token,
        "active_page": "export",
    })


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    redirect, authed, has_token = await _check_auth_and_setup(request)
    if redirect:
        return redirect

    return templates.TemplateResponse("settings.html", {
        "request": request,
        "has_token": has_token,
        "active_page": "settings",
    })


@app.get("/setup", response_class=HTMLResponse)
async def setup_page(request: Request):
    async with async_session() as db:
        password = await _get_setting(db, "access_password")
    if password:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse("setup.html", {"request": request})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    async with async_session() as db:
        password = await _get_setting(db, "access_password")
    if not password:
        return RedirectResponse("/setup", status_code=303)
    if verify_session(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request})
