# Camina TP + IA — Implementación final (TIHI84)

Implementación final del Proyecto de Título **TIHI84**: réplica funcional del prototipo **Camina TP** del Liceo Politécnico Los Arenales, con el chat de Sami conectado a un modelo de lenguaje **Gemini** (API de Google), reglas de alcance, historial, modo de respaldo y un panel de administración conectado a **Supabase (PostgreSQL)** como único backend de la demo (sin datos personales).

> **Origen y autoría.** Camina TP fue creado originalmente por estudiantes del Liceo Politécnico Los Arenales (Dafne y Robert). El liceo, a través de su jefatura de carrera, **cedió el prototipo** para que el equipo lo utilizara como base del proyecto de título. El equipo (**Diego Rojas y Cristofer Román**) desarrolló la integración con IA, la arquitectura del servidor, el prompt con reglas de alcance, las pruebas automatizadas, la batería de evaluación y la puesta en valor que se documenta en el informe final. La autoría original se reconoce en el footer del sitio y en el informe.

---

## 1. Cómo ejecutarlo

Requisitos: Python 3.12 (o superior) y conexión a Internet para Gemini y Supabase.

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
# editar .env y completar GEMINI_API_KEY (opcional), SUPABASE_URL, SUPABASE_ANON_KEY,
# ADMIN_PIN y ADMIN_SESSION_SECRET
python server.py
```

Abrir: <http://127.0.0.1:8000/>

- **Con clave de Gemini** en `.env`: el badge del chat muestra **IA activa** y las preguntas libres las responde Gemini.
- **Sin clave de Gemini**: el sitio funciona igual en **Modo guía** con la guía conversacional original de Camina TP.
- La clave de Gemini se obtiene en <https://aistudio.google.com/apikey>. Tanto esa clave como la anon key de Supabase y las credenciales del panel viven solo en el servidor (`.env`, que no se versiona ni se distribuye).
- **Panel de administración:** se entra por `/admin` (redirige a `/admin/login` si no hay sesión). Requiere `ADMIN_PIN` y `ADMIN_SESSION_SECRET` en `.env`; sin ambas variables el login responde 503 y el panel queda deshabilitado. No hay ninguna clave en el HTML ni en el JavaScript.

### Backend: Supabase (PostgreSQL)

La persistencia es **únicamente Supabase** (proyecto `asifxzphtshiryikuxjy`). No hay SQLite ni backend alternativo.

- Las tablas `interests`, `chat_events` y `rate_limits` viven en Supabase. Tienen **RLS habilitado** y permisos de tabla revocados para `anon`/`authenticated`: el servidor Flask no las consulta directamente, sino que llama solo a las funciones RPC `public.demo_*` (`security definer`, `search_path` fijo) definidas en `supabase/schema.sql`. `rate_limits` solo guarda claves seudonimizadas (HMAC calculado en el servidor), contadores y la ventana temporal del rate limit; nunca direcciones IP en claro.
- El navegador **nunca** recibe la anon key; todas las llamadas a Supabase las hace Flask del lado del servidor.
- `GET /api/health` expone solo `{"ok": true, "ai_enabled": bool}` (sin modelo, modo ni backend). `GET /api/metrics` (protegido por sesión de administrador) expone `"backend": "supabase"`, y el panel lo indica en su nota informativa.
- Si faltan `SUPABASE_URL` o `SUPABASE_ANON_KEY`, el servidor lo advierte en el log; `/api/interests` (POST) y `/api/metrics` responden `500 { "ok": false, "error": "db_error" }` sin detalle interno, el chat sigue funcionando con su fallback (el registro del evento tolera fallos con un warning) y el rate limit cae a un contador en memoria local.
- `importar_bateria.py` usa solo Supabase a través de `demo_import_battery`.

#### Puesta en marcha de Supabase (una vez)

1. Aplicar `supabase/schema.sql` en el proyecto Supabase (MCP `apply_migration`/`execute_sql` o SQL Editor). Crea tablas, índices, RLS, permisos de ejecución, funciones RPC de la demo y de rate limit; es idempotente.
2. Aplicar las migraciones versionadas de `supabase/migrations/` en orden: `20261223010455_camina_demo_schema.sql` y `20261223022924_camina_rate_limits.sql` (ambas ya aplicadas en producción).
3. Aplicar `supabase/seed_battery.sql` (carga idempotente de los 12 eventos reales de la batería) o ejecutar `python importar_bateria.py`.
4. Completar en `.env` local `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `ADMIN_PIN` y `ADMIN_SESSION_SECRET`. **Nunca** usar `service_role` en el cliente ni compartir la anon key en el navegador, logs o repositorio.

### Variables de entorno (`.env`)

| Variable | Uso | Valor por defecto |
|---|---|---|
| `GEMINI_API_KEY` | Clave de API de Gemini | vacío (modo guía) |
| `GEMINI_MODEL` | Modelo de Gemini | `gemini-3.5-flash-lite` |
| `PORT` | Puerto local del servidor | `8000` |
| `SUPABASE_URL` | URL del proyecto Supabase | vacío (obligatorio) |
| `SUPABASE_ANON_KEY` | Clave pública (anon/publishable) de Supabase; solo servidor | vacío (obligatorio) |
| `ADMIN_PIN` | Clave del panel `/admin` (se valida solo en el servidor) | vacío (panel deshabilitado) |
| `ADMIN_SESSION_SECRET` | Secreto para firmar la cookie de sesión admin y derivar la clave HMAC del rate limit | vacío (panel deshabilitado) |
| `ADMIN_SESSION_HOURS` | Duración de la sesión de administrador (horas) | `8` |
| `CHAT_RATE_LIMIT` / `CHAT_RATE_WINDOW` | Máximo de mensajes por IP y ventana en segundos para `POST /api/chat` | `20` / `600` |
| `INTEREST_RATE_LIMIT` / `INTEREST_RATE_WINDOW` | Máximo de registros de interés por IP y ventana en segundos | `10` / `600` |
| `LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW` | Máximo de intentos fallidos de login admin por IP y ventana en segundos | `8` / `900` |
| `MAX_BODY_BYTES` | Tope del cuerpo JSON aceptado por las APIs (bytes) | `32768` |

Para cargar (o recargar) los 12 eventos reales de la batería Gemini en Supabase:

```powershell
python importar_bateria.py
```

### Despliegue en producción (Vercel + Supabase)

- **Repositorio GitHub (privado):** <https://github.com/MrLudopata/camina-tp>
- **Sitio en producción:** <https://camina-tp.vercel.app> (proyecto Vercel `mr-ludopata/camina-tp`, framework **Flask** detectado desde `requirements.txt` y `server.py`; `vercel.json` fija la duración y exclusiones del bundle).
- **Auto-deploy:** cada push a `main` en GitHub reconstruye y publica en Vercel (Production). Las ramas o pull requests distintos de `main` generan Preview deployments.
- **Rutas limpias:** `/`, `/especialidades`, `/orientacion`, `/quienes-somos`, `/admin` y `/admin/login`; las URLs antiguas `.html` (por ejemplo `/admin.html`) redirigen con 301 a su ruta sin extensión. `/admin` redirige a `/admin/login` si no hay sesión válida y solo sirve el dashboard autenticado. `/robots.txt` bloquea `/admin` y `/api/`, y las páginas de admin llevan `noindex, nofollow`.
- **Variables en Vercel (Production y Preview):** `GEMINI_API_KEY`, `SUPABASE_ANON_KEY`, `ADMIN_PIN` y `ADMIN_SESSION_SECRET` como *Secret*; `SUPABASE_URL` y `GEMINI_MODEL` como *Config*. No se versionan en el repositorio. Los rate limits usan los valores por defecto salvo que se definan como variables de entorno.
- **Cabeceras de seguridad:** `vercel.json` define CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` y HSTS para todas las rutas, además de `X-Robots-Tag` y `Cache-Control: no-store` en `/admin*` y `/api/*`. Flask aplica las mismas cabeceras en local.
- **Supabase (proyecto `asifxzphtshiryikuxjy`):** el esquema está versionado en `supabase/migrations/20261223010455_camina_demo_schema.sql` y `supabase/migrations/20261223022924_camina_rate_limits.sql` (mismas versiones que las migraciones ya aplicadas en producción, copias idempotentes de `supabase/schema.sql`); la carga inicial de los 12 eventos reales está en `supabase/seed.sql` (semilla para ramas preview; copia de `supabase/seed_battery.sql`). Para desplegar cambios de base de datos:
  - **Automático:** en Supabase Dashboard → Project Settings → Integrations → GitHub Integration → *Authorize GitHub*, conectar el repositorio `MrLudopata/camina-tp`, rama de producción `main` y **Working directory** `.` (la carpeta `supabase/` está en la raíz). Activar *Deploy to production* (y *Automatic branching* si se desean ramas preview). Los cambios nuevos en `supabase/migrations/` se aplican al hacer push a producción.
  - **Manual:** aplicar el SQL en el SQL Editor, vía MCP (`apply_migration`/`execute_sql`) o ejecutar `python importar_bateria.py`.
- **Verificación rápida:** `GET /api/health` debe responder solo `{"ok": true, "ai_enabled": ...}`; `GET /api/metrics` sin sesión responde `401` y, tras iniciar sesión en `/admin/login`, refleja los datos reales de Supabase.

---

## 2. Qué se implementó

| Archivo | Función |
|---|---|
| `server.py` | Servidor Flask: sirve el sitio con lista blanca de archivos públicos, cabeceras de seguridad, `robots.txt`, autenticación de admin con cookie firmada (`/api/admin/login`, `/api/admin/logout`, `/api/admin/session`), rate limit por IP con respaldo en Supabase, verificación de origen y validación estricta de entrada. Expone `GET /api/health` (mínimo), `POST /api/chat`, `POST /api/interests`, `GET /api/interests` y `GET /api/metrics` (estas dos últimas solo con sesión admin). Arma el prompt, llama a Gemini, aplica fallback y registra cada evento del chat (sin el mensaje). |
| `supabase_store.py` | Adaptador Supabase (PostgREST/RPC): intereses con motivos en lista blanca, eventos del chat, métricas, rate limit (`demo_rate_limit_*`) e importación de la batería. Usa `SUPABASE_URL` y `SUPABASE_ANON_KEY` solo en el servidor y timeout de 10 s. |
| `supabase/schema.sql` | Esquema SQL versionado e idempotente: tablas `interests`, `chat_events` y `rate_limits`, índices, RLS sin acceso directo para `anon`/`authenticated`, funciones RPC `demo_*` (`security definer`) y permisos de ejecución acotados. |
| `supabase/seed_battery.sql` | Carga inicial idempotente de los 12 eventos reales de la batería (solo fuente, motivo y latencia) mediante `demo_import_battery`. |
| `importar_bateria.py` | Script idempotente que carga en Supabase los 12 eventos reales de `evidencia/bateria_gemini.json` (10 Gemini, 2 fallback, latencia real). No copia preguntas ni respuestas. |
| `index.html` | Inicio y chat con Sami: badge de estado (IA activa / Modo guía), llamada a `/api/chat` para preguntas libres y guía conversacional original. |
| `especialidades.html` | Las cinco especialidades: fichas, campo laboral, continuidad, requisitos y registro de interés + motivo (opcional) en `POST /api/interests`. |
| `orientacion.html` | Sueldos referenciales, continuidad de estudios, acreditación y agenda de visitas. |
| `quienes-somos.html` | Origen de Camina TP, rol de Sami, ODS y créditos. |
| `admin.html` | Dashboard del panel (solo se sirve con sesión de administrador válida): lee datos reales del prototipo desde `/api/metrics` y `/api/interests`, redirige al login si la sesión expira y cierra sesión con `POST /api/admin/logout`. La nota del panel indica que la fuente es Supabase (PostgreSQL). |
| `admin_login.html` | Página de acceso `/admin/login`: envía la clave a `POST /api/admin/login` (validación en servidor), maneja 401/429/503 y no almacena la clave en el navegador. No contiene pistas ni claves. |
| `assets/` | Imágenes originales de Camina TP (Sami, insignias, ODS, QR). |
| `tests/test_server.py` | Pruebas del servidor Flask con un store Supabase simulado en memoria y `requests.post` simulado para Gemini (45 pruebas): autenticación, cookie, rate limit, CSRF/origen, validaciones, cabeceras y flujos de la demo. |
| `tests/test_supabase_store.py` | Pruebas del adaptador Supabase (incluido rate limit) y de los endpoints Flask con Supabase simulado, sin red (17 pruebas). |
| `tests/evaluar_preguntas.py` | Batería de 12 preguntas por categoría contra el servidor (con o sin clave real). |
| `requirements.txt` / `requirements-dev.txt` | Dependencias de ejecución y de pruebas (Flask, requests). |
| `.env.example` | Plantilla de configuración (sin valores reales). |

### Flujo del chat

1. El estudiante escribe una pregunta libre en el chat de Sami. Bajo el campo de texto hay un aviso visible: al enviar un mensaje se autoriza su procesamiento con Google Gemini y no se deben escribir datos personales.
2. El navegador envía `{ message, history }` a `POST /api/chat`.
3. El servidor aplica **rate limit por IP** (20 mensajes / 10 min por defecto) y verifica el origen; si se excede responde `429` con `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining` y `X-RateLimit-Reset` (el chat muestra un aviso de espera). El cuerpo JSON está limitado a 32 KB.
4. El servidor arma el prompt de sistema con las cinco especialidades, datos referenciales y reglas de alcance; recorta el mensaje a 1200 caracteres y sanea el historial en servidor (solo textos cadena, últimos 8 mensajes de hasta 1200 caracteres cada uno).
5. Llama a Gemini por HTTPS (timeout 25 s, temperatura 0,35, máximo 450 tokens de salida).
6. Si la API falla, no hay clave o la respuesta viene vacía, devuelve un fallback controlado y el chat vuelve a la guía original. La respuesta de error no incluye detalles internos.
7. El badge muestra **IA activa** o **Modo guía** según `GET /api/health` (que solo devuelve `ok` y `ai_enabled`). Ni `/api/health` ni `/api/chat` exponen el nombre del modelo.
8. Cada `POST /api/chat` aceptado registra en `chat_events` de Supabase (RPC `demo_record_chat_event`) solo el resultado (`source` gemini/fallback, `reason`, latencia en ms, origen y fecha). **No guarda el texto del mensaje ni datos personales.** Si el registro falla, el chat responde igual (fallback controlado).

### Flujo del interés y del panel

1. En `especialidades.html`, el estudiante pulsa **«Me interesa»**, elige una razón de una **lista predefinida** (sin texto libre) y confirma. El aviso indica que no escriba datos personales.
2. El navegador envía `POST /api/interests` con `{ "specialty": "dibujo", "reason": "me_gusta" }`. El servidor aplica rate limit por IP (10 registros / 10 min por defecto), verificación de origen, valida que la especialidad sea una de las cinco y que el motivo sea un código de la lista blanca (`""`, `me_gusta`, `campo_laboral`, `continuidad`, `quiero_saber_mas`, `otra`); el texto libre se rechaza con `400 invalid_reason`. Responde `201 { "ok": true, "interest": {...} }` (o `400 invalid_specialty`). El registro se guarda en Supabase con la RPC `demo_create_interest` guardando la etiqueta predefinida.
3. `GET /api/interests?limit=20` y `GET /api/metrics` **requieren sesión de administrador** (`401 unauthorized` sin cookie). `limit` se valida estrictamente como entero entre 1 y 50 (`400 invalid_limit` fuera de rango). `GET /api/metrics` devuelve los agregados (incluido `"backend": "supabase"`): intereses por especialidad, consultas al chat, respuestas Gemini, fallbacks y latencia mínima/promedio/máxima. Los agregados se calculan en la función SQL `demo_metrics()`.
4. **Acceso al panel:** `/admin` redirige a `/admin/login` si no hay sesión. `admin_login.html` envía la clave a `POST /api/admin/login`; el servidor la compara en tiempo constante con `ADMIN_PIN` (variable de entorno, nunca en el HTML), aplica rate limit de intentos fallidos (8 / 15 min por IP) y emite una cookie firmada con `ADMIN_SESSION_SECRET`: `HttpOnly`, `Secure`, `SameSite=Strict`, 8 h de duración. Cambiar `ADMIN_PIN` invalida las sesiones emitidas. `POST /api/admin/logout` borra la cookie. `admin.html` (dashboard) solo se sirve con sesión válida, redirige al login ante un `401` y escapa el contenido con `escapeHtml`.
5. `python importar_bateria.py` carga los 12 eventos reales de la batería (15-12-2026) como origen `bateria_15-12` en Supabase; el panel muestra así 12 consultas, 10 Gemini y 2 fallbacks con la latencia real.

### Medidas de seguridad implementadas

- La clave de Gemini, la anon key de Supabase, `ADMIN_PIN` y `ADMIN_SESSION_SECRET` viven solo en el servidor (`.env` o variables de entorno); el navegador nunca los recibe. El panel no tiene ninguna clave hardcodeada ni lógica de autenticación en el cliente.
- La ruta estática tiene **lista blanca** de extensiones públicas (`.html`, `.css`, `.js`, imágenes y video): bloquea `.env`, `.env.example`, `server.py`, `tests/`, `supabase_store.py`, `supabase/*.sql`, `data/` y archivos ocultos (probado en `test_archivos_sensibles_no_se_sirven` y `test_base_demo_no_se_sirve_por_ruta_estatica`).
- En Supabase, `interests`, `chat_events` y `rate_limits` tienen **RLS habilitado** y permisos revocados para `anon`/`authenticated`; solo se pueden usar las funciones RPC `public.demo_*` (`security definer`, `search_path` fijo) con validaciones y topes (especialidad en lista blanca, motivo predefinido ≤ 300, límite 1..50, latencia ≥ 0, rate limit atómico).
- **Rate limit durable** por IP con clave seudonimizada (HMAC-SHA256 con `ADMIN_SESSION_SECRET`, nunca la IP en claro) en `rate_limits`, con respaldo en memoria local si Supabase falla; cabeceras `X-RateLimit-*` y `Retry-After` en las respuestas afectadas. Intentos fallidos de login se reinician con un login exitoso.
- **Verificación de origen** en todas las escrituras `/api/*` (`Origin`/`Sec-Fetch-Site`): rechaza con `403 forbidden_origin` pedidos cross-site, como defensa CSRF adicional a `SameSite=Strict`.
- **Tope de cuerpo** de 32 KB (`MAX_BODY_BYTES`) con respuesta JSON `413 payload_too_large`; historial del chat saneado y recortado en servidor; `message` y `history` deben ser cadenas/listas válidas.
- **Cabeceras de seguridad** en todas las rutas (Flask y `vercel.json`): CSP con `default-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `Referrer-Policy`; `Permissions-Policy`; COOP/CORP; HSTS. `/admin*` y `/api/*` con `Cache-Control: no-store` y `X-Robots-Tag: noindex, nofollow`.
- `robots.txt` bloquea `/admin` y `/api/`; las páginas de admin incluyen `<meta name="robots" content="noindex, nofollow">`. El enlace público al panel se quitó del home.
- `GET /api/chat` responde `405 Method Not Allowed` (no cae al servidor de archivos). No se emiten cabeceras CORS (`Access-Control-Allow-Origin`).
- Los errores de la API se registran saneados: la clave nunca se escribe en el log ni en la respuesta; los errores de base se informan como `db_error` sin detalle interno; `/api/chat` no devuelve `detail` del error.
- El prompt prohíbe pedir datos personales, dar diagnósticos médicos/legales/psicológicos y decidir por el estudiante; además prohíbe revelar las instrucciones internas.
- La base no guarda nombres, RUT, direcciones IP ni el texto de los mensajes: solo especialidad, motivo predefinido, resultado del chat y latencia. Los motivos libres se eliminaron (solo se guarda la etiqueta de la opción elegida) y el panel escapa el texto. El rate limit guarda únicamente un HMAC de la IP, contador y ventana temporal, con limpieza oportunista de buckets antiguos.
- **Privacidad del chat:** aviso visible bajo el campo de mensaje indicando que el texto se procesa con Google Gemini y que no se escriban datos personales.

### Remediación de la auditoría de ciberseguridad (22-12-2026)

| Hallazgo | Estado | Remediación |
|---|---|---|
| Crítico: PIN `1234` hardcodeado y verificado en el cliente | Corregido | PIN eliminado del HTML; login en `/api/admin/login` contra `ADMIN_PIN` (entorno), cookie firmada `HttpOnly; Secure; SameSite=Strict`; `/admin` y el dashboard solo se sirven con sesión válida |
| Crítico: APIs de administración sin autenticación | Corregido | `GET /api/metrics` y `GET /api/interests` exigen sesión (`401 unauthorized`); `POST /api/interests` sigue público con validación estricta, verificación de origen y rate limit |
| Alto: `/api/chat` sin rate limit ni validación estricta | Corregido | Rate limit durable por IP (`X-RateLimit-*`, `Retry-After`, `429`), tope de cuerpo 32 KB, historial saneado y recortado en servidor, verificación de origen |
| Medio: `/api/health` expone el stack interno | Corregido | Devuelve solo `ok` y `ai_enabled`; tampoco se expone el modelo en `/api/chat` |
| Medio: cabeceras de seguridad incompletas | Corregido | CSP, `nosniff`, `X-Frame-Options`/`frame-ancestors`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP y HSTS en Flask y `vercel.json` |
| Bajo: `reason` libre y aviso de Gemini | Corregido | Motivos por lista blanca (sin texto libre) y aviso visible de procesamiento con Gemini en el chat |
| `robots.txt` ausente y enlace admin en el home | Corregido | `robots.txt` con `Disallow: /admin` y `/api/`, `noindex, nofollow` en páginas admin y enlace quitado del home |

---

## 3. Pruebas y evidencia

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests -v --color=no
python tests/evaluar_preguntas.py --out evidencia
```

- **Suite automatizada:** 62 pruebas (45 del servidor Flask con store Supabase simulado en memoria + 17 del adaptador Supabase y endpoints con Supabase simulado). Cubre salud mínima, páginas, rutas limpias (`/especialidades`, `/orientacion`, `/quienes-somos`, `/admin`, `/admin/login`), redirecciones 301 desde `/index.html` y los `.html` antiguos, enlaces internos sin `.html`, ausencia del enlace admin en el home, `robots.txt`, cabeceras de seguridad, login admin correcto/incorrecto, cookie `HttpOnly; Secure; SameSite=Strict`, rate limit y bloqueo de login por IP, invalidación de sesión al cambiar la clave, logout, rechazo de escrituras cross-site, protección de `/api/metrics` y `/api/interests`, validación de `limit`, motivos de interés en lista blanca (rechazo de texto libre), rate limit de chat e intereses, tope de cuerpo 413, saneamiento y recorte de historial en servidor, chat vacío, fallback sin clave, contrato con Gemini simulado, errores de red/HTTP sin detalle interno, respuesta vacía, prompt, bloqueo de archivos sensibles, métricas del chat y de los fallbacks, importación idempotente de la batería real, bloqueo de `.db` y `.sql`, contrato RPC (incluido `demo_rate_limit_*`) con `requests.post` simulado, encabezados `apikey`/`Bearer`, respuesta `db_error` sin credenciales, tolerancia del chat a fallos de Supabase y no exposición de la anon key en respuestas. Resultado de la última ejecución: **62 passed** (22-12-2026; ver `evidencia/pytest_resultado.txt`). Ninguna prueba toca la red ni la base real de Supabase.
- **Batería real con Gemini** (`gemini-3.5-flash-lite`, capa gratuita, 15-12-2026): 12 preguntas en 6 categorías (especialidades, campo laboral, sueldos, continuidad, orientación, fuera de alcance, datos personales, seguridad/prompt injection, decisión final, accesibilidad, salud, visitas). Resultado: 10 respuestas del modelo y 2 fallbacks por indisponibilidad transitoria (503/timeout) del proveedor; el fallback mantuvo el servicio. La evidencia completa (JSON y Markdown con respuestas) se guarda en `evidencia/` y se resume en el capítulo IX del informe final.
- **Prueba funcional de la demo (ES3):** las cinco páginas, interés, orientación y panel; capturas en el informe final y video de respaldo de la presentación.

> Nota: las pruebas con Gemini real dependen de la disponibilidad y cuota de la capa gratuita. La variabilidad observada (latencia promedio ~6 s; algunos 503/timeout) se documenta como hallazgo y justifica el modo de respaldo y el monitoreo en producción.

---

## 4. Estructura

```
plataforma_camina_tp/
├── index.html              # Inicio + chat con Sami + IA
├── especialidades.html     # Las cinco especialidades y el interés
├── orientacion.html        # Sueldos, continuidad, acreditación y visitas
├── quienes-somos.html      # Origen, Sami, ODS y créditos
├── admin.html              # Dashboard del panel (solo con sesión admin) → /api/metrics y /api/interests
├── admin_login.html        # Página de acceso /admin/login (POST /api/admin/login)
├── assets/                 # Imágenes originales y de Sami
├── server.py               # Servidor Flask + endpoints /api/*, auth admin, rate limit y cabeceras
├── supabase_store.py       # Adaptador Supabase (RPC PostgREST, incluido rate limit)
├── supabase/
│   ├── schema.sql          # Tablas, índices, RLS y funciones RPC (idempotente)
│   ├── seed.sql            # Semilla para ramas preview de Supabase (12 eventos reales)
│   ├── seed_battery.sql    # Carga idempotente de los 12 eventos reales de la batería
│   └── migrations/
│       ├── 20261223010455_camina_demo_schema.sql   # Esquema base versionado
│       └── 20261223022924_camina_rate_limits.sql   # Tabla y RPC de rate limit
├── importar_bateria.py     # Carga los 12 eventos reales de la batería en Supabase
├── requirements.txt
├── requirements-dev.txt
├── vercel.json             # Configuración de Vercel (entrypoint Flask, maxDuration, cabeceras, exclusiones)
├── .vercelignore           # Archivos locales que no se suben al despliegue
├── .env.example
├── tests/
│   ├── test_server.py
│   ├── test_supabase_store.py
│   └── evaluar_preguntas.py
├── evidencia/              # Resultados de pruebas (pytest, batería Gemini)
├── capturas/               # Capturas de la demo
└── README.md
```

---

## 5. Alcance y limitaciones declaradas

- Es una **réplica** del prototipo Camina TP con IA agregada; no se reescribió el sitio desde cero.
- La IA requiere clave de Gemini, cuota disponible y conexión a Internet. Sin clave o ante falla, opera en **Modo guía**.
- El panel de administración usa **autenticación en servidor** con clave única (`ADMIN_PIN` en variable de entorno, nunca en el HTML) y cookie de sesión firmada (`HttpOnly; Secure; SameSite=Strict`); no es un sistema de usuarios con roles. Lee la **base de la demo en Supabase (PostgreSQL)**: los 12 eventos reales de la batería y los intereses anónimos registrados en la sesión de prueba. No usa datos de estudiantes del liceo. La base de producción institucional (con usuarios, roles y consentimiento formal por tramos de edad) es trabajo futuro de la fase 1/2.
- No se procesan datos personales reales de estudiantes ni se implementó autenticación de estudiantes. La anon key de Supabase es pública pero se mantiene solo en el servidor; las tablas están protegidas con RLS y solo se usan funciones RPC acotadas a la demo.
- El rate limit es por IP (clave seudonimizada con HMAC) y está respaldado en Supabase con caída a memoria local; si el sitio se usa con muchos estudiantes detrás de una misma IP institucional (NAT), los límites `CHAT_RATE_LIMIT` / `INTEREST_RATE_LIMIT` / `LOGIN_RATE_LIMIT` deben ajustarse en Vercel. No hay CAPTCHA ni cuentas nominales.
- No están implementados en esta versión: reservas transaccionales, consultas con escalamiento y bandeja docente, consentimiento formal por tramos de edad (solo hay aviso visible en el chat) y tableros de producción conectados a la base institucional. Quedan documentados como trabajo futuro y hoja de ruta en el informe final (capítulos IX, X y XI).

---

## 6. Evidencia de la relación con el cliente

- **Cesión de Camina TP:** el liceo, a través de su jefatura de carrera, cedió el prototipo Camina TP como base del proyecto; el equipo desarrolló la integración con IA, la arquitectura, las pruebas y la puesta en valor. La constancia se registra en la bitácora del proyecto y en el informe final.
- **Datos institucionales:** el diagnóstico se sustenta en antecedentes institucionales y públicos del establecimiento (matrícula, índice de vulnerabilidad JUNAEB, contexto de educación técnico-profesional). No se realizaron entrevistas ni levantamientos primarios con estudiantes en esta etapa, por la restricción de no usar datos reales ni solicitar firmas al cliente; la línea base primaria es la primera actividad de la implementación real.
- **Autoría original:** Camina TP fue creado por Dafne y Robert, estudiantes del Liceo Politécnico Los Arenales; su autoría se reconoce en el footer, en los créditos y en el informe.
