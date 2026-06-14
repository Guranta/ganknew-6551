from datetime import datetime
from sqlalchemy import Integer, String, Boolean, Text, BigInteger, TIMESTAMP, ARRAY, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class MonitoredAccount(Base):
    __tablename__ = "monitored_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    follower_count: Mapped[int | None] = mapped_column(Integer)
    bio: Mapped[str | None] = mapped_column(Text)

    watch_new_tweet: Mapped[bool] = mapped_column(Boolean, default=True)
    watch_reply: Mapped[bool] = mapped_column(Boolean, default=True)
    watch_quote: Mapped[bool] = mapped_column(Boolean, default=True)
    watch_retweet: Mapped[bool] = mapped_column(Boolean, default=True)
    watch_new_follower: Mapped[bool] = mapped_column(Boolean, default=False)
    watch_unfollower: Mapped[bool] = mapped_column(Boolean, default=False)
    watch_ca: Mapped[bool] = mapped_column(Boolean, default=False)
    watch_profile_update: Mapped[bool] = mapped_column(Boolean, default=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    added_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)


class Tweet(Base):
    __tablename__ = "tweets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tweet_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))

    retweet_count: Mapped[int] = mapped_column(Integer, default=0)
    favorite_count: Mapped[int] = mapped_column(Integer, default=0)
    reply_count: Mapped[int] = mapped_column(Integer, default=0)
    quote_count: Mapped[int] = mapped_column(Integer, default=0)
    view_count: Mapped[int] = mapped_column(BigInteger, default=0)

    is_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    is_quote: Mapped[bool] = mapped_column(Boolean, default=False)
    is_retweet: Mapped[bool] = mapped_column(Boolean, default=False)

    hashtags: Mapped[list | None] = mapped_column(ARRAY(String))
    media_urls: Mapped[list | None] = mapped_column(ARRAY(Text))
    mention_users: Mapped[list | None] = mapped_column(ARRAY(String))

    tweet_created_at: Mapped[datetime | None] = mapped_column(TIMESTAMP)
    received_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow, index=True)
    event_type: Mapped[str | None] = mapped_column(String(50))


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
