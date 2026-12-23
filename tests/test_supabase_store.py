# -*- coding: utf-8 -*-
"""Pruebas del adaptador Supabase y de la selección de backend (sin red).

``requests.post`` se reemplaza por un doble para verificar el contrato RPC, los
encabezados (apikey/Bearer), el recorte de datos y que la anon key nunca llegue
al navegador. Ninguna prueba toca la base real de Supabase.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server  # noqa: E402
import supabase_store  # noqa: E402

SUPABASE_URL = "https://asifxzphtshiryikuxjy.supabase.co"
TEST_KEY = "anon-key-de-prueba-no-real"


class FakeResponse:
    def __init__(self, payload=None, status_code=200, text='{"ok":true}', error=None):
        self._payload = payload
        self.status_code = status_code
        self.text = text
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error

    def json(self):
        return self._payload


@pytest.fixture()
def supabase_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", TEST_KEY)
    yield


@pytest.fixture()
def rpc(monkeypatch):
    """Simula requests.post y registra cada llamada RPC."""
    calls: list[dict] = []
    responses: dict[str, FakeResponse] = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        for name, response in responses.items():
            if url.endswith("/rpc/" + name):
                return response
        return FakeResponse({})

    monkeypatch.setattr("requests.post", fake_post)
    return {"calls": calls, "responses": responses}


@pytest.fixture()
def client():
    server.app.config.update(TESTING=True)
    with server.app.test_client() as c:
        yield c


@pytest.fixture(autouse=True)
def admin_creds(monkeypatch):
    """Credenciales de admin de prueba y rate limit local limpio en cada prueba."""
    monkeypatch.setattr(server, "ADMIN_PIN", "clave-admin-de-prueba")
    monkeypatch.setattr(server, "ADMIN_SESSION_SECRET", "secreto-de-prueba-para-firmar-cookie")
    with server._local_rate_lock:
        server._local_rate_state.clear()
    yield
    with server._local_rate_lock:
        server._local_rate_state.clear()


def login_admin(client, pin="clave-admin-de-prueba"):
    return client.post("/api/admin/login", json={"pin": pin})


# --- Adaptador supabase_store -------------------------------------------------

def test_is_configured_lee_entorno(monkeypatch, supabase_env):
    assert supabase_store.is_configured() is True
    monkeypatch.delenv("SUPABASE_ANON_KEY")
    assert supabase_store.is_configured() is False


def test_create_interest_llama_rpc_y_normaliza(supabase_env, rpc):
    rpc["responses"]["demo_create_interest"] = FakeResponse({
        "id": 7,
        "specialty": "dibujo",
        "specialty_name": "Dibujo Técnico",
        "reason": "Me gusta la especialidad",
        "origin": "demo",
        "created_at": "2026-12-22T21:00:00Z",
    })
    result = supabase_store.create_interest("  Dibujo ", "  ME_GUSTA  ")
    assert result == {
        "id": 7,
        "specialty": "dibujo",
        "specialty_name": "Dibujo Técnico",
        "reason": "Me gusta la especialidad",
        "origin": "demo",
        "created_at": "2026-12-22T21:00:00Z",
    }
    call = rpc["calls"][0]
    assert call["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_create_interest"
    assert call["headers"]["apikey"] == TEST_KEY
    assert call["headers"]["Authorization"] == f"Bearer {TEST_KEY}"
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["timeout"] == supabase_store.TIMEOUT
    assert call["json"] == {
        "p_specialty": "dibujo",
        "p_reason": "Me gusta la especialidad",
        "p_origin": "demo",
    }


def test_create_interest_sin_motivo_guarda_vacio(supabase_env, rpc):
    rpc["responses"]["demo_create_interest"] = FakeResponse({
        "id": 8, "specialty": "grafica", "specialty_name": "Gráfica",
        "reason": "", "origin": "demo", "created_at": "2026-12-22T21:00:00Z",
    })
    result = supabase_store.create_interest("grafica", "")
    assert result["reason"] == ""
    assert rpc["calls"][0]["json"]["p_reason"] == ""


def test_create_interest_invalida_no_llama_red(supabase_env, rpc):
    assert supabase_store.create_interest("astronomia", "otra") is None
    assert supabase_store.create_interest("dibujo", "texto libre escrito por el estudiante") is None
    assert supabase_store.create_interest("dibujo", "me_gusta; drop table") is None
    assert rpc["calls"] == []


def test_create_interest_rpc_null_devuelve_none(supabase_env, rpc):
    rpc["responses"]["demo_create_interest"] = FakeResponse(None, text="null")
    assert supabase_store.create_interest("grafica", "otra") is None


def test_list_interests_limita_y_normaliza(supabase_env, rpc):
    rpc["responses"]["demo_list_interests"] = FakeResponse([
        {"id": 2, "specialty": "grafica", "reason": "diseño", "origin": "demo",
         "created_at": "2026-12-22T21:00:00Z"},
        {"id": 1, "specialty": "dibujo", "reason": "", "origin": "demo",
         "created_at": "2026-12-22T20:00:00Z"},
    ])
    items = supabase_store.list_interests(0)
    assert rpc["calls"][0]["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_list_interests"
    assert rpc["calls"][0]["json"] == {"p_limit": 1}
    assert [item["id"] for item in items] == [2, 1]
    assert items[0]["specialty_name"] == "Gráfica"
    assert items[1]["specialty_name"] == "Dibujo Técnico"

    supabase_store.list_interests(999)
    assert rpc["calls"][1]["json"] == {"p_limit": supabase_store.MAX_LIMIT}


def test_list_interests_respuesta_vacia(supabase_env, rpc):
    rpc["responses"]["demo_list_interests"] = FakeResponse([])
    assert supabase_store.list_interests(20) == []


def test_record_chat_event_llama_rpc_y_acepta_204(supabase_env, rpc):
    rpc["responses"]["demo_record_chat_event"] = FakeResponse(None, status_code=204, text="")
    supabase_store.record_chat_event("fallback", "api_error", -50)
    call = rpc["calls"][0]
    assert call["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_record_chat_event"
    assert call["json"] == {
        "p_source": "fallback",
        "p_reason": "api_error",
        "p_latency_ms": 0,
        "p_origin": "demo",
    }


def test_rate_limit_rpcs_llaman_endpoints_correctos(supabase_env, rpc):
    rpc["responses"]["demo_rate_limit_hit"] = FakeResponse({
        "allowed": True, "limit": 20, "remaining": 19, "reset_at": 1700000000, "retry_after": 0,
    })
    state = supabase_store.hit_rate_limit("chat:abc", 20, 600)
    assert state["allowed"] is True
    assert state["remaining"] == 19
    call = rpc["calls"][0]
    assert call["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_rate_limit_hit"
    assert call["json"] == {"p_key": "chat:abc", "p_limit": 20, "p_window_seconds": 600}
    assert call["headers"]["apikey"] == TEST_KEY

    rpc["responses"]["demo_rate_limit_status"] = FakeResponse({
        "allowed": False, "limit": 8, "remaining": 0, "reset_at": 1700000900, "retry_after": 300,
    })
    status = supabase_store.peek_rate_limit("login:abc", 8, 900)
    assert status["allowed"] is False
    assert rpc["calls"][1]["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_rate_limit_status"
    assert rpc["calls"][1]["json"] == {"p_key": "login:abc", "p_limit": 8, "p_window_seconds": 900}

    rpc["responses"]["demo_rate_limit_reset"] = FakeResponse(None, status_code=204, text="")
    supabase_store.reset_rate_limit("login:abc")
    assert rpc["calls"][2]["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_rate_limit_reset"
    assert rpc["calls"][2]["json"] == {"p_key": "login:abc"}


def test_rate_limit_respuesta_invalida_devuelve_none(supabase_env, rpc):
    # El doble devuelve {} por defecto: el servidor cae a su limitador local.
    assert supabase_store.hit_rate_limit("chat:abc", 20, 600) is None
    assert supabase_store.peek_rate_limit("login:abc", 8, 900) is None


def test_get_metrics_devuelve_json_de_la_rpc(supabase_env, rpc):
    payload = {
        "interests": {"total": 0, "by_specialty": [], "by_origin": {}, "last_created_at": None},
        "chat": {
            "total": 12, "gemini": 10, "fallback": 2, "fallback_reasons": {"api_error": 2},
            "by_origin": {"bateria_15-12": 12}, "avg_latency_ms": 6084,
            "min_latency_ms": 1266, "max_latency_ms": 25343,
        },
    }
    rpc["responses"]["demo_metrics"] = FakeResponse(payload)
    metrics = supabase_store.get_metrics()
    assert metrics["chat"]["total"] == 12
    assert metrics["chat"]["avg_latency_ms"] == 6084
    assert "generated_at" in metrics
    assert rpc["calls"][0]["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_metrics"
    assert rpc["calls"][0]["json"] == {}


def test_import_battery_envia_solo_resumen_sin_preguntas_ni_respuestas(supabase_env, rpc):
    rpc["responses"]["demo_import_battery"] = FakeResponse({
        "imported": 12, "origin": "bateria_15-12", "created_at": "2026-12-15T14:32:03Z",
    })
    json_path = ROOT / "evidencia" / "bateria_gemini.json"
    result = supabase_store.import_battery(json_path)
    assert result == {
        "imported": 12,
        "origin": "bateria_15-12",
        "created_at": "2026-12-15T14:32:03",
    }
    call = rpc["calls"][0]
    assert call["url"] == SUPABASE_URL + "/rest/v1/rpc/demo_import_battery"
    payload = call["json"]
    assert payload["p_origin"] == "bateria_15-12"
    assert payload["p_created_at"].startswith("2026-12-15T14:32:03")
    assert len(payload["p_events"]) == 12
    assert all(set(event) == {"fuente", "motivo", "latencia_ms"} for event in payload["p_events"])
    flat = json.dumps(payload, ensure_ascii=False)
    assert "pregunta" not in flat
    assert "respuesta" not in flat


def test_rpc_sin_configuracion_falla_sin_red(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)

    def boom(*args, **kwargs):
        raise AssertionError("no debió llamar a la red")

    monkeypatch.setattr("requests.post", boom)
    with pytest.raises(RuntimeError):
        supabase_store.get_metrics()


def test_error_http_se_propaga_sin_exponer_clave(supabase_env, rpc):
    rpc["responses"]["demo_metrics"] = FakeResponse(
        None, status_code=500, text="", error=RuntimeError("HTTP 500")
    )
    with pytest.raises(RuntimeError) as exc_info:
        supabase_store.get_metrics()
    assert "HTTP 500" in str(exc_info.value)
    assert TEST_KEY not in str(exc_info.value)


# --- Flask con Supabase simulado ---------------------------------------------

def test_endpoints_sin_credenciales_supabase_devuelven_db_error(client, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.setattr(server, "store", supabase_store)

    def boom(*args, **kwargs):
        raise AssertionError("no debió llamar a la red sin credenciales")

    monkeypatch.setattr("requests.post", boom)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json() == {"ok": True, "ai_enabled": bool(server.GEMINI_API_KEY)}
    # El login no depende de Supabase (cae al rate limit local si la RPC falla).
    assert login_admin(client).status_code == 200
    r1 = client.post("/api/interests", json={"specialty": "dibujo", "reason": "otra"})
    assert r1.status_code == 500 and r1.get_json() == {"ok": False, "error": "db_error"}
    r2 = client.get("/api/interests")
    assert r2.status_code == 500 and r2.get_json() == {"ok": False, "error": "db_error"}
    r3 = client.get("/api/metrics")
    assert r3.status_code == 500 and r3.get_json() == {"ok": False, "error": "db_error"}


def test_endpoints_flask_con_supabase_simulado(client, monkeypatch, supabase_env, rpc):
    monkeypatch.setattr(server, "store", supabase_store)
    rpc["responses"]["demo_create_interest"] = FakeResponse({
        "id": 3,
        "specialty": "dibujo",
        "specialty_name": "Dibujo Técnico",
        "reason": "Me gusta la especialidad",
        "origin": "demo",
        "created_at": "2026-12-22T21:00:00Z",
    })
    rpc["responses"]["demo_metrics"] = FakeResponse({
        "generated_at": "2026-12-22T21:00:00Z",
        "interests": {
            "total": 1,
            "by_specialty": [{"key": "dibujo", "name": "Dibujo Técnico", "count": 1}],
            "by_origin": {"demo": 1},
            "last_created_at": "2026-12-22T21:00:00Z",
        },
        "chat": {
            "total": 12, "gemini": 10, "fallback": 2, "fallback_reasons": {"api_error": 2},
            "by_origin": {"bateria_15-12": 12}, "avg_latency_ms": 6084,
            "min_latency_ms": 1266, "max_latency_ms": 25343,
        },
    })

    r = client.post("/api/interests", json={"specialty": "dibujo", "reason": "me_gusta"})
    assert r.status_code == 201
    assert r.get_json()["interest"]["id"] == 3
    assert TEST_KEY not in r.get_data(as_text=True)
    create_calls = [c for c in rpc["calls"] if c["url"].endswith("/rpc/demo_create_interest")]
    assert len(create_calls) == 1
    assert create_calls[0]["headers"]["apikey"] == TEST_KEY
    assert create_calls[0]["json"]["p_reason"] == "Me gusta la especialidad"

    # /api/health ya no expone backend; /api/metrics exige sesión de admin.
    health = client.get("/api/health").get_json()
    assert health == {"ok": True, "ai_enabled": bool(server.GEMINI_API_KEY)}
    assert client.get("/api/metrics").status_code == 401
    assert client.get("/admin").status_code == 302

    assert login_admin(client).status_code == 200
    metrics_res = client.get("/api/metrics")
    metrics = metrics_res.get_json()
    assert metrics["ok"] is True
    assert metrics["backend"] == "supabase"
    assert metrics["chat"]["total"] == 12
    assert metrics["chat"]["avg_latency_ms"] == 6084
    assert TEST_KEY not in metrics_res.get_data(as_text=True)
    admin_html = client.get("/admin").get_data(as_text=True)
    assert 'id="dashboard"' in admin_html
    assert TEST_KEY not in admin_html


def test_chat_no_se_rompe_si_falla_supabase(client, monkeypatch, supabase_env, rpc):
    monkeypatch.setattr(server, "store", supabase_store)
    monkeypatch.setattr(server, "GEMINI_API_KEY", "")
    rpc["responses"]["demo_record_chat_event"] = FakeResponse(
        None, status_code=500, text="", error=RuntimeError("HTTP 500")
    )
    r = client.post("/api/chat", json={"message": "hola"})
    assert r.status_code == 200
    assert r.get_json()["source"] == "fallback"
    assert r.get_json()["reason"] == "no_api_key"
