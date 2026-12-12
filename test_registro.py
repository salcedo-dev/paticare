"""Pruebas del modo registro del jurado: QR → «probar» → nombre y rol → código o aprobación → equipo de prueba aislado."""
import re
import unittest
from datetime import timedelta
from unittest import mock

import db
import logica
import ia
import registro
from test_flujos import SalidaFalsa
from test_seguimiento import Base as BaseSeguimiento, DUENO, ASHLY, MAFER, AHORA, hora

J1, J2, J3 = "51900000071", "51900000072", "51900000073"  # tres miembros del jurado (teléfonos ficticios)


class Base(BaseSeguimiento):
    def setUp(self):
        super().setUp()
        self.neg["registro_demo"] = True
        with db.conn() as c:
            c.execute("UPDATE personas SET extras='admin' WHERE telefono=?", (DUENO,))
        self.dueno = db.persona_por_id(DUENO)
        p = mock.patch.object(ia, "interpretar_trabajador", lambda *a, **k: {"accion": "otro", "tareas": [], "plazo": None, "detalle": None, "respuesta": None})
        p.start()
        self.addCleanup(p.stop)  # estas pruebas nunca llaman a Gemini de verdad
        logica._prospectos.clear()  # la respuesta informativa a desconocidos se limita a una por hora

    def prospecto(self, tel, texto, lid=None):
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, tel, texto, lid)
        return self.s.respuestas[-1] if self.s.respuestas else None

    def admin_dice(self, texto):
        self.s = SalidaFalsa("central")
        logica.procesar(self.s, db.persona_por_id(DUENO), texto)
        return self.s

    def codigo_de(self, tel):
        return db.solicitud_de(tel)["codigo"]

    def registrar(self, tel, nombre, opcion):
        self.prospecto(tel, "quiero probar a Pati")
        self.prospecto(tel, nombre)
        self.prospecto(tel, opcion)
        return self.codigo_de(tel)

    def persona(self, tel):
        return db.persona_por_id(tel)

    def alta_dueno(self, tel, nombre):
        """Un jurado entra como dueño (con el código que le da el administrador) y arma su equipo de prueba."""
        self.prospecto(tel, self.registrar(tel, nombre, "1"))
        return db.persona_por_id(tel)

    def alta_empleado(self, tel, nombre, dueno):
        """Un jurado entra como empleado escribiendo el código de equipo de su dueño."""
        self.prospecto(tel, "quiero probar")
        self.prospecto(tel, nombre)
        self.prospecto(tel, "2")
        self.prospecto(tel, db.codigo_de_grupo(db.persona_por_id(dueno["telefono"])["grupo"]))
        return db.persona_por_id(tel)


class TestFlujoDeRegistro(Base):
    def test_el_mensaje_del_qr_inicia_el_registro_y_pide_el_nombre(self):
        r = self.prospecto(J1, "Hola Pati, quiero probarte 🐙")
        self.assertIn("¿Cómo te llamas?", r)
        self.assertEqual(db.solicitud_de(J1)["paso"], "nombre")

    def test_un_mensaje_cualquiera_no_inicia_el_registro(self):
        r = self.prospecto(J1, "buenas tardes, ¿venden vacunas?")
        self.assertIn("uso interno", r)
        self.assertIsNone(db.solicitud_de(J1))

    def test_apagado_por_defecto_no_registra_a_nadie(self):
        self.neg["registro_demo"] = False
        r = self.prospecto(J1, "quiero probar")
        self.assertIn("uso interno", r)
        self.assertIsNone(db.solicitud_de(J1))

    def test_pide_el_rol_despues_del_nombre(self):
        self.prospecto(J1, "probar")
        r = self.prospecto(J1, "lucía")
        self.assertIn("Lucía", r)
        self.assertIn("dueño", r)
        self.assertEqual(db.solicitud_de(J1)["paso"], "rol")

    def test_nombre_invalido_se_vuelve_a_pedir(self):
        self.prospecto(J1, "probar")
        r = self.prospecto(J1, "12345 !!!")
        self.assertIn("solo tu nombre", r)
        self.assertEqual(db.solicitud_de(J1)["paso"], "nombre")

    def test_nombre_repetido_pide_una_inicial(self):
        self.prospecto(J1, "probar")
        r = self.prospecto(J1, "ashly")
        self.assertIn("agregar una inicial", r)

    def test_rol_invalido_se_vuelve_a_preguntar(self):
        self.prospecto(J1, "probar")
        self.prospecto(J1, "Lucía")
        r = self.prospecto(J1, "no sé")
        self.assertIn("*1*", r)
        self.assertEqual(db.solicitud_de(J1)["paso"], "rol")

    def test_al_elegir_rol_se_genera_un_codigo_de_4_digitos_y_se_avisa_al_administrador(self):
        self.s = SalidaFalsa("central")
        self.prospecto(J1, "probar")
        self.prospecto(J1, "Lucía")
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, J1, "1", None)
        codigo = self.codigo_de(J1)
        self.assertRegex(codigo, r"^\d{4}$")
        aviso = [t for tel, t in self.s.enviados if tel == DUENO]
        self.assertTrue(aviso and codigo in aviso[0] and "Lucía" in aviso[0] and "dueño" in aviso[0])
        self.assertNotIn(codigo, self.s.respuestas[-1])  # el jurado NO ve su propio código

    def test_cada_numero_recibe_un_codigo_distinto(self):
        c1 = self.registrar(J1, "Lucía", "1")
        c2 = self.registrar(J2, "Pedro", "1")
        self.assertNotEqual(c1, c2)

    def test_cancelar_borra_la_solicitud(self):
        self.prospecto(J1, "probar")
        r = self.prospecto(J1, "cancelar")
        self.assertIn("cancelé", r)
        self.assertIsNone(db.solicitud_de(J1))


class TestEntrarConCodigo(Base):
    def test_el_codigo_correcto_registra_como_dueno_y_le_arma_su_equipo_de_prueba(self):
        codigo = self.registrar(J1, "Lucía", "1")
        r = self.prospecto(J1, codigo)
        p = self.persona(J1)
        self.assertEqual((p["nombre"], p["rol"]), ("Lucía", "maestro"))
        self.assertRegex(p["grupo"], r"^demo-\d{4}$")
        self.assertIn("¿Qué quieres hacer primero?", r)  # bienvenida corta; el código sale con el botón «Suma a tu equipo»
        self.assertIn("dueño", r)
        self.assertIsNone(db.solicitud_de(J1))

    def test_el_empleado_se_une_con_el_codigo_de_equipo_de_su_dueno(self):
        lucia = self.alta_dueno(J1, "Lucía")
        self.prospecto(J2, "probar")
        self.prospecto(J2, "Pedro")
        r = self.prospecto(J2, "2")
        self.assertIn("código de equipo", r)
        self.assertIsNone(self.persona(J2))  # todavía no: falta el código
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, J2, db.codigo_de_grupo(lucia["grupo"]), None)
        p = self.persona(J2)
        self.assertEqual((p["rol"], p["grupo"]), ("trabajador", lucia["grupo"]))
        self.assertTrue(any(tel == J1 and "Pedro" in t and "se unió" in t for tel, t in self.s.enviados))  # al dueño le avisa

    def test_un_codigo_de_equipo_que_no_existe_no_deja_entrar_y_se_bloquea(self):
        self.alta_dueno(J1, "Lucía")
        self.prospecto(J2, "probar")
        self.prospecto(J2, "Pedro")
        self.prospecto(J2, "2")
        for _ in range(registro.MAX_INTENTOS):
            r = self.prospecto(J2, "0000")
        self.assertIn("más tarde", r)
        self.assertIsNone(self.persona(J2))

    def test_el_empleado_no_pasa_por_el_administrador(self):
        self.alta_dueno(J1, "Lucía")
        self.prospecto(J2, "probar")
        self.prospecto(J2, "Pedro")
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, J2, "2", None)
        self.assertFalse(any(tel == DUENO for tel, _ in self.s.enviados))  # no se le pide aprobación al administrador
        self.assertEqual(db.solicitud_de(J2)["paso"], "equipo")

    def test_el_administrador_se_entera_de_quien_entro(self):
        codigo = self.registrar(J1, "Lucía", "1")
        self.s = SalidaFalsa("central")
        logica.atender_prospecto(self.s, J1, codigo, None)
        self.assertTrue(any("Lucía" in t and "entró" in t for tel, t in self.s.enviados if tel == DUENO))

    def test_el_codigo_de_otro_numero_no_sirve(self):
        c1 = self.registrar(J1, "Lucía", "1")
        self.registrar(J2, "Pedro", "1")
        r = self.prospecto(J2, c1)
        self.assertIn("no es", r)
        self.assertIsNone(self.persona(J2))

    def test_codigo_equivocado_cuenta_intentos_y_bloquea(self):
        codigo = self.registrar(J1, "Lucía", "1")
        malo = "0000" if codigo != "0000" else "1111"
        for _ in range(registro.MAX_INTENTOS):
            r = self.prospecto(J1, malo)
        self.assertIn("más tarde", r)
        r = self.prospecto(J1, codigo)  # ni el código bueno entra mientras esté bloqueado
        self.assertIn("más tarde", r)
        self.assertIsNone(self.persona(J1))

    def test_un_texto_que_no_es_codigo_no_cuenta_como_intento(self):
        self.registrar(J1, "Lucía", "1")
        r = self.prospecto(J1, "hola ¿ya está?")
        self.assertIn("4 dígitos", r)
        self.assertEqual(db.solicitud_de(J1)["intentos"], 0)

    def test_el_codigo_sirve_una_sola_vez(self):
        codigo = self.registrar(J1, "Lucía", "1")
        self.prospecto(J1, codigo)
        self.assertIsNone(db.solicitud_de(J1))
        with db.conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM personas WHERE telefono=?", (J1,)).fetchone()[0], 1)

    def test_la_solicitud_vence_a_las_2_horas(self):
        self.registrar(J1, "Lucía", "1")
        with db.conn() as c:
            c.execute("UPDATE solicitudes_registro SET creado_en=datetime('now','localtime','-3 hours')")
        self.assertIsNone(db.solicitud_de(J1))

    def test_tope_de_solicitudes_abiertas(self):
        with mock.patch.object(registro, "MAX_PENDIENTES", 2):
            self.prospecto(J1, "probar")
            self.prospecto(J2, "probar")
            r = self.prospecto(J3, "probar")
        self.assertIn("muchas personas", r)
        self.assertIsNone(db.solicitud_de(J3))


class TestAprobacionDelAdministrador(Base):
    def test_aprobar_con_codigo_registra_y_avisa_al_jurado(self):
        codigo = self.registrar(J1, "Lucía", "1")
        s = self.admin_dice(f"aprobar {codigo}")
        self.assertTrue(db.es_demo(self.persona(J1)["grupo"]))
        self.assertTrue(any(tel == J1 and "Ya eres *dueño*" in t for tel, t in s.enviados))
        self.assertIn("Aprobé", s.respuestas[-1])

    def test_aprobar_sin_codigo_con_una_sola_pendiente(self):
        self.registrar(J1, "Pedro", "1")
        self.admin_dice("aprobar")
        self.assertEqual(self.persona(J1)["rol"], "maestro")

    def test_aprobar_sin_codigo_con_varias_pide_el_codigo(self):
        self.registrar(J1, "Lucía", "1")
        self.registrar(J2, "Pedro", "1")
        s = self.admin_dice("aprobar")
        self.assertIsNone(self.persona(J1))
        self.assertIn("Indica el código", s.respuestas[-1])

    def test_rechazar_borra_la_solicitud_y_avisa(self):
        codigo = self.registrar(J1, "Lucía", "1")
        s = self.admin_dice(f"rechazar {codigo}")
        self.assertIsNone(db.solicitud_de(J1))
        self.assertIsNone(self.persona(J1))
        self.assertTrue(any(tel == J1 for tel, _ in s.enviados))

    def test_codigo_inexistente(self):
        s = self.admin_dice("aprobar 9999")
        self.assertIn("No encontré", s.respuestas[-1])

    def test_solo_el_administrador_puede_aprobar(self):
        codigo = self.registrar(J1, "Lucía", "1")
        with db.conn() as c:
            c.execute("UPDATE personas SET extras='' WHERE telefono=?", (DUENO,))
        self.admin_dice(f"aprobar {codigo}")
        self.assertIsNone(self.persona(J1))

    def test_un_miembro_del_jurado_no_puede_aprobarse_a_si_mismo(self):
        codigo = self.registrar(J1, "Lucía", "1")
        self.prospecto(J1, codigo)  # ya es dueño del equipo de prueba
        c2 = self.registrar(J2, "Pedro", "1")
        s = SalidaFalsa("central")
        logica.procesar(s, self.persona(J1), f"aprobar {c2}")
        self.assertIsNone(self.persona(J2))

    def test_solicitudes_lista_las_pendientes(self):
        c = self.registrar(J1, "Lucía", "1")
        s = self.admin_dice("solicitudes")
        self.assertIn("Lucía", s.respuestas[-1])
        self.assertIn(c, s.respuestas[-1])

    def test_retirar_demo_deja_a_todos_como_clientes_y_cancela_sus_tareas(self):
        lucia = self.alta_dueno(J1, "Lucía")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        tid = self.tarea(pedro, "Limpiar", hora(60))
        s = self.admin_dice("retirar demo")
        self.assertEqual((self.persona(J1)["rol"], self.persona(J2)["rol"]), ("cliente", "cliente"))
        self.assertEqual(self.fila(tid)["estado"], "cancelada")
        self.assertIn("2 persona", s.respuestas[-1])

    def test_un_retirado_puede_volver_a_probar(self):
        self.alta_dueno(J1, "Pedro")
        self.admin_dice("retirar demo")
        s = SalidaFalsa("central")
        logica.procesar(s, self.persona(J1), "quiero probar otra vez")
        self.assertIn("¿Cómo te llamas?", s.respuestas[-1])


class TestAislamientoDelEquipoDePrueba(Base):
    """Lo más importante: el jurado jamás ve ni toca al equipo real."""

    def test_un_dueno_de_prueba_no_ve_a_los_empleados_reales(self):
        lucia = self.alta_dueno(J1, "Lucía")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        with db.en_grupo(lucia["grupo"]):
            self.assertEqual([w["nombre"] for w in db.asignables()], ["Pedro"])
            self.assertEqual([d["nombre"] for d in db.duenos()], ["Lucía"])
        with db.en_grupo(""):
            self.assertNotIn("Pedro", [w["nombre"] for w in db.asignables()])
            self.assertNotIn("Lucía", [d["nombre"] for d in db.duenos()])

    def test_equipo_de_prueba_solo_muestra_a_los_de_su_equipo(self):
        lucia = self.alta_dueno(J1, "Lucía")
        self.alta_empleado(J2, "Pedro", lucia)
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, ".equipo")
        texto = s.respuestas[-1]
        self.assertIn("Lucía", texto)
        self.assertIn("Pedro", texto)
        self.assertNotIn("Ashly", texto)
        self.assertNotIn("Mafer", texto)

    def test_el_equipo_real_no_ve_al_jurado(self):
        self.alta_dueno(J1, "Lucía")
        s = self.admin_dice(".equipo")
        self.assertNotIn("Lucía", s.respuestas[-1])
        self.assertIn("Ashly", s.respuestas[-1])

    def test_un_dueno_de_prueba_no_puede_mandarle_una_tarea_a_un_empleado_real(self):
        lucia = self.alta_dueno(J1, "Lucía")
        self.alta_empleado(J2, "Pedro", lucia)
        self.llm.respuestas = []
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, ".tarea ashly: limpiar para las 5")
        with db.conn() as c:
            n = c.execute("SELECT COUNT(*) FROM tareas t JOIN personas p ON p.id=t.responsable_id WHERE p.nombre='Ashly'").fetchone()[0]
        self.assertEqual(n, 0)
        self.assertFalse(any(tel == ASHLY for tel, _ in s.enviados))

    def test_flujo_completo_dueno_de_prueba_manda_tarea_y_empleado_la_completa(self):
        lucia = self.alta_dueno(J1, "Lucía")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        s = SalidaFalsa("central")
        logica.procesar(s, lucia, ".tarea pedro: limpiar el quirófano")
        logica.procesar(s, lucia, "sí")
        self.assertTrue(any(tel == J2 and "limpiar" in t.lower() for tel, t in s.enviados))
        tid = db.tareas_abiertas_de_todos.__wrapped__ if False else None
        with db.conn() as c:
            tid = c.execute("SELECT id FROM tareas WHERE responsable_id=?", (pedro["id"],)).fetchone()["id"]
        s2 = SalidaFalsa("central")
        logica.procesar_boton(s2, pedro, f"listo:{tid}")
        self.assertEqual(self.fila(tid)["estado"], "completada")
        self.assertTrue(any(tel == J1 for tel, _ in s2.enviados))  # le llega a Lucía
        self.assertFalse(any(tel == DUENO for tel, _ in s2.enviados))  # y NO al dueño real

    def test_la_tarea_vencida_de_un_empleado_de_prueba_escala_solo_al_dueno_de_prueba(self):
        lucia = self.alta_dueno(J1, "Lucía")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        self.tarea(pedro, "Limpiar", hora(-30), rec_previo=1, rec_vencida_en=(AHORA - timedelta(minutes=30)).replace(tzinfo=None).isoformat())
        self.s = SalidaFalsa("central")  # solo lo que envíe el seguimiento
        self.correr(0)
        self.assertTrue(any("Pedro" in t for tel, t in self.s.enviados if tel == J1))
        self.assertFalse(any("Pedro" in t for tel, t in self.s.enviados if tel == DUENO))

    def test_el_resumen_del_dueno_real_no_incluye_tareas_del_jurado(self):
        lucia = self.alta_dueno(J1, "Lucía")
        pedro = self.alta_empleado(J2, "Pedro", lucia)
        self.tarea(pedro, "Tarea secreta del jurado", hora(60))
        self.assertNotIn("Tarea secreta", logica.texto_resumen_diario())
        self.assertNotIn("Pedro", logica.texto_resumen_diario())

    def test_registrar_demo_no_pisa_a_una_persona_del_equipo_real(self):
        self.assertIsNone(db.registrar_demo(ASHLY, None, "Intrusa", "maestro"))
        self.assertEqual(db.persona_por_id(ASHLY)["rol"], "trabajador")
        self.assertEqual(db.persona_por_id(ASHLY)["grupo"], "")

    def test_un_miembro_del_equipo_real_escribiendo_probar_no_cambia_nada(self):
        s = SalidaFalsa("central")
        logica.procesar(s, db.persona_por_id(ASHLY), "quiero probar")
        self.assertIsNone(db.solicitud_de(ASHLY))
        self.assertEqual(db.persona_por_id(ASHLY)["grupo"], "")


if __name__ == "__main__":
    unittest.main()
