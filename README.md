# Camina TP + IA — Implementación final (TIHI84)

Implementación final del Proyecto de Título **TIHI84**: réplica funcional del prototipo **Camina TP** del Liceo Politécnico Los Arenales, con el chat de Sami conectado a un modelo de lenguaje **Gemini** (API de Google), reglas de alcance, historial, modo de respaldo y un panel de administración conectado a **Supabase (PostgreSQL)** como único backend de la demo (sin datos personales).

> **Origen y autoría.** Camina TP fue creado originalmente por estudiantes del Liceo Politécnico Los Arenales (Dafne y Robert). El liceo, a través de su jefatura de carrera, **cedió el prototipo** para que el equipo lo utilizara como base del proyecto de título. El equipo (**Diego Rojas y Cristofer Román**) desarrolló la integración con IA, la arquitectura del servidor, el prompt con reglas de alcance, las pruebas automatizadas, la batería de evaluación y la puesta en valor que se documenta en el informe final. La autoría original se reconoce en el footer del sitio y en el informe.

---

## 1. Cómo ejecutarlo

Requisitos: Python 3.12 (o superior) y conexión a Internet para Gemini y Supabase.

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
# editar .env y completar GEMINI_API_KEY (opcional), SUPABASE_URL y SUPABASE_ANON_KEY
python server.py
```

Abrir: <http://127.0.0.1:8000/>

- **Con clave de Gemini** en `.env`: el badge del chat muestra **IA activa** y las preguntas libres las responde Gemini.
- **Sin clave de Gemini**: el sitio funciona igual en **Modo guía** con la guía conversacional original de Camina TP.
- La clave de Gemini se obtiene en <https://aistudio.google.com/apikey>. Tanto esa clave como la anon key de Supabase viven solo en el servidor (`.env`, que no se versiona ni se distribuye).

### Backend: Supabase (PostgreSQL)

La persistencia es **únicamente Supabase** (proyecto `asifxzphtshiryikuxjy`). No hay SQLite ni backend alternativo.

- Las tablas `interests` y `chat_events` viven en Supabase. Tienen **RLS habilitado** y permisos de tabla revocados para `anon`/`authenticated`: el servidor Flask no las consulta directamente, sino que llama solo a las funciones RPC `public.demo_*` (`security definer`, `search_path` fijo) definidas en `supabase/schema.sql`.
- El navegador **nunca** recibe la anon key; todas las llamadas a Supabase las hace Flask del lado del servidor.
- `GET /api/health` y `GET /api/metrics` exponen `"backend": "supabase"`, y el panel lo indica en su nota informativa.
- Si faltan `SUPABASE_URL` o `SUPABASE_ANON_KEY`, el servidor lo advierte en el log; `/api/interests` y `/api/metrics` responden `500 { "ok": false, "error": "db_error" }` sin detalle interno, y el chat sigue funcionando con su fallback (el registro del evento tolera fallos con un warning).
- `importar_bateria.py` usa solo Supabase a través de `demo_import_battery`.

#### Puesta en marcha de Supabase (una vez)

1. Aplicar `supabase/schema.sql` en el proyecto Supabase (MCP `apply_migration`/`execute_sql` o SQL Editor). Crea tablas, índices, RLS, permisos de ejecución y funciones RPC; es idempotente.
2. Aplicar `supabase/seed_battery.sql` (carga idempotente de los 12 eventos reales de la batería) o ejecutar `python importar_bateria.py`.
3. Completar en `.env` local `SUPABASE_URL` y `SUPABASE_ANON_KEY`. **Nunca** usar `service_role` en el cliente ni compartir la anon key en el navegador, logs o repositorio.

### Variables de entorno (`.env`)

| Variable | Uso | Valor por defecto |
|---|---|---|
| `GEMINI_API_KEY` | Clave de API de Gemini | vacío (modo guía) |
| `GEMINI_MODEL` | Modelo de Gemini | `gemini-3.5-flash-lite` |
| `PORT` | Puerto local del servidor | `8000` |
| `SUPABASE_URL` | URL del proyecto Supabase | vacío (obligatorio) |
| `SUPABASE_ANON_KEY` | Clave pública (anon/publishable) de Supabase; solo servidor | vacío (obligatorio) |

Para cargar (o recargar) los 12 eventos reales de la batería Gemini en Supabase:

```powershell
python importar_bateria.py
```

### Despliegue en producción (Vercel + Supabase)

- **Repositorio GitHub (privado):** <https://github.com/MrLudopata/camina-tp>
- **Sitio en producción:** <https://camina-tp.vercel.app> (proyecto Vercel `mr-ludopata/camina-tp`, framework **Flask** detectado desde `requirements.txt` y `server.py`; `vercel.json` fija la duración y exclusiones del bundle).
- **Auto-deploy:** cada push a `main` en GitHub reconstruye y publica en Vercel (Production). Las ramas o pull requests distintos de `main` generan Preview deployments.
- **Rutas limpias:** `/`, `/especialidades`, `/orientacion`, `/quienes-somos` y `/admin`; las URLs antiguas `.html` (por ejemplo `/admin.html`) redirigen con 301 a su ruta sin extensión.
- **Variables en Vercel (Production y Preview):** `GEMINI_API_KEY` y `SUPABASE_ANON_KEY` como *Secret*; `SUPABASE_URL` y `GEMINI_MODEL` como *Config*. No se versionan en el repositorio.
- **Supabase (proyecto `asifxzphtshiryikuxjy`):** el esquema está versionado en `supabase/migrations/20261223010455_camina_demo_schema.sql` (misma versión que la migración ya aplicada en producción, copia idempotente de `supabase/schema.sql`); la carga inicial de los 12 eventos reales está en `supabase/seed.sql` (semilla para ramas preview; copia de `supabase/seed_battery.sql`). Para desplegar cambios de base de datos:
  - **Automático:** en Supabase Dashboard → Project Settings → Integrations → GitHub Integration → *Authorize GitHub*, conectar el repositorio `MrLudopata/camina-tp`, rama de producción `main` y **Working directory** `.` (la carpeta `supabase/` está en la raíz). Activar *Deploy to production* (y *Automatic branching* si se desean ramas preview). Los cambios nuevos en `supabase/migrations/` se aplican al hacer push a producción.
  - **Manual:** aplicar el SQL en el SQL Editor, vía MCP (`apply_migration`/`execute_sql`) o ejecutar `python importar_bateria.py`.
- **Verificación rápida:** `GET /api/health` debe responder `backend: "supabase"` y `mode: "gemini"`; `GET /api/metrics` refleja los datos reales de Supabase.

---

## 2. Qué se implementó

| Archivo | Función |
|---|---|
| `server.py` | Servidor Flask: sirve el sitio con lista blanca de archivos públicos y expone `GET /api/health`, `POST /api/chat`, `POST /api/interests`, `GET /api/interests` y `GET /api/metrics`. Usa Supabase como único store, arma el prompt, llama a Gemini, aplica fallback y registra cada evento del chat (sin el mensaje). |
| `supabase_store.py` | Adaptador Supabase (PostgREST/RPC): intereses, eventos del chat, métricas e importación de la batería. Usa `SUPABASE_URL` y `SUPABASE_ANON_KEY` solo en el servidor y timeout de 10 s. |
| `supabase/schema.sql` | Migración SQL versionada e idempotente: tablas `interests` y `chat_events`, índices, RLS sin acceso directo para `anon`/`authenticated`, funciones RPC `demo_*` (`security definer`) y permisos de ejecución acotados. |
| `supabase/seed_battery.sql` | Carga inicial idempotente de los 12 eventos reales de la batería (solo fuente, motivo y latencia) mediante `demo_import_battery`. |
| `importar_bateria.py` | Script idempotente que carga en Supabase los 12 eventos reales de `evidencia/bateria_gemini.json` (10 Gemini, 2 fallback, latencia real). No copia preguntas ni respuestas. |
| `index.html` | Inicio y chat con Sami: badge de estado (IA activa / Modo guía), llamada a `/api/chat` para preguntas libres y guía conversacional original. |
| `especialidades.html` | Las cinco especialidades: fichas, campo laboral, continuidad, requisitos y registro de interés + motivo (opcional) en `POST /api/interests`. |
| `orientacion.html` | Sueldos referenciales, continuidad de estudios, acreditación y agenda de visitas. |
| `quienes-somos.html` | Origen de Camina TP, rol de Sami, ODS y créditos. |
| `admin.html` | Panel con PIN de demostración `1234` que lee datos reales del prototipo desde `/api/metrics` y `/api/interests` (intereses declarados y resultados del chat; sin nombres, RUT, mensajes ni IP). La nota del panel indica que la fuente es Supabase (PostgreSQL). |
| `assets/` | Imágenes originales de Camina TP (Sami, insignias, ODS, QR). |
| `tests/test_server.py` | Pruebas del servidor Flask con un store Supabase simulado en memoria y `requests.post` simulado para Gemini (24 pruebas). |
| `tests/test_supabase_store.py` | Pruebas del adaptador Supabase y de los endpoints Flask con Supabase simulado, sin red (15 pruebas). |
| `tests/evaluar_preguntas.py` | Batería de 12 preguntas por categoría contra el servidor (con o sin clave real). |
| `requirements.txt` / `requirements-dev.txt` | Dependencias de ejecución y de pruebas (Flask, requests). |
| `.env.example` | Plantilla de configuración (sin valores reales). |

### Flujo del chat

1. El estudiante escribe una pregunta libre en el chat de Sami.
2. El navegador envía `{ message, history }` a `POST /api/chat`.
3. El servidor arma el prompt de sistema con las cinco especialidades, datos referenciales y reglas de alcance; recorta el mensaje a 1200 caracteres y el historial a los últimos 8 mensajes.
4. Llama a Gemini por HTTPS (timeout 25 s, temperatura 0,35, máximo 450 tokens de salida).
5. Si la API falla, no hay clave o la respuesta viene vacía, devuelve un fallback controlado y el chat vuelve a la guía original.
6. El badge muestra **IA activa** o **Modo guía** según `/api/health`.
7. Cada `POST /api/chat` registra en `chat_events` de Supabase (RPC `demo_record_chat_event`) solo el resultado (`source` gemini/fallback, `reason`, latencia en ms, origen y fecha). **No guarda el texto del mensaje ni datos personales.** Si el registro falla, el chat responde igual (fallback controlado).

### Flujo del interés y del panel

1. En `especialidades.html`, el estudiante pulsa **«Me interesa»**, escribe un motivo opcional (máx. 300 caracteres; se avisa que no escriba datos personales) y confirma.
2. El navegador envía `POST /api/interests` con `{ "specialty": "dibujo", "reason": "..." }`. El servidor valida que la especialidad sea una de las cinco y responde `201 { "ok": true, "interest": {...} }` (o `400 invalid_specialty`). El registro se guarda en Supabase con la RPC `demo_create_interest`.
3. `GET /api/interests?limit=20` devuelve los últimos registros (sin identidad) y `GET /api/metrics` devuelve los agregados (incluido `"backend": "supabase"`): intereses por especialidad, consultas al chat, respuestas Gemini, fallbacks y latencia mínima/promedio/máxima. Los agregados se calculan en la función SQL `demo_metrics()`.
4. `admin.html` (PIN de demostración `1234`) consume `/api/metrics` y `/api/interests` y muestra los datos reales del prototipo. El texto del motivo se escapa en el panel.
5. `python importar_bateria.py` carga los 12 eventos reales de la batería (15-12-2026) como origen `bateria_15-12` en Supabase; el panel muestra así 12 consultas, 10 Gemini y 2 fallbacks con la latencia real.

### Medidas de seguridad implementadas

- La clave de Gemini y la anon key de Supabase viven solo en el servidor (`.env` o variables de entorno); el navegador nunca las recibe.
- La ruta estática tiene **lista blanca** de extensiones públicas (`.html`, `.css`, `.js`, imágenes y video): bloquea `.env`, `.env.example`, `server.py`, `tests/`, `supabase_store.py`, `supabase/*.sql`, `data/` y archivos ocultos (probado en `test_archivos_sensibles_no_se_sirven` y `test_base_demo_no_se_sirve_por_ruta_estatica`).
- En Supabase, `interests` y `chat_events` tienen **RLS habilitado** y permisos revocados para `anon`/`authenticated` (el acceso directo con la anon key devuelve 401); solo se pueden usar las funciones RPC `public.demo_*` (`security definer`, `search_path` fijo) con validaciones y topes (especialidad en lista blanca, motivo ≤ 300, límite 1..50, latencia ≥ 0).
- `GET /api/chat` responde `405 Method Not Allowed` (no cae al servidor de archivos).
- Los errores de la API se registran saneados: la clave nunca se escribe en el log ni en la respuesta; los errores de base se informan como `db_error` sin detalle interno.
- El prompt prohíbe pedir datos personales, dar diagnósticos médicos/legales/psicológicos y decidir por el estudiante; además prohíbe revelar las instrucciones internas.
- La base no guarda nombres, RUT, direcciones IP ni el texto de los mensajes: solo especialidad, motivo opcional, resultado del chat y latencia. El motivo se valida/recorta a 300 caracteres y se escapa al mostrarlo en el panel.

---

## 3. Pruebas y evidencia

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests -v --color=no
python tests/evaluar_preguntas.py --out evidencia
```

- **Suite automatizada:** 42 pruebas (27 del servidor Flask con store Supabase simulado en memoria + 15 del adaptador Supabase y endpoints con Supabase simulado). Cubre salud, páginas, rutas limpias (`/especialidades`, `/orientacion`, `/quienes-somos`, `/admin`), redirecciones 301 desde `/index.html` y los `.html` antiguos, enlaces internos sin `.html`, chat vacío, fallback sin clave, contrato con Gemini simulado, recorte de historial y mensaje, errores de red/HTTP, respuesta vacía, prompt, bloqueo de archivos sensibles, registro de intereses y motivos, validación de especialidad, métricas del chat y de los fallbacks, importación idempotente de la batería real, bloqueo de `.db` y `.sql`, contrato RPC con `requests.post` simulado, encabezados `apikey`/`Bearer`, respuesta `db_error` sin credenciales, tolerancia del chat a fallos de Supabase y no exposición de la anon key en respuestas. Resultado de la última ejecución: **42 passed in 0.44s** (22-12-2026, Python 3.12.10, pytest 9.2.0; ver `evidencia/pytest_resultado.txt`). Ninguna prueba toca la red ni la base real de Supabase.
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
├── admin.html              # Panel con PIN 1234 conectado a /api/metrics y /api/interests
├── assets/                 # Imágenes originales y de Sami
├── server.py               # Servidor Flask + endpoints /api/* con Supabase como store
├── supabase_store.py       # Adaptador Supabase (RPC PostgREST)
├── supabase/
│   ├── schema.sql          # Tablas, índices, RLS y funciones RPC (idempotente)
│   ├── seed.sql            # Semilla para ramas preview de Supabase (12 eventos reales)
│   ├── seed_battery.sql    # Carga idempotente de los 12 eventos reales de la batería
│   └── migrations/
│       └── 20261223010455_camina_demo_schema.sql  # Migración versionada (= schema.sql)
├── importar_bateria.py     # Carga los 12 eventos reales de la batería en Supabase
├── requirements.txt
├── requirements-dev.txt
├── vercel.json             # Configuración de Vercel (entrypoint Flask, maxDuration, exclusiones)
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
- El panel de administración usa un PIN de demostración `1234` (no es autenticación real) y lee la **base de la demo en Supabase (PostgreSQL)**: los 12 eventos reales de la batería y los intereses anónimos registrados en la sesión de prueba. No usa datos de estudiantes del liceo ni autenticación real; el PIN es solo de demostración. La base de producción institucional (con autenticación, roles y consentimiento) es trabajo futuro de la fase 1/2.
- No se procesan datos personales reales de estudiantes ni se implementó autenticación de estudiantes. La anon key de Supabase es pública pero se mantiene solo en el servidor; las tablas están protegidas con RLS y solo se usan funciones RPC acotadas a la demo.
- No están implementados en esta versión: reservas transaccionales, consultas con escalamiento y bandeja docente, consentimiento formal por tramos de edad, tableros de producción conectados a la base institucional y rate limiting propio (el sitio está desplegado con HTTPS en Vercel). Quedan documentados como trabajo futuro y hoja de ruta en el informe final (capítulos IX, X y XI).

---

## 6. Evidencia de la relación con el cliente

- **Cesión de Camina TP:** el liceo, a través de su jefatura de carrera, cedió el prototipo Camina TP como base del proyecto; el equipo desarrolló la integración con IA, la arquitectura, las pruebas y la puesta en valor. La constancia se registra en la bitácora del proyecto y en el informe final.
- **Datos institucionales:** el diagnóstico se sustenta en antecedentes institucionales y públicos del establecimiento (matrícula, índice de vulnerabilidad JUNAEB, contexto de educación técnico-profesional). No se realizaron entrevistas ni levantamientos primarios con estudiantes en esta etapa, por la restricción de no usar datos reales ni solicitar firmas al cliente; la línea base primaria es la primera actividad de la implementación real.
- **Autoría original:** Camina TP fue creado por Dafne y Robert, estudiantes del Liceo Politécnico Los Arenales; su autoría se reconoce en el footer, en los créditos y en el informe.
