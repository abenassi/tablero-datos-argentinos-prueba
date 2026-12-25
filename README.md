# Tablero de datos argentinos

Una plantilla para tener tu propio tablero, publicado en internet y que se actualiza solo todos los
días, sin instalar nada ni escribir código. Elegís las series en un archivo de texto; el resto lo hace GitHub, gratis.

**Mirá el ejemplo:** https://abenassi.github.io/tablero-datos-argentinos/

![Tablero de ejemplo con inflación, comercio exterior y desempleo](docs/tablero.png)

Los datos salen de [Argentina Data](https://argentinadata.mymcps.dev), que junta series del INDEC, ministerios y otros organismos.

## Armá el tuyo en cinco pasos

Necesitás una cuenta de [GitHub](https://github.com/signup) y una de
[Argentina Data](https://argentinadata.mymcps.dev) (las dos tienen plan gratis). Lleva unos diez minutos.

### 1. Copiá la plantilla

Con tu sesión de GitHub iniciada, abrí
**[Crear mi tablero desde esta plantilla](https://github.com/new?template_name=tablero-datos-argentinos&template_owner=abenassi)**.
(Es lo mismo que el botón verde **Use this template** → **Create a new repository** de arriba, que solo aparece con la sesión iniciada.)

- **Repository name:** el nombre que quieras, por ejemplo `mi-tablero`. Va a ser parte de la dirección.
- **Public:** dejalo público. La página gratis de GitHub solo funciona en repos públicos.

Tocá **Create repository**. Lo que sigue se hace en tu copia, no en esta página.

### 2. Guardá tu clave

1. En [tu panel de Argentina Data](https://argentinadata.mymcps.dev/dashboard), copiá tu clave («API key»).
2. En tu repo, entrá a **Settings** (arriba) → **Secrets and variables** (a la izquierda) → **Actions** →
   **New repository secret**.
3. En **Name** escribí `ARGENTINA_DATA_API_KEY`. En **Secret**, pegá la clave. Tocá **Add secret**.

GitHub la guarda cifrada: no se puede volver a leer, no aparece en la página y no se copia si alguien usa
tu repo de plantilla. **No la pegues en ningún archivo:** todo lo demás del repo es público.

### 3. Prendé la página

En **Settings** → **Pages** (a la izquierda), donde dice **Source**, elegí **GitHub Actions**. No hay que guardar nada más.

### 4. Elegí tus datos

1. En la pestaña **Code**, abrí el archivo `tablero.yml` y tocá el lápiz.
2. Cambiá el título y los gráficos (abajo está [qué podés poner](#qué-podés-poner-en-tableroyml)).
3. Tocá **Commit changes…** y otra vez **Commit changes**.

Con eso arranca la primera actualización. Si querés empezar con los gráficos de ejemplo, entrá a **Actions** →
**Actualizar el tablero** → **Run workflow** → **Run workflow**.

### 5. Abrí tu tablero

En la pestaña **Actions** vas a ver la corrida. Cuando queda con el tilde verde (uno o dos minutos), tu tablero está en:

`https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/`

Desde ahí se actualiza solo todos los días a las 19:37 de Argentina.

![Una corrida terminada, en la pestaña Actions](docs/paso-5.png)

## Qué podés poner en `tablero.yml`

Un gráfico es un bloque como este. Para sumar uno, copiá un bloque entero; para sacarlo, borralo. Respetá los
espacios del principio de cada renglón.

```yaml
  - titulo: Salarios y precios
    tipo: linea
    desde: 2020-01-01
    calculo: variacion_anual
    nota: Cuánto subió cada uno contra el mismo mes del año anterior.
    series:
      - id: salarios
        nombre: Índice de salarios
      - id: ipc
        nombre: Precios al consumidor
```

| Campo | Qué es | Si no lo ponés |
|---|---|---|
| `titulo` | El título del gráfico. También le da el nombre al CSV | Es obligatorio |
| `tipo` | `linea` o `barras` | `linea` |
| `desde` | La primera fecha: `2020-01-01` | `2016-01-01` |
| `calculo` | `valor` (como se publica), `variacion` (% contra el período anterior) o `variacion_anual` (% contra un año antes) | `valor` |
| `frecuencia` | Junta los datos en períodos más largos: `mensual`, `trimestral`, `semestral` o `anual` (promedio; en las variaciones, la acumulada). El período en curso no se muestra hasta que termina | La de la fuente |
| `nota` | Una aclaración debajo del título | Nada |
| `series` | De una a ocho, cada una con su `id` y el `nombre` que querés mostrar | Es obligatorio |

En `filtros`, `periodo` y `series` prenden o apagan los botones del tablero (`sí` o `no`).

### Algunas series para empezar

| `id` | Qué es | Fuente |
|---|---|---|
| `inflacion_mensual` | Inflación de cada mes | INDEC |
| `inflacion_interanual` | Inflación de los últimos doce meses | INDEC |
| `inflacion_nucleo` | Inflación núcleo de cada mes | INDEC |
| `ipc` | Índice de precios al consumidor | INDEC |
| `emae` | Actividad económica | INDEC |
| `ipi` | Producción industrial | INDEC |
| `isac` | Construcción | INDEC |
| `ventas_supermercados` | Ventas de supermercados, a precios constantes | INDEC |
| `exportaciones`, `importaciones`, `saldo_comercial` | Comercio exterior, en millones de dólares | INDEC |
| `desempleo`, `empleo` | Tasas de desempleo y de empleo, por trimestre | INDEC |
| `salarios` | Índice de salarios | INDEC |
| `ripte` | Sueldo promedio de los trabajadores registrados estables | Seguridad Social |
| `salario_minimo` | Salario mínimo, vital y móvil | ANSES |
| `canasta_total_caba` | Canasta total de un hogar tipo en la Ciudad de Buenos Aires | IDECBA |

Hay miles más. Para encontrar el `id` de otra, preguntale a tu asistente con
[Argentina Data conectado](https://argentinadata.mymcps.dev/conectar/): «¿Cuál es el id de la serie de patentamientos?».
Antes de publicar una serie, fijate en las condiciones de uso de su fuente: tu tablero es público.

### Cuántas consultas gasta

Una por gráfico en cada actualización: la diaria y cada vez que cambiás el repo. El plan gratis tiene 20 por día,
100 por semana y 300 por mes, así que con tres gráficos usás unas 90 por mes. Hasta ocho gráficos entran cómodos.

## Usar los datos en otro lado

Cada gráfico deja un CSV en la carpeta `datos`, y también en la página. Son públicos, y la dirección no cambia
mientras no cambies el título del gráfico:

`https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/datos/inflacion-mensual.csv`

- **Datawrapper:** al crear el gráfico, en el paso de los datos elegí el enlace externo y pegá esa dirección.
- **Power BI:** Obtener datos → Web, y pegá esa dirección.

La primera columna es la fecha (`2026-11-01` es noviembre de 2026) y los decimales van con punto.

## Si algo no anda

Entrá a **Actions** y abrí la última corrida: el motivo está escrito en castellano. Cuando una actualización falla,
**el tablero sigue publicado con los últimos datos buenos**, y GitHub te avisa por mail.

| Qué dice | Qué hacer |
|---|---|
| Falta tu clave | Repetí el [paso 2](#2-guardá-tu-clave). El nombre tiene que ser exactamente `ARGENTINA_DATA_API_KEY` |
| No reconoce tu clave | Copiala de nuevo de tu panel. En **Settings** → **Secrets and variables** → **Actions**, tocá el lápiz al lado del secreto y pegala |
| Se agotó el cupo | Esperá a la fecha que dice, sacá algún gráfico o pasate a un plan con más consultas |
| No existe la serie | Revisá el `id` en `tablero.yml` |
| No pude leer `tablero.yml` | Mirá el renglón que indica: suele ser un espacio de más o de menos |
| Falta prender la página | Hacé el [paso 3](#3-prendé-la-página) y volvé a correr la actualización |

### El tablero dejó de actualizarse sin ningún error

GitHub apaga las tareas programadas de un repo público cuando pasan **60 días sin actividad**. Para prenderla de nuevo:
**Actions** → **Actualizar el tablero** → **Enable workflow**, y después **Run workflow**. Tu página y tus datos
no se pierden.

### Pegué la clave en un archivo

Borrarla no alcanza, porque queda en el historial. En [tu panel](https://argentinadata.mymcps.dev/dashboard) tocá
**Regenerar key**: la anterior deja de funcionar. Guardá la nueva como en el paso 2.

## Para quien quiera tocar el código

`scripts/actualizar_datos.py` baja las series a `datos/`, `scripts/armar_pagina.py` arma la página con lo que hay en
`pagina/`, y `.github/workflows/actualizar.yml` corre las dos cosas. Es Python y JavaScript sin dependencias, salvo PyYAML.
Para probarlo: `python -m unittest discover pruebas`.

La información es orientativa y no constituye asesoramiento. Licencia MIT.
