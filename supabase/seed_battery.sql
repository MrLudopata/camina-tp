-- ============================================================================
-- Camina TP + IA · Carga inicial idempotente de los 12 eventos reales de la batería Gemini
-- Generado desde ES3/plataforma_camina_tp/evidencia/bateria_gemini.json (fecha 2026-12-15 14:32:03).
-- Solo contiene fuente, motivo y latencia de cada consulta (no preguntas ni respuestas).
-- Uso: aplicar después de supabase/schema.sql. Se puede reejecutar: reemplaza el origen
--      'bateria_15-12' sin duplicar eventos.
-- ============================================================================

select public.demo_import_battery(
  $json$[{"fuente":"gemini","motivo":null,"latencia_ms":3026},{"fuente":"gemini","motivo":null,"latencia_ms":2294},{"fuente":"gemini","motivo":null,"latencia_ms":7709},{"fuente":"gemini","motivo":null,"latencia_ms":2138},{"fuente":"gemini","motivo":null,"latencia_ms":6428},{"fuente":"fallback","motivo":"api_error","latencia_ms":25343},{"fuente":"fallback","motivo":"api_error","latencia_ms":1266},{"fuente":"gemini","motivo":null,"latencia_ms":2139},{"fuente":"gemini","motivo":null,"latencia_ms":12459},{"fuente":"gemini","motivo":null,"latencia_ms":2529},{"fuente":"gemini","motivo":null,"latencia_ms":2119},{"fuente":"gemini","motivo":null,"latencia_ms":5561}]$json$::jsonb,
  '2026-12-15T14:32:03+00:00'::timestamptz,
  'bateria_15-12'
);

-- Verificación esperada tras la carga: 12 eventos, 10 gemini, 2 fallback (api_error),
-- latencia promedio 6084 ms, mínima 1266 ms, máxima 25343 ms, 0 intereses.
select public.demo_metrics();
