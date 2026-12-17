from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

from app import auth as auth_mod
from app import config as config_mod
from app.database import SessionLocal, engine, init_db
from app.main import app
from app.models import Project
from app.services import decision_engine


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_p0_apply_candidate_rbac_and_approval_invalidation():
    init_db()
    with TestClient(app) as client:
        eng_h = _login(client, "engineer", "tiwa2026")
        sales_h = _login(client, "sales", "tiwa2026")
        dir_h = _login(client, "director", "tiwa-dir-2026")
        dev_h = _login(client, "developer", "tiwa-dev-2026")

        created = client.post(
            "/api/projects",
            json={
                "proposal_no": "TEST/SEC/001",
                "client_name": "PT Security Patch Test",
                "system_type": "BWRO",
                "capacity_m3_day": 24.0,
                "raw_tds_ppm": 1500.0,
                "data_verified_by_engineer": True,
                "auto_generate_bom": True,
            },
            headers=eng_h,
        )
        assert created.status_code == 200, created.text
        proj = created.json()
        pid = proj["id"]
        bom_id = proj["bom_items"][0]["id"]

        try:
            # P0-1: SALES cannot mutate BoM pricing via apply-candidate
            sales_res = client.post(
                "/api/pricing/apply-candidate",
                json={"bom_item_id": bom_id, "unit_cost": 123456, "save_to_master_catalog": False},
                headers=sales_h,
            )
            assert sales_res.status_code == 403

            # P0-2: DEVELOPER cannot approve projects (allow_developer defaults to False)
            dev_approve = client.post(f"/api/projects/{pid}/approve", headers=dev_h)
            assert dev_approve.status_code == 403

            # Ensure all items priced so approval succeeds
            with SessionLocal() as db:
                p_obj = db.query(Project).filter(Project.id == pid).first()
                assert p_obj is not None
                for item in p_obj.bom_items:
                    if item.is_active and item.unit_cost <= 0:
                        item.unit_cost = 100000.0
                db.commit()

            dir_approve = client.post(f"/api/projects/{pid}/approve", headers=dir_h)
            assert dir_approve.status_code == 200, dir_approve.text
            assert dir_approve.json()["status"] == "APPROVED"

            # P0-1: Mutating price via apply-candidate resets APPROVED -> DRAFT
            eng_apply = client.post(
                "/api/pricing/apply-candidate",
                json={"bom_item_id": bom_id, "unit_cost": 250000, "save_to_master_catalog": False},
                headers=eng_h,
            )
            assert eng_apply.status_code == 200, eng_apply.text

            after = client.get(f"/api/projects/{pid}", headers=eng_h).json()
            assert after["status"] == "DRAFT"
            assert after["approved_by"] is None
        finally:
            client.delete(f"/api/projects/{pid}", headers=eng_h)


def test_p0_production_guards_fail_fast(monkeypatch):
    monkeypatch.setenv("TIWA_ENV", "production")
    monkeypatch.delenv("TIWA_AUTH_SECRET", raising=False)
    monkeypatch.delenv("TIWA_MASTER_KEY", raising=False)

    with pytest.raises(RuntimeError):
        config_mod.get_auth_secret()
    with pytest.raises(RuntimeError):
        config_mod._get_fernet()

    # ensure_default_users must be a no-op in production
    with SessionLocal() as db:
        auth_mod.ensure_default_users(db)


def test_p1_ephemeral_token_and_sqlite_wal():
    init_db()
    with engine.connect() as conn:
        mode = conn.exec_driver_sql("PRAGMA journal_mode;").scalar()
        assert str(mode).lower() == "wal"

    with TestClient(app) as client:
        res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert res.status_code == 200
        api_jwt = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {api_jwt}"}

        # Full 24h API JWT must be rejected in URL query string
        bad_q = client.get(f"/api/projects/1/export/hpp.xlsx?token={api_jwt}")
        assert bad_q.status_code == 401

        # Scoped 60s ephemeral token works in URL query string
        ephem = client.post("/api/auth/ephemeral-token", headers=headers)
        assert ephem.status_code == 200
        ephem_tok = ephem.json()["token"]
        assert ephem.json()["expires_in"] == 60

        ok_q = client.get(f"/api/projects/1/export/hpp.xlsx?token={ephem_tok}")
        assert ok_q.status_code == 200


def test_p2_decision_questions_thresholds_synced(monkeypatch):
    captured = {}

    class _FakeSettings:
        enable_llm_decision_audit = True

    def _fake_decision(_inp, questions):
        captured.update(questions)
        return {}

    monkeypatch.setattr(config_mod, "load_settings", lambda: _FakeSettings())
    monkeypatch.setattr(decision_engine, "call_gemini_decision_sync", _fake_decision)

    decision_engine.evaluate_process_rules(
        {"tds_ppm": 1500, "turbidity_ntu": 2.0, "iron_ppm": 0.08, "manganese_ppm": 0.01},
        {"feed_flow_m3h": 2.0, "product_flow_m3h": 1.0, "membrane_qty": 2, "pv_qty": 1, "elements_per_pv": 2},
        {"system_type": "BWRO", "capacity_m3_day": 24},
    )
    assert "10 NTU" in captured["sand_filter"]["instructions"]
    assert "0.1 ppm" in captured["manganese_filter"]["instructions"]
