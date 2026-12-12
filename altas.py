"""PatiCare - agregar personas al equipo desde el chat (reglas fijas, sin IA).

«agrega a Ana 987654321», «registra a Luis como empleado, su número es 999 888 777», «agrega a mi hermana como dueña»...
Solo se reconoce el pedido si trae un número de WhatsApp o dice claramente que es una persona del equipo
(trabajador, empleado, dueño, equipo...), para no confundirlo con «agrega una cita» o «agrega una tarea».
"""
import re
import unicodedata

VERBO = re.compile(
    r"^\s*(?:por favor\s+)?(?:(?:quiero|puedes|podrias|necesito|deseo|me gustaria)\s+(?:que\s+)?)?"
    r"(?:agrega|agregar|agregame|agregale|anade|anadir|suma|sumar|registra|registrar|incorpora|incorporar|"
    r"incluye|incluir|da de alta|dar de alta|crea|crear)\b")
PALABRAS_EQUIPO = re.compile(r"\b(trabajador|trabajadora|empleado|empleada|colaborador|colaboradora|dueno|duena|jefe|jefa|"
                             r"socio|socia|equipo|miembro|integrante)\b")
ROL_DUENO = re.compile(r"\b(dueno|duena|jefe|jefa|socio|socia)\b")
TELEFONO = re.compile(r"(?<!\d)\+?\d(?:[\s\-]?\d){8,14}(?!\d)")
RELLENO = set("""a al la el los las un una uno nuevo nueva como de del en mi mis tu su equipo miembro integrante colaborador
colaboradora trabajador trabajadora empleado empleada dueno duena jefe jefa socio socia por favor que con numero telefono tel
cel celular whatsapp wsp es y para se llama llamada llamado nombre persona gente quiero puedes necesito si ok dale""".split())

NO_NOMBRES = set("hola buenas buenos dias tardes noches manana hoy ahora gracias cita citas recordatorio mensaje pedido urgente luego despues".split())


def _st(texto):
    """Minúsculas y sin tildes (la ñ pasa a n; el largo no cambia)."""
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def normalizar_telefono(crudo):
    """Teléfono en formato internacional sin «+». None si no parece un número de WhatsApp."""
    d = re.sub(r"\D", "", crudo or "")
    if len(d) == 9 and d.startswith("9"):
        return "51" + d
    if len(d) == 11 and d.startswith("519"):
        return d
    if 10 <= len(d) <= 15 and not d.startswith("0"):
        return d  # número de otro país
    return None


def _buscar_telefono(texto):
    m = TELEFONO.search(texto)
    return (normalizar_telefono(m.group(0)), m) if m else (None, None)


def _nombre(texto):
    """Nombre: las primeras 1 a 3 palabras que no son de relleno (se corta en cuanto aparece una de relleno)."""
    palabras = []
    for tok in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", texto):
        if _st(tok) in RELLENO:
            if palabras:
                break
            continue
        palabras.append(tok)
        if len(palabras) == 3:
            break
    nombre = " ".join(palabras).title()
    return nombre if 2 <= len(nombre) <= 25 else None


def _extraer(resto):
    tel, m = _buscar_telefono(resto)
    sin_tel = (resto[:m.start()] + " " + resto[m.end():]) if m else resto
    return {"nombre": _nombre(sin_tel), "telefono": tel, "telefono_crudo": bool(m) or bool(re.search(r"\d{5,}", resto)),
            "rol": "maestro" if ROL_DUENO.search(_st(resto)) else "trabajador"}


def parse(texto):
    """Pedido de agregar a alguien al equipo: {"nombre", "telefono", "rol"} (campos que falten, None). None si no lo es."""
    bajo = _st(texto)
    m = VERBO.match(bajo)
    if not m:
        return None
    resto = texto[m.end():]
    if not (TELEFONO.search(resto) or PALABRAS_EQUIPO.search(_st(resto))):
        return None
    return _extraer(resto)


def parse_solo_datos(texto):
    """«Ashley 900 000 234», «Ana: 987654321», «987654321 Ana»: solo un nombre y un número, nada más.
    Se usa únicamente cuando Pati está esperando que el dueño agregue a su equipo (ver logica._control_nuevo)."""
    tel, m = _buscar_telefono(texto)
    if tel is None:
        return None
    resto = texto[:m.start()] + " " + texto[m.end():]
    if re.search(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ\s,:;\-\.]", resto):
        return None  # hay otras cosas (números, símbolos): no es solo «nombre + número»
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", resto)
    if not 1 <= len(palabras) <= 3 or any(_st(p) in RELLENO or _st(p) in NO_NOMBRES for p in palabras):
        return None
    nombre = " ".join(palabras).title()
    if not 2 <= len(nombre) <= 25:
        return None
    return {"nombre": nombre, "telefono": tel, "telefono_crudo": True, "rol": "trabajador"}


def respuesta_datos(texto):
    """Respuesta a «dime su nombre y su número»: lo que haya de nombre y de teléfono."""
    return _extraer(texto)
