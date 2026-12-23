-- ============================================================================
-- Camina TP + IA · Rate limiting durable para el servidor Flask
-- Proyecto: asifxzphtshiryikuxjy
--
-- Uso: aplicar este archivo completo en Supabase (MCP apply_migration/
-- execute_sql o SQL Editor). Es idempotente: se puede volver a ejecutar sin
-- duplicar datos ni objetos.
--
-- Privacidad y seguridad:
-- - La tabla public.rate_limits solo guarda claves seudonimizadas (hash HMAC
--   calculado en el servidor, nunca IPs ni identificadores en claro),
--   contadores de intentos y la ventana temporal de cada bucket.
-- - La tabla tiene RLS habilitado y NO se expone a anon/authenticated; solo se
--   puede operar a través de las funciones RPC public.demo_rate_limit_*.
-- - Las funciones son SECURITY DEFINER con search_path fijo y validan sus
--   entradas; la limpieza oportunista elimina filas con ventanas antiguas.
-- - El sufijo de tiempo del archivo mantiene el orden de aplicación después
--   del esquema base de la demo.
-- ============================================================================

-- 1) Tabla ----------------------------------------------------------------

create table if not exists public.rate_limits (
  bucket_key text primary key,
  window_start timestamptz not null default now(),
  hits integer not null default 0 check (hits >= 0)
);

create index if not exists rate_limits_window_idx on public.rate_limits (window_start);

-- 2) RLS y permisos de tablas: sin acceso directo para anon/authenticated -----

alter table public.rate_limits enable row level security;

revoke all on table public.rate_limits from public, anon, authenticated;

-- 3) Funciones RPC acotadas a la demo --------------------------------------

-- 3.6 Registrar un intento en la ventana actual del bucket (upsert atómico).
--     Devuelve allowed=true mientras hits <= limit (el intento número limit
--     se permite; el siguiente queda bloqueado).
create or replace function public.demo_rate_limit_hit(
  p_key text,
  p_limit integer,
  p_window_seconds integer
)
returns jsonb
language plpgsql
volatile
security definer
set search_path = public, pg_temp
as $$
declare
  v_key text := left(btrim(coalesce(p_key, '')), 200);
  v_limit integer := greatest(1, least(10000, coalesce(p_limit, 60)));
  v_window integer := greatest(1, least(86400, coalesce(p_window_seconds, 60)));
  v_now timestamptz := now();
  v_row public.rate_limits%rowtype;
begin
  if v_key = '' then
    raise exception using errcode = '22023', message = 'invalid key';
  end if;

  insert into public.rate_limits as rl (bucket_key, window_start, hits)
  values (v_key, v_now, 1)
  on conflict (bucket_key) do update
  set
    window_start = case
      when rl.window_start + make_interval(secs => v_window) <= v_now then v_now
      else rl.window_start
    end,
    hits = case
      when rl.window_start + make_interval(secs => v_window) <= v_now then 1
      else rl.hits + 1
    end
  returning * into v_row;

  -- Limpieza oportunista de buckets con ventanas antiguas (la fila recién
  -- tocada tiene window_start reciente y no se ve afectada).
  if random() < 0.02 then
    delete from public.rate_limits where window_start < v_now - interval '1 day';
  end if;

  return jsonb_build_object(
    'allowed', (v_row.hits <= v_limit),
    'limit', v_limit,
    'remaining', greatest(0, v_limit - v_row.hits),
    'reset_at', extract(epoch from (v_row.window_start + make_interval(secs => v_window)))::bigint,
    'retry_after', greatest(0, ceil(extract(epoch from (v_row.window_start + make_interval(secs => v_window) - v_now))))::integer
  );
end;
$$;

-- 3.7 Consultar el estado del bucket SIN incrementar ni crear la fila.
--     Se consulta antes de un intento: allowed=true si aún quedan intentos
--     disponibles (hits < limit).
create or replace function public.demo_rate_limit_status(
  p_key text,
  p_limit integer,
  p_window_seconds integer
)
returns jsonb
language plpgsql
stable
security definer
set search_path = public, pg_temp
as $$
declare
  v_key text := left(btrim(coalesce(p_key, '')), 200);
  v_limit integer := greatest(1, least(10000, coalesce(p_limit, 60)));
  v_window integer := greatest(1, least(86400, coalesce(p_window_seconds, 60)));
  v_now timestamptz := now();
  v_row public.rate_limits%rowtype;
begin
  if v_key = '' then
    raise exception using errcode = '22023', message = 'invalid key';
  end if;

  select * into v_row
  from public.rate_limits
  where bucket_key = v_key;

  if not found or v_row.window_start + make_interval(secs => v_window) <= v_now then
    return jsonb_build_object(
      'allowed', true,
      'limit', v_limit,
      'remaining', v_limit,
      'reset_at', extract(epoch from (v_now + make_interval(secs => v_window)))::bigint,
      'retry_after', 0
    );
  end if;

  return jsonb_build_object(
    'allowed', (v_row.hits < v_limit),
    'limit', v_limit,
    'remaining', greatest(0, v_limit - v_row.hits),
    'reset_at', extract(epoch from (v_row.window_start + make_interval(secs => v_window)))::bigint,
    'retry_after', greatest(0, ceil(extract(epoch from (v_row.window_start + make_interval(secs => v_window) - v_now))))::integer
  );
end;
$$;

-- 3.8 Reiniciar (eliminar) un bucket concreto.
create or replace function public.demo_rate_limit_reset(p_key text)
returns void
language plpgsql
volatile
security definer
set search_path = public, pg_temp
as $$
declare
  v_key text := left(btrim(coalesce(p_key, '')), 200);
begin
  if v_key = '' then
    raise exception using errcode = '22023', message = 'invalid key';
  end if;
  delete from public.rate_limits where bucket_key = v_key;
end;
$$;

-- 4) Permisos de ejecución: solo anon/service_role pueden llamar las RPC ------

revoke all on function public.demo_rate_limit_hit(text, integer, integer) from public, anon, authenticated;
revoke all on function public.demo_rate_limit_status(text, integer, integer) from public, anon, authenticated;
revoke all on function public.demo_rate_limit_reset(text) from public, anon, authenticated;

grant execute on function public.demo_rate_limit_hit(text, integer, integer) to anon, service_role;
grant execute on function public.demo_rate_limit_status(text, integer, integer) to anon, service_role;
grant execute on function public.demo_rate_limit_reset(text) to anon, service_role;

-- Refrescar la caché de PostgREST para que las RPC queden disponibles de inmediato.
notify pgrst, 'reload schema';
