"""PatiCare - llamada a Gemini (REST directo, sin SDK)."""
import json
import os
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "30"))


def _lista_modelos():
    """Modelos en orden de uso. Si uno se queda sin cupo o falla, se pasa al siguiente.

    GEMINI_MODELS="a,b,c" manda; si no existe se usan los dos Flash-Lite (cupo diario separado por modelo).
    El antiguo GEMINI_MODEL se agrega al final como último recurso.
    """
    base = os.getenv("GEMINI_MODELS") or "gemini-3.1-flash-lite,gemini-3.5-flash-lite"
    lista = [m.strip() for m in base.split(",") if m.strip()]
    viejo = (os.getenv("GEMINI_MODEL") or "").strip()
    if viejo and viejo not in lista:
        lista.append(viejo)
    return lista


MODELOS = _lista_modelos()


def _url(modelo):
    return f"https://generativelanguage.googleapis.com/v1/models/{modelo}:generateContent"


# ── Errores de Gemini ─────────────────────────────────────────────────────────

MENSAJES_USUARIO = {
    "cuota": "Hoy ya usé todo mi cupo de inteligencia artificial 😅. Inténtalo más tarde o avisa al equipo técnico.",
    "transitorio": "El servicio de IA está saturado en este momento. Inténtalo de nuevo en un minuto.",
    "config": "Tengo un problema de configuración con la IA. Avisa al equipo técnico.",
    "respuesta": "No logré entender bien ese mensaje. ¿Puedes escribirlo de otra forma?",
}


class GeminiError(Exception):
    """kind: cuota | transitorio | config | respuesta. Nunca contiene la API key."""

    def __init__(self, kind, detalle):
        super().__init__(f"[{kind}] {detalle}")
        self.kind = kind
        self.mensaje_usuario = MENSAJES_USUARIO[kind]


def _log(texto):
    print(f"[GEMINI] {texto.replace(API_KEY, '***') if API_KEY else texto}")


# ── Contador de uso diario (el cupo es por modelo y por clave, compartido por todos los negocios) ──

USO_ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uso_gemini.json")  # no se sube a git
LIMITE_RPD = {"gemini-3.1-flash-lite": 500, "gemini-3.5-flash-lite": 500}  # plan gratis visto en AI Studio
LIMITE_RPD_OTROS = 20
_uso_lock = threading.Lock()


def _dia_de_cupo():
    """El cupo diario se reinicia a medianoche de California (por verificar con AI Studio)."""
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def _leer_uso():
    try:
        with open(USO_ARCHIVO, encoding="utf-8") as f:
            datos = json.load(f)
        if datos.get("dia") == _dia_de_cupo() and isinstance(datos.get("modelos"), dict):
            return datos
    except (OSError, ValueError, AttributeError):
        pass
    return {"dia": _dia_de_cupo(), "modelos": {}}


def _registrar_uso(modelo):
    """Cuenta cada petición enviada a Gemini (aunque falle: también gasta cupo). Nunca rompe el bot."""
    try:
        with _uso_lock:
            datos = _leer_uso()
            n = datos["modelos"].get(modelo, 0) + 1
            datos["modelos"][modelo] = n
            with open(USO_ARCHIVO, "w", encoding="utf-8") as f:
                json.dump(datos, f)
        try:
            import db  # import tardío: ia.py casi no depende de la base
            db.registrar_uso_ia(modelo)  # historial diario (el JSON solo guarda el día actual)
        except Exception as e:
            print(f"[AVISO uso] no pude guardar el historial de uso ({type(e).__name__})")
        limite = LIMITE_RPD.get(modelo, LIMITE_RPD_OTROS)
        if n >= limite * 0.8 and (n == int(limite * 0.8) or n % 10 == 0 or n >= limite):
            _log(f"AVISO: {modelo} lleva {n}/{limite} peticiones hoy")
    except Exception as e:  # el contador es solo informativo
        print(f"[AVISO uso] no pude registrar el uso: {type(e).__name__}")


def resumen_uso():
    """Texto con las peticiones de hoy por modelo frente a su límite diario."""
    datos = _leer_uso()
    lineas = [f"Uso de Gemini hoy (día de cupo {datos['dia']}, hora de California):"]
    for modelo in dict.fromkeys(list(MODELOS) + list(datos["modelos"])):
        n = datos["modelos"].get(modelo, 0)
        limite = LIMITE_RPD.get(modelo, LIMITE_RPD_OTROS)
        lineas.append(f"  {modelo}: {n}/{limite} ({100 * n // limite}%)")
    return "\n".join(lineas)


def _llamar(sistema, contexto, temperatura, adjuntos=None):
    """Prueba cada modelo de MODELOS hasta que uno responda; si todos fallan, lanza el último error.

    `adjuntos`: partes extra del mensaje (por ejemplo un audio en `inlineData`).
    """
    ultimo = None
    for i, modelo in enumerate(MODELOS):
        try:
            return _llamar_modelo(modelo, sistema, contexto, temperatura, adjuntos)
        except GeminiError as e:
            ultimo = e
            if e.kind == "config" and "falta GEMINI_API_KEY" in str(e):
                raise  # sin clave ningún modelo va a funcionar
            if i + 1 < len(MODELOS):
                _log(f"{modelo} falló ({e.kind}); pruebo {MODELOS[i + 1]}")
    raise ultimo


def _llamar_modelo(MODELO, sistema, contexto, temperatura, adjuntos=None):
    """Una llamada HTTP a UN modelo, con un reintento ante fallos transitorios."""
    if not API_KEY:
        raise GeminiError("config", "falta GEMINI_API_KEY en el archivo .env")
    cuerpo = {
        "systemInstruction": {"parts": [{"text": sistema}]},
        "contents": [{"role": "user", "parts": [{"text": contexto}] + list(adjuntos or [])}],
        "generationConfig": {"temperature": temperatura, "responseMimeType": "application/json"},
    }
    r = None
    for intento in (1, 2):  # un solo reintento
        _registrar_uso(MODELO)
        try:
            r = httpx.post(_url(MODELO), headers={"x-goog-api-key": API_KEY}, json=cuerpo, timeout=TIMEOUT)
        except httpx.HTTPError as e:
            _log(f"{MODELO} intento {intento}: error de red {type(e).__name__}")
            if intento == 2:
                raise GeminiError("transitorio", f"red/timeout: {type(e).__name__}")
            time.sleep(2)
            continue

        if r.status_code == 200:
            break
        _log(f"{MODELO} intento {intento}: HTTP {r.status_code} {r.text[:200]!r}")

        if r.status_code == 429:
            # Cuota: solo se reintenta si Google pide una espera corta
            espera = r.headers.get("Retry-After", "")
            if intento == 1 and espera.isdigit() and int(espera) <= 10:
                time.sleep(int(espera))
                continue
            raise GeminiError("cuota", "HTTP 429")
        if r.status_code >= 500:
            if intento == 2:
                raise GeminiError("transitorio", f"HTTP {r.status_code}")
            time.sleep(2)
            continue
        # 400 / 401 / 403 / 404: configuración, no se reintenta
        raise GeminiError("config", f"HTTP {r.status_code} (modelo {MODELO})")

    try:
        data = r.json()
        partes = data["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text", "") for p in partes)
        resultado = json.loads(texto)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        _log(f"{MODELO}: respuesta inválida ({type(e).__name__})")
        raise GeminiError("respuesta", f"respuesta vacía o JSON inválido: {type(e).__name__}")
    if not isinstance(resultado, dict):
        raise GeminiError("respuesta", "el JSON no es un objeto")
    return resultado


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _ahora():
    n = datetime.now(ZoneInfo("America/Lima"))
    return f"{DIAS[n.weekday()]} {n.strftime('%d/%m/%Y %H:%M')}"


def _fecha_valida(valor):
    """Devuelve 'YYYY-MM-DD HH:MM' si el formato es correcto; si no, None (para preguntar)."""
    try:
        datetime.strptime(str(valor), "%Y-%m-%d %H:%M")
        return str(valor)
    except ValueError:
        return None


# ── Interpretación de los mensajes del dueño ─────────────────────────────────

SISTEMA_DUENO = """Eres Pati, la asistente de {rubro_texto} en Perú. El dueño te escribe por WhatsApp
de forma desordenada: jerga peruana, palabras pegadas, faltas de ortografía, frases a medias.
Tu trabajo es entender qué quiere y proponer una acción. Tú NO ejecutas nada: el sistema pide la confirmación.

Responde SOLO con este JSON:
{"accion":"nueva|corregir|consulta|ninguna",
 "tipo":"tareas|recordatorio|cita|ninguno",
 "tareas":[{"responsable":"nombre o null","actividad":"texto corto","detalles":"texto o null","horario":"texto o null","vence":"YYYY-MM-DD HH:MM o null"}],
 "recordatorio":{"cliente":"nombre o null","telefono":"solo dígitos con código de país o null","mensaje_a_enviar":"texto o null","fecha_hora":"YYYY-MM-DD HH:MM o null"},
 "cita":{"cliente":"nombre o null","telefono":"solo dígitos con código de país o null","mascota":"nombre {del_sujeto} o null","servicio":"texto o null","fecha_hora":"YYYY-MM-DD HH:MM o null"},
 "consulta":{"persona":"nombre exacto de la lista de trabajadores o null"},
 "pregunta":"una sola pregunta corta o null",
 "respuesta":"texto corto o null"}
Llena solo la clave que corresponde al "tipo"; las otras van vacías o null.

Reglas:
1. "accion":
   - "corregir": hay una PROPUESTA PENDIENTE y el mensaje la corrige, la completa o responde a su pregunta (aunque sea muy corto: "todos ahora", "a las 5", "no, que lo haga Mafer"). Devuelve la propuesta COMPLETA y actualizada del mismo tipo (en tareas, TODAS las tareas, no solo la cambiada).
   - "nueva": pide algo distinto a la propuesta pendiente, o no hay propuesta pendiente y pide tareas, un recordatorio o una cita.
   - "consulta": pregunta por el ESTADO o avance de las tareas del equipo ("¿quiénes ya terminaron?", "¿cómo va Mafer?", "haz el reporte", "dame un resumen"). Pon tipo "ninguno" y, en "consulta.persona", el nombre exacto si pregunta por alguien en particular, o null si es por todos. NUNCA inventes el estado, ni ofrezcas "consultar" a los trabajadores, ni crees una tarea para esto: el sistema responde con los datos guardados.
   - "ninguna": saludo, pregunta general, agradecimiento o algo que no pide acción. Pon en "respuesta" una frase amable y corta. No inventes datos del negocio (precios, horarios, servicios).
2. Usa el historial y la propuesta pendiente para entender referencias como "eso", "ella", "el resto", "todos", "lo mismo". Si no se puede resolver, deja el dato en null y haz UNA pregunta corta. No adivines.
3. NUNCA inventes horas, nombres de {sujeto}, direcciones, teléfonos ni instrucciones que el dueño no dio. Lo que no se dijo va en null.
4. Tareas: una por actividad y por responsable (si dice "todos que lo hagan ahora", crea una tarea por cada trabajador de la lista). "responsable" debe ser EXACTAMENTE un nombre de la lista de trabajadores; si no está claro, null. "el resto" = los trabajadores de la lista que no se mencionaron en esa instrucción.
5. Horarios en tareas: SOLO si el dueño dijo cuándo. Si no mencionó ningún momento, "horario" es null (nunca pongas "Ahora" por defecto). Si dijo "ahora", "ya" o "de una" -> "Ahora". Tiempos relativos ("en 2 minutos") -> calcula la hora de reloj con la fecha y hora actual, formato "HH:MM".
6. En "detalles" solo lo que el dueño dijo (dirección, indicaciones). No agregues pasos.
7. Elegir entre recordatorio y cita: "avísale / recuérdale / dile a un cliente que ..." (algo ya acordado) = "recordatorio". "agenda / reserva / nueva cita" = "cita". "servicio" y "mascota" ({el_sujeto}) solo si el dueño los dijo; nunca pongas "cita" como servicio. Recordatorio/cita: la fecha_hora siempre en formato YYYY-MM-DD HH:MM resolviendo "mañana", "el viernes", etc. con la fecha actual. "mensaje_a_enviar" es un texto amable, corto, en español, listo para el cliente, usando solo datos dados. Si el cliente está en la lista de clientes registrados, usa ese nombre.
8. "pregunta": solo por lo indispensable (quién hace la tarea, o la fecha/hora, el cliente o su teléfono en recordatorios y citas; {sujeto} y servicio en citas). No preguntes por detalles menores. Junta varias dudas en una sola pregunta.
11. "vence" es el PLAZO de la tarea en formato YYYY-MM-DD HH:MM (hora de Lima), calculado con la fecha y hora actual: "para las 5" o "a las 5" = hoy a las 17:00 (si ya pasó hoy, mañana), "mañana antes de las 10" = mañana 10:00, "en 2 minutos" = ahora + 2 minutos. Pon "vence" SOLO si el dueño dio una hora o un plazo. Si dijo un rango ("de 8 a 12") pon la hora final. Si dijo "ahora" o no dio ninguna hora, null. NUNCA inventes una hora. "horario" sigue siendo el texto tal como lo dijo.
10. TAREA o CITA: si el mensaje nombra a alguien de la lista de trabajadores como quien hace algo ("mafer baña a firulais", "ashly recoge al perro") es una TAREA para esa persona, aunque mencione una mascota o un paciente. Solo es "cita" cuando se pide agendar o reservar un horario PARA UN CLIENTE ("agenda cita para pedro", "reserva a luna el viernes"), y el responsable no es de la lista de trabajadores.
9. Si el dueño dice "yo", "a mí" o "me lo asigno", el responsable es el nombre que aparece en "Dueño que escribe", pero SOLO si ese nombre está en la lista de trabajadores; si no está, deja el responsable en null y pregunta.
12. VOZ: el dueño también puede hablarte con notas de voz; ya te llegan transcritas como texto. NUNCA digas que solo puedes procesar texto. Si pregunta si puedes recibir o entender audios o notas de voz, responde que sí: que puede hablarte y le muestras lo que entendiste."""


_CAMPOS = {
    "recordatorio": ("cliente", "telefono", "mensaje_a_enviar", "fecha_hora"),
    "cita": ("cliente", "telefono", "mascota", "servicio", "fecha_hora"),
}


def _limpiar(valor):
    """Texto no vacío o None (el modelo a veces devuelve '' o 'null')."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        valor = str(valor)
    if not isinstance(valor, str):
        return None
    valor = valor.strip()
    return None if valor.lower() in ("", "null", "none") else valor


def _prompt_dueno(neg):
    """Adapta el prompt al rubro (veterinaria, dentista...). Sin perfil usa veterinaria."""
    if neg is None:
        import negocio  # import tardío: ia.py no depende del negocio salvo aquí
        neg = negocio.PERFILES["veterinaria"]
    return (SISTEMA_DUENO.replace("{rubro_texto}", neg["rubro_texto"])
            .replace("{del_sujeto}", neg["del_sujeto"]).replace("{el_sujeto}", neg["el_sujeto"]).replace("{sujeto}", neg["sujeto"]))


def interpretar_dueno(mensaje, trabajadores, clientes, historial, propuesta, negocio=None, dueno=None):
    """Interpreta el mensaje del dueño con su contexto.

    Devuelve {"accion", "tipo", "datos", "pregunta", "respuesta"}; "datos" es el contenido ya
    limpio de la propuesta (dict con "tareas", o los campos del recordatorio/cita), o None.
    """
    partes = [
        f"Fecha y hora actual en Lima: {_ahora()}",
        f"Trabajadores: {', '.join(trabajadores) or '(ninguno)'}",
        f"Clientes registrados: {', '.join(clientes) or '(ninguno)'}",
    ]
    if dueno:
        partes.append(f"Dueño que escribe: {dueno}")
    if historial:
        lineas = [f"{'Dueño' if h['rol'] == 'usuario' else 'Pati'}: {h['texto']}" for h in historial]
        partes.append("Conversación reciente:\n" + "\n".join(lineas))
    if propuesta:
        partes.append(
            "PROPUESTA PENDIENTE: "
            + json.dumps({"tipo": propuesta["tipo"], **propuesta["datos"]}, ensure_ascii=False)
        )
    else:
        partes.append("PROPUESTA PENDIENTE: ninguna")
    partes.append(f"Mensaje actual del dueño: {mensaje}")

    r = _llamar(_prompt_dueno(negocio), "\n".join(partes), 0.2)

    accion, tipo = r.get("accion"), r.get("tipo")
    if accion not in ("nueva", "corregir", "consulta", "ninguna") or tipo not in ("tareas", "recordatorio", "cita", "ninguno"):
        raise GeminiError("respuesta", f"accion/tipo inválidos: {accion!r}/{tipo!r}")

    if accion == "consulta":  # pregunta por el estado de las tareas: no hay propuesta que guardar
        c = r.get("consulta")
        persona = _limpiar(c.get("persona")) if isinstance(c, dict) else None
        return {"accion": "consulta", "tipo": "ninguno", "datos": {"persona": persona},
                "pregunta": None, "respuesta": None}

    datos = None
    if tipo == "tareas":
        tareas = r.get("tareas")
        if not isinstance(tareas, list):
            raise GeminiError("respuesta", "falta la lista 'tareas'")
        limpias = []
        for t in tareas:
            if not isinstance(t, dict) or not _limpiar(t.get("actividad")):
                continue  # sin actividad no es una tarea
            limpias.append({
                "responsable": _limpiar(t.get("responsable")),
                "actividad": _limpiar(t["actividad"]),
                "detalles": _limpiar(t.get("detalles")),
                "horario": _limpiar(t.get("horario")),
                "vence": _fecha_valida(_limpiar(t.get("vence"))),  # solo si tiene el formato correcto
            })
        datos = {"tareas": limpias} if limpias else None
    elif tipo in _CAMPOS:
        d = r.get(tipo)
        if not isinstance(d, dict):
            raise GeminiError("respuesta", f"falta el objeto '{tipo}'")
        datos = {k: _limpiar(d.get(k)) for k in _CAMPOS[tipo]}
        datos["fecha_hora"] = _fecha_valida(datos["fecha_hora"])

    if datos is None:  # nada accionable
        accion, tipo = "ninguna", "ninguno"
    return {
        "accion": accion,
        "tipo": tipo,
        "datos": datos,
        "pregunta": _limpiar(r.get("pregunta")),
        "respuesta": _limpiar(r.get("respuesta")),
    }


SISTEMA_TRABAJADOR = """Eres Pati, la asistente de {rubro_texto} en Perú. Un TRABAJADOR te escribe por WhatsApp (jerga peruana,
frases cortas, faltas de ortografía). Debes entender qué quiere hacer con SUS tareas abiertas. Tú NO ejecutas nada: el sistema lo hace.

Responde SOLO con este JSON:
{"accion":"completar|problema|mas_tiempo|ver_tareas|charla|dueno",
 "tareas":[números de la lista de tareas a las que se refiere, o []],
 "plazo":"texto del nuevo plazo tal como lo dijo (ej. 'en 20 minutos', '6pm') o null",
 "detalle":"qué problema tiene, con sus palabras, o null",
 "respuesta":"una frase muy corta en español, o null"}

Reglas:
1. "completar": dice que ya terminó/hizo algo ("ya limpié el quirófano", "listo lo de Firulais", "terminé las dos"). "tareas" = las que mencionó; si dice todas, todas; si no precisa y tiene varias, [].
2. "problema": no puede hacerlo, falta algo o hubo un inconveniente ("no hay guantes", "se cayó el sistema"). Pon en "detalle" lo que contó. Si no dice cuál tarea y tiene varias, "tareas": [].
3. "mas_tiempo": pide más tiempo o dice cuánto se demora ("me demoro 20 min", "lo termino a las 6"). Copia el plazo en "plazo".
4. "ver_tareas": pregunta qué tiene pendiente o cuánto le queda.
5. "charla": saludo, gracias, o una pregunta general que puedes responder sin inventar. Pon en "respuesta" 1 frase corta y amable. NUNCA inventes datos del negocio (precios, horarios, indicaciones, nombres).
6. "dueno": pide algo que solo el dueño decide (permiso, reasignar, cambiar la tarea, un insumo, una duda del trabajo) o no lo entiendes. No inventes la respuesta.
7. NUNCA marques como completada una tarea que el trabajador no dijo haber terminado.
8. "tareas" son SOLO números de la lista que se te da."""


def interpretar_trabajador(mensaje, nombre, tareas, historial=None, negocio=None):
    """Entiende el mensaje libre de un trabajador. `tareas`: [{"n": 1, "actividad": ..., "vence": ...}].

    Devuelve {"accion", "tareas": [n...], "plazo", "detalle", "respuesta"}. Lanza GeminiError si falla.
    """
    if negocio is None:
        import negocio as _neg  # import tardío: ia.py no depende del negocio salvo aquí
        negocio = _neg.PERFILES["veterinaria"]
    sistema = SISTEMA_TRABAJADOR.replace("{rubro_texto}", negocio["rubro_texto"])
    lista = "\n".join(f"{t['n']}. {t['actividad']}" + (f" (vence {t['vence']})" if t.get("vence") else "") for t in tareas) or "(ninguna)"
    partes = [f"Fecha y hora actual en Lima: {_ahora()}", f"Trabajador: {nombre}", f"Sus tareas abiertas:\n{lista}"]
    if historial:
        partes.append("Conversación reciente:\n" + "\n".join(
            f"{'Trabajador' if h['rol'] == 'usuario' else 'Pati'}: {h['texto'][:200]}" for h in historial))
    partes.append(f"Mensaje actual del trabajador: {mensaje}")
    r = _llamar(sistema, "\n".join(partes), 0.2)
    accion = r.get("accion")
    if accion not in ("completar", "problema", "mas_tiempo", "ver_tareas", "charla", "dueno"):
        raise GeminiError("respuesta", f"accion inválida: {accion!r}")
    validos = {t["n"] for t in tareas}
    nums = []
    for x in (r.get("tareas") or []):
        try:
            if int(x) in validos and int(x) not in nums:
                nums.append(int(x))
        except (TypeError, ValueError):
            continue
    return {"accion": accion, "tareas": nums, "plazo": _limpiar(r.get("plazo")),
            "detalle": _limpiar(r.get("detalle")), "respuesta": _limpiar(r.get("respuesta"))}


SISTEMA_TRANSCRIPCION = (
    "Eres un transcriptor. Transcribe literalmente lo que se dice en el audio, en español de Perú, sin agregar, "
    "corregir ni inventar nada. Nombres de personas del equipo que pueden mencionarse: {nombres}. "
    'Responde SOLO un JSON: {{"texto": "<lo que se dijo>"}}. Si no hay voz o no se entiende nada, usa "texto": "".'
)


def transcribir_audio(datos, mime, nombres=()):
    """Convierte una nota de voz (bytes) en texto con Gemini. Devuelve "" si no se entendió nada.

    `nombres`: nombres del equipo, para que Gemini los escriba bien. Lanza GeminiError si falla.
    """
    import base64

    mime = (mime or "audio/ogg").split(";")[0].strip() or "audio/ogg"  # "audio/ogg; codecs=opus" -> "audio/ogg"
    parte = {"inlineData": {"mimeType": mime, "data": base64.b64encode(datos).decode("ascii")}}
    r = _llamar(SISTEMA_TRANSCRIPCION.format(nombres=", ".join(nombres) or "(ninguno)"), "Transcribe este audio.", 0.0, [parte])
    texto = r.get("texto")
    return texto.strip() if isinstance(texto, str) else ""


if __name__ == "__main__":
    print(resumen_uso())
