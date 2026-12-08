from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import RuntimeSettings
from app.database import init_db
from app.main import app
from app.services import camoufox_agent, copilot


class _FakeLocator:
    def __init__(self) -> None:
        self.first = self

    async def count(self) -> int:
        return 1

    async def fill(self, value: str, timeout: int = 8000) -> None:
        self.last_fill = value

    async def press(self, key: str, timeout: int = 8000) -> None:
        self.last_press = key

    async def click(self, timeout: int = 8000) -> None:
        return None


class _FakeMouse:
    async def wheel(self, dx: int, dy: int) -> None:
        return None


class _FakePage:
    def __init__(self, pages_by_url: dict[str, dict]) -> None:
        self.pages_by_url = pages_by_url
        self.url = ""
        self.mouse = _FakeMouse()
        self.visited: list[str] = []

    async def goto(self, url: str, wait_until: str = "domcontentloaded", timeout: int = 20000) -> None:
        self.url = url
        self.visited.append(url)

    async def evaluate(self, _script: str):
        for prefix, payload in self.pages_by_url.items():
            if self.url.startswith(prefix):
                return payload
        return {
            "url": self.url,
            "title": "Empty",
            "text_excerpt": "",
            "inputs": [],
            "links": [],
        }

    def locator(self, _selector: str):
        return _FakeLocator()

    def get_by_text(self, _text: str, exact: bool = False):
        return _FakeLocator()

    async def screenshot(self, type: str = "png", full_page: bool = False) -> bytes:
        return b"\x89PNG\r\n\x1a\nfakepng"


class _FakeBrowser:
    def __init__(self, page: _FakePage) -> None:
        self.page = page

    async def new_page(self) -> _FakePage:
        return self.page


class _FakeBrowserContext:
    def __init__(self, page: _FakePage) -> None:
        self.page = page

    async def __aenter__(self) -> _FakeBrowser:
        return _FakeBrowser(self.page)

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


def test_ssrf_guard_blocks_private_and_local_targets():
    for bad in (
        "http://127.0.0.1:8000/api/settings",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://backend:8000/api/health",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://192.168.1.10/login",
    ):
        with pytest.raises(ValueError):
            camoufox_agent._validate_public_http_url(bad, resolve_dns=False)

    ok_url = camoufox_agent._validate_public_http_url("https://www.indotrading.com/search?q=sensor", resolve_dns=False)
    assert ok_url.startswith("https://www.indotrading.com")


@pytest.mark.asyncio
async def test_camoufox_llm_controller_loop_antibot_and_anti_hallucination(monkeypatch):
    monkeypatch.setattr(camoufox_agent, "_validate_public_http_url", lambda u, resolve_dns=True: u)
    monkeypatch.setattr(
        camoufox_agent,
        "load_settings",
        lambda: RuntimeSettings(
            openrouter_api_key="test-key",
            camoufox_enabled=True,
            camoufox_max_steps=6,
            camoufox_timeout_seconds=30,
        ),
    )

    pages = {
        "https://html.duckduckgo.com": {
            "url": "https://html.duckduckgo.com/html/?q=turbidity+sensor+4-20mA",
            "title": "DuckDuckGo Search",
            "text_excerpt": "Hasil: Sensor Turbidity RS485 di Indotrading & Supplier",
            "inputs": [],
            "links": [
                {
                    "text": "Captcha Protected Marketplace",
                    "href": "https://blocked-site.example/item1",
                    "snippet": "Check product",
                },
                {
                    "text": "Inline Turbidity Sensor RS485 4-20mA Supmea",
                    "href": "https://supplier-air.example/turbidity-rs485",
                    "snippet": "Inline Turbidity Sensor RS485 4-20mA Rp 4.850.000 Jakarta",
                },
            ],
        },
        "https://blocked-site.example": {
            "url": "https://blocked-site.example/item1",
            "title": "Attention Required! | Cloudflare",
            "text_excerpt": "Please verify you are human cf-turnstile challenge",
            "inputs": [],
            "links": [],
        },
        "https://supplier-air.example": {
            "url": "https://supplier-air.example/turbidity-rs485",
            "title": "Inline Turbidity Sensor Supmea SUP-PTU 4-20mA",
            "text_excerpt": "Supmea SUP-PTU Inline Turbidity Sensor RS485 4-20mA IP68 Harga Rp 4.850.000 ready stock Surabaya",
            "inputs": [],
            "links": [
                {
                    "text": "Supmea SUP-PTU Inline Turbidity Sensor 4-20mA",
                    "href": "https://supplier-air.example/turbidity-rs485",
                    "snippet": "Supmea SUP-PTU Harga Rp 4.850.000",
                }
            ],
        },
    }
    fake_page = _FakePage(pages)
    monkeypatch.setattr(camoufox_agent, "_create_camoufox_browser", lambda **kwargs: _FakeBrowserContext(fake_page))

    llm_turns = iter(
        [
            {"action": "web_search", "query": "turbidity sensor 4-20mA", "source_hint": "general"},
            {"action": "navigate", "url": "https://blocked-site.example/item1"},
            {"action": "navigate", "url": "https://supplier-air.example/turbidity-rs485"},
            {
                "action": "finish",
                "summary": "Ditemukan Inline Turbidity Sensor non-katalog Supmea SUP-PTU.",
                "candidates": [
                    {
                        "title": "Supmea SUP-PTU Inline Turbidity Sensor RS485 4-20mA",
                        "price": 4850000,
                        "store_name": "PT Supplier Air Nusantara",
                        "location": "Surabaya",
                        "url": "https://supplier-air.example/turbidity-rs485",
                        "source_domain": "supplier-air.example",
                        "specs_summary": "Output 4-20mA + RS485 Modbus, IP68",
                    },
                    {
                        "title": "Sensor Fiktif Harga Halusinasi",
                        "price": 9999999,
                        "store_name": "Toko Halusinasi",
                        "location": "Jakarta",
                        "url": "https://fake-never-visited.example/item",
                        "source_domain": "fake-never-visited.example",
                    },
                ],
            },
        ]
    )

    async def _fake_llm(*args, **kwargs):
        return next(llm_turns)

    monkeypatch.setattr(camoufox_agent, "call_llm_json", _fake_llm)

    from app.database import SessionLocal

    init_db()
    db = SessionLocal()
    try:
        res = await camoufox_agent.run_camoufox_crawl_agent(
            db,
            query="inline turbidity sensor 4-20mA RS485",
            specs_context="Proyek BWRO 50 CMD",
        )
        assert "blocked-site.example" in res.blocked_domains
        assert any(s.status == "BLOCKED_BY_ANTIBOT" for s in res.crawl_steps)
        assert len(res.candidates) == 1
        assert res.candidates[0].title == "Supmea SUP-PTU Inline Turbidity Sensor RS485 4-20mA"
        assert res.candidates[0].price == 4850000
        assert res.candidates[0].source_method == "CAMOUFOX_LLM"
        assert res.candidates[0].url == "https://supplier-air.example/turbidity-rs485"
    finally:
        db.close()


def test_pricing_crawl_and_copilot_non_catalog_preview_apply(monkeypatch):
    from app.schemas import CrawlTraceStep, MarketplaceCandidate, MarketplaceSearchResponse

    init_db()
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        crawl_calls = {"count": 0}

        async def _mock_crawl(db, *, query, specs_context=None, source_preference="auto", max_steps=None):
            crawl_calls["count"] += 1
            return MarketplaceSearchResponse(
                query_used=query,
                tier_used=1,
                from_cache=False,
                candidates=[
                    MarketplaceCandidate(
                        title="Supmea Inline Turbidity Sensor SUP-PTU RS485 4-20mA",
                        price=4850000.0,
                        store_name="Supplier Instrument Surabaya",
                        location="Surabaya",
                        url="https://supplier-air.example/turbidity-rs485",
                        source_domain="supplier-air.example",
                        tier=1,
                        relevance_score=0.95,
                        specs_summary="4-20mA + RS485",
                        source_method="CAMOUFOX_LLM",
                    )
                ],
                or_equal_substitutes=[],
                crawl_steps=[
                    CrawlTraceStep(
                        step=1,
                        action="web_search",
                        target="https://html.duckduckgo.com",
                        status="OK",
                        detail="Search finished",
                    ),
                    CrawlTraceStep(
                        step=2,
                        action="finish",
                        target="1",
                        status="DONE",
                        detail="Extracted Supmea SUP-PTU",
                    ),
                ],
                agent_summary="Berhasil menemukan 1 kandidat sensor non-katalog.",
            )

        monkeypatch.setattr("app.routers.pricing.run_camoufox_crawl_agent", _mock_crawl)
        monkeypatch.setattr("app.services.copilot.run_camoufox_crawl_agent", _mock_crawl)

        crawl_res = client.post(
            "/api/pricing/crawl",
            json={"query": "inline turbidity sensor 4-20mA", "source_preference": "auto"},
            headers=headers,
        )
        assert crawl_res.status_code == 200, crawl_res.text
        cjson = crawl_res.json()
        assert cjson["candidates"][0]["source_method"] == "CAMOUFOX_LLM"
        assert len(cjson["crawl_steps"]) == 2
        assert crawl_calls["count"] == 1

        created = client.post(
            "/api/projects",
            json={
                "proposal_no": "TEST/CAMOUFOX/001",
                "client_name": "PT Test Camoufox NonCatalog",
                "system_type": "BWRO",
                "capacity_m3_day": 24.0,
                "raw_tds_ppm": 1500.0,
                "data_verified_by_engineer": True,
                "auto_generate_bom": True,
            },
            headers=headers,
        )
        assert created.status_code == 200, created.text
        pid = created.json()["id"]

        try:
            async def _mock_copilot_llm(*args, **kwargs):
                return {
                    "upgrade_ss316": False,
                    "downgrade_ss304": False,
                    "toggle_modules": {},
                    "include_distribution_system": None,
                    "markup_material": None,
                    "markup_labor": None,
                    "webscrape_search": {
                        "needed": True,
                        "query": "inline turbidity sensor 4-20mA RS485",
                        "target_category_code": "15_INSTRUMENT_VALVE",
                        "qty": 1,
                        "unit": "unit",
                        "action_mode": "add_new",
                        "target_keyword": None,
                    },
                }

            monkeypatch.setattr(copilot, "call_llm_json", _mock_copilot_llm)

            prev = client.post(
                f"/api/projects/{pid}/copilot",
                json={"instruction": "Cari di web inline turbidity sensor 4-20mA RS485", "dry_run": True},
                headers=headers,
            )
            assert prev.status_code == 200, prev.text
            pjson = prev.json()
            assert pjson["requires_confirmation"] is True
            assert pjson["crawl_plan_id"]
            assert len(pjson["crawl_steps"]) == 2
            assert pjson["diff_items"][0]["action"] == "ADD_CRAWLED_ITEM"
            assert pjson["diff_items"][0]["source_url"] == "https://supplier-air.example/turbidity-rs485"
            assert crawl_calls["count"] == 2

            applied = client.post(
                f"/api/projects/{pid}/copilot",
                json={
                    "instruction": "Cari di web inline turbidity sensor 4-20mA RS485",
                    "dry_run": False,
                    "crawl_plan_id": pjson["crawl_plan_id"],
                },
                headers=headers,
            )
            assert applied.status_code == 200, applied.text
            assert crawl_calls["count"] == 2
            names = [b["item_name"] for b in applied.json()["project"]["bom_items"]]
            assert "Supmea Inline Turbidity Sensor SUP-PTU RS485 4-20mA" in names
        finally:
            client.delete(f"/api/projects/{pid}", headers=headers)