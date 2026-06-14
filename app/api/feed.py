import asyncio
import json
from fastapi import APIRouter, Request, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.auth import require_auth
from app.services.event_handler import add_sse_queue, remove_sse_queue

router = APIRouter()


@router.get("/api/feed/stream")
async def feed_stream(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    async def event_generator():
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        add_sse_queue(queue)

        yield f"data: {json.dumps({'type': 'connected'})}\n\n"

        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield f": keepalive\n\n"
        finally:
            remove_sse_queue(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
