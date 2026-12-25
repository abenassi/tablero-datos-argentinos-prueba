"""Lee tablero.yml y explica en castellano qué hay que corregir."""
import datetime
import re
import unicodedata

import yaml

ARCHIVO = "tablero.yml"
MAX_SERIES = 8  # la paleta tiene ocho colores que se distinguen entre sí
CALCULOS = {"valor": "value", "variacion": "pct_change", "variacion_anual": "pct_change_year"}
FRECUENCIAS = ("mensual", "trimestral", "semestral", "anual")
TIPOS = ("linea", "barras")
PARECEN_CLAVE = ("clave", "key", "token", "secret")


class ErrorDeConfiguracion(Exception):
    pass


class _Lector(yaml.SafeLoader):
    """Como SafeLoader, pero un campo repetido es un error (YAML se queda con el último, sin avisar)."""


def _mapa(lector, nodo):
    vistos = set()
    for clave, _ in nodo.value:
        nombre = str(clave.value)
        if nombre in vistos:
            raise ErrorDeConfiguracion(
                f"{ARCHIVO}, renglón {clave.start_mark.line + 1}: «{nombre}» está repetido. "
                "Si es otro gráfico u otra serie, le falta el guion («- ») adelante.")
        vistos.add(nombre)
    return yaml.SafeLoader.construct_mapping(lector, nodo, deep=True)


_Lector.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapa)
# Las fechas se leen como texto: con una que no existe (2020-02-30), YAML corta con un error en inglés.
_Lector.add_constructor("tag:yaml.org,2002:timestamp", yaml.SafeLoader.construct_yaml_str)


def slug(texto):
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plano).strip("-")[:60].strip("-")


def _campos(datos, permitidos, donde):
    if not isinstance(datos, dict):
        raise ErrorDeConfiguracion(f"{donde}: esperaba campos del tipo «nombre: valor». Revisá los espacios y los guiones.")
    for campo in datos:
        if any(p in str(campo).lower() for p in PARECEN_CLAVE):
            raise ErrorDeConfiguracion(
                f"{donde}: la clave no va en {ARCHIVO}, que es público. Borrala, generá una clave nueva en tu panel "
                "de Argentina Data (la que pegaste ya se vio) y guardá la nueva en Settings > Secrets and variables > Actions.")
        if campo not in permitidos:
            raise ErrorDeConfiguracion(f"{donde}: no conozco el campo «{campo}». Los que valen son: {', '.join(permitidos)}.")


def _texto(datos, campo, donde, obligatorio=True):
    valor = datos.get(campo)
    if valor is None or str(valor).strip() == "":
        if obligatorio:
            raise ErrorDeConfiguracion(f"{donde}: falta «{campo}».")
        return ""
    if isinstance(valor, (dict, list)):
        raise ErrorDeConfiguracion(f"{donde}: «{campo}» tiene que ser un texto. Si lleva dos puntos, ponelo entre comillas.")
    return str(valor).strip()


def _si_no(datos, campo, donde):
    valor = datos.get(campo, True)
    if isinstance(valor, bool):
        return valor
    plano = slug(str(valor))
    if plano in ("si", "no"):
        return plano == "si"
    raise ErrorDeConfiguracion(f"{donde}: «{campo}» va con sí o no.")


def _fecha(valor, donde):
    texto = str(valor).strip()
    completa = texto + {4: "-01-01", 7: "-01"}.get(len(texto), "")
    try:
        return datetime.datetime.strptime(completa, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ErrorDeConfiguracion(f"{donde}: «desde: {texto}» no es una fecha válida. Va como 2020-01-31: año, mes y día.") from None


def _opcion(datos, campo, opciones, defecto, donde):
    valor = datos.get(campo)
    if valor is None:
        return defecto
    plano = slug(str(valor)).replace("-", "_")
    if plano not in opciones:
        raise ErrorDeConfiguracion(f"{donde}: «{campo}: {valor}» no vale. Las opciones son: {', '.join(opciones)}.")
    return plano


def validar(crudo):
    _campos(crudo, ("titulo", "descripcion", "filtros", "graficos"), ARCHIVO)
    filtros = crudo.get("filtros") or {}
    _campos(filtros, ("periodo", "series"), f"{ARCHIVO}, filtros")
    graficos = crudo.get("graficos")
    if not isinstance(graficos, list) or not graficos:
        raise ErrorDeConfiguracion(f"{ARCHIVO}: hace falta al menos un gráfico en «graficos».")

    salida, archivos = [], set()
    for numero, g in enumerate(graficos, 1):
        donde = f"{ARCHIVO}, gráfico {numero}"
        _campos(g, ("titulo", "tipo", "desde", "calculo", "frecuencia", "nota", "series"), donde)
        titulo = _texto(g, "titulo", donde)
        donde += f" («{titulo}»)"
        archivo = slug(titulo)
        if not archivo:
            raise ErrorDeConfiguracion(f"{donde}: el título necesita alguna letra o número.")
        if archivo in archivos:
            raise ErrorDeConfiguracion(f"{donde}: hay otro gráfico con el mismo título. Cambiá uno de los dos.")
        archivos.add(archivo)

        series = g.get("series")
        if not isinstance(series, list) or not series:
            raise ErrorDeConfiguracion(f"{donde}: hace falta al menos una serie en «series», cada una con «- id:».")
        if len(series) > MAX_SERIES:
            raise ErrorDeConfiguracion(f"{donde}: tiene {len(series)} series y el máximo es {MAX_SERIES}. Repartilas en dos gráficos.")
        lista = []
        for s in series:
            _campos(s, ("id", "nombre"), f"{donde}, series")
            ident = _texto(s, "id", f"{donde}, series")
            if "," in ident:
                raise ErrorDeConfiguracion(f"{donde}: cada serie va en su propio «- id:», sin comas.")
            lista.append({"id": ident, "nombre": _texto(s, "nombre", donde, obligatorio=False) or ident})
        for campo in ("id", "nombre"):
            valores = [s[campo].lower() for s in lista]
            if len(set(valores)) != len(valores):
                raise ErrorDeConfiguracion(f"{donde}: hay dos series con el mismo {campo}.")
        if any(s["nombre"].lower() == "fecha" for s in lista):
            raise ErrorDeConfiguracion(f"{donde}: una serie no puede llamarse «fecha».")

        salida.append({
            "archivo": archivo,
            "titulo": titulo,
            "nota": _texto(g, "nota", donde, obligatorio=False),
            "tipo": _opcion(g, "tipo", TIPOS, "linea", donde),
            "desde": _fecha(g.get("desde") or "2016-01-01", donde),
            "calculo": _opcion(g, "calculo", tuple(CALCULOS), "valor", donde),
            "frecuencia": _opcion(g, "frecuencia", FRECUENCIAS, None, donde),
            "series": lista,
        })
    return {
        "titulo": _texto(crudo, "titulo", ARCHIVO),
        "descripcion": _texto(crudo, "descripcion", ARCHIVO, obligatorio=False),
        "filtros": {c: _si_no(filtros, c, f"{ARCHIVO}, filtros") for c in ("periodo", "series")},
        "graficos": salida,
    }


def leer(ruta=ARCHIVO):
    try:
        with open(ruta, encoding="utf-8-sig") as f:
            crudo = yaml.load(f, Loader=_Lector)
    except yaml.YAMLError as e:
        marca = getattr(e, "problem_mark", None)
        renglon = f" cerca del renglón {marca.line + 1}" if marca else ""
        raise ErrorDeConfiguracion(
            f"No pude leer {ARCHIVO}: hay un error{renglon}. Suele ser un espacio de más o de menos al principio, "
            "una tabulación, o un texto con dos puntos sin comillas.") from None
    return validar(crudo)
