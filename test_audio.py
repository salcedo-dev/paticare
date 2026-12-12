"""Pruebas de las notas de voz: se descargan, se transcriben con Gemini (simulado) y entran al flujo de texto."""
import base64
import json
import os
import tempfile
import unittest
from unittest import mock

import ia
from test_ia import Resp, ok


class TestTranscribir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(ia, "API_KEY", "clave-falsa"), mock.patch.object(ia, "MODELOS", ["modelo-a"]),
                  mock.patch.object(ia, "USO_ARCHIVO", os.path.join(self.tmp.name, "uso.json")),
                  mock.patch.object(ia.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def test_envia_el_audio_en_base64_con_su_tipo_y_devuelve_el_texto(self):
        with mock.patch.object(ia.httpx, "post", return_value=ok(json.dumps({"texto": " Hola Mafer "}))) as post:
            texto = ia.transcribir_audio(b"\x01\x02\x03", "audio/ogg; codecs=opus", ["Mafer", "Ashly"])
        self.assertEqual(texto, "Hola Mafer")
        cuerpo = post.call_args.kwargs["json"]
        partes = cuerpo["contents"][0]["parts"]
        self.assertEqual(partes[1]["inlineData"], {"mimeType": "audio/ogg", "data": base64.b64encode(b"\x01\x02\x03").decode()})
        self.assertIn("Mafer, Ashly", cuerpo["systemInstruction"]["parts"][0]["text"])

    def test_sin_voz_devuelve_vacio(self):
        with mock.patch.object(ia.httpx, "post", return_value=ok(json.dumps({"texto": ""}))):
            self.assertEqual(ia.transcribir_audio(b"x", "audio/ogg"), "")

    def test_si_la_respuesta_no_trae_texto_devuelve_vacio(self):
        with mock.patch.object(ia.httpx, "post", return_value=ok("{}")):
            self.assertEqual(ia.transcribir_audio(b"x", "audio/ogg"), "")

    def test_los_errores_de_gemini_suben(self):
        with mock.patch.object(ia.httpx, "post", return_value=Resp(429, "cuota")):
            with self.assertRaises(ia.GeminiError):
                ia.transcribir_audio(b"x", "audio/ogg")


if __name__ == "__main__":
    unittest.main()
