import httpx
import logging

logger = logging.getLogger(__name__)

API_BASE = "https://ai.6551.io"


class Twitter6551Client:
    def __init__(self, token: str):
        self.token = token
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=API_BASE,
                timeout=30.0,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def _post(self, path: str, json_data: dict | None = None) -> dict:
        client = await self._get_client()
        for attempt in range(3):
            try:
                resp = await client.post(path, json=json_data or {})
                resp.raise_for_status()
                return resp.json()
            except (httpx.ConnectError, httpx.RemoteProtocolError) as e:
                if attempt < 2:
                    logger.warning(f"Retry {attempt+1}/3 for {path}: {e}")
                    await self.close()
                    continue
                raise
        return {}

    async def get_user_info(self, username: str) -> dict:
        data = await self._post("/open/twitter_user_info", {"username": username})
        return data.get("data", data)

    async def get_user_by_id(self, user_id: str) -> dict:
        data = await self._post("/open/twitter_user_by_id", {"userId": user_id})
        return data.get("data", data)

    async def get_user_tweets(
        self,
        username: str,
        max_results: int = 20,
        product: str = "Latest",
        include_replies: bool = False,
        include_retweets: bool = False,
    ) -> list:
        max_results = max(1, min(100, max_results))
        body = {
            "username": username,
            "maxResults": max_results,
            "product": product,
            "includeReplies": include_replies,
            "includeRetweets": include_retweets,
        }
        data = await self._post("/open/twitter_user_tweets", body)
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def search_tweets(
        self,
        keywords: str = "",
        from_user: str = "",
        to_user: str = "",
        mention_user: str = "",
        hashtag: str = "",
        exclude_replies: bool = False,
        exclude_retweets: bool = False,
        min_likes: int = 0,
        min_retweets: int = 0,
        min_replies: int = 0,
        since_date: str = "",
        until_date: str = "",
        lang: str = "",
        product: str = "Top",
        max_results: int = 20,
    ) -> list:
        max_results = max(1, min(100, max_results))
        body: dict = {"product": product, "maxResults": max_results}
        if keywords:
            body["keywords"] = keywords
        if from_user:
            body["fromUser"] = from_user
        if to_user:
            body["toUser"] = to_user
        if mention_user:
            body["mentionUser"] = mention_user
        if hashtag:
            body["hashtag"] = hashtag
        if exclude_replies:
            body["excludeReplies"] = True
        if exclude_retweets:
            body["excludeRetweets"] = True
        if min_likes > 0:
            body["minLikes"] = min_likes
        if min_retweets > 0:
            body["minRetweets"] = min_retweets
        if min_replies > 0:
            body["minReplies"] = min_replies
        if since_date:
            body["sinceDate"] = since_date
        if until_date:
            body["untilDate"] = until_date
        if lang:
            body["lang"] = lang

        data = await self._post("/open/twitter_search", body)
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def get_follower_events(
        self, username: str, is_follow: bool = True, max_results: int = 20
    ) -> list:
        max_results = max(1, min(100, max_results))
        body = {
            "username": username,
            "isFollow": is_follow,
            "maxResults": max_results,
        }
        data = await self._post("/open/twitter_follower_events", body)
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def get_deleted_tweets(self, username: str, max_results: int = 20) -> list:
        max_results = max(1, min(100, max_results))
        data = await self._post(
            "/open/twitter_deleted_tweets",
            {"username": username, "maxResults": max_results},
        )
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def get_kol_followers(self, username: str) -> dict:
        data = await self._post("/open/twitter_kol_followers", {"username": username})
        return data.get("data", data)

    async def get_tweet_by_id(self, tw_id: str) -> dict:
        data = await self._post("/open/twitter_tweet_by_id", {"twId": tw_id})
        return data.get("data", data)

    async def get_quote_tweets(self, tweet_id: str, max_results: int = 20) -> list:
        max_results = max(1, min(100, max_results))
        data = await self._post(
            "/open/twitter_quote_tweets_by_id",
            {"id": tweet_id, "maxResults": max_results},
        )
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def get_retweet_users(self, tweet_id: str, cursor: str = "") -> dict:
        data = await self._post(
            "/open/twitter_retweet_users_by_id",
            {"id": tweet_id, "cursor": cursor},
        )
        return data.get("data", data)

    async def get_watch_list(self) -> list:
        data = await self._post("/open/twitter_watch", {})
        if isinstance(data, dict):
            return data.get("data", [])
        return data

    async def add_watch(self, username: str, **flags) -> dict:
        body: dict = {"username": username}
        flag_map = {
            "new_tweet": "newTweetBol",
            "new_follow": "newFlwBol",
            "new_unfollow": "newUnFlwBol",
            "new_tweet_reply": "newTweetReplyBol",
            "new_tweet_quote": "newTweetQuoteBol",
            "new_retweet": "newRetweetBol",
            "update_name": "updateNameBol",
            "update_desc": "updateDescBol",
            "update_avatar": "updateAvatarBol",
            "update_banner": "updateBannerBol",
            "new_ca": "newCaBol",
            "tweet_topping": "tweetToppingBol",
        }
        for key, api_key in flag_map.items():
            if key in flags and flags[key] is not None:
                body[api_key] = flags[key]
        data = await self._post("/open/twitter_watch_add", body)
        return data.get("data", data)

    async def delete_watch(self, username: str) -> dict:
        data = await self._post(
            "/open/twitter_watch_delete", {"username": username}
        )
        return data.get("data", data)
