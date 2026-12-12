"""Pruebas del lenguaje natural con los trabajadores: la IA (simulada) entiende y el sistema ejecuta sobre SUS tareas."""
import unittest
from unittest import mock

import db
import ia
import logica
from test_seguimiento import Base as BaseSeguimiento, DUENO, MAFER, ASHLY, hora


def resp(accion, tareas=(), plazo=None, detalle=None, respuesta=None):
    return {"accion": accion, "tareas": list(tareas), "plazo": plazo, "detalle": detalle, "respuesta": respuesta}


class Base(BaseSeguimiento):
    def setUp(self):
        super().setUp()
        self.t1 = self.tarea(self.mafer, "Limpiar quirófano", hora(60))
        self.llamadas = []
        self.cola = []
        def falso(mensaje, nombre, tareas, historial=None, negocio=None):
            self.llamadas.append({"mensaje": mensaje, "tareas": tareas})
            r = self.cola.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        p = mock.patch.object(ia, "interpretar_trabajador", falso)
        p.start()
        self.addCleanup(p.stop)

    def dice(self, texto, persona=None):
        logica.procesar(self.s, persona or self.mafer, texto)

    def estado(self, tid):
        return self.fila(tid)["estado"]


class TestEntender(Base):
    def test_ya_termine_completa_la_unica_tarea_y_avisa_al_dueno(self):
        self.cola.append(resp("completar"))
        self.dice("ya acabé con lo del quirófano pe")
        self.assertEqual(self.estado(self.t1), "completada")
        self.assertTrue(any("Limpiar quirófano" in t for tel, t in self.s.enviados if tel == DUENO))
        self.assertEqual(self.llamadas[0]["tareas"][0]["actividad"], "Limpiar quirófano")

    def test_con_varias_tareas_completa_solo_la_que_dijo(self):
        t2 = self.tarea(self.mafer, "Bañar a Firulais", hora(90))
        self.cola.append(resp("completar", [2]))
        self.dice("ya quedó bañado firulais")
        self.assertEqual((self.estado(self.t1), self.estado(t2)), ("pendiente", "completada"))

    def test_con_varias_tareas_y_sin_precisar_pregunta_cual(self):
        self.tarea(self.mafer, "Bañar a Firulais", hora(90))
        self.cola.append(resp("completar"))
        self.dice("ya acabé con todo")
        self.assertEqual(self.estado(self.t1), "pendiente")
        self.assertEqual(db.get_estado(self.mafer["id"])["esperando"], "cual_tarea")

    def test_la_ia_no_puede_tocar_tareas_de_otra_persona(self):
        otra = self.tarea(self.ashly, "Atender la caja", hora(60))
        self.cola.append(resp("completar", [1]))  # solo existe 1 (la suya); la lista de la IA no trae la de Ashly
        self.dice("ya quedó todo reluciente")
        self.assertEqual(self.estado(otra), "pendiente")
        self.assertEqual([t["actividad"] for t in self.llamadas[0]["tareas"]], ["Limpiar quirófano"])

    def test_problema_con_detalle_lo_registra_y_avisa_al_dueno(self):
        self.cola.append(resp("problema", detalle="no hay guantes"))
        self.dice("se acabaron los guantes para limpiar")
        self.assertEqual(self.estado(self.t1), "con_incidencia")
        aviso = [t for tel, t in self.s.enviados if tel == DUENO][-1]
        self.assertIn("no hay guantes", aviso)

    def test_problema_sin_detalle_pregunta_que_paso(self):
        self.cola.append(resp("problema"))
        self.dice("tuve un inconveniente con eso")
        self.assertIn("¿Qué pasó con *Limpiar quirófano*?", self.ultima)
        self.assertEqual(db.get_estado(self.mafer["id"])["esperando"], "detalle_incidencia")

    def test_mas_tiempo_cambia_el_plazo(self):
        antes = self.fila(self.t1)["vence_en"]
        self.cola.append(resp("mas_tiempo", plazo="en 30 minutos"))
        self.dice("voy a tardar como media hora más")
        self.assertNotEqual(self.fila(self.t1)["vence_en"], antes)

    def test_mas_tiempo_sin_plazo_entendible_lo_pregunta(self):
        self.cola.append(resp("mas_tiempo", plazo="cuando pueda"))
        self.dice("necesito un ratito extra")
        self.assertEqual(db.get_estado(self.mafer["id"])["esperando"], "nuevo_plazo")

    def test_ver_tareas(self):
        self.cola.append(resp("ver_tareas"))
        self.dice("qué me falta por hacer hoy")
        self.assertIn("Limpiar quirófano", self.ultima)

    def test_charla_responde_corto(self):
        self.cola.append(resp("charla", respuesta="¡De nada, Mafer! 🐾"))
        self.dice("muchas gracias pati por tu ayuda")  # no es trivial exacto
        self.assertEqual(self.ultima, "¡De nada, Mafer! 🐾")

    def test_un_pedido_pasa_al_dueno(self):
        self.cola.append(resp("dueno"))
        self.dice("me pueden dar permiso para salir a las 4")
        self.assertTrue(any("permiso" in t for tel, t in self.s.enviados if tel == DUENO))

    def test_si_falla_la_ia_se_comporta_como_antes_y_pasa_al_dueno(self):
        self.cola.append(ia.GeminiError("cuota", "429"))
        self.dice("necesito que me ayuden con el inventario")
        self.assertTrue(any("inventario" in t for tel, t in self.s.enviados if tel == DUENO))

    def test_los_mensajes_triviales_no_gastan_ia(self):
        self.dice("ok")
        self.assertEqual(self.llamadas, [])

    def test_las_reglas_fijas_siguen_primero_sin_usar_ia(self):
        self.dice("listo")  # lo resuelve la regla de siempre
        self.assertEqual(self.llamadas, [])
        self.assertEqual(self.estado(self.t1), "completada")

    def test_tope_de_mensajes_por_hora_a_la_ia(self):
        for i in range(logica.MAX_IA_TRABAJADOR_HORA):
            self.cola.append(resp("dueno"))
            self.dice(f"necesito ayuda con algo número {i}")
        n = len(self.llamadas)
        self.cola.append(resp("charla", respuesta="no debería salir"))
        self.dice("necesito otra cosa diferente por favor")
        self.assertEqual(len(self.llamadas), n)


class TestInterpretarTrabajador(unittest.TestCase):
    def llamar(self, r):
        with mock.patch.object(ia, "_llamar", return_value=r) as m:
            out = ia.interpretar_trabajador("ya terminé", "Mafer", [{"n": 1, "actividad": "Limpiar", "vence": None}])
        return out, m

    def test_acepta_solo_numeros_de_la_lista(self):
        out, _ = self.llamar({"accion": "completar", "tareas": [1, 7, "x", 1], "plazo": None})
        self.assertEqual(out["tareas"], [1])

    def test_accion_invalida_es_error(self):
        with self.assertRaises(ia.GeminiError):
            self.llamar({"accion": "borrar_todo", "tareas": []})

    def test_el_prompt_lleva_las_tareas_y_el_mensaje(self):
        _, m = self.llamar({"accion": "ver_tareas", "tareas": []})
        contexto = m.call_args[0][1]
        self.assertIn("1. Limpiar", contexto)
        self.assertIn("Mensaje actual del trabajador: ya terminé", contexto)


if __name__ == "__main__":
    unittest.main()
