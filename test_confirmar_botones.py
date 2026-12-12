"""Pruebas de los botones ✅ Sí / ❌ No: el dueño confirma con un toque lo que Pati le propone."""
import unittest

import db
import logica
from test_flujos import SalidaFalsa, tareas
from test_seguimiento import Base as BaseSeguimiento


class TestConfirmarConBotones(BaseSeguimiento):
    def setUp(self):
        super().setUp()
        self.neg["botones"] = True

    def propuesta(self):
        self.llm.poner(tareas("nueva", ("Mafer", "Limpiar quirófano", None, None)))
        logica.procesar(self.s, self.dueno, "mafer limpia el quirófano")

    def test_la_propuesta_lleva_botones_si_no_en_vez_de_pedir_que_escriba(self):
        self.propuesta()
        self.assertEqual(self.s.botones_respuestas[-1], logica.BOTONES_SI_NO)
        self.assertNotIn("Responde", self.ultima)  # los botones ya lo dicen
        self.assertTrue(self.ultima.endswith("¿Las envío?"))

    def test_tocar_si_envia_las_tareas(self):
        self.propuesta()
        logica.procesar_boton(self.s, self.dueno, "si:0")
        self.assertTrue(any("Limpiar quirófano" in t for tel, t in self.s.enviados if tel == "51900000003"))
        self.assertEqual(self.ultima, "✅ Enviado a Mafer")
        self.assertNotIn("propuesta", db.get_estado(self.dueno["id"]))

    def test_tocar_no_descarta_la_propuesta(self):
        self.propuesta()
        logica.procesar_boton(self.s, self.dueno, "no:0")
        self.assertEqual(self.s.enviados, [])
        self.assertNotIn("propuesta", db.get_estado(self.dueno["id"]))

    def test_escribir_si_sigue_funcionando(self):
        self.propuesta()
        logica.procesar(self.s, self.dueno, "sí")
        self.assertTrue(any("Limpiar quirófano" in t for _, t in self.s.enviados))

    def test_un_toque_sin_nada_pendiente_avisa_y_no_hace_nada(self):
        logica.procesar_boton(self.s, self.dueno, "si:0")
        self.assertEqual(self.ultima, "Esa confirmación ya no está pendiente.")
        self.assertEqual(self.s.enviados, [])

    def test_un_toque_viejo_despues_de_confirmar_no_repite_el_envio(self):
        self.propuesta()
        logica.procesar_boton(self.s, self.dueno, "si:0")
        enviados = len(self.s.enviados)
        logica.procesar_boton(self.s, self.dueno, "si:0")
        self.assertEqual(len(self.s.enviados), enviados)
        self.assertEqual(self.ultima, "Esa confirmación ya no está pendiente.")

    def test_con_los_botones_apagados_todo_queda_como_antes(self):
        self.neg["botones"] = False
        self.propuesta()
        self.assertIsNone(self.s.botones_respuestas[-1])
        self.assertIn("Responde *SÍ* o *NO*", self.ultima)

    def test_solo_el_dueno_recibe_botones_de_confirmacion(self):
        logica._decir(self.s, self.mafer, "¿Lo envío? Responde *SÍ* o *NO*.")
        self.assertIsNone(self.s.botones_respuestas[-1])

    def test_en_la_linea_del_negocio_no_se_ponen(self):
        corporativa = SalidaFalsa("corporativa")
        logica._decir(corporativa, self.dueno, "¿Lo envío? Responde *SÍ* o *NO*.")
        self.assertIsNone(corporativa.botones_respuestas[-1])

    def test_una_orden_de_control_tambien_lleva_los_botones(self):
        self.tarea(self.mafer, "Limpiar")
        logica.procesar(self.s, self.dueno, ".cancelar todas")
        self.assertEqual(self.s.botones_respuestas[-1], logica.BOTONES_SI_NO)
        logica.procesar_boton(self.s, self.dueno, "si:0")
        self.assertIn("Cancelé", self.ultima)

    def test_un_boton_si_no_de_un_trabajador_no_hace_nada(self):
        logica.procesar_boton(self.s, self.mafer, "si:0")
        self.assertEqual(self.s.respuestas, [])


class TestBotonesDelEquipoApagados(BaseSeguimiento):
    def setUp(self):
        super().setUp()
        self.neg["botones"] = True
        self.neg["botones_equipo"] = False

    def test_la_tarea_llega_en_texto_simple_pero_el_dueno_conserva_sus_botones(self):
        self.llm.poner(tareas("nueva", ("Mafer", "Limpiar quirófano", None, None)))
        logica.procesar(self.s, self.dueno, "mafer limpia el quirófano")
        self.assertEqual(self.s.botones_respuestas[-1], logica.BOTONES_SI_NO)  # el dueño sigue con ✅ Sí / ❌ No
        logica.procesar_boton(self.s, self.dueno, "si:0")
        tel, texto = next((t, x) for t, x in self.s.enviados if t == "51900000003")
        self.assertIn("Responde ✅ *listo* o ⚠️ *problema*", texto)
        self.assertIsNone(self.s.botones_enviados[self.s.enviados.index((tel, texto))])

    def test_los_recordatorios_de_plazo_tambien_van_en_texto_con_las_instrucciones(self):
        from test_seguimiento import hora
        self.tarea(self.mafer, "Limpiar", hora(10))
        self.correr(0)
        self.assertIn("✅ *listo*", self.avisos_a("51900000003")[0])
        self.assertIsNone(self.s.botones_enviados[-1])


if __name__ == "__main__":
    unittest.main()
