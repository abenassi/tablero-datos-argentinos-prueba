"""Baja las series de tablero.yml a datos/*.csv (una consulta por gráfico).

Nada se pisa hasta tener la respuesta completa y revisada: si algo falla, quedan los datos anteriores.
La clave se lee del entorno (ARGENTINA_DATA_API_KEY) y nunca se escribe ni se muestra.
"""
import csv
import datetime
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import configuracion

URL = os.environ.get("ARGENTINA_DATA_URL", "https://argentinadata.mymcps.dev/api/v1/series")
PLANTILLA = "abenassi/tablero-datos-argentinos"
CARPETA = "datos"
INDICE = "series.json"
ESPERAS = (3, 10)  # segundos antes de cada reintento
DONDE_SECRETO = "Settings > Secrets and variables > Actions, con el nombre ARGENTINA_DATA_API_KEY"


class CorteTotal(Exception):
    """Falla que afecta a todos los gráficos: no tiene sentido seguir consultando."""


class FallaDeGrafico(Exception):
    pass


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    """urllib reenvía la clave al destino de una redirección: mejor no seguir ninguna."""

    def redirect_request(self, *_args, **_kw):
        return None


_abrir = urllib.request.build_opener(_SinRedireccion).open


def _escapar(texto):
    return texto.replace("%", "%25").replace("\r", "").replace("\n", " ")


def avisar(nivel, texto):
    """Mensaje visible en la corrida de GitHub (y en su resumen), o en la terminal."""
    print(f"::{nivel}::{_escapar(texto)}" if os.environ.get("GITHUB_ACTIONS") else f"{nivel}: {texto}")
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as f:
            f.write(f"- {'❌' if nivel == 'error' else '⚠️' if nivel == 'warning' else 'ℹ️'} {texto}\n")


def _cuerpo(respuesta):
    try:
        datos = json.loads(respuesta.read().decode("utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (ValueError, OSError):
        return {}


def consultar(grafico, clave, esperar=time.sleep):
    parametros = {
        "ids": ",".join(s["id"] for s in grafico["series"]),
        "fecha_desde": grafico["desde"],
        "source": "plantilla-tablero",
    }
    if grafico["calculo"] != "valor":
        parametros["representation_mode"] = configuracion.CALCULOS[grafico["calculo"]]
    if grafico["frecuencia"]:
        parametros["frecuencia"] = grafico["frecuencia"]
    pedido = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(parametros)}", headers={
        "Authorization": f"Bearer {clave}",
        "Accept": "application/json",
        "User-Agent": "tablero-datos-argentinos/1.0",
    })
    for intento in range(len(ESPERAS) + 1):
        try:
            with _abrir(pedido, timeout=60) as respuesta:
                return _cuerpo(respuesta)
        except urllib.error.HTTPError as e:
            datos = _cuerpo(e)
            e.close()
            if e.code == 401:
                raise CorteTotal(
                    "Argentina Data no reconoce tu clave: puede estar vencida, revocada o mal copiada. Copiala de nuevo "
                    f"de tu panel (https://argentinadata.mymcps.dev/dashboard) y actualizá el secreto en {DONDE_SECRETO}.") from None
            if e.code == 402:
                cuando = str(datos.get("reset_at") or "")[:10]
                raise CorteTotal(
                    "Se agotó el cupo de consultas de tu clave" + (f"; se renueva el {cuando}" if cuando else "") +
                    ". Este tablero usa una consulta por gráfico en cada actualización.") from None
            if e.code != 429 and e.code < 500:
                detalle = str(datos.get("error") or datos.get("message") or "")
                if detalle.startswith("No se encontró ninguna"):
                    return {"no_encontradas": [s["id"] for s in grafico["series"]]}
                raise FallaDeGrafico(detalle or f"la consulta fue rechazada (código {e.code}).") from None
            motivo = f"el servicio respondió con el código {e.code}"
        except (urllib.error.URLError, OSError):
            motivo = "no hubo conexión"
        if intento < len(ESPERAS):
            esperar(ESPERAS[intento])
    raise CorteTotal(f"No se pudo consultar Argentina Data: {motivo}, en {len(ESPERAS) + 1} intentos. "
                     "Suele arreglarse solo en la próxima actualización.")


def bloques_en_orden(grafico, respuesta):
    """Un bloque de la respuesta por cada serie pedida, en el orden de tablero.yml."""
    faltan = respuesta.get("no_encontradas") or []
    if faltan:
        raise FallaDeGrafico(f"no existe la serie {', '.join(f'«{x}»' for x in faltan)}. Revisá el «id» en tablero.yml.")
    for a in respuesta.get("ambiguas") or []:
        opciones = "; ".join(f"{c.get('serie_id')} ({c.get('descripcion') or 'sin descripción'})" for c in a.get("candidatas") or [])
        raise FallaDeGrafico(f"«{a.get('texto')}» puede ser más de una serie. Elegí un id: {opciones}.")
    por_texto = {}
    for b in respuesta.get("series") or []:
        por_texto[str((b.get("resuelto_desde") or {}).get("texto", "")).strip().lower()] = b
        por_texto.setdefault(str(b.get("serie_id", "")).lower(), b)
    bloques = []
    for s in grafico["series"]:
        b = por_texto.get(s["id"].lower())
        if not b or not puntos(b):
            raise FallaDeGrafico(f"la serie «{s['id']}» no trae datos desde {grafico['desde']}.")
        bloques.append(b)
    return bloques


def numero(v):
    """El valor sin ruido de decimales: el mismo dato da siempre el mismo texto."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FallaDeGrafico("la respuesta trae un valor que no es un número.")
    texto = f"{v:.{6 if abs(v) >= 0.001 or v == 0 else 12}f}"
    texto = texto.rstrip("0").rstrip(".")
    return "0" if texto == "-0" else texto


def valor(punto):
    """En la inflación, el INDEC publica la variación con un decimal: ésa es la cifra oficial."""
    publicada = punto.get("variacion_publicada")
    return punto.get("valor") if publicada is None else publicada


def puntos(bloque):
    """Sin los períodos a medio cubrir: el año en curso no se compara con un año entero."""
    return [p for p in bloque.get("datos") or [] if valor(p) is not None and not p.get("periodo_incompleto")]


def armar(grafico, bloques):
    """(texto del CSV, ficha del gráfico)."""
    nombres = [s["nombre"] for s in grafico["series"]]
    filas = {}
    for i, b in enumerate(bloques):
        for punto in puntos(b):
            filas.setdefault(str(punto["fecha"])[:10], [""] * len(bloques))[i] = numero(valor(punto))
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\n")
    escritor.writerow(["fecha", *nombres])
    for fecha in sorted(filas):
        escritor.writerow([fecha, *filas[fecha]])
    ficha = {
        "frecuencia": grafico["frecuencia"] or str(bloques[0].get("frecuencia_original") or ""),
        "series": [{
            "id": s["id"],
            "nombre": s["nombre"],
            "serie_id": b.get("serie_id"),
            "descripcion": b.get("descripcion") or b.get("nombre"),
            "fuente": b.get("fuente"),
            "unidad": b.get("unidad"),
            "ultimo_dato": str(puntos(b)[-1]["fecha"])[:10],
        } for s, b in zip(grafico["series"], bloques)],
    }
    return salida.getvalue(), ficha


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _escribir(ruta, texto):
    with open(ruta + ".nuevo", "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    os.replace(ruta + ".nuevo", ruta)


def actualizar(config, clave, carpeta=CARPETA, hoy=None, esperar=time.sleep):
    """Devuelve la lista de errores. Un gráfico que falla conserva sus datos; los demás se actualizan."""
    os.makedirs(carpeta, exist_ok=True)
    hoy = hoy or datetime.date.today().isoformat()
    ruta_indice = os.path.join(carpeta, INDICE)
    indice = json.loads(_leer(ruta_indice) or "{}")
    nuevo, errores, corte = {}, [], False
    for g in config["graficos"]:
        anterior = indice.get(g["archivo"])
        if anterior:
            nuevo[g["archivo"]] = anterior
        if corte:
            continue
        try:
            bloques = bloques_en_orden(g, consultar(g, clave, esperar))
            texto, ficha = armar(g, bloques)
        except CorteTotal as e:
            errores.append(str(e))
            corte = True
            continue
        except FallaDeGrafico as e:
            errores.append(f"Gráfico «{g['titulo']}»: {e}")
            continue
        for s, b in zip(g["series"], bloques):
            if (b.get("resuelto_desde") or {}).get("confianza") == "media":
                avisar("warning", f"Gráfico «{g['titulo']}»: «{s['id']}» se interpretó como «{b.get('descripcion') or b.get('nombre')}». "
                                  f"Si es la que querés, poné su id exacto: {b.get('serie_id')}.")
            if b.get("recorte"):
                avisar("warning", f"Gráfico «{g['titulo']}»: «{s['nombre']}» tiene demasiados datos y llegó resumida. "
                                  "Elegí un «desde» más reciente o una «frecuencia» más larga.")
        if len({str(b.get("unidad")) for b in bloques}) > 1:
            avisar("warning", f"Gráfico «{g['titulo']}»: las series están en unidades distintas y comparten un solo eje. "
                              "Conviene separarlas en dos gráficos o usar «calculo: variacion_anual».")
        ruta = os.path.join(carpeta, g["archivo"] + ".csv")
        sin_fecha = {k: v for k, v in (anterior or {}).items() if k != "actualizado"}
        igual = _leer(ruta) == texto and sin_fecha == ficha
        ficha["actualizado"] = anterior["actualizado"] if igual else hoy
        _escribir(ruta, texto)
        nuevo[g["archivo"]] = ficha
        print(f"{g['titulo']}: {'sin cambios' if igual else 'actualizado'}")
    # Lo que ya no está en tablero.yml se borra recién cuando todo lo demás salió bien.
    if errores:
        nuevo = {**indice, **nuevo}
    else:
        for nombre in os.listdir(carpeta):
            if nombre.endswith(".csv") and nombre[:-4] not in nuevo:
                os.remove(os.path.join(carpeta, nombre))
    _escribir(ruta_indice, json.dumps(nuevo, ensure_ascii=False, indent=2) + "\n")
    return errores


def main():
    try:
        config = configuracion.leer()
    except configuracion.ErrorDeConfiguracion as e:
        avisar("error", str(e))
        return 1
    clave = os.environ.get("ARGENTINA_DATA_API_KEY", "").strip()
    if not clave:
        if os.environ.get("GITHUB_EVENT_NAME") == "push" or os.environ.get("GITHUB_REPOSITORY") == PLANTILLA:
            avisar("notice", f"Todavía no hay clave: el tablero se publica con los datos guardados. Para actualizarlos, guardá tu clave en {DONDE_SECRETO}.")
            return 0
        avisar("error", f"Falta tu clave de Argentina Data. Guardala en {DONDE_SECRETO}, y volvé a correr la actualización.")
        return 1
    try:
        clave.encode("ascii")
        if any(c.isspace() for c in clave):
            raise ValueError
    except ValueError:
        avisar("error", f"La clave guardada tiene espacios o letras que no van. Copiala de nuevo de tu panel y actualizá el secreto en {DONDE_SECRETO}.")
        return 1
    errores = actualizar(config, clave)
    for e in errores:
        avisar("error", e)
    if errores:
        avisar("notice", "Los gráficos con error conservan los datos anteriores.")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
