# -*- coding: utf-8 -*-
"""Importa a Supabase los 12 eventos reales de la batería Gemini (15-12-2026).

Uso:
    python importar_bateria.py [ruta_json]

Usa Supabase (PostgreSQL) a través de la función RPC ``demo_import_battery``.
Requiere ``SUPABASE_URL`` y ``SUPABASE_ANON_KEY`` en ``.env`` o en el entorno.

Solo copia fuente (gemini/fallback), motivo, latencia y fecha; no copia preguntas ni
respuestas. Es idempotente: reemplaza los eventos con origen "bateria_15-12".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import server  # noqa: E402  (carga .env y expone el store de Supabase)
import supabase_store  # noqa: E402


def _default_json() -> Path:
    candidates = [
        BASE_DIR / "evidencia" / "bateria_gemini.json",
        BASE_DIR.parents[1] / "ES4" / "evidencia" / "bateria_gemini.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else _default_json()
    if not path.exists():
        raise SystemExit(f"No se encontró el JSON de la batería: {path}")
    if not supabase_store.is_configured():
        raise SystemExit("Faltan SUPABASE_URL y/o SUPABASE_ANON_KEY en .env o en el entorno")
    store = server.store
    result = store.import_battery(path)
    metrics = store.get_metrics()
    print(f"Batería importada: {result['imported']} eventos de {path.name} (origen {result['origin']})")
    print("Base: Supabase (PostgreSQL) vía RPC demo_import_battery")
    print("Chat:", json.dumps(metrics["chat"], ensure_ascii=False))
    print("Intereses:", json.dumps(metrics["interests"], ensure_ascii=False))


if __name__ == "__main__":
    main()
