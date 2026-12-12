"""PatiCare - bienvenida e inducción por el chat (reglas fijas, sin IA).

Al registrarse, el dueño recibe un mensaje CORTO con 3 botones:
  · Suma a tu equipo        → cómo se une su gente (código de equipo) o cómo agregarla por número.
  · Ver qué puedo hacer     → la lista completa de funciones + sticker + «¿Quedó claro? Sí / No».
  · Iniciar inducción       → Pati lo acompaña como un asesor, probando lo más importante paso a paso:
        ¿ya registraste a tu equipo? → ¿quieres probar todo? → tarea por audio → tarea con plazo →
        «¿cómo va todo?» → encuesta al equipo → cancelar una tarea.
    Cada paso se da por cumplido cuando el dueño de verdad lo hace (el sistema avisa con `evento`).
    «saltar» pasa al siguiente y «salir» termina la inducción.
El empleado recibe un solo mensaje corto con lo que verá y cómo responder.

Todas las funciones reciben `decir(texto, botones=None)`: quien escribe en el chat de la persona.
"""
import re

import db
import negocio

PIDE_TUTORIAL = re.compile(r"^(tutorial|onboarding|primeros pasos|como empiezo|como se usa|como te uso|empezar|empecemos|"
                           r"guia|guiame|que hago primero|por donde empiezo|inicio|menu)$")
PIDE_INDUCCION = re.compile(r"^(iniciar (la )?induccion|induccion|empezar (la )?induccion|quiero (la )?induccion|"
                            r"hazme (la )?induccion|inducir)$")
SALIR = re.compile(r"^(salir|terminar|salir de la induccion|terminar induccion|terminar la induccion|ya no quiero la induccion)$")
SALTAR = {"saltar", "siguiente", "omitir", "skip", "saltalo", "saltar paso", "pasar"}
SI = {"si", "sii", "siii", "claro", "dale", "vamos", "probemos", "ok", "oki", "listo", "ya", "ya estan", "si ya estan",
      "si entendi", "entendi", "si probemos", "si quiero", "quiero"}
NO = {"no", "aun no", "todavia no", "ahora no", "luego", "mas tarde", "no entendi", "no del todo", "nop"}

BOTONES_INICIO = [("Suma a tu equipo", "ob:equipo"), ("Ver qué puedo hacer", "ob:ayuda"), ("Iniciar inducción", "ob:guia")]
BOTONES_INDUCCION = [("Iniciar inducción", "ob:guia")]
TEXTOS_BOTON = {"suma a tu equipo": "ob:equipo", "sumar a tu equipo": "ob:equipo", "sumar equipo": "ob:equipo",
                "ver que puedo hacer": "ob:ayuda", "ver todo": "ob:ayuda", "que puedes hacer": "ob:ayuda"}

PASOS = ["audio", "plazo", "estado", "encuesta", "control"]  # lo que se prueba, en orden


def _link_pati():
    numero = str((negocio.config().get("lineas") or {}).get("central") or "").replace("+", "").replace(" ", "")
    return f"https://wa.me/{numero}?text=Hola" if numero else None


def texto_dueno(nombre, prueba=False, codigo=None):
    """Bienvenida corta del dueño (los botones los pone quien la envía)."""
    donde = " en el equipo de prueba" if prueba else ""
    return f"¡Listo, {nombre}! 🎉 Ya eres *dueño*{donde}. Soy *Pati* 🐙, tu asistente en WhatsApp.\n\n¿Qué quieres hacer primero?"


def texto_empleado(nombre, dueno=None, prueba=False):
    quien = f"*{dueno}* te agregó" if dueno else "Te agregaron"
    donde = " al equipo de prueba" if prueba else " a su equipo"
    return (f"¡Hola, {nombre}! 🐙 Soy *Pati*. {quien}{donde}.\n\n"
            "Aquí te voy a escribir tus tareas, con su plazo. Cuando termines, toca:\n"
            "✅ *Listo* · ⚠️ *Problema* (me cuentas qué pasó) · ⏳ *Más tiempo*\n\n"
            "Para ver lo que tienes pendiente escribe *mis pendientes*.")


def texto_equipo(persona):
    """Cómo sumar gente al equipo (con el código de equipo si es un equipo de prueba)."""
    codigo = db.codigo_de_grupo(db.grupo_de(persona))
    if codigo:
        return ("👥 *Suma a tu equipo*\n\n"
                f"Tus empleados escanean el QR, escriben *probar*, eligen *2* y escriben tu código de equipo: *{codigo}* 🔑\n\n"
                "O agrégalos tú: *agrega a Ana 987654321*\n"
                "Si olvidas tu código, escribe *mi código*.")
    return "👥 *Suma a tu equipo*\n\nEscríbeme *agrega a Ana 987654321* (su nombre y su WhatsApp) y yo la registro, con tu SÍ."


# ── estado ────────────────────────────────────────────────────────────────────

def _paso(persona):
    return db.get_estado(persona["id"]).get("onboarding")


def _guardar(persona, paso):
    estado = db.get_estado(persona["id"])
    if paso is None:
        estado.pop("onboarding", None)
    else:
        estado["onboarding"] = paso
    db.set_estado(persona["id"], estado)


def _sticker(salida, persona, nombre):
    enviar = getattr(salida, "sticker", None)
    if enviar is None:
        return
    try:
        enviar(persona["telefono"], nombre)
    except Exception as e:  # un sticker nunca debe romper la conversación
        print(f"[STICKER] no se pudo enviar ({type(e).__name__}: {e})")


def _empleado(persona):
    """Nombre del primer empleado del equipo de este dueño (None si todavía no tiene)."""
    with db.en_grupo(db.grupo_de(persona)):
        otros = [w["nombre"] for w in db.asignables() if w["id"] != persona["id"]]
    return otros[0] if otros else None


# ── bienvenida ────────────────────────────────────────────────────────────────

def iniciar(salida, persona, decir, prueba=False, codigo=None):
    """Bienvenida (también la repite «tutorial»). Dueño: mensaje corto con 3 botones. Empleado: un mensaje."""
    if persona["rol"] == "maestro":
        _guardar(persona, "inicio")
        decir(texto_dueno(persona["nombre"], prueba), BOTONES_INICIO)
    else:
        _guardar(persona, None)
        decir(texto_empleado(persona["nombre"], None, prueba))
    _sticker(salida, persona, "saludo")


# ── botones y texto ───────────────────────────────────────────────────────────

def boton(salida, persona, bid, decir):
    """Toque en un botón «ob:...»."""
    import logica  # import tardío: logica importa este módulo
    if persona["rol"] != "maestro":
        return
    if bid == "ob:equipo":
        _guardar(persona, "equipo_info")
        decir(texto_equipo(persona) + "\n\nCuando estén todos, toca *Iniciar inducción* y probamos juntos.", BOTONES_INDUCCION)
    elif bid == "ob:ayuda":
        _guardar(persona, "ent")
        decir(logica.texto_ayuda_dueno(persona))
        _sticker(salida, persona, "ideas")
        decir("¿Quedó claro?", [("✅ Sí, entendí", "ob:ent_si"), ("❌ No del todo", "ob:ent_no")])
    elif bid == "ob:ent_si":
        _guardar(persona, "inicio")
        decir("¡Genial! 🙌 Cuando quieras practicar, toca el botón y lo probamos juntos.", BOTONES_INDUCCION)
    elif bid == "ob:ent_no":
        _guardar(persona, "inicio")
        decir("Sin problema 🙂 Lo vemos juntos, paso a paso, con ejemplos reales. ¿Empezamos?", BOTONES_INDUCCION)
    elif bid == "ob:guia":
        _guardar(persona, "eq")
        decir("🎓 *Inducción*: te acompaño paso a paso (escribe *salir* cuando quieras).\n\n"
              "¿Ya registraste a todos los miembros de tu equipo?",
              [("Sí, ya están", "ob:eq_si"), ("Todavía no", "ob:eq_no")])
    elif bid == "ob:eq_no":
        _guardar(persona, "equipo_info")
        decir(texto_equipo(persona) + "\n\nCuando estén todos, toca *Iniciar inducción*.", BOTONES_INDUCCION)
    elif bid == "ob:eq_si":
        _guardar(persona, "probar")
        decir("¡Perfecto! ¿Quieres probar conmigo todas las funciones?", [("Sí, probemos", "ob:probar_si"), ("Ahora no", "ob:probar_no")])
    elif bid == "ob:probar_no":
        _guardar(persona, None)
        decir("Está bien 🙂 Cuando quieras, escribe *inducción*. Mientras tanto, escríbeme normal y te ayudo.")
    elif bid == "ob:probar_si":
        if _empleado(persona) is None:
            _guardar(persona, "equipo_info")
            decir("Para probar necesito al menos un empleado en tu equipo 🙂\n\n" + texto_equipo(persona), BOTONES_INDUCCION)
        else:
            _ir(salida, persona, PASOS[0], decir)


def texto(salida, persona, t, decir):
    """Texto (ya normalizado) del dueño: ¿era para la guía? True si la atendió."""
    if persona["rol"] != "maestro":
        return False
    if PIDE_INDUCCION.match(t):
        boton(salida, persona, "ob:guia", decir)
        return True
    if PIDE_TUTORIAL.match(t):
        iniciar(salida, persona, decir, prueba=db.es_demo(db.grupo_de(persona)))
        return True
    if t in TEXTOS_BOTON:
        boton(salida, persona, TEXTOS_BOTON[t], decir)
        return True
    paso = _paso(persona)
    pares = {"eq": ("ob:eq_si", "ob:eq_no"), "probar": ("ob:probar_si", "ob:probar_no"), "ent": ("ob:ent_si", "ob:ent_no")}
    if paso in pares:
        if t in SI:
            boton(salida, persona, pares[paso][0], decir)
            return True
        if t in NO:
            boton(salida, persona, pares[paso][1], decir)
            return True
    if paso in PASOS:
        if SALIR.match(t):
            _guardar(persona, None)
            decir("Listo, salimos de la inducción 🙂 Cuando quieras retomarla, escribe *inducción*.")
            return True
        if t in SALTAR:
            _siguiente(salida, persona, paso, decir)
            return True
    return False


# ── la inducción paso a paso ──────────────────────────────────────────────────

def _prompt(paso, emp, n, total):
    cab = f"*Paso {n} de {total}* · "
    pie = "\n\n(Escribe *saltar* si quieres pasar al siguiente.)"
    if paso == "audio":
        return (f"🎙️ {cab}Delega con un audio\n\nMándame un *audio* diciéndole a *{emp}* que haga una tarea. "
                f"Por ejemplo: «{emp}, limpia el quirófano». Yo te la muestro y tú confirmas con *SÍ*." + pie)
    if paso == "plazo":
        return (f"⏰ {cab}Ponle un plazo\n\nAhora escríbeme una tarea con hora: «{emp}, revisa la caja en 1 hora». "
                f"Le recuerdo antes de que venza y te aviso si no la completa." + pie)
    if paso == "estado":
        return f"📊 {cab}Mira cómo va\n\nPregúntame: «*¿cómo va todo?*»" + pie
    if paso == "encuesta":
        return (f"📋 {cab}Pregúntale al equipo\n\nEscríbeme: «*pregúntale al equipo si pueden quedarse hasta las 8*». "
                "Les llega una encuesta y te cuento quién votó." + pie)
    return f"🛠️ {cab}Cambia de idea\n\nCancela una tarea: «*cancela lo de {emp}*»." + pie


def _ir(salida, persona, paso, decir):
    _guardar(persona, paso)
    emp = _empleado(persona) or "tu empleado"
    decir(_prompt(paso, emp, PASOS.index(paso) + 1, len(PASOS)))


def _siguiente(salida, persona, paso, decir):
    i = PASOS.index(paso) + 1
    if i < len(PASOS):
        _ir(salida, persona, PASOS[i], decir)
        return
    _guardar(persona, None)
    decir("🎉 *¡Listo, ya probaste lo esencial!*\n\nDelegaste con audio, pusiste plazos, viste el estado, preguntaste al equipo "
          "y cambiaste una tarea. Escribe *ayuda* para ver todo lo demás, o *inducción* para repetirlo.")
    _sticker(salida, persona, "exito")


def evento(salida, persona, que, decir, nombre=None, plazo=False):
    """Algo pasó (que = "equipo" | "tarea" | "estado" | "encuesta" | "cancelar"). Si era lo que la inducción esperaba,
    se celebra y se pasa al siguiente paso."""
    paso = _paso(persona)
    if que == "equipo":
        estado = db.get_estado(persona["id"])
        if paso in ("inicio", "equipo_info", "ent") and not estado.get("tip_induccion"):
            estado["tip_induccion"] = True
            db.set_estado(persona["id"], estado)
            decir("💡 Cuando ya estén todos tus empleados, toca el botón y probamos juntos.", BOTONES_INDUCCION)
        return
    esperado = {"audio": "tarea", "plazo": "tarea", "estado": "estado", "encuesta": "encuesta", "control": "cancelar"}
    if paso not in esperado or esperado[paso] != que or (paso == "plazo" and not plazo):
        return
    decir("✅ ¡Muy bien!")
    _siguiente(salida, persona, paso, decir)
