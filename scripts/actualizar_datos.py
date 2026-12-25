"""Baja las series de tablero.yml a datos/*.csv (una consulta por gráfico).

Nada se pisa hasta tener la respuesta completa y revisada: si algo falla, quedan los datos anteriores.
La clave se lee del entorno (ARGENTINA_DATA_API_KEY) y nunca se escribe ni se muestra.
"""
import csv
import http.client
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
CARPETA = "datos"
INDICE = "series.json"
ESPERAS = (3, 10)  # segundos antes de cada reintento
FRECUENCIAS = ("diaria", "semanal", "quincenal", "mensual", "bimestral", "trimestral", "cuatrimestral", "semestral", "anual")  # de más a menos seguido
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


class RespuestaIlegible(Exception):
    pass


def _cuerpo(respuesta):
    try:
        datos = json.loads(respuesta.read().decode("utf-8"))
    except (ValueError, OSError, http.client.HTTPException):
        raise RespuestaIlegible from None
    if not isinstance(datos, dict):
        raise RespuestaIlegible
    return datos


def _cuerpo_del_error(e):
    try:
        return _cuerpo(e)
    except RespuestaIlegible:
        return {}
    finally:
        e.close()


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
                datos = _cuerpo(respuesta)
            if isinstance(datos.get("series"), list):
                return datos
            raise RespuestaIlegible
        except urllib.error.HTTPError as e:
            datos = _cuerpo_del_error(e)
            codigo = e.code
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
                    return {"no_encontradas": [s["id"] for s in grafico["series"]], "warnings": [detalle]}
                raise FallaDeGrafico(detalle or f"la consulta fue rechazada (código {e.code}).") from None
            motivo = f"el servicio respondió con el código {e.code}"
        except RespuestaIlegible:
            codigo, motivo = None, "la respuesta llegó incompleta"
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            codigo, motivo = None, "no hubo conexión"
        if intento < len(ESPERAS):
            esperar(ESPERAS[intento])
    if codigo in (500, 504):  # falló esta consulta; las de los otros gráficos pueden andar
        raise FallaDeGrafico(f"el servicio no pudo responder esta consulta (código {codigo}), en {len(ESPERAS) + 1} intentos. "
                             "Si se repite, probá con menos series o un «desde» más reciente.")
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


def frecuencia_de(grafico, bloque):
    """Cada cuánto trae datos el bloque. Pedir una frecuencia más corta que la de la fuente no agrega datos."""
    opciones = [f for f in (grafico["frecuencia"], str(bloque.get("frecuencia_original") or "").lower()) if f in FRECUENCIAS]
    return max(opciones, key=FRECUENCIAS.index, default="diaria")


def estado_de(bloque):
    if bloque.get("activa") is False:
        return "discontinuada"
    return "atrasada" if bloque.get("dato_atrasado") is True else None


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
        "pedido": pedido_de(grafico),
        "frecuencia": min((frecuencia_de(grafico, b) for b in bloques), key=FRECUENCIAS.index),
        "series": [{
            "id": s["id"],
            "nombre": s["nombre"],
            "serie_id": b.get("serie_id"),
            "descripcion": b.get("descripcion") or b.get("nombre"),
            "fuente": b.get("fuente"),
            "unidad": b.get("unidad"),
            "frecuencia": frecuencia_de(grafico, b),
            "ultimo_dato": str(puntos(b)[-1]["fecha"])[:10],
            "estado": estado_de(b),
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


def pedido_de(grafico):
    return {c: grafico[c] for c in ("desde", "calculo", "frecuencia")}


def datos_por_serie(texto):
    """Cuántos datos trae cada columna de un CSV."""
    filas = list(csv.reader(io.StringIO(texto)))[1:]
    return [sum(1 for celda in columna if celda) for columna in list(zip(*filas))[1:]]


def controlar_retroceso(grafico, anterior, texto_anterior, texto, ficha):
    """Una respuesta con menos datos que la guardada, para el mismo pedido, no la pisa."""
    if not anterior or not texto_anterior or anterior.get("pedido") != ficha["pedido"]:
        return
    antes, ahora = anterior["series"], ficha["series"]
    if [s["id"] for s in antes] != [s["id"] for s in ahora]:
        return
    for a, b in zip(antes, ahora):
        if a["serie_id"] != b["serie_id"]:
            avisar("warning", f"Gráfico «{grafico['titulo']}»: «{b['id']}» ahora trae otra serie: «{b['descripcion']}» ({b['serie_id']}). "
                              f"Antes era «{a['descripcion']}» ({a['serie_id']}).")
            return
    menos = any(n < 0.9 * a for a, n in zip(datos_por_serie(texto_anterior), datos_por_serie(texto)))
    if menos or any(b["ultimo_dato"] < a["ultimo_dato"] for a, b in zip(antes, ahora)):
        raise FallaDeGrafico("llegaron menos datos que los que ya estaban guardados, así que se conservan los anteriores. "
                             f"Si el cambio es correcto, borrá {CARPETA}/{grafico['archivo']}.csv y volvé a correr la actualización.")


def advertir(grafico, bloques, ficha):
    donde = f"Gráfico «{grafico['titulo']}»"
    for s, b in zip(ficha["series"], bloques):
        if (b.get("resuelto_desde") or {}).get("confianza") == "media":
            avisar("warning", f"{donde}: «{s['id']}» se interpretó como «{s['descripcion']}». Si es la que querés, poné su id exacto: {s['serie_id']}.")
        if s["estado"] == "discontinuada":
            avisar("warning", f"{donde}: la fuente dejó de publicar «{s['nombre']}»; su último dato es del {s['ultimo_dato']}.")
        elif s["estado"] == "atrasada":
            avisar("warning", f"{donde}: «{s['nombre']}» está atrasada; su último dato es del {s['ultimo_dato']}.")
    if len({s["unidad"] for s in ficha["series"]}) > 1:
        avisar("warning", f"{donde}: las series están en unidades distintas y comparten un solo eje. "
                          "Conviene separarlas en dos gráficos o usar «calculo: variacion_anual».")
    if len({s["frecuencia"] for s in ficha["series"]}) > 1:
        avisar("warning", f"{donde}: las series se publican con frecuencias distintas. Con «frecuencia: trimestral» (o la más larga) quedan parejas.")


def actualizar(config, clave, carpeta=CARPETA, esperar=time.sleep):
    """Devuelve la lista de errores. Un gráfico que falla conserva sus datos; los demás se actualizan."""
    os.makedirs(carpeta, exist_ok=True)
    ruta_indice = os.path.join(carpeta, INDICE)
    indice = json.loads(_leer(ruta_indice) or "{}")
    nuevo, errores, corte = {}, [], False
    for g in config["graficos"]:
        anterior = indice.get(g["archivo"])
        if anterior:
            nuevo[g["archivo"]] = anterior
        if corte:
            continue
        ruta = os.path.join(carpeta, g["archivo"] + ".csv")
        guardado = _leer(ruta)
        try:
            respuesta = consultar(g, clave, esperar)
            for nota in respuesta.get("warnings") or []:
                print(f"  Nota de Argentina Data: {_escapar(str(nota))}")
            bloques = bloques_en_orden(g, respuesta)
            texto, ficha = armar(g, bloques)
            controlar_retroceso(g, anterior, guardado, texto, ficha)
        except CorteTotal as e:
            errores.append(str(e))
            corte = True
            continue
        except FallaDeGrafico as e:
            errores.append(f"Gráfico «{g['titulo']}»: {e}")
            continue
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            errores.append(f"Gráfico «{g['titulo']}»: la respuesta no tiene la forma esperada ({type(e).__name__}).")
            continue
        advertir(g, bloques, ficha)
        _escribir(ruta, texto)
        nuevo[g["archivo"]] = ficha
        print(f"{g['titulo']}: {'sin cambios' if guardado == texto and anterior == ficha else 'actualizado'}")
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
        # Un repo recién copiado trae los datos de ejemplo: ahí no hay nada que corregir todavía.
        indice = json.loads(_leer(os.path.join(CARPETA, INDICE)) or "{}")
        completo = all(
            g["archivo"] in indice and indice[g["archivo"]].get("pedido") == pedido_de(g)
            and [s["id"] for s in indice[g["archivo"]]["series"]] == [s["id"] for s in g["series"]]
            for g in config["graficos"])
        if os.environ.get("GITHUB_EVENT_NAME") == "push" and completo:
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
