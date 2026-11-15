"""Pruebas del registro de envíos por tipo y del historial de llamadas a Gemini (métricas de uso y costos)."""
import tempfile
import unittest
from unittest import mock

import db
from test_flujos import SalidaFalsa
from test_seguimiento import Base as BaseSeguimiento, DUENO, MAFER, hora
import logica


class TestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        db.DB = f"{self.tmp.name}/t.db"
        db.init()
        with db.conn() as c:
            c.execute("INSERT INTO personas(telefono, lid, nombre, rol) VALUES('51900000003', NULL, 'Mafer', 'trabajador')")

    def envios(self):
        with db.conn() as c:
            return [dict(f) for f in c.execute("SELECT * FROM envios ORDER BY id")]

    def test_por_defecto_el_tipo_es_respuesta(self):
        self.assertEqual(db.tipo_envio(), "respuesta")
        db.log_envio("central", "51900000003", 25, botones=True)
        e = self.envios()[0]
        self.assertEqual((e["tipo"], e["linea"], e["largo"], e["botones"]), ("respuesta", "central", 25, 1))
        self.assertEqual(e["persona_id"], db.persona_por_id("51900000003")["id"])

    def test_como_cambia_el_tipo_solo_dentro_del_bloque(self):
        with db.como("resumen_diario"):
            self.assertEqual(db.tipo_envio(), "resumen_diario")
            db.log_envio("central", "51900000003", 10)
            with db.como("checkin"):
                db.log_envio("central", "51900000003", 10)
        db.log_envio("central", "51900000003", 10)
        self.assertEqual([e["tipo"] for e in self.envios()], ["resumen_diario", "checkin", "respuesta"])

    def test_no_se_guarda_telefono_ni_contenido(self):
        db.log_envio("corporativa", "51900000003", 7)
        self.assertEqual(set(self.envios()[0]), {"id", "creado_en", "tipo", "linea", "persona_id", "largo", "botones"})

    def test_un_numero_desconocido_se_anota_sin_persona(self):
        db.log_envio("central", "51911111111", 5)
        self.assertIsNone(self.envios()[0]["persona_id"])

    def test_si_falla_la_base_no_rompe_al_programa(self):
        with mock.patch.object(db, "conn", side_effect=RuntimeError("disco lleno")):
            db.log_envio("central", "51900000003", 5)  # no debe lanzar

    def test_historial_de_llamadas_a_gemini_por_dia_y_modelo(self):
        for _ in range(3):
            db.registrar_uso_ia("gemini-3.1-flash-lite")
        db.registrar_uso_ia("gemini-3.5-flash-lite")
        with db.conn() as c:
            filas = {f["modelo"]: f["llamadas"] for f in c.execute("SELECT * FROM uso_ia")}
        self.assertEqual(filas, {"gemini-3.1-flash-lite": 3, "gemini-3.5-flash-lite": 1})


class SalidaConTipos(SalidaFalsa):
    """Anota con qué tipo estaba marcado el envío en el momento exacto de enviar."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.tipos = []

    def enviar(self, telefono, texto, botones=None):
        self.tipos.append(db.tipo_envio())
        return super().enviar(telefono, texto, botones)


class TestSeguimientoMarcaSusTipos(BaseSeguimiento):
    def test_previo_vencida_y_escalada_salen_con_su_tipo(self):
        self.s = SalidaConTipos("central")
        tid = self.tarea(self.mafer, "Limpiar", hora(10))
        self.correr(0)
        self.correr(10)
        self.correr(20)
        self.assertEqual(self.s.tipos, ["seguimiento_previo", "seguimiento_vencida", "seguimiento_escalada"])

    def test_los_avisos_al_dueno_normales_no_se_confunden_con_la_escalada(self):
        self.s = SalidaConTipos("central")
        logica._notificar_duenos(self.s, "hola")
        self.assertEqual(self.s.tipos, ["aviso_al_dueno"])


if __name__ == "__main__":
    unittest.main()
