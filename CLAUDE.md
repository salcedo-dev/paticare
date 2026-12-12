# PatiCare · guía para Claude (léela completa antes de tocar nada)

Este archivo explica **qué es PatiCare, cómo funciona en la operación diaria y cómo está construido**. Complementa a `README.md` (instalación) y `docs/ARQUITECTURA.md` (decisiones). Si algo de aquí contradice al código, manda el código; avísalo y corrige este archivo.

## 1. Qué es y qué se vende
- **Pati** es un asistente de WhatsApp para **dueños de negocios pequeños de salud y bienestar en Perú** (primer caso: veterinarias; también dentistas, psicólogos, estética).
- **Hipótesis a validar:** el dueño puede delegar y supervisar su negocio desde WhatsApp, sin perseguir a cada trabajador.
- **Lo que se vende no es "una IA"**: es un *servicio de delegación y supervisión por WhatsApp* (≈ S/ 28 al mes por negocio). Pati es la cara. El valor está en las garantías del sistema: seguimiento de plazos, confirmación del dueño, cada trabajador ve solo lo suyo.
- **Casi todo es de reglas fijas.** La IA (Gemini) se usa en **una sola función**: entender el texto libre del dueño (`ia.interpretar_dueno`). Botones, encuestas, comandos, seguimiento y citas no usan IA.
- Hay un **centro operacional de PatiCare** (las personas del proyecto). Los clientes **no se auto-registran**: el centro registra a cada persona con *nombre + número de WhatsApp + rol (dueño o trabajador)*, vincula la línea del negocio y hace los cambios que pidan.

## 2. Reglas de producto (no negociables)
1. **Pati nunca inventa datos**: si falta quién, qué o para cuándo, pregunta.
2. **Todo lo que envía mensajes a otras personas pide el SÍ del dueño** (los recordatorios de plazos de tareas ya confirmadas son la excepción).
3. **Cada trabajador ve y toca solo lo suyo.**
4. **Siempre hay una persona**: lo que Pati no entiende se pasa al dueño (máx. 5 por hora) o a "atención".
5. Mensajes de Pati: español simple, cortos y amables.

## 3. Quién es quién (roles)
Las personas están en `personas.json` (no se sube a git; ver `personas.example.json`) y en la tabla `personas`:
- `rol`: `maestro` (= **dueño**; puede haber varios, todos reciben los avisos) o `trabajador`.
- `tambien`: `atencion` (recibe derivaciones de clientes y avisos de citas) o `trabajador` (un dueño que además recibe tareas).
- Rol `cliente` = clientes y personas retiradas (se conserva su historial).
- `personas.json` se lee **solo al encender**. Los cambios en vivo se hacen en la base (`db.cargar_personas()` o SQL) y además en el JSON.

## 4. Las dos líneas de WhatsApp
| Línea | Número | Quién habla | Sesión |
|---|---|---|---|
| **Central** | el número de Pati (chip dedicado) | dueño(s) y equipo | `pati_sesion.sqlite3` |
| **Corporativa** (opcional) | el número del negocio | clientes | `sesion_corporativa.sqlite3` |

- Se configuran en `negocio.json` → `"lineas": {"central": "...", "corporativa": "..."}`. Sin corporativa solo funciona la central.
- **Vinculación:** la primera vez cada línea muestra un QR en la ventana. Se escanea desde WhatsApp → *Dispositivos vinculados* → *Vincular un dispositivo*, **con el celular de ese número** (para la corporativa, el celular del negocio; Pati queda como un dispositivo más y el celular sigue normal). Se hace **una línea a la vez** para no confundir los QR. Luego la sesión queda guardada.
- Las líneas de Pati **nunca se escriben entre sí**, y se ignoran mensajes de más de 10 minutos.

## 5. Cómo funciona el día a día (el flujo operativo)
**Dueño → tarea.** Escribe normal («Mafer, limpia el quirófano para las 5»). La IA lo interpreta y Pati *propone*; el dueño responde **SÍ** (o NO, o ajusta: «sin Mafer», «solo a Ana»). Con SÍ, Pati crea la tarea y se la envía al trabajador **corta, con plazo y botones**. También puede usar comandos con punto (sin IA): `.tarea mafer: limpiar para las 5`.

**Trabajador → respuesta.** Toca **✅ Listo**, **⚠️ Problema** (cuenta qué pasó y le llega al dueño) o **⏳ Más tiempo** (15/30/60 min). Con varias tareas abiertas, Pati le muestra un selector. Si escribe libre, se lo pasa al dueño.

**Seguimiento automático.** Cada minuto el scheduler revisa plazos: aviso previo, aviso de vencida, y escalada al dueño si vence sin completarse. El dueño recibe: avisos de completadas/problemas, **resumen diario a las 19:00**, reportes a las horas de `horas_reporte`, y opcionalmente un **check-in** («¿Cómo va tu día?») de lunes a sábado.

**Encuestas.** `.encuesta ¿Pregunta? opciones: a, b` envía una encuesta nativa de WhatsApp. Votos en BD, un recordatorio a los 30 min a quien no votó, resumen al dueño al votar todos o con `.resultados`. Si alguien vota «Tengo un problema», Pati le pide el detalle y se lo manda al dueño.

**Cliente (línea corporativa).** Escribe «hola» → menú → servicio → día → hora libre → confirmar. Conversación guiada por pasos (el paso se guarda en `conversaciones`), de reglas fijas. Se guarda la **cita**, se avisa a atención y se envía un **recordatorio 24 h antes**. Si necesita a una persona, se deriva a atención.

**Comandos del dueño** (solo si el punto va al inicio; aceptan mayúsculas y tildes; sugieren el comando parecido): `.ayuda .equipo .tarea .estado .encuesta .resultados .checkin .recordar .resolver .cancelar .reasignar .plazo .aviso .historial .agenda .deshacer`. Los nombres con punto (`.mafer`) valen en todos. Con una propuesta pendiente solo funcionan los de lectura.

## 6. Cómo decide el programa cada mensaje (`main.al_recibir` → `logica`)
1. **Filtros:** grupos, mensajes propios, líneas de Pati, duplicados, más de 10 min, y chat en **pausa humana** (si una persona del negocio escribe, Pati se calla 5 min en ese chat).
2. **Identificar:** WhatsApp a veces manda un ID interno (LID) en vez del teléfono → `main._telefono_de_lid` lo resuelve leyendo `whatsmeow_lid_map` de la sesión (solo lectura) y aprende el LID.
3. **Detectar el tipo:** toque de botón (`templateButtonReplyMessage`, id `pati|accion:tarea`), voto de encuesta (`pollUpdateMessage`) o texto.
4. **Según el rol:** dueño → `logica.flujo_dueno`; trabajador → `flujo_trabajador`; cliente/desconocido → `flujo_cliente` (o `atender_desconocidos`).
5. **Orden en `flujo_dueno`:** comandos con punto → propuesta pendiente (SÍ/NO/ajuste) → control del equipo → encuestas → ayuda → agenda → estado → **IA (último recurso)**.
6. **Salida:** `main.enviar` (pausa "humana", fallback a texto si los botones fallan). **Todo envío debe registrar su ID con `_recordar(resp)`**; si no, Pati confunde su propio mensaje con uno humano y pausa su chat (anti-bucle).

Diagramas (comercial, flujo del agente y arquitectura): `docs/diagramas/`.

## 7. Piezas del código
| Archivo | Responsabilidad |
|---|---|
| `main.py` | Conexión neonize, eventos, envío, botones, votos de encuesta, LID, **scheduler** y jobs |
| `logica.py` | Toda la conversación y reglas (dueño, trabajador, cliente, control, encuestas, seguimiento). Sin WhatsApp: se prueba con una "salida falsa" |
| `comandos.py` | Comandos con punto (reglas fijas, sin IA) |
| `ia.py` | Cliente de Gemini por REST (httpx, sin SDK de Google): dos modelos con respaldo y contador diario (`uso_gemini.json`) |
| `db.py` | SQLite (`pati.db`) y migraciones por ALTER |
| `agenda.py` | Horarios libres y cupos de citas |
| `negocio.py` | Lee `negocio.json` (perfil, servicios, horario, agenda, botones, reportes, check-in) |
| `operacion.py` | Operación confiable: `pati.log` con rotación, copia diaria, avisos de caída y de cupo |
| `Iniciar_Pati.bat` | Enciende Pati, evita dos instancias y la reinicia si se cae |

**Tablas de `pati.db`:** `personas`, `conversaciones`, `mensajes`, `mensajes_procesados`, `pausas` · `tareas`, `eventos` (historial de cada cambio) · `encuestas`, `encuesta_envios`, `votos` · `citas`, `mascotas`, `recordatorios`, `resumen_diario` · `avisos_pendientes` (cola de avisos) · `envios` (cada mensaje que Pati envía, con su tipo, línea, a quién y largo; sin contenido) · `uso_ia` (llamadas a Gemini por día y modelo).

**Scheduler (APScheduler, hora de Lima):** cada minuto → recordatorios, seguimiento, encuestas y avisos pendientes; cada 30 min → recordatorios de citas; cada 10 min → vigilancia del cupo de Gemini; diario → resumen 19:00, copia 03:00, check-in (opcional); a las horas elegidas → reporte de estado.

## 8. Operación (cómo se mantiene vivo)
- Corre **en una PC con Windows que debe quedar encendida**, una por negocio (por ahora no hay un servidor central multi-negocio; `PATI_DATA_DIR` permite varias instalaciones).
- **Registro de errores:** todo lo impreso queda en `pati.log` (rotación a 2 MB). `pruebas_equipo.log` anota qué llegó y cómo (sin contenido).
- **Copias:** cada madrugada `datos/copias/pati_AAAA-MM-DD.db` (últimas 7).
- **Avisos al dueño** si Pati se cerró sin avisar (marca `datos/pati_corriendo.txt`) o si Gemini llega al 80 % del cupo diario.
- **Cola de avisos:** `db.encolar_aviso(telefono, texto)` deja un mensaje que Pati envía por la línea central en el próximo minuto. Úsala para escribir a alguien **sin abrir una segunda conexión** (nunca abras dos conexiones con la misma sesión: WhatsApp cierra la sesión).
- **Métricas de uso y costos:** todo envío queda en `envios` con su tipo (`respuesta`, `tarea_enviada`, `seguimiento_previo|vencida|escalada`, `resumen_diario`, `reporte_estado`, `checkin`, `encuesta`, `recordatorio_cita`, `aviso_al_dueno`, `aviso_manual`...). El tipo se marca con `with db.como("tipo"):` alrededor del envío; si no se marca, es `respuesta`. Las llamadas a Gemini se acumulan por día en `uso_ia`. Para un resumen de uso (sin teléfonos ni contenido) hay un script de ejemplo en `datos/reporte_uso.py` (local, no se sube).
- **Cambios de equipo en vivo:** editar `personas.json` + actualizar la base; no hace falta reiniciar. Cambios de **código** sí requieren reiniciar (Ctrl+C y `S` en la ventana, y abrir de nuevo "Iniciar Pati").
- Gemini gratis: `gemini-3.1-flash-lite` y `gemini-3.5-flash-lite`, 500 peticiones/día cada uno. Si la IA falla, los botones y comandos siguen funcionando.

## 9. Hechos técnicos que cuestan tiempo (neonize 0.5.2)
- `decrypt_poll_vote` falla (`expected bytes, LP_Bytes found`): se resuelve en `main._descifrar_voto` leyendo `crudo.contents.get_bytes()` y liberando con `neonize._binder.free_bytes`.
- Las opciones de encuesta se identifican por `sha256(nombre)`.
- Botones: `ButtonMessage` (quick_reply). Los toques llegan como `templateButtonReplyMessage`, con respaldo por texto citado y `stanzaID`.
- Timestamps en milisegundos. Los mensajes proactivos salen con etiqueta "IA".
- Sin ffmpeg el aviso de neonize sobre stickers/notas de voz es normal.

## 10. Cómo trabajar en este repo
- **Stack fijo:** Python 3.11 (`venv\Scripts\python.exe`), neonize 0.5.2, Gemini por REST/httpx, SQLite, APScheduler, zona America/Lima. No cambiar la tecnología.
- **Pruebas** (808 al 12/12/2026, sin WhatsApp ni Gemini; usan SQLite temporal y una salida/IA falsas):
  ```
  venv\Scripts\python.exe -m unittest discover
  ```
  Todo cambio de comportamiento lleva su prueba. Los tests de `main` redirigen `operacion.CARPETA` a una carpeta temporal para no ensuciar `datos/`.
- **Nunca** imprimir, copiar ni subir: `.env` (clave de Gemini), `personas.json`, `negocio.json`, `*.db`, `*.sqlite3`, `uso_gemini.json`, `*.log`, `datos/`. En tests y docs se usan teléfonos ficticios (`519000000xx`). No tocar `.env`.
- **Git:** no hacer commit/push si el usuario no lo pide; añadir archivos por nombre (nunca `git add -A`).
- **Pruebas con WhatsApp real:** desde un celular personal, con anti-bucle (nunca entre líneas de Pati) y topes de mensajes.
- **Estilo de comunicación con el equipo (no técnico):** español simple y breve; separar «qué hice» de «qué debes hacer tú»; comandos de terminal en bloque propio; antes de un cambio en vivo, avisar qué reiniciar.
- Los edits con `\` o regex se hacen con la herramienta de edición (los heredocs de bash en Windows colapsan `\\`).

## 11. Estado y pendientes
- **Última actualización: 12 de diciembre de 2026.** El proyecto cerró su etapa académica: 2.º puesto en el concurso de emprendimiento del curso; el equipo no continúa el desarrollo.
- **Funciones agregadas para el concurso** (detalle en `README.md`, sección «Todo lo que Pati puede hacer hoy»): notas de voz (`ia.transcribir_audio`, solo línea central, ≤ 2 min); modo registro de prueba (`registro.py`, con `registro_demo: true`; dueño de prueba aprobado por el admin con código de 4 dígitos, empleados con código de equipo); equipos aislados por `personas.grupo` (`db.grupo_actual()`, `db.en_grupo()`, decorador `logica._en_su_grupo`); inducción guiada y bienvenida con botones (`onboarding.py`); altas por chat (`altas.py`); stickers (`stickers/`, `main.enviar_sticker`); extra `admin` en `tambien`; pedido de borrar datos avisa al admin; `_jid` prefiere el LID; `ReceiptEv` registra `[RECIBO]`.
- **Línea corporativa (clientes):** implementada y con tests, pero no se usó en vivo en el concurso.
- **Hecho:** agente de equipo completo (tareas, seguimiento, botones, encuestas con detalle de problema, selectores, comandos, control del dueño, varios dueños), línea de clientes con citas, operación confiable, cola de avisos.
- **Piloto:** con una veterinaria real, del 19/10 al 01/11/2026; meta de la semana: **70 % de tareas respondidas a tiempo**.
- **Sin verificar en vivo:** selectores del trabajador con varias tareas, `.cancelar .nombre`, ajuste «sin X» sobre propuesta pendiente, el rol de varios dueños en uso real.
- **Siguiente:** iteración 8 de **métricas** (`.metricas` y exportar a Excel: tareas delegadas, % completadas, tiempo hasta completar, incidencias, atrasadas) y proporción de mensajes que usan IA frente al total; luego notas de voz, grupos y **multi-negocio en un servidor** (hoy es una PC por negocio).
- **Pendiente del usuario:** rotar la clave de Gemini al final del piloto (el repo nunca la tuvo).

## 12. Replicar PatiCare para un negocio o un compañero nuevo
El código es el mismo para todos; **cada persona pone sus propios datos, números y QR**. No hace falta reescribir nada.
1. Clonar el repositorio y crear el entorno: `py -3.11 -m venv venv` y `venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. **Su propia clave de Gemini** (gratis, aistudio.google.com/apikey): copiar `.env.example` como `.env` y pegarla. No compartir claves.
3. Copiar `personas.example.json` → `personas.json` y `negocio.example.json` → `negocio.json`, y completarlos con **sus** personas (nombre, teléfono con `51`, rol) y **su** negocio (rubro, servicios, horario, números de las líneas).
4. Crear la base: `venv\Scripts\python.exe db.py`.
5. Encender con `Iniciar_Pati.bat`. La primera vez aparece el **QR de la línea central**: escanearlo desde el celular del chip de Pati (WhatsApp → Dispositivos vinculados → Vincular un dispositivo).
6. Opcional, **línea corporativa**: agregar `"corporativa"` en `negocio.json`, reiniciar y escanear el nuevo QR **desde el celular del negocio**.
7. Probar con `venv\Scripts\python.exe -m unittest discover` (no usa WhatsApp ni Gemini).
- **Cada persona usa su propia sesión de WhatsApp** (`pati_sesion.sqlite3`): una sesión no se comparte entre dos computadoras.
- Los archivos con datos propios (`.env`, `personas.json`, `negocio.json`, `*.sqlite3`, `*.db`, `datos/`) ya están en `.gitignore` y no se suben.
- Para el contexto del proyecto, leer en este orden: este archivo → `README.md` → `docs/ARQUITECTURA.md` → `docs/diagramas/` (3 diagramas).
