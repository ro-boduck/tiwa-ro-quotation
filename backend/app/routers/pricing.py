from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit
from app.config import load_settings
from app.database import SessionLocal, get_db
from app.models import MasterItem, Project, ProjectBomItem, User
from app.schemas import (
    ApplyPriceCandidateRequest,
    CrawlSessionStartResponse,
    CrawlSessionStateResponse,
    MarketplaceCrawlRequest,
    MarketplaceSearchRequest,
    MarketplaceSearchResponse,
)
from app.services.calculator import calculate_project_summary
from app.services.camoufox_agent import run_camoufox_crawl_agent
from app.services.crawl_sessions import LiveCrawlSession, crawl_session_manager
from app.services.marketplace_search import search_marketplace_candidates


router = APIRouter(prefix="/api/pricing", tags=["Marketplace Pricing"])


@router.post("/search", response_model=MarketplaceSearchResponse)
async def search_marketplace(
    payload: MarketplaceSearchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarketplaceSearchResponse:
    return await search_marketplace_candidates(
        db=db,
        query=payload.query,
        material=payload.material,
        size=payload.size,
        relax_query=payload.relax_query,
    )


@router.post("/crawl", response_model=MarketplaceSearchResponse)
async def crawl_marketplace_with_camoufox(
    payload: MarketplaceCrawlRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarketplaceSearchResponse:
    specs_ctx = (payload.specs_context or "").strip()
    if not specs_ctx and payload.bom_item_id:
        bom_item = db.query(ProjectBomItem).filter(ProjectBomItem.id == payload.bom_item_id).first()
        if bom_item:
            specs_ctx = f"Kategori: {bom_item.category_name}; Catatan: {bom_item.specs_note or bom_item.item_name}"

    res = await run_camoufox_crawl_agent(
        db=db,
        query=payload.query.strip(),
        specs_context=specs_ctx or None,
        source_preference=payload.source_preference,
        max_steps=payload.max_steps,
    )
    log_audit(
        db,
        user=user,
        action="CAMOUFOX_CRAWL",
        detail={
            "query": payload.query[:140],
            "candidates_count": len(res.candidates),
            "steps_count": len(res.crawl_steps),
            "blocked_domains": res.blocked_domains,
        },
    )
    db.commit()
    return res


def _assert_session_access(sess: LiveCrawlSession | None, user: User) -> LiveCrawlSession:
    if not sess:
        raise HTTPException(status_code=404, detail="Sesi webscrape tidak ditemukan.")
    if sess.user_id != user.id and user.role not in ("ADMIN", "DEVELOPER"):
        raise HTTPException(status_code=403, detail="Tidak memiliki akses ke sesi webscrape ini.")
    return sess


async def _run_live_crawl_task(
    *,
    session_id: str,
    user_id: int,
    query: str,
    specs_context: str | None,
    source_preference: str,
    max_steps: int | None,
) -> None:
    sess = crawl_session_manager.get_session(session_id)
    if not sess:
        return

    def _on_event(ev: dict) -> None:
        crawl_session_manager.publish_event(session_id, ev)

    def _on_raw_frame(raw: bytes, cur_u: str | None, cur_t: str | None) -> None:
        crawl_session_manager.publish_raw_frame(session_id, raw, cur_u, cur_t)

    db = SessionLocal()
    try:
        res = await run_camoufox_crawl_agent(
            db=db,
            query=query,
            specs_context=specs_context,
            source_preference=source_preference,
            max_steps=max_steps,
            on_event=_on_event,
            on_raw_frame=_on_raw_frame,
            pause_event=sess.pause_event,
        )
        u = db.query(User).filter(User.id == user_id).first()
        if u:
            log_audit(
                db,
                user=u,
                action="CAMOUFOX_CRAWL",
                detail={
                    "query": query[:140],
                    "candidates_count": len(res.candidates),
                    "steps_count": len(res.crawl_steps),
                    "blocked_domains": res.blocked_domains,
                },
            )
            db.commit()
        crawl_session_manager.publish_event(session_id, {"event": "complete", "result": res})
    except asyncio.CancelledError:
        crawl_session_manager.publish_event(
            session_id,
            {"event": "error", "status": "stopped", "error": "Sesi webscrape dihentikan."},
        )
    except Exception as exc:
        crawl_session_manager.publish_event(
            session_id,
            {"event": "error", "status": "error", "error": str(exc) or "Gagal menjalankan Camoufox."},
        )
    finally:
        db.close()


@router.post("/crawl/start", response_model=CrawlSessionStartResponse)
async def start_live_camoufox_crawl(
    payload: MarketplaceCrawlRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CrawlSessionStartResponse:
    specs_ctx = (payload.specs_context or "").strip()
    if not specs_ctx and payload.bom_item_id:
        bom_item = db.query(ProjectBomItem).filter(ProjectBomItem.id == payload.bom_item_id).first()
        if bom_item:
            specs_ctx = f"Kategori: {bom_item.category_name}; Catatan: {bom_item.specs_note or bom_item.item_name}"

    settings = load_settings()
    steps_limit = min(max(int(payload.max_steps or getattr(settings, "camoufox_max_steps", 6) or 6), 2), 10)
    sess = crawl_session_manager.create_session(
        user_id=user.id,
        query=payload.query.strip(),
        max_steps=steps_limit,
    )
    sess.task = asyncio.create_task(
        _run_live_crawl_task(
            session_id=sess.session_id,
            user_id=user.id,
            query=payload.query.strip(),
            specs_context=specs_ctx or None,
            source_preference=payload.source_preference,
            max_steps=payload.max_steps,
        )
    )
    return CrawlSessionStartResponse(session_id=sess.session_id, status=sess.status)


@router.get("/crawl/sessions/{session_id}", response_model=CrawlSessionStateResponse)
def get_live_crawl_session(
    session_id: str,
    user: User = Depends(get_current_user),
) -> CrawlSessionStateResponse:
    sess = _assert_session_access(crawl_session_manager.get_session(session_id), user)
    return CrawlSessionStateResponse(**crawl_session_manager.to_state_dict(sess))


@router.get("/crawl/sessions/{session_id}/stream")
async def stream_live_crawl_session(
    session_id: str,
    request: Request,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    sess = _assert_session_access(crawl_session_manager.get_session(session_id), user)
    queue = crawl_session_manager.subscribe(session_id)
    if queue is None:
        raise HTTPException(status_code=404, detail="Sesi webscrape tidak ditemukan.")

    def _sse_line(ev_name: str, data: dict) -> str:
        return f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def _event_generator():
        try:
            yield _sse_line("snapshot", crawl_session_manager.to_state_dict(sess))
            if sess.status in ("completed", "error", "stopped"):
                return
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    ev_name = str(msg.get("event") or "message")
                    yield _sse_line(ev_name, msg.get("data") or {})
                    if ev_name in ("complete", "error"):
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            crawl_session_manager.unsubscribe(session_id, queue)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/crawl/sessions/{session_id}/mjpeg")
async def stream_live_crawl_mjpeg(
    session_id: str,
    request: Request,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    sess = _assert_session_access(crawl_session_manager.get_session(session_id), user)

    async def _mjpeg_generator():
        last_seq = -1
        while True:
            if await request.is_disconnected():
                break
            raw = sess.latest_frame_bytes
            seq = sess.frame_seq
            if raw and seq != last_seq:
                last_seq = seq
                header = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
                )
                yield header + raw + b"\r\n"
            if sess.status in ("completed", "error", "stopped") and seq == last_seq:
                break
            sess.frame_event.clear()
            try:
                await asyncio.wait_for(sess.frame_event.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                if sess.status in ("completed", "error", "stopped"):
                    break

    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/crawl/sessions/{session_id}/pause")
def pause_live_crawl_session(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    _assert_session_access(crawl_session_manager.get_session(session_id), user)
    ok = crawl_session_manager.pause_session(session_id)
    return {"status": "paused" if ok else "unchanged"}


@router.post("/crawl/sessions/{session_id}/resume")
def resume_live_crawl_session(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    _assert_session_access(crawl_session_manager.get_session(session_id), user)
    ok = crawl_session_manager.resume_session(session_id)
    return {"status": "running" if ok else "unchanged"}


@router.post("/crawl/sessions/{session_id}/stop")
def stop_live_crawl_session(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    _assert_session_access(crawl_session_manager.get_session(session_id), user)
    ok = crawl_session_manager.stop_session(session_id)
    return {"status": "stopped" if ok else "unchanged"}


@router.post("/apply-candidate")
def apply_price_candidate(
    payload: ApplyPriceCandidateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.save_to_master_catalog and user.role not in ("ENGINEER", "ADMIN", "DIRECTOR", "DEVELOPER"):
        raise HTTPException(
            status_code=403,
            detail="Hanya role ENGINEER, DIRECTOR, ADMIN, atau DEVELOPER yang boleh menyimpan harga ke Master Catalog.",
        )
    bom_item = db.query(ProjectBomItem).filter(ProjectBomItem.id == payload.bom_item_id).first()
    if not bom_item:
        raise HTTPException(status_code=404, detail="BoM item not found")

    if payload.custom_name:
        bom_item.item_name = payload.custom_name
    bom_item.unit_cost = float(payload.unit_cost)
    bom_item.shipping_cost = float(payload.shipping_cost)
    bom_item.source_url = payload.source_url
    bom_item.price_status = payload.price_status

    # Layer 3: Self-Growing Catalog (opt-in only, role-gated)
    saved_master_id = bom_item.item_id
    if payload.save_to_master_catalog and payload.unit_cost > 0:
        if bom_item.item_id:
            m = db.query(MasterItem).filter(MasterItem.id == bom_item.item_id).first()
            if m:
                m.unit_cost = float(payload.unit_cost)
                m.default_shipping_cost = float(payload.shipping_cost)
                m.source_url = payload.source_url
                m.price_source = "TOKOPEDIA" if payload.price_status == "MARKETPLACE" else "MANUAL"
                m.price_updated_at = datetime.now(timezone.utc)
        else:
            sku = f"MKT-{bom_item.id}-{int(datetime.now().timestamp())}"
            m = MasterItem(
                sku_code=sku,
                category_code=bom_item.category_code,
                category_name=bom_item.category_name,
                section_type=bom_item.section_type,
                standard_name=bom_item.item_name,
                unit=bom_item.unit,
                unit_cost=float(payload.unit_cost),
                default_shipping_cost=float(payload.shipping_cost),
                price_source="TOKOPEDIA" if payload.price_status == "MARKETPLACE" else "MANUAL",
                source_url=payload.source_url,
                price_updated_at=datetime.now(timezone.utc),
            )
            db.add(m)
            db.flush()
            bom_item.item_id = m.id
            saved_master_id = m.id

    project = db.query(Project).filter(Project.id == bom_item.project_id).first()
    if project:
        db.flush()
        db.refresh(project)
        project.summary_json = calculate_project_summary(project)
        project.risk_tier = project.summary_json.get("risk_tier", "MEDIUM")
        log_audit(
            db,
            user=user,
            action="APPLY_PRICE_CANDIDATE",
            project_id=project.id,
            detail={
                "bom_item_id": bom_item.id,
                "unit_cost": bom_item.unit_cost,
                "price_status": bom_item.price_status,
                "save_to_master_catalog": payload.save_to_master_catalog,
            },
        )
    db.commit()

    return {
        "status": "applied",
        "bom_item_id": bom_item.id,
        "master_item_id": saved_master_id,
        "summary": project.summary_json if project else {},
    }
