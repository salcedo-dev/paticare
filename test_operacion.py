"""Pruebas de operacion.py: log en archivo, copia diaria de la base y avisos. Sin WhatsApp ni Gemini."""
import io
import os
import sqlite3
import tempfile
import unittest

import operacion


class TestLog(unittest.TestCase):
    def test_lo_impreso_queda_en_el_archivo_y_en_pantalla(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            ruta = os.path.join(d, "pati.log")
            pantalla = io.StringIO()
            dup = operacion._Duplicado(pantalla, ruta)
            dup.write("hola\n")
            self.assertEqual(pantalla.getvalue(), "hola\n")
            self.assertIn("hola", open(ruta, encoding="utf-8").read())

    def test_si_el_archivo_falla_la_pantalla_sigue(self):
        pantalla = io.StringIO()
        dup = operacion._Duplicado(pantalla, os.path.join("no", "existe", "x", "pati.log"))
        dup.write("sigo\n")
        self.assertEqual(pantalla.getvalue(), "sigo\n")

    def test_rota_cuando_pesa_demasiado(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            ruta = os.path.join(d, "pati.log")
            with open(ruta, "w") as f:
                f.write("x" * (operacion.LOG_MAX_BYTES + 1))
            operacion._Duplicado(io.StringIO(), ruta).write("nuevo\n")
            self.assertTrue(os.path.exists(ruta + ".1"))
            self.assertEqual(open(ruta, encoding="utf-8").read(), "nuevo\n")


class TestCopia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = os.path.join(self.tmp.name, "pati.db")
        con = sqlite3.connect(self.base)
        con.execute("CREATE TABLE t (x TEXT)")
        con.execute("INSERT INTO t VALUES ('dato')")
        con.commit()
        con.close()
        self.copias = os.path.join(self.tmp.name, "copias")

    def tearDown(self):
        self.tmp.cleanup()

    def test_la_copia_tiene_los_datos(self):
        ruta = operacion.copia_diaria(self.base, self.copias, "2026-10-18")
        con = sqlite3.connect(ruta)
        self.assertEqual(con.execute("SELECT x FROM t").fetchone()[0], "dato")
        con.close()
        self.assertTrue(operacion.hay_copia_de_hoy(self.copias, "2026-10-18"))
        self.assertFalse(operacion.hay_copia_de_hoy(self.copias, "2026-10-19"))

    def test_guarda_solo_las_ultimas_7(self):
        for dia in range(1, 11):
            operacion.copia_diaria(self.base, self.copias, f"2026-10-{dia:02d}")
        archivos = sorted(os.listdir(self.copias))
        self.assertEqual(len(archivos), 7)
        self.assertEqual(archivos[0], "pati_2026-10-04.db")
        self.assertEqual(archivos[-1], "pati_2026-10-10.db")

    def test_si_falla_devuelve_none_sin_romper(self):
        self.assertIsNone(operacion.copia_diaria(os.path.join(self.tmp.name, "no_hay", "x.db"), self.copias, "2026-10-18"))


class TestCaida(unittest.TestCase):
    def test_primera_vez_no_avisa_y_sin_cierre_limpio_si(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            marca = os.path.join(d, "x", "corriendo.txt")
            self.assertFalse(operacion.marcar_inicio(marca))  # primera vez
            self.assertTrue(operacion.marcar_inicio(marca))   # no hubo cierre limpio entre medio
            operacion.marcar_cierre(marca)
            self.assertFalse(operacion.marcar_inicio(marca))  # se cerró bien


class TestCupo(unittest.TestCase):
    LIM = {"m1": 500}

    def test_avisa_una_sola_vez_por_modelo_y_dia(self):
        vistos = set()
        uso = {"dia": "d1", "modelos": {"m1": 400}}
        self.assertEqual(len(operacion.modelos_al_80(uso, self.LIM, 20, vistos)), 1)
        self.assertEqual(operacion.modelos_al_80(uso, self.LIM, 20, vistos), [])
        uso["dia"] = "d2"
        self.assertEqual(len(operacion.modelos_al_80(uso, self.LIM, 20, vistos)), 1)

    def test_no_avisa_bajo_el_80(self):
        self.assertEqual(operacion.modelos_al_80({"dia": "d", "modelos": {"m1": 399}}, self.LIM, 20, set()), [])

    def test_modelo_desconocido_usa_el_limite_chico(self):
        self.assertEqual(len(operacion.modelos_al_80({"dia": "d", "modelos": {"otro": 16}}, self.LIM, 20, set())), 1)


if __name__ == "__main__":
    unittest.main()
