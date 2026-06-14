import asyncio
import json
import logging
from datetime import datetime

import websockets

from app.services.event_handler import handle_event

logger = logging.getLogger(__name__)

WS_URL = "wss://ai.6551.io/open/twitter_wss"


class WSClient:
    def __init__(self):
        self._task: asyncio.Task | None = None
        self._running = False
        self._token: str | None = None

    async def start(self, token: str):
        self._token = token
        if self._running:
            await self.stop()
        self._running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def restart(self, token: str):
        await self.stop()
        await asyncio.sleep(1)
        await self.start(token)

    async def _run(self):
        retry_delay = 5
        max_delay = 60
        while self._running:
            try:
                uri = f"{WS_URL}?token={self._token}"
                logger.info(f"Connecting to 6551 WebSocket...")
                async with websockets.connect(uri, ping_interval=30, ping_timeout=10) as ws:
                    logger.info("WebSocket connected, subscribing...")
                    retry_delay = 5

                    sub_msg = json.dumps(
                        {"jsonrpc": "2.0", "id": 1, "method": "twitter.subscribe"}
                    )
                    await ws.send(sub_msg)

                    async for raw in ws:
                        if not self._running:
                            break
                        try:
                            msg = json.loads(raw)
                            method = msg.get("method", "")
                            if method == "twitter.event":
                                await handle_event(msg.get("params", {}))
                        except json.JSONDecodeError:
                            logger.warning(f"Bad WS message: {raw[:200]}")
                        except Exception as e:
                            logger.error(f"Error processing WS event: {e}", exc_info=True)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"WebSocket disconnected: {e}, retry in {retry_delay}s")

            if self._running:
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, max_delay)

        logger.info("WebSocket client stopped")


ws_client = WSClient()
