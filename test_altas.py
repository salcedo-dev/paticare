"""Pruebas de: agregar personas al equipo desde el chat, la guía de onboarding y el pedido de borrar datos."""
import unittest

import altas
import db
import logica
from test_flujos import SalidaFalsa
from test_registro import Base, J1, J2, DUENO, ASHLY, MAFER

NUEVO = "51987654321"


class TestInterpretarPedido(unittest.TestCase):
    def test_nombre_y_numero(self):
        r = altas.parse("agrega a Ana 987654321")
        self.assertEqual((r["nombre"], r["telefono"], r["rol"]), ("Ana", "51987654321", "trabajador"))

    def test_con_codigo_de_pais_y_espacios(self):
        r = altas.parse("Agrega a María Pérez como dueña, su número es +51 900 000 377")
        self.assertEqual((r["nombre"], r["telefono"], r["rol"]), ("María Pérez", "51900000377", "maestro"))

    def test_sin_numero_pero_con_rol_pide_lo_que_falta(self):
        r = altas.parse("agrega a xiomara como trabajadora")
        self.assertEqual((r["nombre"], r["telefono"]), ("Xiomara", None))

    def test_agregar_al_equipo(self):
        r = altas.parse("quiero agregar al equipo a Luis 999 888 777")
        self.assertEqual((r["nombre"], r["telefono"]), ("Luis", "51999888777"))

    def test_otras_ordenes_no_se_confunden(self):
        for frase in ("agrega una cita para mañana", "agrega una tarea a Mafer", "recuérdale a Lucía su cita",
                      "Mafer, limpia el quirófano", "cuántas citas hay", "agrega a Mafer una tarea para las 5"):
            with self.subTest(frase=frase):
                self.assertIsNone(altas.parse(frase))

    def test_telefono_invalido(self):
        r = altas.parse("agrega a Ana como empleada 12345")
        self.assertIsNone(r["telefono"])

    def test_respuesta_con_solo_numero_o_nombre_y_numero(self):
        self.assertEqual(altas.respuesta_datos("999888777")["telefono"], "51999888777")
        r = altas.respuesta_datos("sí a Andrés: 900 000 539")
        self.assertEqual((r["nombre"], r["telefono"]), ("Andrés", "51900000539"))


class TestAgregarAlEquipo(Base):
    def dice(self, persona, texto):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, persona, texto)
        return self.s.respuestas[-1] if self.s.respuestas else ""

    def test_agregar_con_confirmacion(self):
        r = self.dice(self.dueno, "agrega a Ana 987654321")
        self.assertIn("Ana", r)
        self.assertIn("¿Confirmas?", r)
        self.assertIsNone(db.persona_por_id(NUEVO))  # todavía no: falta el SÍ
        r = self.dice(self.dueno, "sí")
        p = db.persona_por_id(NUEVO)
        self.assertEqual((p["nombre"], p["rol"], p["grupo"]), ("Ana", "trabajador", ""))
        self.assertIn("✅ Agregué a *Ana*", r)
        self.assertTrue(any(tel == NUEVO and "Soy *Pati*" in t for tel, t in self.s.enviados))

    def test_no_cancela(self):
        self.dice(self.dueno, "agrega a Ana 987654321")
        self.dice(self.dueno, "no")
        self.assertIsNone(db.persona_por_id(NUEVO))

    def test_si_falta_el_numero_lo_pide_y_luego_confirma(self):
        r = self.dice(self.dueno, "agrega a Luis como empleado")
        self.assertIn("número de WhatsApp", r)
        r = self.dice(self.dueno, "999 888 777")
        self.assertIn("¿Confirmas?", r)
        self.dice(self.dueno, "sí")
        self.assertEqual(db.persona_por_id("51999888777")["nombre"], "Luis")

    def test_si_falta_todo_pide_nombre_y_numero(self):
        r = self.dice(self.dueno, "agrega a mi nuevo empleado")
        self.assertIn("nombre", r)
        r = self.dice(self.dueno, "Ana 987654321")
        self.assertIn("¿Confirmas?", r)

    def test_numero_que_ya_esta_en_el_equipo(self):
        r = self.dice(self.dueno, f"agrega a Pepe {ASHLY[2:]}")
        self.assertIn("ya está en tu equipo", r)
        self.assertEqual(db.persona_por_id(ASHLY)["nombre"], "Ashly")

    def test_nombre_repetido_pide_otro(self):
        r = self.dice(self.dueno, "agrega a Mafer 987654321")
        self.assertIn("Ya hay alguien llamado *Mafer*", r)
        r = self.dice(self.dueno, "Mafer R")
        self.assertIn("¿Confirmas?", r)

    def test_numero_invalido_se_vuelve_a_pedir(self):
        self.dice(self.dueno, "agrega a Ana como empleada")
        r = self.dice(self.dueno, "12345")
        self.assertIn("no parece", r)

    def test_si_no_se_le_puede_escribir_avisa_y_da_el_enlace(self):
        self.neg["lineas"] = {"central": "51999999999"}
        self.dice(self.dueno, "agrega a Ana 987654321")
        self.s = SalidaFalsa("central")
        self.s.falla_envio = True
        logica.procesar(self.s, self.dueno, "sí")
        self.assertIsNotNone(db.persona_por_id(NUEVO))  # quedó registrada igual
        self.assertIn("no pude escribirle", self.s.respuestas[-1])
        self.assertIn("wa.me/51999999999", self.s.respuestas[-1])

    def test_agregar_a_un_dueno(self):
        self.dice(self.dueno, "agrega a Rosa como dueña 987654321")
        self.dice(self.dueno, "sí")
        self.assertEqual(db.persona_por_id(NUEVO)["rol"], "maestro")

    def test_el_nuevo_empleado_recibe_tareas(self):
        self.dice(self.dueno, "agrega a Ana 987654321")
        self.dice(self.dueno, "sí")
        self.dice(self.dueno, ".tarea ana: limpiar el quirófano")
        self.dice(self.dueno, "sí")
        self.assertTrue(any(tel == NUEVO and "quirófano" in t.lower() for tel, t in self.s.enviados))

    def test_alguien_que_era_cliente_pasa_a_ser_del_equipo(self):
        db.crear_cliente(NUEVO, None, "Cliente")
        self.dice(self.dueno, "agrega a Ana 987654321")
        self.dice(self.dueno, "sí")
        self.assertEqual(db.persona_por_id(NUEVO)["rol"], "trabajador")

    def test_un_trabajador_no_puede_agregar_gente(self):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, db.persona_por_id(MAFER), "agrega a Ana 987654321")
        self.assertIsNone(db.persona_por_id(NUEVO))


class TestAgregarEnElEquipoDePrueba(Base):
    def alta(self, tel, nombre, opcion):
        self.prospecto(tel, self.registrar(tel, nombre, opcion))
        return db.persona_por_id(tel)

    def test_el_miembro_agregado_por_un_jurado_queda_en_su_equipo_de_prueba(self):
        lucia = self.alta(J1, "Lucía", "1")
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, "agrega a Pedro 987654321")
        logica.procesar(s, lucia, "sí")
        p = db.persona_por_id(NUEVO)
        self.assertEqual((p["rol"], p["grupo"]), ("trabajador", lucia["grupo"]))
        with db.en_grupo(""):
            self.assertNotIn("Pedro", [w["nombre"] for w in db.asignables()])

    def test_un_jurado_puede_usar_un_nombre_que_existe_en_el_equipo_real(self):
        lucia = self.alta(J1, "Lucía", "1")
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, "agrega a Mafer 987654321")  # Mafer existe, pero en OTRO equipo
        self.assertIn("¿Confirmas?", s.respuestas[-1])


class TestOnboarding(Base):
    """Bienvenida corta con 3 botones y una inducción que va probando lo más importante, paso a paso."""

    def setUp(self):
        super().setUp()
        self.neg["botones"] = True

    def alta(self, tel, nombre, opcion):
        self.prospecto(tel, self.registrar(tel, nombre, opcion))
        return db.persona_por_id(tel)

    def estado(self, p):
        return db.get_estado(p["id"]).get("onboarding")

    def test_con_los_botones_apagados_las_opciones_van_escritas_y_se_pueden_contestar_escribiendo(self):
        self.neg["botones"] = False
        r = self.dice(self.dueno, "tutorial")
        self.assertIn("Responde: *Suma a tu equipo* · *Ver qué puedo hacer* · *Iniciar inducción*", r)
        self.assertEqual(self.s.botones_respuestas[-1], None)
        self.assertIn("¿Ya registraste", self.dice(self.dueno, "iniciar inducción"))
        self.assertIn("¿Quieres probar", self.dice(self.dueno, "sí, ya están"))

    def boton(self, persona, bid):
        self.s = SalidaFalsa("central")
        logica.procesar_boton(self.s, persona, bid)
        return self.s

    def dice(self, persona, texto):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, persona, texto)
        return self.s.respuestas[-1] if self.s.respuestas else ""

    def etiquetas(self, s, i=-1):
        return [e for e, _ in (s.botones_respuestas[i] or [])]

    def con_equipo(self):
        lucia = self.alta(J1, "Lucía", "1")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        return lucia, pedro

    def alta_empleado(self, tel, nombre, dueno):
        self.prospecto(tel, "quiero probar")
        self.prospecto(tel, nombre)
        self.prospecto(tel, "2")
        self.prospecto(tel, db.codigo_de_grupo(db.persona_por_id(dueno["telefono"])["grupo"]))
        return db.persona_por_id(tel)

    # ── la bienvenida ──
    def test_al_registrarse_un_dueno_recibe_un_mensaje_corto_con_3_botones(self):
        codigo = self.registrar(J1, "Lucía", "1")
        r = self.prospecto(J1, codigo)
        self.assertIn("Ya eres *dueño*", r)
        self.assertLess(len(r), 220)  # corto: no se tira toda la explicación de golpe
        self.assertEqual(self.etiquetas(self.s), ["Suma a tu equipo", "Ver qué puedo hacer", "Iniciar inducción"])
        self.assertEqual(self.estado(db.persona_por_id(J1)), "inicio")

    def test_al_unirse_un_empleado_recibe_como_responder(self):
        lucia = self.alta(J1, "Lucía", "1")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        self.assertEqual(pedro["rol"], "trabajador")
        self.assertIn("Más tiempo", self.s.respuestas[-1])

    def test_tutorial_repite_la_bienvenida_con_los_botones(self):
        r = self.dice(self.dueno, "tutorial")
        self.assertIn("¿Qué quieres hacer primero?", r)
        self.assertEqual(self.etiquetas(self.s), ["Suma a tu equipo", "Ver qué puedo hacer", "Iniciar inducción"])

    # ── opción 1: suma a tu equipo ──
    def test_suma_a_tu_equipo_explica_el_codigo_de_equipo_y_agregar_por_numero(self):
        lucia = self.alta(J1, "Lucía", "1")
        s = self.boton(lucia, "ob:equipo")
        codigo = db.codigo_de_grupo(lucia["grupo"])
        self.assertIn(f"código de equipo: *{codigo}*", s.respuestas[-1])
        self.assertIn("agrega a Ana", s.respuestas[-1])
        self.assertEqual(self.etiquetas(s), ["Iniciar inducción"])

    def test_escribir_el_nombre_del_boton_funciona_igual(self):
        lucia = self.alta(J1, "Lucía", "1")
        r = self.dice(lucia, "Suma a tu equipo")
        self.assertIn("código de equipo", r)

    def test_cuando_alguien_se_une_despues_de_ver_la_opcion_le_sugiere_la_induccion(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:equipo")
        self.s = SalidaFalsa("central")
        self.prospecto(J2, "probar"); self.prospecto(J2, "Pedro"); self.prospecto(J2, "2")
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, J2, db.codigo_de_grupo(lucia["grupo"]), None)
        a_lucia = " ".join(t for tel, t in self.s.enviados if tel == J1)
        self.assertIn("se unió a tu equipo", a_lucia)
        self.assertIn("toca el botón", a_lucia)

    # ── opción 2: ver qué puedo hacer ──
    def test_ver_que_puedo_hacer_manda_la_lista_completa_un_sticker_y_pregunta_si_quedo_claro(self):
        class ConSticker(SalidaFalsa):
            def __init__(self):
                super().__init__("central")
                self.stickers = []

            def sticker(self, telefono, nombre):
                self.stickers.append(nombre)

        lucia = self.alta(J1, "Lucía", "1")
        s = ConSticker()
        logica.procesar_boton(s, lucia, "ob:ayuda")
        self.assertIn("Esto puedo hacer", s.respuestas[0])
        self.assertIn("Encuestas al equipo", s.respuestas[0])
        self.assertEqual(s.stickers, ["ideas"])
        self.assertEqual(s.respuestas[-1], "¿Quedó claro?")
        self.assertEqual([e for e, _ in s.botones_respuestas[-1]], ["✅ Sí, entendí", "❌ No del todo"])

    def test_si_entendio_lo_celebra_y_si_no_ofrece_la_induccion(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:ayuda")
        s = self.boton(lucia, "ob:ent_si")
        self.assertIn("Genial", s.respuestas[-1])
        s = self.boton(lucia, "ob:ent_no")
        self.assertIn("paso a paso", s.respuestas[-1])
        self.assertEqual(self.etiquetas(s), ["Iniciar inducción"])

    def test_se_puede_contestar_si_o_no_escribiendo(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:ayuda")
        self.assertIn("Genial", self.dice(lucia, "sí"))

    # ── opción 3: la inducción ──
    def test_la_induccion_empieza_preguntando_si_ya_registro_a_su_equipo(self):
        lucia = self.alta(J1, "Lucía", "1")
        s = self.boton(lucia, "ob:guia")
        self.assertIn("¿Ya registraste a todos los miembros de tu equipo?", s.respuestas[-1])
        self.assertEqual(self.etiquetas(s), ["Sí, ya están", "Todavía no"])

    def test_si_dice_que_no_ha_registrado_a_todos_le_explica_como(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:guia")
        s = self.boton(lucia, "ob:eq_no")
        self.assertIn("código de equipo", s.respuestas[-1])

    def test_si_ya_registro_pregunta_si_quiere_probar_todo(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:guia")
        s = self.boton(lucia, "ob:eq_si")
        self.assertIn("¿Quieres probar conmigo todas las funciones?", s.respuestas[-1])
        self.assertEqual(self.etiquetas(s), ["Sí, probemos", "Ahora no"])

    def test_para_probar_necesita_al_menos_un_empleado(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.boton(lucia, "ob:guia")
        self.boton(lucia, "ob:eq_si")
        s = self.boton(lucia, "ob:probar_si")
        self.assertIn("al menos un empleado", s.respuestas[-1])

    def test_primer_paso_pide_un_audio_para_el_empleado_real_del_equipo(self):
        lucia, pedro = self.con_equipo()
        self.boton(lucia, "ob:guia")
        self.boton(lucia, "ob:eq_si")
        s = self.boton(lucia, "ob:probar_si")
        self.assertIn("Paso 1 de 5", s.respuestas[-1])
        self.assertIn("audio", s.respuestas[-1])
        self.assertIn("Pedro", s.respuestas[-1])
        self.assertEqual(self.estado(db.persona_por_id(J1)), "audio")

    def test_la_induccion_avanza_sola_cuando_el_dueno_de_verdad_hace_cada_cosa(self):
        lucia, pedro = self.con_equipo()
        for b in ("ob:guia", "ob:eq_si", "ob:probar_si"):
            self.boton(lucia, b)
        # paso 1: delegar una tarea (sale con SÍ)
        self.dice(lucia, ".tarea pedro: limpiar el quirófano")
        self.dice(lucia, "sí")
        self.assertIn("Paso 2 de 5", " ".join(self.s.respuestas))
        self.assertEqual(self.estado(db.persona_por_id(J1)), "plazo")
        # paso 2: una tarea CON plazo
        self.dice(lucia, ".tarea pedro: revisar la caja para las 11pm")
        self.dice(lucia, "sí")
        self.assertIn("Paso 3 de 5", " ".join(self.s.respuestas))
        # paso 3: ¿cómo va todo?
        self.dice(lucia, "¿cómo va todo?")
        self.assertIn("Paso 4 de 5", " ".join(self.s.respuestas))
        self.assertEqual(self.estado(db.persona_por_id(J1)), "encuesta")

    def test_una_tarea_sin_plazo_no_cumple_el_paso_del_plazo(self):
        lucia, pedro = self.con_equipo()
        for b in ("ob:guia", "ob:eq_si", "ob:probar_si"):
            self.boton(lucia, b)
        self.dice(lucia, ".tarea pedro: limpiar el quirófano")
        self.dice(lucia, "sí")  # cumple el paso 1
        self.dice(lucia, ".tarea pedro: ordenar la sala")
        self.dice(lucia, "sí")  # sin plazo
        self.assertEqual(self.estado(db.persona_por_id(J1)), "plazo")

    def test_saltar_pasa_al_siguiente_y_al_final_felicita(self):
        lucia, pedro = self.con_equipo()
        for b in ("ob:guia", "ob:eq_si", "ob:probar_si"):
            self.boton(lucia, b)
        for esperado in ("plazo", "estado", "encuesta", "control"):
            self.dice(lucia, "saltar")
            self.assertEqual(self.estado(db.persona_por_id(J1)), esperado)
        r = self.dice(lucia, "saltar")
        self.assertIn("ya probaste lo esencial", r)
        self.assertIsNone(self.estado(db.persona_por_id(J1)))

    def test_salir_termina_la_induccion(self):
        lucia, pedro = self.con_equipo()
        for b in ("ob:guia", "ob:eq_si", "ob:probar_si"):
            self.boton(lucia, b)
        r = self.dice(lucia, "salir")
        self.assertIn("salimos de la inducción", r)
        self.assertIsNone(self.estado(db.persona_por_id(J1)))

    def test_escribir_induccion_la_inicia(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.assertIn("¿Ya registraste", self.dice(lucia, "inducción"))
        self.assertIn("¿Ya registraste", self.dice(lucia, "iniciar inducción"))

    def test_la_induccion_no_interfiere_con_las_confirmaciones_normales(self):
        lucia, pedro = self.con_equipo()
        self.dice(lucia, ".tarea pedro: limpiar el quirófano")  # propuesta pendiente
        self.boton(lucia, "ob:guia")
        r = self.dice(lucia, "sí")  # este SÍ es para la propuesta, no para la guía
        self.assertTrue(any(tel == J2 for tel, _ in self.s.enviados))

    def test_solo_el_dueno_ve_estos_botones(self):
        lucia, pedro = self.con_equipo()
        s = self.boton(pedro, "ob:guia")
        self.assertEqual(s.respuestas, [])

    def test_un_trabajador_con_tutorial_recibe_su_mensaje(self):
        s = SalidaFalsa("central")
        logica.procesar(s, db.persona_por_id(MAFER), "primeros pasos")
        self.assertIn("Más tiempo", s.respuestas[-1])

    def test_los_stickers_son_opcionales_y_si_fallan_no_rompen_la_bienvenida(self):
        class Roto(SalidaFalsa):
            def sticker(self, telefono, nombre):
                raise RuntimeError("sin red")

        s = Roto("central")
        logica.procesar(s, self.dueno, "tutorial")
        self.assertIn("¿Qué quieres hacer primero?", s.respuestas[-1])

    def test_la_bienvenida_manda_el_sticker_de_saludo(self):
        class ConSticker(SalidaFalsa):
            def __init__(self):
                super().__init__("central")
                self.stickers = []

            def sticker(self, telefono, nombre):
                self.stickers.append((telefono, nombre))

        s = ConSticker()
        logica.procesar(s, self.dueno, "tutorial")
        self.assertEqual(s.stickers, [(DUENO, "saludo")])

    def test_mi_codigo_lo_muestra_cuando_quiera(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.assertIn(db.codigo_de_grupo(lucia["grupo"]), self.dice(lucia, "mi código"))

    def test_dos_mesas_de_jurados_no_se_mezclan(self):
        lucia = self.alta(J1, "Lucía", "1")
        otro = self.alta(J2, "Marco", "1")
        self.assertNotEqual(lucia["grupo"], otro["grupo"])
        with db.en_grupo(lucia["grupo"]):
            self.assertEqual([d["nombre"] for d in db.duenos()], ["Lucía"])


class TestBorrarDatos(Base):
    def test_pedir_borrar_datos_avisa_a_una_persona_y_no_promete_lo_que_no_hace(self):
        db.registrar_demo(J1, None, "Lucía", "maestro")
        lucia = db.persona_por_id(J1)
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, "bórrame mis datos, ya no quiero utilizarte")
        self.assertIn("equipo de PatiCare", s.respuestas[-1])
        self.assertNotIn("ya no se procesarán", s.respuestas[-1])
        self.assertTrue(any(tel == DUENO and "Lucía" in t and "borren" in t for tel, t in s.enviados))
        self.assertEqual(self.llm.llamadas if hasattr(self.llm, "llamadas") else [], [])  # sin IA

    def test_un_trabajador_tambien(self):
        s = SalidaFalsa("central")
        logica.procesar(s, db.persona_por_id(MAFER), "elimina mi cuenta por favor")
        self.assertIn("equipo de PatiCare", s.respuestas[-1])
        self.assertTrue(any(tel == DUENO for tel, _ in s.enviados))

    def test_una_orden_normal_con_la_palabra_registro_no_se_confunde(self):
        s = SalidaFalsa("central")
        logica.procesar(s, db.persona_por_id(MAFER), "ya llené el registro de vacunas")
        self.assertFalse(any("borren" in t for _, t in s.enviados))


class TestDuenoSinEquipoYAvisosPendientes(Base):
    """Lo que pasó con un jurado: pidió tareas sin tener empleados y Pati se enredó y repetía «Sigo esperando tu SÍ o NO»."""

    def alta(self, tel, nombre, opcion):
        self.prospecto(tel, self.registrar(tel, nombre, opcion))
        return db.persona_por_id(tel)

    def dice(self, persona, texto):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, persona, texto)
        return self.s.respuestas[-1] if self.s.respuestas else ""

    def test_sin_empleados_no_se_arman_tareas_sin_responsable_y_se_explica_como_sumar_gente(self):
        from test_flujos import tareas
        lucia = self.alta(J1, "Lucía", "1")
        self.llm.poner(tareas("nueva", ("Xiomara", "Revisa redes sociales", None, None), (None, "Tienes una cita a las 8pm", None, None)))
        r = self.dice(lucia, "Xiomara: Revisa redes sociales\nLucia: tienes una cita a las 8pm")
        equipo = db.codigo_de_grupo(lucia["grupo"])
        self.assertIn("Todavía no tienes empleados", r)
        self.assertIn(f"código de equipo: {equipo}", r)
        self.assertIn("agrega a Ana", r)
        self.assertNotIn("sin responsable", r)
        self.assertNotIn("Sigo esperando", r)
        self.assertNotIn("propuesta", db.get_estado(lucia["id"]))

    def test_quiero_registrar_mis_trabajadores_explica_las_dos_formas_sin_llamar_a_la_ia(self):
        lucia = self.alta(J1, "Lucía", "1")
        for frase in ("Quiero registrar mis trabajadores", "cómo agrego a mi equipo", "quiero agregar empleados"):
            with self.subTest(frase=frase):
                r = self.dice(lucia, frase)
                self.assertIn("código de equipo", r)
                self.assertIn("agrega a Ana", r)
        self.assertEqual(self.llm.llamadas, [])

    def test_para_el_equipo_real_explica_solo_agregar_por_numero(self):
        r = self.dice(self.dueno, "quiero registrar mis trabajadores")
        self.assertIn("agrega a Ana", r)
        self.assertNotIn("código de equipo", r)

    def test_no_pide_si_o_no_cuando_a_la_propuesta_le_falta_algo(self):
        from test_flujos import tareas
        self.llm.poner(tareas("nueva", (None, "Limpiar el quirófano", None, None)))
        self.dice(self.dueno, "hay que limpiar el quirófano")  # propuesta incompleta: sin responsable
        self.llm.poner({"accion": "ninguna", "tipo": None, "pregunta": None, "respuesta": "Cuéntame qué necesitas.", "datos": None})
        r = self.dice(self.dueno, "hola")
        self.assertNotIn("Sigo esperando", r)

    def test_si_la_propuesta_esta_completa_lo_recuerda_una_vez_por_mensaje_libre(self):
        from test_flujos import tareas
        self.llm.poner(tareas("nueva", ("Mafer", "Limpiar el quirófano", None, None)))
        self.dice(self.dueno, "Mafer, limpia el quirófano")
        self.llm.poner({"accion": "ninguna", "tipo": None, "pregunta": None, "respuesta": "Cuéntame qué necesitas.", "datos": None})
        r = self.dice(self.dueno, "hola")
        self.assertIn("Sigo esperando tu *SÍ* o *NO*", r)

    def test_la_ayuda_tampoco_repite_el_recordatorio_si_la_propuesta_esta_incompleta(self):
        from test_flujos import tareas
        self.llm.poner(tareas("nueva", (None, "Limpiar", None, None)))
        self.dice(self.dueno, "hay que limpiar")
        r = self.dice(self.dueno, "ayuda")
        self.assertNotIn("Sigo esperando", r)


class TestNombreYNumeroASecas(Base):
    """Lo que pasó: la guía decía «agrega a Ana 987654321», el jurado escribió «Ashley 900 000 234» y Pati lo tomó por un cliente."""

    def alta(self, tel, nombre, opcion):
        self.prospecto(tel, self.registrar(tel, nombre, opcion))
        return db.persona_por_id(tel)

    def dice(self, persona, texto):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, persona, texto)
        return self.s.respuestas[-1] if self.s.respuestas else ""

    def test_nombre_y_numero_a_secas_en_el_paso_1_de_la_guia_se_toma_como_agregar_al_equipo(self):
        lucia = self.alta(J1, "Lucía", "1")
        r = self.dice(lucia, "Ashley 900 000 234")
        self.assertIn("Voy a agregar a *Ashley*", r)
        self.assertIn("¿Confirmas?", r)
        self.assertNotIn("cliente", r.lower())
        self.assertEqual(self.llm.llamadas, [])  # sin IA: no hay forma de que lo tome por un cliente

    def test_confirma_y_queda_en_su_equipo_y_la_guia_avanza(self):
        lucia = self.alta(J1, "Lucía", "1")
        self.dice(lucia, "Ashley 900 000 234")
        r = self.dice(lucia, "sí")
        ash = db.persona_por_id("51900000234")
        self.assertEqual((ash["rol"], ash["grupo"]), ("trabajador", lucia["grupo"]))
        self.assertIn("Agregué a *Ashley*", " ".join(self.s.respuestas))

    def test_si_ya_tiene_equipo_y_no_esta_en_la_guia_un_nombre_con_numero_no_se_toma_por_empleado(self):
        # el dueño real ya tiene equipo y no está en el paso 1: sigue el flujo de siempre (la IA decide)
        self.llm.poner({"accion": "ninguna", "tipo": None, "pregunta": None, "respuesta": "Cuéntame qué necesitas.", "datos": None})
        self.dice(self.dueno, "Lucía 987654321")
        self.assertEqual(len(self.llm.llamadas), 1)
        self.assertIsNone(db.persona_por_id("51987654321"))

    def test_un_jurado_que_ya_habia_probado_en_otro_equipo_se_muda_al_nuevo(self):
        db.registrar_demo("51900000234", None, "Ashley", "trabajador", "demo")  # equipo de prueba viejo
        lucia = self.alta(J1, "Lucía", "1")
        r = self.dice(lucia, "Ashley 900 000 234")
        self.assertIn("¿Confirmas?", r)
        self.dice(lucia, "sí")
        self.assertEqual(db.persona_por_id("51900000234")["grupo"], lucia["grupo"])

    def test_un_miembro_del_equipo_real_no_se_puede_llevar_a_un_equipo_de_prueba(self):
        lucia = self.alta(J1, "Lucía", "1")
        r = self.dice(lucia, f"Ashly {ASHLY[2:]}")
        self.assertIn("ya pertenece a otro equipo", r)
        self.assertEqual(db.persona_por_id(ASHLY)["grupo"], "")

    def test_palabras_sueltas_no_son_nombres(self):
        self.assertIsNone(altas.parse_solo_datos("hola 987654321"))
        self.assertIsNone(altas.parse_solo_datos("Ana 987654321 mañana"))
        self.assertIsNone(altas.parse_solo_datos("recuérdale a Lucía 987654321 su cita"))
        self.assertEqual(altas.parse_solo_datos("987654321 Ana")["nombre"], "Ana")


if __name__ == "__main__":
    unittest.main()
