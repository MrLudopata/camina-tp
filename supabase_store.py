# -*- coding: utf-8 -*-
"""Persistencia en Supabase (PostgreSQL + PostgREST) para la demo de Camina TP + IA.

Ejecuta las funciones RPC ``public.demo_*`` definidas en ``supabase/schema.sql``
a través de la API REST de Supabase. Las tablas tienen RLS y no se acceden
directamente: solo se llaman funciones ``security definer`` acotadas a la demo.
Es el único backend de la aplicación.

Variables de entorno (solo en el servidor, nunca en el navegador):
- ``SUPABASE_URL``: https://<proyecto>.supabase.co
- ``SUPABASE_ANON_KEY``: clave pública (anon/publishable) del proyecto

La clave nunca se registra en logs ni se devuelve en respuestas de error.
Si faltan las variables, ``is_configured()`` devuelve False y cualquier RPC
lanza RuntimeError (la API Flask responde ``db_error`` sin filtrar detalles).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

SPECIALTIES: list[tuple[str, str]] = [
    ("mecanica", "Mecánica Automotriz"),
    ("refrigeracion", "Refrigeración y Climatización"),
    ("dibujo", "Dibujo Técnico"),
    ("administracion", "Administración con mención en Logística"),
    ("grafica", "Gráfica"),
]
SPECIALTY_NAMES = dict(SPECIALTIES)
MAX_REASON = 300
MAX_LIMIT = 50
BATTERY_ORIGIN = "bateria_15-12"
TIMEOUT = 10


def _config() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    return url, key


def is_configured() -> bool:
    """Indica si hay URL y anon key de Supabase definidas en el entorno."""
    url, key = _config()
    return bool(url and key)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _post_rpc(function_name: str, payload: dict[str, Any]) -> Any:
    """Llama a una función RPC de PostgREST y devuelve la respuesta HTTP validada."""
    url, key = _config()
    if not url or not key:
        raise RuntimeError("Supabase no configurado: faltan SUPABASE_URL y/o SUPABASE_ANON_KEY")
    endpoint = f"{url}/rest/v1/rpc/{function_name}"
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    response = requests.post(endpoint, json=payload, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()
    return response


def _json_body(response: Any) -> Any:
    """Extrae el JSON de una respuesta RPC; las funciones void (204) devuelven None."""
    status_code = getattr(response, "status_code", None)
    if status_code == 204:
        return None
    text = getattr(response, "text", None)
    if text is not None and not str(text).strip():
        return None
    return response.json()


def _normalize_interest(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    specialty = str(item.get("specialty", ""))
    raw_id = item.get("id")
    try:
        interest_id: Any = int(raw_id)
    except (TypeError, ValueError):
        interest_id = raw_id
    created_at = item.get("created_at")
    return {
        "id": interest_id,
        "specialty": specialty,
        "specialty_name": item.get("specialty_name") or SPECIALTY_NAMES.get(specialty, specialty),
        "reason": str(item.get("reason") or ""),
        "origin": str(item.get("origin") or "demo"),
        "created_at": str(created_at) if created_at is not None else "",
    }


def record_chat_event(source: str, reason: str | None, latency_ms: int, origin: str = "demo") -> None:
    """Registra el resultado de una consulta al chat (sin el texto del mensaje)."""
    latency = max(0, int(latency_ms))
    _post_rpc(
        "demo_record_chat_event",
        {
            "p_source": source,
            "p_reason": reason,
            "p_latency_ms": latency,
            "p_origin": origin,
        },
    )


def create_interest(specialty: str, reason: str = "", origin: str = "demo") -> dict[str, Any] | None:
    """Registra un interés si la especialidad es una de las cinco del liceo.

    Devuelve el registro creado o None si la especialidad no es válida.
    """
    key = str(specialty or "").strip().lower()
    if key not in SPECIALTY_NAMES:
        return None
    clean_reason = " ".join(str(reason or "").split())[:MAX_REASON]
    response = _post_rpc(
        "demo_create_interest",
        {"p_specialty": key, "p_reason": clean_reason, "p_origin": origin},
    )
    return _normalize_interest(_json_body(response))


def list_interests(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(MAX_LIMIT, int(limit)))
    response = _post_rpc("demo_list_interests", {"p_limit": limit})
    data = _json_body(response)
    if not isinstance(data, list):
        return []
    items = [_normalize_interest(item) for item in data]
    return [item for item in items if item is not None]


def get_metrics() -> dict[str, Any]:
    """Agregados para el panel: intereses por especialidad y resultados del chat."""
    response = _post_rpc("demo_metrics", {})
    data = _json_body(response)
    if not isinstance(data, dict):
        raise RuntimeError("Respuesta inesperada de la función demo_metrics")
    data.setdefault("generated_at", _now())
    return data


def import_battery(json_path: str | Path) -> dict[str, Any]:
    """Importa los eventos reales de la batería Gemini de forma idempotente.

    Solo envía fuente, motivo y latencia (nunca preguntas ni respuestas).
    Reemplaza los eventos con origen ``bateria_15-12`` en Supabase.
    """
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    raw_created_at = str(data.get("fecha", "")).replace(" ", "T") or _now()
    rows = data.get("resultados", []) or []
    events = [
        {
            "fuente": str(item.get("fuente", "fallback")),
            "motivo": item.get("motivo"),
            "latencia_ms": int(item.get("latencia_ms", 0)),
        }
        for item in rows
        if isinstance(item, dict)
    ]
    try:
        stamp = datetime.fromisoformat(raw_created_at)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        created_param = stamp.isoformat()
    except ValueError:
        created_param = _now()
    response = _post_rpc(
        "demo_import_battery",
        {"p_events": events, "p_created_at": created_param, "p_origin": BATTERY_ORIGIN},
    )
    result = _json_body(response)
    imported = len(events)
    if isinstance(result, dict) and result.get("imported") is not None:
        imported = int(result["imported"])
    return {"imported": imported, "origin": BATTERY_ORIGIN, "created_at": raw_created_at}
