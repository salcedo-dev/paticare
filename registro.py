"""PatiCare - modo registro para el jurado (equipo de prueba).

Quien escanea el QR escribe «probar». Pati le pide su nombre y si entra como dueño o empleado, y le avisa a quien
administra con un código corto de 4 dígitos. Hay dos formas de entrar:
  1. el administrador responde «aprobar» (o «aprobar 4821»), o
  2. el administrador le dice el código a la persona y ella se lo escribe a Pati.
Cada número tiene su propio código, que sirve una sola vez y vence a las 2 horas.
Un DUEÑO que entra arma su propio equipo de prueba y recibe un «código de equipo» de 4 dígitos. Un EMPLEADO no necesita
aprobación: se une escribiendo el código de equipo de su dueño (así queda relacionado con él). Cada equipo de prueba
(grupo «demo-4821») es independiente: ve y toca solo a su gente, nunca al equipo real ni a otras mesas (ver db.grupo_actual).
Sin IA: todo son reglas fijas.
"""
import re
import secrets
import unicodedata
from datetime import datetime, timedelta

import db
import negocio
import onboarding

MAX_PENDIENTES = 30        # solicitudes abiertas a la vez (evita que alguien llene la cola)
MAX_INTENTOS = 5           # códigos equivocados antes del bloqueo
BLOQUEO_MIN = 60
LARGO_NOMBRE = 25

DISPARADOR = re.compile(r"\b(probar|probarte|prueba|probarla|registrar\w*|demo|unirme|entrar)\b", re.I)
CANCELAR = re.compile(r"^\s*(cancelar|salir|no quiero)\s*$", re.I)
APROBAR = re.compile(r"^\s*(aprobar|aprobado|rechazar)(?:\s+(\d{4}))?\s*$", re.I)
CODIGO = re.compile(r"^\s*(\d{4})\s*$")
RETIRAR = re.compile(r"^\s*(retirar|terminar|limpiar)\s+(demo|prueba)\s*$", re.I)
VER = re.compile(r"^\s*(solicitudes|pendientes de registro)\s*$", re.I)


def activo():
    return bool(negocio.config().get("registro_demo", False))


def _norm(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _nombre_limpio(texto):
    """Primer nombre o apodo: solo letras, tildes y espacios, de 2 a 25 caracteres. None si no sirve."""
    t = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]", "", texto or "").strip()
    t = re.sub(r"\s+", " ", t)
    if len(t) < 2 or len(t) > LARGO_NOMBRE:
        return None
    return t.title()


def _rol(texto):
    t = _norm(texto)
    if t.strip() in ("1", "dueno", "dueña") or re.search(r"\b(dueno|jefe|jefa|gerente|propietari\w*)\b", t):
        return "maestro"
    if t.strip() == "2" or re.search(r"\b(empleado|empleada|trabajador\w*|colaborador\w*)\b", t):
        return "trabajador"
    return None


def _nuevo_codigo():
    while True:
        c = f"{secrets.randbelow(10000):04d}"
        if not db.codigo_en_uso(c):
            return c


def _admins():
    with db.en_grupo(""):  # quien administra PatiCare es del equipo real
        return db.personas_con_extra("admin") or db.duenos()


def _avisar_admins(salida, texto):
    for a in _admins():
        try:
            with db.como("registro_demo"):
                salida.enviar(a["telefono"], texto)
        except Exception as e:
            print(f"[ERROR registro: aviso al administrador] {type(e).__name__}: {e}")


def _etiqueta_rol(rol):
    return "dueño" if rol == "maestro" else "empleado"


def _registrar(salida, sol, via, enviar_a_usuario, avisar=True, grupo=None):
    """Da de alta a la persona, le da la bienvenida y avisa al administrador. `enviar_a_usuario(texto)` le escribe."""
    persona = db.registrar_demo(sol["telefono"], sol["lid"], sol["nombre"], sol["rol"], grupo)
    if persona is None:
        enviar_a_usuario("Este número ya está registrado en PatiCare 🙂")
        db.borrar_solicitud(sol["telefono"])
        return None
    onboarding.iniciar(salida, persona, enviar_a_usuario, prueba=True, codigo=db.codigo_de_grupo(db.grupo_de(persona)))
    if avisar:
        _avisar_admins(salida, f"✅ *{persona['nombre']}* entró al equipo de prueba como *{_etiqueta_rol(persona['rol'])}* ({via}).")
    return persona


def atender(salida, telefono, lid, texto):
    """Mensaje de alguien que NO está en el equipo (o que fue retirado). True si Pati lo manejó aquí."""
    if not activo() or not texto:
        return False
    sol = db.solicitud_de(telefono)
    if sol and sol["bloqueado_hasta"] and sol["bloqueado_hasta"] > datetime.now().strftime("%Y-%m-%d %H:%M:%S"):
        salida.responder("Hubo demasiados intentos. Prueba de nuevo más tarde 🙏")
        return True
    if sol is None:
        if not DISPARADOR.search(texto):
            return False
        if db.solicitudes_abiertas() >= MAX_PENDIENTES:
            salida.responder("Ahora mismo hay muchas personas probando a Pati. Inténtalo en unos minutos 🙏")
            return True
        db.crear_solicitud(telefono, lid)
        salida.responder("¡Hola! 👋 Soy *Pati*, la asistente de PatiCare. Para probarme te registro en un equipo de prueba.\n\n"
                         "¿Cómo te llamas? (escribe solo tu nombre)")
        return True
    if CANCELAR.match(texto):
        db.borrar_solicitud(telefono)
        salida.responder("Listo, cancelé tu registro. Si quieres probarme otra vez, escribe *probar* 🙂")
        return True

    paso = sol["paso"]
    if paso == "nombre":
        nombre = _nombre_limpio(texto)
        if nombre is None:
            salida.responder("Escríbeme solo tu nombre, con letras (por ejemplo: *Lucía*).")
        elif db.nombre_ocupado(nombre):
            salida.responder(f"Ya hay alguien llamado *{nombre}*. ¿Puedes agregar una inicial? (por ejemplo: *{nombre} R*)")
        else:
            db.actualizar_solicitud(telefono, nombre=nombre, paso="rol")
            salida.responder(f"Mucho gusto, *{nombre}* 😊\n\n¿Cómo quieres probarme?\n"
                             "*1* · Como *dueño*: mandas tareas y ves cómo va el equipo\n"
                             "*2* · Como *empleado*: recibes tareas y las marcas como listas")
        return True
    if paso == "rol":
        rol = _rol(texto)
        if rol is None:
            salida.responder("Responde *1* para dueño o *2* para empleado.")
            return True
        if rol == "trabajador":  # el empleado se une con el código de equipo de su dueño, sin pasar por el administrador
            db.actualizar_solicitud(telefono, rol=rol, paso="equipo")
            salida.responder(f"Perfecto, *{sol['nombre']}*. Ahora necesito el *código de equipo* de tu dueño (4 dígitos) 🔑\n\n"
                             "Pídeselo: él lo ve escribiéndome *mi código*.")
            return True
        codigo = _nuevo_codigo()
        db.actualizar_solicitud(telefono, rol=rol, codigo=codigo, paso="codigo")
        _avisar_admins(salida, f"🆕 *{sol['nombre']}* quiere entrar al equipo de prueba como *{_etiqueta_rol(rol)}*.\n"
                               f"Su código es *{codigo}*.\n\n"
                               f"• Para dejarlo entrar ahora, responde *aprobar {codigo}*.\n"
                               f"• O dale el código y que me lo escriba.\n"
                               f"• Para negarlo, responde *rechazar {codigo}*.")
        salida.responder(f"Perfecto, *{sol['nombre']}*. Ya le avisé al equipo de PatiCare 📩\n\n"
                         "Pídeles tu *código de 4 dígitos* y escríbemelo aquí. Sirve solo para este número.")
        return True
    if paso == "equipo":
        m = CODIGO.match(texto)
        if m is None:
            salida.responder("Escríbeme el *código de equipo* de tu dueño: son 4 dígitos. Él lo ve escribiéndome *mi código*.")
            return True
        dueno = db.dueno_de_equipo(m.group(1))
        if dueno is None:
            intentos = (sol["intentos"] or 0) + 1
            if intentos >= MAX_INTENTOS:
                bloqueo = (datetime.now() + timedelta(minutes=BLOQUEO_MIN)).strftime("%Y-%m-%d %H:%M:%S")
                db.actualizar_solicitud(telefono, intentos=intentos, bloqueado_hasta=bloqueo)
                salida.responder("Ese código de equipo no existe. Por seguridad te pido que lo intentes más tarde 🙏")
            else:
                db.actualizar_solicitud(telefono, intentos=intentos)
                salida.responder(f"Ese código de equipo no existe 🤔 Confírmalo con tu dueño. Te quedan {MAX_INTENTOS - intentos} intentos.")
            return True
        persona = _registrar(salida, sol, "con el código de equipo", salida.responder, avisar=False, grupo=dueno["grupo"])
        if persona is not None:
            _avisar_dueno(salida, dueno, persona)
        return True
    if paso == "codigo":
        m = CODIGO.match(texto)
        if m is None:
            salida.responder("Escríbeme tu código de 4 dígitos. Si no lo tienes, pídeselo al equipo de PatiCare.")
            return True
        if m.group(1) != sol["codigo"]:
            intentos = (sol["intentos"] or 0) + 1
            if intentos >= MAX_INTENTOS:
                bloqueo = (datetime.now() + timedelta(minutes=BLOQUEO_MIN)).strftime("%Y-%m-%d %H:%M:%S")
                db.actualizar_solicitud(telefono, intentos=intentos, bloqueado_hasta=bloqueo)
                salida.responder("Ese código no es. Por seguridad te pido que lo intentes de nuevo más tarde 🙏")
            else:
                db.actualizar_solicitud(telefono, intentos=intentos)
                salida.responder(f"Ese código no es 🤔 Revisa que sea el de 4 dígitos. Te quedan {MAX_INTENTOS - intentos} intentos.")
            return True
        _registrar(salida, sol, "con su código", salida.responder)
        return True
    return False


def _avisar_dueno(salida, dueno, persona):
    """Le dice al dueño que un empleado se unió a su equipo y avanza su guía de bienvenida."""
    def decir(texto, botones=None):
        try:
            with db.como("registro_demo"):
                salida.enviar(dueno["telefono"], texto, botones) if botones else salida.enviar(dueno["telefono"], texto)
        except Exception as e:
            print(f"[ERROR registro: aviso al dueño] {type(e).__name__}: {e}")
    decir(f"🙌 *{persona['nombre']}* se unió a tu equipo como empleado.")
    onboarding.evento(salida, dueno, "equipo", decir, persona["nombre"])


def es_admin(persona):
    return persona is not None and persona["rol"] == "maestro" and "admin" in (persona["extras"] or "").split(",")


def procesar_admin(salida, admin, texto):
    """Respuestas del administrador a las solicitudes: aprobar, rechazar, ver pendientes o retirar el equipo de prueba.
    True si el mensaje era uno de esos comandos."""
    if not activo() or not es_admin(admin):
        return False
    if RETIRAR.match(texto):
        n = db.retirar_demo()
        salida.responder(f"Listo: retiré a {n} persona(s) del equipo de prueba y cancelé sus tareas abiertas. "
                         "Quedan como clientes y pueden volver a probar escribiendo *probar*.")
        return True
    if VER.match(texto):
        filas = db.solicitudes_con_codigo()
        if not filas:
            salida.responder("No hay solicitudes pendientes.")
        else:
            salida.responder("📋 *Solicitudes pendientes*\n" + "\n".join(
                f"• {f['nombre']} ({_etiqueta_rol(f['rol'])}) — código {f['codigo']}" for f in filas))
        return True
    m = APROBAR.match(texto)
    if not m:
        return False
    rechazar = _norm(m.group(1)) == "rechazar"
    codigo = m.group(2)
    filas = db.solicitudes_con_codigo()
    if codigo:
        filas = [f for f in filas if f["codigo"] == codigo]
    elif len(filas) > 1:
        salida.responder("Hay varias solicitudes. Indica el código:\n" + "\n".join(
            f"• *{'rechazar' if rechazar else 'aprobar'} {f['codigo']}* → {f['nombre']} ({_etiqueta_rol(f['rol'])})" for f in filas))
        return True
    if not filas:
        salida.responder("No encontré esa solicitud. Escribe *solicitudes* para ver las pendientes.")
        return True
    sol = filas[0]
    if rechazar:
        db.borrar_solicitud(sol["telefono"])
        salida.enviar(sol["telefono"], "Por ahora no pude darte acceso 🙏 Si crees que es un error, habla con el equipo de PatiCare.")
        salida.responder(f"Rechacé a *{sol['nombre']}*.")
        return True
    persona = _registrar(salida, sol, "aprobado por ti", lambda t, b=None: salida.enviar(sol["telefono"], t, b) if b else salida.enviar(sol["telefono"], t), avisar=False)
    if persona is not None:
        salida.responder(f"✅ Aprobé a *{persona['nombre']}* como *{_etiqueta_rol(persona['rol'])}*.")
    return True
