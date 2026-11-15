"""Genera los 3 diagramas de PatiCare como HTML con SVG (luego se exportan a PNG con Edge).
d1 = comercial (carriles), d2 = técnico del agente (cómo decide), d3 = arquitectura completa."""
import html

AZUL, AZUL_OSC, PILL, CREMA, FRANJA = "#2F6FE0", "#1F3A8A", "#2563D8", "#FDF9F3", "#D6E5FB"
VERDE, AMARILLO, ROSA, GRIS = "#DDF5E7", "#FCE9A8", "#FBE0E0", "#EEF3FB"


def esc(t):
    return html.escape(t, quote=False)


class Lienzo:
    def __init__(self, w, h, titulo, subtitulo):
        self.w, self.h, self.p = w, h, []
        self.p.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="#E3EEFC"/>')
        self.p.append(f'<rect x="30" y="30" width="{w-60}" height="{h-60}" rx="40" fill="{CREMA}"/>')
        self.p.append(f'<text x="80" y="105" class="t1">{esc(titulo)}</text>')
        self.p.append(f'<text x="80" y="148" class="t2">{esc(subtitulo)}</text>')
        self.p.append(f'<image href="assets/wordmark.png" x="{w-330}" y="62" width="230" height="70" preserveAspectRatio="xMidYMid meet"/>')

    def caja(self, x, y, w, h, lineas, fill="#FFFFFF", stroke="#3A6FE0", size=21, color=AZUL_OSC, negrita=True, rx=20, sw=2.5):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        n = len(lineas)
        paso = size * 1.28
        y0 = y + h / 2 - (n - 1) * paso / 2 + size * 0.33
        for i, l in enumerate(lineas):
            cls = "b" if (i == 0 and negrita) else "n"
            self.p.append(f'<text x="{x + w/2}" y="{y0 + i*paso}" text-anchor="middle" class="{cls}" font-size="{size if (i==0 and negrita) else size-2}" fill="{color}">{esc(l)}</text>')

    def pill(self, x, y, w, texto, fill=PILL, size=22):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="23" fill="{fill}"/>')
        self.p.append(f'<text x="{x+w/2}" y="{y+31}" text-anchor="middle" class="b" font-size="{size}" fill="#fff">{esc(texto)}</text>')

    def texto(self, x, y, t, size=20, color=AZUL_OSC, anchor="start", cls="n"):
        self.p.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="{cls}" font-size="{size}" fill="{color}">{esc(t)}</text>')

    def flecha(self, pts, etiqueta=None, ex=0, ey=-8, dash=False, color="#3A6FE0"):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        da = ' stroke-dasharray="9 7"' if dash else ""
        self.p.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3.2"{da} marker-end="url(#fl)"/>')
        if etiqueta:
            a, b = pts[0], pts[-1]
            mx, my = (a[0] + b[0]) / 2 + ex, (a[1] + b[1]) / 2 + ey
            self.p.append(f'<text x="{mx}" y="{my}" text-anchor="middle" class="b" font-size="18" fill="{AZUL}" stroke="{CREMA}" stroke-width="6" paint-order="stroke">{esc(etiqueta)}</text>')

    def rombo(self, cx, cy, w, h, lineas):
        self.p.append(f'<polygon points="{cx},{cy-h/2} {cx+w/2},{cy} {cx},{cy+h/2} {cx-w/2},{cy}" fill="{AMARILLO}" stroke="#E0B93B" stroke-width="2.5"/>')
        n = len(lineas)
        for i, l in enumerate(lineas):
            self.p.append(f'<text x="{cx}" y="{cy + (i-(n-1)/2)*26 + 7}" text-anchor="middle" class="b" font-size="21" fill="{AZUL_OSC}">{esc(l)}</text>')

    def carril(self, x, y, w, h, nombre, fill):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="24" fill="{fill}" opacity="0.75"/>')
        self.p.append(f'<text x="{x+34}" y="{y+h/2+8}" class="t3" fill="{AZUL_OSC}">{esc(nombre)}</text>')

    def html(self):
        css = ("@font-face{font-family:Nunito;font-weight:600;src:url(assets/nunito-latin-600-normal.woff)}"
               "@font-face{font-family:Nunito;font-weight:700;src:url(assets/nunito-latin-700-normal.woff)}"
               "@font-face{font-family:Nunito;font-weight:800;src:url(assets/nunito-latin-800-normal.woff)}"
               "body{margin:0;background:#E3EEFC}svg text{font-family:Nunito,sans-serif}"
               ".t1{font-weight:800;font-size:56px;fill:#2F6FE0}.t2{font-weight:600;font-size:25px;fill:#2A4A9C}"
               ".t3{font-weight:800;font-size:27px}.b{font-weight:800}.n{font-weight:600}")
        defs = '<defs><marker id="fl" markerUnits="userSpaceOnUse" markerWidth="18" markerHeight="18" refX="14" refY="9" orient="auto"><path d="M0,1 L16,9 L0,17 z" fill="#3A6FE0"/></marker></defs>'
        return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head><body>'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">{defs}{"".join(self.p)}</svg></body></html>')


# ════════════ D1 · COMERCIAL ═══════════════════════════════════════════════════
L = Lienzo(2000, 1180, "Así trabaja PatiCare", "El dueño habla normal por WhatsApp. Pati reparte, hace seguimiento y avisa. Nadie persigue a nadie.")
ys = {"Dueño": 190, "Pati": 400, "Equipo": 610, "Clientes": 820}
fills = {"Dueño": "#DCEBFF", "Pati": "#E1F4EA", "Equipo": "#FFF1D6", "Clientes": "#F0E4FA"}
for n, y in ys.items():
    L.carril(60, y, 1880, 195, {"Dueño": "Dueño", "Pati": "Pati", "Equipo": "Equipo", "Clientes": "Clientes"}[n], fills[n])
cx = [330, 700, 1070, 1440]
W, H = 320, 120
def pasos(carril, i, num, lineas, fill="#FFFFFF"):
    y = ys[carril] + 38
    L.caja(cx[i], y, W, H, lineas, fill=fill, size=22)
    L.p.append(f'<circle cx="{cx[i]+4}" cy="{y+6}" r="22" fill="{PILL}"/><text x="{cx[i]+4}" y="{y+14}" text-anchor="middle" class="b" font-size="24" fill="#fff">{num}</text>')
    return (cx[i], y)
p1 = pasos("Dueño", 0, 1, ["Escribe como habla", "«Mafer, limpia el quirófano", "para las 5»"])
p2 = pasos("Pati", 0, 2, ["Entiende y propone", "Si falta un dato,", "pregunta. No inventa."])
p3 = pasos("Dueño", 1, 3, ["Responde SÍ", "Nada sale sin su", "confirmación"])
p4 = pasos("Pati", 1, 4, ["Envía la tarea", "con plazo y botones", "a cada trabajador"])
p5 = pasos("Equipo", 1, 5, ["Cada quien ve lo suyo", "Toca Listo, Problema", "o Más tiempo"])
p6 = pasos("Pati", 2, 6, ["Hace el seguimiento", "Recuerda plazos y avisa", "si algo no se cumplió"])
p7 = pasos("Dueño", 3, 7, ["Se entera sin perseguir", "Avisos al instante y", "resumen cada día, 7 pm"])
c1 = pasos("Clientes", 0, "A", ["El cliente escribe", "«hola» al número", "del negocio"])
c2 = pasos("Clientes", 1, "B", ["Pati responde, ofrece", "horarios libres y", "agenda la cita"], fill="#E1F4EA")
c3 = pasos("Clientes", 2, "C", ["Pati recuerda la cita", "un día antes"], fill="#E1F4EA")
c4 = pasos("Clientes", 3, "D", ["La persona de atención", "recibe los casos que", "Pati no puede resolver"])
def bajo(p): return (p[0] + W / 2, p[1] + H)
def alto(p): return (p[0] + W / 2, p[1])
def der(p): return (p[0] + W, p[1] + H / 2)
def izq(p): return (p[0], p[1] + H / 2)
L.flecha([bajo(p1), alto(p2)])
L.flecha([der(p2), (p3[0] - 30, der(p2)[1]), (p3[0] - 30, der(p3)[1]), izq(p3)])
L.flecha([bajo(p3), alto(p4)])
L.flecha([bajo(p4), alto(p5)])
L.flecha([der(p5), (p6[0] - 30, der(p5)[1]), (p6[0] - 30, der(p6)[1]), izq(p6)], "respuesta", 0, -10)
L.flecha([der(p6), (p7[0] - 30, der(p6)[1]), (p7[0] - 30, der(p7)[1]), izq(p7)])
L.flecha([der(c1), izq(c2)]); L.flecha([der(c2), izq(c3)]); L.flecha([der(c3), izq(c4)])
L.pill(80, 1045, 520, "Pati no inventa datos: pregunta", "#2563D8", 21)
L.pill(640, 1045, 560, "Nada sale sin el SÍ del dueño", "#1F9D55", 21)
L.pill(1240, 1045, 620, "Cada trabajador ve y toca solo lo suyo", "#D79A12", 21)
open("d1_comercial.html", "w", encoding="utf-8").write(L.html())


# ════════════ D2 · TÉCNICO DEL AGENTE ══════════════════════════════════════════
L = Lienzo(2100, 1500, "Cómo decide Pati (flujo del agente)", "Reglas fijas primero; la IA solo interpreta el texto libre del dueño, y nada se envía sin su SÍ.")
L.caja(70, 190, 330, 110, ["Mensaje de WhatsApp", "texto, toque de botón", "o voto de encuesta"], fill=GRIS)
L.caja(470, 190, 430, 110, ["main.al_recibir · filtros", "más de 10 min · propio · línea de Pati", "duplicado · chat en pausa humana"], fill=ROSA)
L.caja(970, 190, 420, 110, ["Identificar a la persona", "ID interno (LID) → teléfono", "buscar en la tabla personas"], fill=GRIS)
L.rombo(1670, 245, 300, 160, ["¿Qué rol", "tiene?"])
L.flecha([(400, 245), (470, 245)]); L.flecha([(900, 245), (970, 245)]); L.flecha([(1390, 245), (1520, 245)])
cols = {"Dueño": 70, "Trabajador": 740, "Cliente": 1410}
for n, x in cols.items():
    L.pill(x, 380, 600, "Cliente o desconocido" if n == "Cliente" else n, PILL, 26)
L.p.append('<path d="M 1670 325 L 1670 352 M 370 352 L 1710 352" fill="none" stroke="#3A6FE0" stroke-width="3.2"/>')
for _x in (370, 1040, 1710):
    L.flecha([(_x, 352), (_x, 380)])
# Dueño
M, S = 250, 310
def fila(x, y, pregunta, resp, fill_r=VERDE, h=84):
    L.caja(x, y, M, h, pregunta, fill=AMARILLO, stroke="#E0B93B", size=20)
    L.caja(x + M + 40, y, S, h, resp, fill=fill_r, size=19)
    L.flecha([(x + M, y + h / 2), (x + M + 40, y + h / 2)], "sí", 0, -8)
def abajo(x, y1, y2, et="no"):
    L.flecha([(x + M / 2, y1), (x + M / 2, y2)], et, 22, 0)
x = 70
fila(x, 460, ["¿Empieza con «.»?"], ["comandos.py", "reglas fijas, sin IA"]); abajo(x, 544, 590)
fila(x, 590, ["¿Hay una propuesta", "esperando?"], ["SÍ ejecuta · NO cancela", "«sin Mafer» la ajusta"]); abajo(x, 674, 720)
L.caja(x, 720, M, 84, ["Texto libre"], fill=GRIS, size=21)
L.flecha([(x + M / 2, 804), (x + M / 2, 850)])
L.caja(x, 850, M + 40 + S, 120, ["ia.py → Gemini (REST, 2 modelos con respaldo)", "Entiende el texto y devuelve tarea, consulta o charla", "Si falta quién, qué o cuándo: pregunta"], fill="#EDE3FA", stroke="#8A63D2", size=20)
L.flecha([(x + (M + 40 + S) / 2, 970), (x + (M + 40 + S) / 2, 1020)])
L.caja(x, 1020, M + 40 + S, 84, ["Propone y guarda la propuesta", "espera el SÍ del dueño"], fill=GRIS, size=20)
L.flecha([(x + (M + 40 + S) / 2, 1104), (x + (M + 40 + S) / 2, 1150)])
L.caja(x, 1150, M + 40 + S, 100, ["Ejecuta · logica._ejecutar_control", "crea la tarea en la base y la envía", "con botones al trabajador"], fill=VERDE, size=20)
# Trabajador
x = 740
fila(x, 460, ["¿Toque de botón?"], ["Listo · Problema · Más tiempo", "actualiza tarea y avisa al dueño"]); abajo(x, 544, 590)
fila(x, 590, ["¿Voto de encuesta?"], ["Descifra y guarda el voto", "«problema» pide el detalle"]); abajo(x, 674, 720)
fila(x, 720, ["¿Tiene varias", "tareas abiertas?"], ["Lista para elegir (selector)", "con opción de cancelar"]); abajo(x, 804, 850)
fila(x, 850, ["Texto libre"], ["Se lo pasa al dueño", "máximo 5 por hora"], ROSA)
# Cliente
x = 1410
L.caja(x, 460, M + 40 + S, 120, ["logica.flujo_cliente", "conversación guiada por pasos", "(el paso se guarda en la tabla conversaciones)"], fill=GRIS, size=20)
L.flecha([(x + 300, 580), (x + 300, 630)])
L.caja(x, 630, M + 40 + S, 120, ["Servicio → día → hora libre → confirmar", "agenda.huecos evita cruces de horario", "es de reglas fijas, sin IA"], fill=GRIS, size=20)
L.flecha([(x + 300, 750), (x + 300, 800)])
L.caja(x, 800, M + 40 + S, 100, ["Guarda la cita en la base", "y avisa a atención"], fill=VERDE, size=20)
L.flecha([(x + 300, 900), (x + 300, 950)])
L.caja(x, 950, M + 40 + S, 100, ["Recordatorio automático", "24 h antes (scheduler)"], fill=VERDE, size=20)
# Salida
L.caja(70, 1310, 1940, 120, ["Salida · main.enviar", "pausa «humana» antes de escribir · todo envío (texto, botones, encuesta) registra su ID para que Pati no confunda su propio mensaje con uno humano (anti-bucle) · mensajes proactivos con etiqueta IA"], fill=FRANJA, stroke="#3A6FE0", size=22)
L.flecha([(370, 1250), (370, 1310)]); L.flecha([(865, 934), (865, 1310)], dash=True); L.flecha([(1710, 1050), (1710, 1310)])
L.texto(880, 1190, "respuesta a quien escribió", 20, AZUL, "start", "b")
open("d2_agente_tecnico.html", "w", encoding="utf-8").write(L.html())


# ════════════ D3 · ARQUITECTURA ═══════════════════════════════════════════════
L = Lienzo(2100, 1330, "Arquitectura de PatiCare", "Un programa Python en una PC con Windows, conectado a WhatsApp, a una base SQLite y a Gemini.")
# Usuarios
L.pill(70, 190, 1100, "Personas", PILL, 24)
for i, (n, d) in enumerate([("Dueño", "da órdenes y confirma · línea central"), ("Trabajadores", "reciben tareas · línea central"), ("Clientes", "piden citas · línea corporativa")]):
    L.caja(70 + i * 372, 255, 356, 90, [n, d], fill=GRIS, size=22)
# Canales
L.pill(70, 395, 1100, "Canales (neonize 0.5.2 · WhatsApp multi-dispositivo)", PILL, 24)
L.caja(70, 460, 540, 110, ["Línea central · número de Pati", "dueño y equipo", "sesión: pati_sesion.sqlite3"], fill=VERDE, size=21)
L.caja(630, 460, 540, 110, ["Línea corporativa · número del negocio", "clientes (opcional)", "sesión: sesion_corporativa.sqlite3"], fill=VERDE, size=21)
for x in (250, 530, 810):
    pass
# Núcleo
L.pill(70, 620, 1100, "Núcleo · Python 3.11 en una PC con Windows (Iniciar_Pati.bat, se reinicia solo)", PILL, 24)
L.caja(70, 685, 1100, 105, ["main.py · conexión con WhatsApp", "recibe eventos, filtra, identifica personas y envía con pausa humana y anti-bucle", "corre el scheduler (APScheduler, hora de Lima)"], fill="#DCEBFF", size=21)
L.caja(70, 820, 1100, 130, ["logica.py · el «cerebro»: toda la conversación y las reglas", "flujo del dueño · flujo del trabajador · flujo del cliente", "control (cancelar, reasignar, plazo) · encuestas · seguimiento de plazos"], fill="#DCEBFF", size=21)
for i, (n, d) in enumerate([("comandos.py", "comandos con punto"), ("agenda.py", "horarios y cupos"), ("negocio.py", "perfil del negocio"), ("ia.py", "cliente de Gemini"), ("db.py", "acceso a la base")]):
    L.caja(70 + i * 222, 985, 206, 88, [n, d], fill="#FFFFFF", size=21)
L.flecha([(620, 790), (620, 820)]); L.flecha([(620, 950), (620, 985)], dash=True)
# Operación
L.caja(70, 1110, 1100, 130, ["operacion.py · operación confiable", "pati.log con rotación · copia diaria de la base a las 3:00 (últimas 7) · aviso al dueño si Pati se cerró sin avisar", "o si Gemini llega al 80 % de su cupo"], fill=ROSA, stroke="#D98080", size=21)
# Derecha: IA y datos
L.pill(1230, 190, 800, "Fuera de la PC", PILL, 24)
L.caja(1230, 255, 800, 140, ["Gemini API (Google) · REST con httpx", "gemini-3.1-flash-lite, respaldo 3.5-flash-lite · 500 consultas al día cada uno", "Solo interpreta el texto libre del dueño · contador en uso_gemini.json"], fill="#EDE3FA", stroke="#8A63D2", size=21)
L.flecha([(1170, 870), (1195, 870), (1195, 325), (1230, 325)])
L.pill(1230, 450, 800, "Datos · pati.db (SQLite)", PILL, 24)
grupos = [("Personas y chat", "personas · conversaciones · mensajes", "mensajes_procesados · pausas"),
          ("Tareas", "tareas · eventos", "(historial de cada cambio)"),
          ("Encuestas", "encuestas · encuesta_envios", "votos"),
          ("Citas", "citas · mascotas", "recordatorios · resumen_diario")]
for i, (n, a, b) in enumerate(grupos):
    L.caja(1230 + (i % 2) * 405, 515 + (i // 2) * 125, 395, 112, [n, a, b], fill="#FFFFFF", size=21)
L.flecha([(1164, 1030), (1215, 1030), (1215, 580), (1230, 580)])
L.pill(1230, 790, 800, "Configuración (en la PC, no se sube a git)", PILL, 24)
L.caja(1230, 855, 262, 100, ["personas.json", "quién es quién"], fill=GRIS, size=20)
L.caja(1500, 855, 262, 100, ["negocio.json", "servicios y horarios"], fill=GRIS, size=20)
L.caja(1770, 855, 260, 100, [".env", "clave de Gemini"], fill=GRIS, size=20)
L.pill(1230, 1005, 800, "Tareas programadas (scheduler)", PILL, 24)
L.caja(1230, 1070, 800, 170, ["cada minuto: recordatorios · seguimiento de plazos · encuestas", "cada 30 min: recordatorios de citas · cada 10 min: vigilancia de Gemini", "todos los días: resumen 19:00 · copia 3:00 · check-in (opcional)", "a las horas elegidas: reporte del estado de tareas"], fill=GRIS, size=20, negrita=False)
open("d3_arquitectura.html", "w", encoding="utf-8").write(L.html())
print("ok")
