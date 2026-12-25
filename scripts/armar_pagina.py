"""Junta tablero.yml y datos/ en _sitio/, la página que publica GitHub Pages. No usa la clave."""
import csv
import html
import json
import os
import shutil
import sys

import configuracion
from actualizar_datos import CARPETA, INDICE, avisar

SITIO = "_sitio"


def leer_csv(ruta):
    with open(ruta, encoding="utf-8", newline="") as f:
        encabezado, *filas = list(csv.reader(f))
    return {
        "fechas": [f[0] for f in filas],
        "valores": [[float(f[i]) if f[i] else None for f in filas] for i in range(1, len(encabezado))],
    }


def contenido(config, carpeta=CARPETA, repo=None):
    try:
        with open(os.path.join(carpeta, INDICE), encoding="utf-8") as f:
            indice = json.load(f)
    except FileNotFoundError:
        indice = {}
    graficos = []
    for g in config["graficos"]:
        ficha = indice.get(g["archivo"])
        ruta = os.path.join(carpeta, g["archivo"] + ".csv")
        datos = {"series": []}
        if ficha and os.path.exists(ruta):
            try:
                datos = {**ficha, **leer_csv(ruta)}
            except (ValueError, IndexError):
                avisar("warning", f"Gráfico «{g['titulo']}»: no pude leer {ruta}. Borralo y volvé a correr la actualización.")
        # Los nombres y las fuentes salen de la ficha guardada con los datos, no de tablero.yml: si la
        # última actualización falló, el gráfico dice qué serie está mostrando de verdad.
        graficos.append({
            "titulo": g["titulo"], "nota": g["nota"], "tipo": g["tipo"], "archivo": g["archivo"],
            **datos,
        })
    return {"filtros": config["filtros"], "repo": repo, "graficos": graficos}


def armar(config, carpeta=CARPETA, sitio=SITIO, repo=None):
    shutil.rmtree(sitio, ignore_errors=True)
    shutil.copytree("pagina", sitio)
    datos = contenido(config, carpeta, repo)
    with open(os.path.join(sitio, "tablero.json"), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.makedirs(os.path.join(sitio, "datos"))
    for g in datos["graficos"]:
        if g["series"]:
            shutil.copy(os.path.join(carpeta, g["archivo"] + ".csv"), os.path.join(sitio, "datos"))
    ruta = os.path.join(sitio, "index.html")
    with open(ruta, encoding="utf-8") as f:
        pagina = f.read()
    for marca, valor in (("{{titulo}}", config["titulo"]), ("{{descripcion}}", config["descripcion"])):
        pagina = pagina.replace(marca, html.escape(valor))
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(pagina)


if __name__ == "__main__":
    try:
        armar(configuracion.leer(), repo=os.environ.get("GITHUB_REPOSITORY"))
    except configuracion.ErrorDeConfiguracion as error:
        avisar("error", str(error))
        sys.exit(1)
