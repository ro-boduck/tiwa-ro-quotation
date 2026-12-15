from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.schemas import CrawlTraceStep, MarketplaceSearchResponse

SESSION_TTL_SECONDS = 600.0
MAX_QUEUE_SIZE = 64


@dataclass
class LiveCrawlSession:
    """In-memory state for a live Camoufox webscraping session."""

    session_id: str
    user_id: int
    query: str
    max_steps: int
    status: str = "queued"  # queued | running | paused | completed | error | stopped
    current_url: str | None = None
    page_title: str | None = None
    step_num: int = 0
    steps: list[CrawlTraceStep] = field(default_factory=list)
    latest_frame_b64: str | None = None
    latest_frame_bytes: bytes | None = None
    frame_seq: int = 0
    cursor: dict[str, Any] | None = None
    result: MarketplaceSearchResponse | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.monotonic)
    updated_at: float = field(default_factory=time.monotonic)
    pause_event: asyncio.Event = field(default_factory=asyncio.Event)
    frame_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[Any] | None = None
    subscribers: list[asyncio.Queue[dict[str, Any]]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.pause_event.set()


class CrawlSessionManager:
    """Manages active & recently completed live Camoufox crawl sessions."""

    def __init__(self, ttl_seconds: float = SESSION_TTL_SECONDS) -> None:
        self._sessions: dict[str, LiveCrawlSession] = {}
        self._ttl_seconds = ttl_seconds

    def _evict_expired(self) -> None:
        now = time.monotonic()
        expired = [
            sid
            for sid, sess in self._sessions.items()
            if sess.status in ("completed", "error", "stopped")
            and (now - sess.updated_at) > self._ttl_seconds
            and not sess.subscribers
        ]
        for sid in expired:
            self._sessions.pop(sid, None)

    def create_session(self, *, user_id: int, query: str, max_steps: int) -> LiveCrawlSession:
        self._evict_expired()
        sid = uuid.uuid4().hex
        sess = LiveCrawlSession(
            session_id=sid,
            user_id=user_id,
            query=query,
            max_steps=max_steps,
        )
        self._sessions[sid] = sess
        return sess

    def get_session(self, session_id: str) -> LiveCrawlSession | None:
        return self._sessions.get(session_id)

    def subscribe(self, session_id: str) -> asyncio.Queue[dict[str, Any]] | None:
        sess = self._sessions.get(session_id)
        if not sess:
            return None
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=MAX_QUEUE_SIZE)
        sess.subscribers.append(q)
        return q

    def unsubscribe(self, session_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        sess = self._sessions.get(session_id)
        if sess and q in sess.subscribers:
            sess.subscribers.remove(q)

    def _broadcast(self, sess: LiveCrawlSession, event_type: str, payload: dict[str, Any]) -> None:
        msg = {"event": event_type, "data": payload}
        for q in list(sess.subscribers):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    def publish_raw_frame(
        self,
        session_id: str,
        raw_bytes: bytes,
        current_url: str | None = None,
        page_title: str | None = None,
    ) -> None:
        sess = self._sessions.get(session_id)
        if not sess or not raw_bytes:
            return
        if raw_bytes == sess.latest_frame_bytes:
            return
        sess.latest_frame_bytes = raw_bytes
        sess.frame_seq += 1
        sess.updated_at = time.monotonic()
        if current_url:
            sess.current_url = current_url
        if page_title:
            sess.page_title = page_title
        sess.frame_event.set()

    def publish_event(self, session_id: str, event: dict[str, Any]) -> None:
        sess = self._sessions.get(session_id)
        if not sess:
            return
        sess.updated_at = time.monotonic()
        ev_type = str(event.get("event") or "status")

        if ev_type == "status":
            if event.get("status"):
                sess.status = str(event["status"])
            if "current_url" in event:
                sess.current_url = event.get("current_url")
            if "page_title" in event:
                sess.page_title = event.get("page_title")
            if "step_num" in event:
                sess.step_num = int(event["step_num"] or 0)
            self._broadcast(
                sess,
                "status",
                {
                    "status": sess.status,
                    "current_url": sess.current_url,
                    "page_title": sess.page_title,
                    "step_num": sess.step_num,
                    "max_steps": sess.max_steps,
                },
            )
        elif ev_type == "frame":
            frame_b64 = event.get("frame_b64")
            if not isinstance(frame_b64, str) or not frame_b64:
                return
            if frame_b64 == sess.latest_frame_b64:
                return
            sess.latest_frame_b64 = frame_b64
            sess.frame_seq += 1
            if "current_url" in event and event.get("current_url"):
                sess.current_url = str(event["current_url"])
            if "page_title" in event and event.get("page_title"):
                sess.page_title = str(event["page_title"])
            self._broadcast(
                sess,
                "frame",
                {
                    "frame_seq": sess.frame_seq,
                    "frame_b64": sess.latest_frame_b64,
                    "current_url": sess.current_url,
                    "page_title": sess.page_title,
                },
            )
        elif ev_type == "cursor":
            cursor_data = {
                "x_pct": float(event.get("x_pct") if event.get("x_pct") is not None else 50.0),
                "y_pct": float(event.get("y_pct") if event.get("y_pct") is not None else 45.0),
                "label": str(event.get("label") or "Menganalisis halaman...")[:80],
                "action": str(event.get("action") or "idle"),
            }
            sess.cursor = cursor_data
            self._broadcast(sess, "cursor", cursor_data)
        elif ev_type == "step":
            step_obj = event.get("step")
            if isinstance(step_obj, CrawlTraceStep):
                sess.steps.append(step_obj)
                sess.step_num = step_obj.step
            elif isinstance(step_obj, dict):
                parsed = CrawlTraceStep.model_validate(step_obj)
                sess.steps.append(parsed)
                sess.step_num = parsed.step
                step_obj = parsed
            if "current_url" in event and event.get("current_url"):
                sess.current_url = str(event["current_url"])
            if "page_title" in event and event.get("page_title"):
                sess.page_title = str(event["page_title"])
            self._broadcast(
                sess,
                "step",
                {
                    "step": step_obj.model_dump() if isinstance(step_obj, CrawlTraceStep) else step_obj,
                    "step_num": sess.step_num,
                    "max_steps": sess.max_steps,
                    "current_url": sess.current_url,
                    "page_title": sess.page_title,
                },
            )
        elif ev_type == "complete":
            res = event.get("result")
            if isinstance(res, MarketplaceSearchResponse):
                sess.result = res
                if res.crawl_steps and not sess.steps:
                    sess.steps = list(res.crawl_steps)
            sess.status = "completed"
            sess.frame_event.set()
            self._broadcast(
                sess,
                "complete",
                {
                    "status": "completed",
                    "result": sess.result.model_dump() if sess.result else None,
                },
            )
        elif ev_type == "error":
            sess.status = str(event.get("status") or "error")
            sess.error = str(event.get("error") or "Crawl gagal")
            sess.frame_event.set()
            self._broadcast(
                sess,
                "error",
                {
                    "status": sess.status,
                    "error": sess.error,
                },
            )

    def pause_session(self, session_id: str) -> bool:
        sess = self._sessions.get(session_id)
        if not sess or sess.status not in ("running", "queued"):
            return False
        sess.pause_event.clear()
        sess.status = "paused"
        sess.updated_at = time.monotonic()
        self._broadcast(
            sess,
            "status",
            {
                "status": "paused",
                "current_url": sess.current_url,
                "page_title": sess.page_title,
                "step_num": sess.step_num,
                "max_steps": sess.max_steps,
            },
        )
        return True

    def resume_session(self, session_id: str) -> bool:
        sess = self._sessions.get(session_id)
        if not sess or sess.status != "paused":
            return False
        sess.status = "running"
        sess.updated_at = time.monotonic()
        sess.pause_event.set()
        self._broadcast(
            sess,
            "status",
            {
                "status": "running",
                "current_url": sess.current_url,
                "page_title": sess.page_title,
                "step_num": sess.step_num,
                "max_steps": sess.max_steps,
            },
        )
        return True

    def stop_session(self, session_id: str) -> bool:
        sess = self._sessions.get(session_id)
        if not sess or sess.status in ("completed", "error", "stopped"):
            return False
        sess.status = "stopped"
        sess.updated_at = time.monotonic()
        sess.pause_event.set()
        sess.frame_event.set()
        if sess.task and not sess.task.done():
            sess.task.cancel()
        self._broadcast(
            sess,
            "error",
            {
                "status": "stopped",
                "error": "Sesi webscrape dihentikan oleh pengguna.",
            },
        )
        return True

    def to_state_dict(self, sess: LiveCrawlSession) -> dict[str, Any]:
        frame_b64 = sess.latest_frame_b64
        if not frame_b64 and sess.latest_frame_bytes:
            import base64

            frame_b64 = base64.b64encode(sess.latest_frame_bytes).decode("ascii")
        return {
            "session_id": sess.session_id,
            "status": sess.status,
            "query": sess.query,
            "current_url": sess.current_url,
            "page_title": sess.page_title,
            "step_num": sess.step_num,
            "max_steps": sess.max_steps,
            "steps": [s.model_dump() for s in sess.steps],
            "frame_seq": sess.frame_seq,
            "latest_frame_b64": frame_b64,
            "cursor": sess.cursor,
            "result": sess.result.model_dump() if sess.result else None,
            "error": sess.error,
        }


crawl_session_manager = CrawlSessionManager()
