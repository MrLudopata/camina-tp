-- ============================================================================
-- Camina TP + IA · Esquema Supabase (PostgreSQL) para la demo sin datos personales
-- Proyecto: asifxzphtshiryikuxjy
--
-- Uso: aplicar este archivo completo en Supabase (MCP apply_migration/execute_sql
-- o SQL Editor). Es idempotente: se puede volver a ejecutar sin duplicar datos.
--
-- Seguridad:
-- - Las tablas tienen RLS habilitado y NO se exponen a anon/authenticated.
-- - El servidor Flask usa la anon key (solo en .env del servidor, nunca en el
--   navegador) para llamar únicamente a las funciones RPC public.demo_*.
-- - Las funciones son SECURITY DEFINER con search_path fijo y validan sus
--   entradas; no guardan nombres, RUT, correos, IP ni texto de mensajes.
-- - La tabla rate_limits solo contiene claves seudonimizadas (hash HMAC
--   calculado en el servidor), contadores y ventanas temporales; nunca IPs
--   ni identificadores en claro.
-- ============================================================================

-- 1) Tablas ----------------------------------------------------------------

create table if not exists public.interests (
  id bigint generated always as identity primary key,
  specialty text not null check (specialty in ('mecanica', 'refrigeracion', 'dibujo', 'administracion', 'grafica')),
  reason text not null default '' check (char_length(reason) <= 300),
  origin text not null default 'demo',
  created_at timestamptz not null default now()
);

create table if not exists public.chat_events (
  id bigint generated always as identity primary key,
  source text not null check (source in ('gemini', 'fallback')),
  reason text,
  latency_ms integer not null default 0 check (latency_ms >= 0),
  origin text not null default 'demo',
  created_at timestamptz not null default now()
);

create table if not exists public.rate_limits (
  bucket_key text primary key,
  window_start timestamptz not null default now(),
  hits integer not null default 0 check (hits >= 0)
);

create index if not exists interests_created_idx on public.interests (created_at desc);
create index if not exists interests_specialty_idx on public.interests (specialty);
create index if not exists chat_events_created_idx on public.chat_events (created_at desc);
create index if not exists rate_limits_window_idx on public.rate_limits (window_start);

-- 2) RLS y permisos de tablas: sin acceso directo para anon/authenticated -----

alter table public.interests enable row level security;
alter table public.chat_events enable row level security;
alter table public.rate_limits enable row level security;

revoke all on table public.interests from public, anon, authenticated;
revoke all on table public.chat_events from public, anon, authenticated;
revoke all on table public.rate_limits from public, anon, authenticated;

-- 3) Funciones RPC acotadas a la demo --------------------------------------

-- 3.1 Registrar un interés (devuelve null si la especialidad no es válida).
create or replace function public.demo_create_interest(
  p_specialty text,
  p_reason text default '',
  p_origin text default 'demo'
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_key text := lower(btrim(coalesce(p_specialty, '')));
  v_reason text;
  v_origin text;
  v_row public.interests%rowtype;
begin
  if v_key not in ('mecanica', 'refrigeracion', 'dibujo', 'administracion', 'grafica') then
    return null;
  end if;
  v_reason := left(regexp_replace(btrim(coalesce(p_reason, '')), '\s+', ' ', 'g'), 300);
  v_origin := left(coalesce(nullif(btrim(coalesce(p_origin, '')), ''), 'demo'), 64);
  insert into public.interests (specialty, reason, origin)
  values (v_key, v_reason, v_origin)
  returning * into v_row;
  return jsonb_build_object(
    'id', v_row.id,
    'specialty', v_row.specialty,
    'specialty_name', case v_row.specialty
      when 'mecanica' then 'Mecánica Automotriz'
      when 'refrigeracion' then 'Refrigeración y Climatización'
      when 'dibujo' then 'Dibujo Técnico'
      when 'administracion' then 'Administración con mención en Logística'
      when 'grafica' then 'Gráfica'
      else v_row.specialty
    end,
    'reason', v_row.reason,
    'origin', v_row.origin,
    'created_at', to_char(v_row.created_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
  );
end;
$$;

-- 3.2 Listar los últimos intereses (más recientes primero, límite 1..50).
create or replace function public.demo_list_interests(p_limit integer default 20)
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  with limited as (
    select id, specialty, reason, origin, created_at
    from public.interests
    order by id desc
    limit greatest(1, least(50, coalesce(p_limit, 20)))
  )
  select coalesce(
    jsonb_agg(
      jsonb_build_object(
        'id', id,
        'specialty', specialty,
        'specialty_name', case specialty
          when 'mecanica' then 'Mecánica Automotriz'
          when 'refrigeracion' then 'Refrigeración y Climatización'
          when 'dibujo' then 'Dibujo Técnico'
          when 'administracion' then 'Administración con mención en Logística'
          when 'grafica' then 'Gráfica'
          else specialty
        end,
        'reason', reason,
        'origin', origin,
        'created_at', to_char(created_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
      )
      order by id desc
    ),
    '[]'::jsonb
  )
  from limited;
$$;

-- 3.3 Métricas del panel con la forma que consume /api/metrics.
create or replace function public.demo_metrics()
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  with specialties(key, name, ord) as (
    values
      ('mecanica', 'Mecánica Automotriz', 1),
      ('refrigeracion', 'Refrigeración y Climatización', 2),
      ('dibujo', 'Dibujo Técnico', 3),
      ('administracion', 'Administración con mención en Logística', 4),
      ('grafica', 'Gráfica', 5)
  ),
  interest_counts as (
    select specialty, count(*)::int as n
    from public.interests
    group by specialty
  ),
  interest_origins as (
    select origin, count(*)::int as n
    from public.interests
    group by origin
  ),
  chat as (
    select
      count(*)::int as total,
      (count(*) filter (where source = 'gemini'))::int as gemini,
      (count(*) filter (where source = 'fallback'))::int as fallback,
      round(avg(latency_ms))::int as avg_ms,
      min(latency_ms)::int as min_ms,
      max(latency_ms)::int as max_ms
    from public.chat_events
  ),
  fallback_reasons as (
    select coalesce(nullif(reason, ''), 'sin_detalle') as reason, count(*)::int as n
    from public.chat_events
    where source = 'fallback'
    group by 1
  ),
  chat_origins as (
    select origin, count(*)::int as n
    from public.chat_events
    group by origin
  )
  select jsonb_build_object(
    'generated_at', to_char(now() at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
    'interests', jsonb_build_object(
      'total', (select count(*)::int from public.interests),
      'by_specialty', (
        select coalesce(
          jsonb_agg(
            jsonb_build_object('key', s.key, 'name', s.name, 'count', coalesce(ic.n, 0))
            order by s.ord
          ),
          '[]'::jsonb
        )
        from specialties s
        left join interest_counts ic on ic.specialty = s.key
      ),
      'by_origin', (
        select coalesce(jsonb_object_agg(origin, n), '{}'::jsonb) from interest_origins
      ),
      'last_created_at', (
        select to_char(max(created_at) at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
        from public.interests
      )
    ),
    'chat', jsonb_build_object(
      'total', (select total from chat),
      'gemini', (select gemini from chat),
      'fallback', (select fallback from chat),
      'fallback_reasons', (
        select coalesce(jsonb_object_agg(reason, n), '{}'::jsonb) from fallback_reasons
      ),
      'by_origin', (
        select coalesce(jsonb_object_agg(origin, n), '{}'::jsonb) from chat_origins
      ),
      'avg_latency_ms', (select avg_ms from chat),
      'min_latency_ms', (select min_ms from chat),
      'max_latency_ms', (select max_ms from chat)
    )
  );
$$;

-- 3.4 Registrar el resultado de una consulta al chat (sin el texto del mensaje).
create or replace function public.demo_record_chat_event(
  p_source text,
  p_reason text default null,
  p_latency_ms integer default 0,
  p_origin text default 'demo'
)
returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_source text := lower(btrim(coalesce(p_source, '')));
  v_reason text := nullif(left(btrim(coalesce(p_reason, '')), 120), '');
  v_origin text := left(coalesce(nullif(btrim(coalesce(p_origin, '')), ''), 'demo'), 64);
begin
  if v_source not in ('gemini', 'fallback') then
    raise exception using errcode = '22023', message = 'invalid source';
  end if;
  insert into public.chat_events (source, reason, latency_ms, origin)
  values (v_source, v_reason, greatest(0, coalesce(p_latency_ms, 0)), v_origin);
end;
$$;

-- 3.5 Importar la batería real de forma idempotente (reemplaza el origen indicado).
--     p_events: [{"fuente": "gemini"|"fallback", "motivo": "...", "latencia_ms": 123}]
create or replace function public.demo_import_battery(
  p_events jsonb,
  p_created_at timestamptz default now(),
  p_origin text default 'bateria_15-12'
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_events jsonb := coalesce(p_events, '[]'::jsonb);
  v_origin text := coalesce(nullif(btrim(coalesce(p_origin, '')), ''), 'bateria_15-12');
  v_created_at timestamptz := coalesce(p_created_at, now());
  v_imported integer := 0;
begin
  if jsonb_typeof(v_events) <> 'array' then
    raise exception using errcode = '22023', message = 'p_events debe ser un arreglo JSON';
  end if;
  delete from public.chat_events where origin = v_origin;
  insert into public.chat_events (source, reason, latency_ms, origin, created_at)
  select
    case when item->>'fuente' = 'gemini' then 'gemini' else 'fallback' end,
    nullif(left(btrim(coalesce(item->>'motivo', '')), 120), ''),
    greatest(0, coalesce((item->>'latencia_ms')::integer, 0)),
    v_origin,
    v_created_at
  from jsonb_array_elements(v_events) as item;
  get diagnostics v_imported = row_count;
  return jsonb_build_object(
    'imported', v_imported,
    'origin', v_origin,
    'created_at', to_char(v_created_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
  );
end;
$$;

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

revoke all on function public.demo_create_interest(text, text, text) from public, anon, authenticated;
revoke all on function public.demo_list_interests(integer) from public, anon, authenticated;
revoke all on function public.demo_metrics() from public, anon, authenticated;
revoke all on function public.demo_record_chat_event(text, text, integer, text) from public, anon, authenticated;
revoke all on function public.demo_import_battery(jsonb, timestamptz, text) from public, anon, authenticated;
revoke all on function public.demo_rate_limit_hit(text, integer, integer) from public, anon, authenticated;
revoke all on function public.demo_rate_limit_status(text, integer, integer) from public, anon, authenticated;
revoke all on function public.demo_rate_limit_reset(text) from public, anon, authenticated;

grant execute on function public.demo_create_interest(text, text, text) to anon, service_role;
grant execute on function public.demo_list_interests(integer) to anon, service_role;
grant execute on function public.demo_metrics() to anon, service_role;
grant execute on function public.demo_record_chat_event(text, text, integer, text) to anon, service_role;
grant execute on function public.demo_import_battery(jsonb, timestamptz, text) to anon, service_role;
grant execute on function public.demo_rate_limit_hit(text, integer, integer) to anon, service_role;
grant execute on function public.demo_rate_limit_status(text, integer, integer) to anon, service_role;
grant execute on function public.demo_rate_limit_reset(text) to anon, service_role;

-- Refrescar la caché de PostgREST para que las RPC queden disponibles de inmediato.
notify pgrst, 'reload schema';
