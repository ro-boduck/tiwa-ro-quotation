from __future__ import annotations

import asyncio
import base64
import time

import pytest
from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app
from app.schemas import CrawlTraceStep, MarketplaceCandidate, MarketplaceSearchResponse
from app.services.crawl_sessions import CrawlSessionManager


@pytest.mark.asyncio
async def test_crawl_session_manager_lifecycle_and_eviction():
    mgr = CrawlSessionManager(ttl_seconds=0.05)
    sess = mgr.create_session(user_id=1, query="pompa ro cnp", max_steps=4)
    assert sess.status == "queued"

    q = mgr.subscribe(sess.session_id)
    assert q is not None

    frame_b64 = base64.b64encode(b"fake-jpeg-bytes").decode("ascii")
    mgr.publish_event(
        sess.session_id,
        {
            "event": "frame",
            "frame_b64": frame_b64,
            "current_url": "https://example.com/search",
            "page_title": "Example Search",
        },
    )
    assert sess.frame_seq == 1
    assert sess.latest_frame_b64 == frame_b64
    assert sess.current_url == "https://example.com/search"

    step = CrawlTraceStep(
        step=1,
        action="web_search",
        target="https://example.com/search",
        status="OK",
        detail="Search ok",
    )
    mgr.publish_event(sess.session_id, {"event": "step", "step": step})
    assert sess.step_num == 1
    assert len(sess.steps) == 1

    assert mgr.pause_session(sess.session_id) is True
    assert sess.status == "paused"
    assert not sess.pause_event.is_set()

    assert mgr.resume_session(sess.session_id) is True
    assert sess.status == "running"
    assert sess.pause_event.is_set()

    res = MarketplaceSearchResponse(
        query_used="pompa ro cnp",
        tier_used=1,
        from_cache=False,
        candidates=[],
        or_equal_substitutes=[],
        crawl_steps=[step],
    )
    mgr.publish_event(sess.session_id, {"event": "complete", "result": res})
    assert sess.status == "completed"
    assert sess.result is not None

    ev1 = await asyncio.wait_for(q.get(), timeout=1.0)
    assert ev1["event"] == "frame"
    mgr.unsubscribe(sess.session_id, q)

    time.sleep(0.08)
    mgr.create_session(user_id=1, query="new query", max_steps=4)
    assert mgr.get_session(sess.session_id) is None


def test_live_crawl_start_stream_and_state(monkeypatch):
    init_db()
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        async def _mock_crawl(
            db,
            *,
            query,
            specs_context=None,
            source_preference="auto",
            max_steps=None,
            on_event=None,
            on_raw_frame=None,
            pause_event=None,
        ):
            if on_raw_frame:
                on_raw_frame(b"jpeg-raw-1", "https://supplier.example/ro", "Supplier RO")
            if on_event:
                on_event({"event": "status", "status": "running", "step_num": 1})
                on_event(
                    {
                        "event": "frame",
                        "frame_b64": base64.b64encode(b"jpeg-1").decode("ascii"),
                        "current_url": "https://supplier.example/ro",
                        "page_title": "Supplier RO",
                    }
                )
                on_event(
                    {
                        "event": "step",
                        "step": CrawlTraceStep(
                            step=1,
                            action="web_search",
                            target="https://supplier.example/ro",
                            status="OK",
                            detail="Found product",
                        ),
                    }
                )
            await asyncio.sleep(0.02)
            return MarketplaceSearchResponse(
                query_used=query,
                tier_used=1,
                from_cache=False,
                candidates=[
                    MarketplaceCandidate(
                        title="Pompa CNP CDMF 2-11",
                        price=5400000,
                        store_name="Toko Pompa",
                        location="Jakarta",
                        url="https://supplier.example/ro",
                        source_domain="supplier.example",
                        tier=1,
                        relevance_score=0.9,
                        source_method="CAMOUFOX_LLM",
                    )
                ],
                or_equal_substitutes=[],
                crawl_steps=[
                    CrawlTraceStep(
                        step=1,
                        action="web_search",
                        target="https://supplier.example/ro",
                        status="OK",
                        detail="Found product",
                    )
                ],
                agent_summary="Ditemukan 1 kandidat.",
            )

        monkeypatch.setattr("app.routers.pricing.run_camoufox_crawl_agent", _mock_crawl)

        start_res = client.post(
            "/api/pricing/crawl/start",
            json={"query": "pompa cnp cdmf 2-11", "source_preference": "auto"},
            headers=headers,
        )
        assert start_res.status_code == 200, start_res.text
        sid = start_res.json()["session_id"]

        with client.stream("GET", f"/api/pricing/crawl/sessions/{sid}/stream", headers=headers) as stream_res:
            assert stream_res.status_code == 200
            body = "".join(stream_res.iter_text())
        assert "event: complete" in body or "event: snapshot" in body

        state_res = client.get(f"/api/pricing/crawl/sessions/{sid}", headers=headers)
        assert state_res.status_code == 200
        st = state_res.json()
        assert st["status"] == "completed"
        assert st["frame_seq"] >= 1
        assert st["latest_frame_b64"] is not None
        assert st["result"]["candidates"][0]["title"] == "Pompa CNP CDMF 2-11"

        mjpeg_res = client.get(f"/api/pricing/crawl/sessions/{sid}/mjpeg", headers=headers)
        assert mjpeg_res.status_code == 200
        assert "multipart/x-mixed-replace" in mjpeg_res.headers.get("content-type", "")
        assert b"jpeg-raw-1" in mjpeg_res.content
