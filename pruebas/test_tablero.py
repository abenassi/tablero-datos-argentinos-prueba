"""python -m unittest discover pruebas   (no usa la red: levanta un servicio de mentira en esta máquina)"""
import contextlib
import copy
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

import actualizar_datos
import armar_pagina
import configuracion

CLAVE = "clave-secreta-de-prueba-123"
FECHAS = ["2026-01-01", "2026-02-01"]


def bloque(ident, valores=(1.5, 2.25), **extra):
    return {"serie_id": f"x:{ident}", "nombre": ident, "descripcion": f"Serie {ident}", "fuente": "INDEC", "unidad": "Índice",
            "frecuencia_original": "mensual", "datos": [{"fecha": f, "valor": v} for f, v in zip(FECHAS, valores)],
            "resuelto_desde": {"texto": ident, "via": "alias", "confianza": "alta"}, **extra}


class Servicio(http.server.BaseHTTPRequestHandler):
    respuestas = {}   # id pedido -> (código, cuerpo) o lista de ellas
    pedidos = []

    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        type(self).pedidos.append((q, self.headers))
        r = self.respuestas.get(q["ids"]) or (200, {"series": [bloque(i) for i in q["ids"].split(",")], "no_encontradas": []})
        codigo, cuerpo = r.pop(0) if isinstance(r, list) else r
        self.send_response(codigo)
        if codigo == 302:
            self.send_header("Location", "/otro?ids=a")
        self.end_headers()
        self.wfile.write(json.dumps(cuerpo).encode())

    def log_message(self, *_):
        pass


def config(*graficos):
    return configuracion.validar({"titulo": "T", "graficos": [
        {"titulo": t, "desde": "2020", "series": [{"id": i} for i in ids]} for t, ids in graficos]})


class Datos(unittest.TestCase):
    def setUp(self):
        Servicio.respuestas, Servicio.pedidos = {}, []
        self.servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servicio)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        actualizar_datos.URL = f"http://127.0.0.1:{self.servidor.server_port}/api/v1/series"
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = carpeta.name

    def correr(self, conf, hoy="2026-03-01"):
        self.salida = io.StringIO()
        with contextlib.redirect_stdout(self.salida):
            return actualizar_datos.actualizar(conf, CLAVE, self.carpeta, hoy=hoy, esperar=lambda _s: None)

    def leer(self, nombre):
        with open(os.path.join(self.carpeta, nombre), encoding="utf-8") as f:
            return f.read()

    def foto(self):
        return {n: self.leer(n) for n in sorted(os.listdir(self.carpeta))}

    def test_baja_dos_series_en_una_consulta(self):
        self.assertEqual(self.correr(config(("Uno", ["a", "b"]))), [])
        self.assertEqual(self.leer("uno.csv"), "fecha,a,b\n2026-01-01,1.5,1.5\n2026-02-01,2.25,2.25\n")
        self.assertEqual(len(Servicio.pedidos), 1)
        q, cabeceras = Servicio.pedidos[0]
        self.assertEqual((q["ids"], q["fecha_desde"]), ("a,b", "2020-01-01"))
        self.assertEqual(cabeceras["Authorization"], f"Bearer {CLAVE}")

    def test_cambiar_la_serie_cambia_el_tablero(self):
        self.correr(config(("Uno", ["a"])))
        Servicio.respuestas["c"] = (200, {"series": [bloque("c", (7, 8))]})
        self.correr(config(("Uno", ["c"])))
        g = armar_pagina.contenido(config(("Uno", ["c"])), self.carpeta)["graficos"][0]
        self.assertEqual((g["series"][0]["id"], g["valores"]), ("c", [[7.0, 8.0]]))

    def test_clave_vencida_y_sin_cupo_conservan_los_datos(self):
        conf = config(("Uno", ["a"]), ("Dos", ["b"]))
        self.correr(conf)
        antes = self.foto()
        for codigo, cuerpo, esperado in (
            (401, {"error": "unauthorized", "message": "You need to sign in"}, "no reconoce tu clave"),
            (402, {"error": "quota_exceeded", "message": "x", "upgrade_url": "https://x/?ref=abc", "reset_at": "2026-12-26T03:00:00Z"}, "se renueva el 2026-12-26"),
        ):
            with self.subTest(codigo):
                Servicio.respuestas, Servicio.pedidos = {"a": (codigo, cuerpo)}, []
                errores = self.correr(conf, hoy="2026-04-01")
                self.assertEqual(len(errores), 1)
                self.assertIn(esperado, errores[0])
                self.assertNotIn("ref=", errores[0])
                self.assertEqual(len(Servicio.pedidos), 1)  # no sigue gastando
                self.assertEqual(self.foto(), antes)

    def test_una_serie_mal_escrita_no_frena_a_las_demas(self):
        conf = config(("Uno", ["a"]), ("Dos", ["b"]))
        self.correr(conf)
        uno = self.leer("uno.csv")
        Servicio.respuestas = {"a": (200, {"series": [], "no_encontradas": ["a"]}), "b": (200, {"series": [bloque("b", (9, 9))]})}
        errores = self.correr(conf)
        self.assertEqual(errores, ["Gráfico «Uno»: no existe la serie «a». Revisá el «id» en tablero.yml."])
        self.assertEqual(self.leer("uno.csv"), uno)
        Servicio.respuestas["a"] = (404, {"error": "No se encontró ninguna de las series pedidas: 'a'."})
        self.assertEqual(self.correr(conf), errores)  # así contesta la API cuando no existe ninguna
        self.assertIn("9", self.leer("dos.csv"))

    def test_sin_datos_nuevos_no_cambia_nada(self):
        self.correr(config(("Uno", ["a"])))
        antes = self.foto()
        self.correr(config(("Uno", ["a"])), hoy="2026-04-01")
        self.assertEqual(self.foto(), antes)

    def test_reintenta_lo_pasajero(self):
        Servicio.respuestas["a"] = [(503, {}), (429, {}), (200, {"series": [bloque("a")]})]
        self.assertEqual(self.correr(config(("Uno", ["a"]))), [])
        Servicio.respuestas["a"] = (500, {})
        self.assertIn("código 500", self.correr(config(("Uno", ["a"])))[0])

    def test_no_sigue_redirecciones_con_la_clave(self):
        Servicio.respuestas["a"] = (302, {})
        self.assertTrue(self.correr(config(("Uno", ["a"]))))
        self.assertEqual(len(Servicio.pedidos), 1)

    def test_cifra_publicada_y_periodo_incompleto(self):
        b = bloque("a")
        b["datos"] = [{"fecha": "2025-01-01", "valor": 2.15, "variacion_publicada": 2.1}, {"fecha": "2026-01-01", "valor": 9, "periodo_incompleto": True}]
        Servicio.respuestas["a"] = (200, {"series": [b]})
        self.correr(config(("Uno", ["a"])))
        self.assertEqual(self.leer("uno.csv"), "fecha,a\n2025-01-01,2.1\n")

    def test_la_clave_no_queda_en_ningun_lado(self):
        conf = config(("Uno", ["a"]), ("Dos", ["b"]))
        Servicio.respuestas["b"] = (400, {"error": "no vale"})
        errores = self.correr(conf)
        with tempfile.TemporaryDirectory() as sitio:
            armar_pagina.armar(conf, self.carpeta, sitio)
            textos = [self.salida.getvalue(), *errores, *self.foto().values()]
            for base, _, archivos in os.walk(sitio):
                for a in archivos:
                    with open(os.path.join(base, a), encoding="utf-8") as f:
                        textos.append(f.read())
        self.assertFalse([t for t in textos if CLAVE in t])


class SinClave(unittest.TestCase):
    def correr(self, **entorno):
        previo = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(previo)))
        for v in ("ARGENTINA_DATA_API_KEY", "GITHUB_EVENT_NAME", "GITHUB_REPOSITORY", "GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY"):
            os.environ.pop(v, None)
        os.environ.update(entorno)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            return actualizar_datos.main(), salida.getvalue()

    def test_recien_copiado_no_falla_pero_la_tarea_diaria_si(self):
        self.assertEqual(self.correr(GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY="ana/tablero")[0], 0)
        codigo, texto = self.correr(GITHUB_EVENT_NAME="schedule", GITHUB_REPOSITORY="ana/tablero")
        self.assertEqual(codigo, 1)
        self.assertIn("Falta tu clave", texto)
        self.assertEqual(self.correr(GITHUB_EVENT_NAME="schedule", GITHUB_REPOSITORY=actualizar_datos.PLANTILLA)[0], 0)

    def test_clave_pegada_con_un_salto_de_renglon(self):
        codigo, texto = self.correr(ARGENTINA_DATA_API_KEY="abc\ndef")
        self.assertEqual(codigo, 1)
        self.assertNotIn("def", texto)


class Configuracion(unittest.TestCase):
    BASE = {"titulo": "T", "graficos": [{"titulo": "G", "series": [{"id": "a"}]}]}

    def error(self, cambio):
        c = copy.deepcopy(self.BASE)
        cambio(c)
        with self.assertRaises(configuracion.ErrorDeConfiguracion) as e:
            configuracion.validar(c)
        return str(e.exception)

    def test_el_archivo_del_repo_vale_y_no_ofrece_series_del_bcra(self):
        c = configuracion.leer()
        with open("tablero.yml", encoding="utf-8") as f:
            self.assertNotIn("bcra", f.read().lower())
        self.assertTrue(c["filtros"]["periodo"])
        self.assertGreaterEqual(len(c["graficos"]), 2)

    def test_mensajes(self):
        g = lambda c: c["graficos"][0]
        self.assertIn("no conozco el campo «colores»", self.error(lambda c: g(c).update(colores=1)))
        self.assertIn("Las opciones son: linea, barras", self.error(lambda c: g(c).update(tipo="torta")))
        self.assertIn("«desde» va como", self.error(lambda c: g(c).update(desde="01/02/2020")))
        self.assertIn("mismo título", self.error(lambda c: c["graficos"].append(g(c))))
        self.assertIn("generá una clave nueva", self.error(lambda c: c.update(clave="x")))
        self.assertIn("el máximo es 8", self.error(lambda c: g(c).update(series=[{"id": str(i)} for i in range(9)])))
        self.assertIn("al menos una serie", self.error(lambda c: g(c).pop("series")))

    def test_yaml_roto(self):
        for texto, esperado in (("titulo: a: b\n", "renglón 1"), ("titulo: a\ntitulo: b\n", "«titulo» está repetido"), ("", "esperaba campos")):
            with self.subTest(texto), tempfile.NamedTemporaryFile("w", suffix=".yml", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                with self.assertRaises(configuracion.ErrorDeConfiguracion) as e:
                    configuracion.leer(f.name)
                self.assertIn(esperado, str(e.exception))


class Pagina(unittest.TestCase):
    def test_grafico_sin_datos_y_titulo_con_html(self):
        c = config(("Uno", ["a"]))
        c["titulo"] = "<script>x</script>"
        with tempfile.TemporaryDirectory() as vacia, tempfile.TemporaryDirectory() as sitio:
            armar_pagina.armar(c, vacia, sitio)
            with open(os.path.join(sitio, "index.html"), encoding="utf-8") as f:
                self.assertNotIn("<script>x", f.read())
            with open(os.path.join(sitio, "tablero.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["graficos"][0]["series"], [])


if __name__ == "__main__":
    unittest.main()
