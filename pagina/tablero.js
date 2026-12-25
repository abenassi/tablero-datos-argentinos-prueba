"use strict";
/* Dibuja los gráficos con los datos ya bajados (tablero.json). No consulta ningún servicio ni usa claves. */

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const PERIODOS = [["Último año", 1], ["5 años", 5], ["Todo", 0]];
const ALTO = 260;
const MARGEN = { arriba: 12, derecha: 12, abajo: 26 };

const color = (i) => `var(--s${i + 1})`;
const dia = (f) => Date.parse(f + "T00:00:00Z") / 864e5;

function el(nombre, atributos = {}, ...hijos) {
  const e = document.createElement(nombre);
  for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
  e.append(...hijos);
  return e;
}

function svg(nombre, atributos = {}, texto) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", nombre);
  for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function muestra(i) {
  const m = el("i");
  m.style.background = color(i);
  return m;
}

function numero(v) {
  const a = Math.abs(v);
  return v.toLocaleString("es-AR", { maximumFractionDigits: a >= 1000 ? 0 : a >= 1 || a === 0 ? 2 : 4 });
}

function rotulo(fecha, frecuencia) {
  const [a, m, d] = fecha.split("-").map(Number);
  if (/anual/.test(frecuencia) && !/bi|semi/.test(frecuencia)) return String(a);
  if (/semestral/.test(frecuencia)) return `${m <= 6 ? "1.er" : "2.º"} semestre ${a}`;
  if (/trimestral/.test(frecuencia)) return `${["1.er", "2.º", "3.er", "4.º"][Math.floor((m - 1) / 3)]} trimestre ${a}`;
  if (/mensual/.test(frecuencia)) return `${MESES[m - 1]} ${a}`;
  return `${d}/${m}/${a}`;
}

/** Marcas redondas que cubren de min a max. */
function escala(min, max) {
  if (min === max) { min -= Math.abs(min) || 1; max += Math.abs(max) || 1; }
  const bruto = (max - min) / 4;
  const base = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((x) => x * base).find((x) => x >= bruto * 0.999);
  const marcas = [];
  for (let k = Math.floor(min / paso + 1e-9); ; k++) {
    marcas.push(Number((k * paso).toPrecision(12)));
    if (k * paso >= max - paso * 1e-9) return marcas;
  }
}

/** Índices de las fechas que entran en el período, contado desde el último dato del gráfico. */
function visibles(fechas, anios) {
  if (!anios) return fechas.map((_, i) => i);
  const [a, resto] = [Number(fechas.at(-1).slice(0, 4)), fechas.at(-1).slice(4)];
  const desde = `${a - anios}${resto}`;
  return fechas.flatMap((f, i) => (f > desde ? [i] : []));
}

function dibujar(g, lienzo, estado) {
  lienzo.replaceChildren();
  const series = g.series.map((s, i) => ({ ...s, i, v: g.valores[i] })).filter((s) => !estado.apagadas.has(s.i));
  const idx = visibles(g.fechas, estado.anios);
  const valores = series.flatMap((s) => idx.map((i) => s.v[i])).filter((v) => v !== null);
  if (!valores.length) {
    lienzo.append(el("p", { class: "vacio" }, series.length ? "No hay datos en este período." : "Prendé alguna serie para ver el gráfico."));
    return;
  }

  const barras = g.tipo === "barras";
  let [min, max] = [Math.min(...valores), Math.max(...valores)];
  if (barras) { min = Math.min(min, 0); max = Math.max(max, 0); }
  const marcas = escala(min, max);
  const ancho = Math.max(260, lienzo.clientWidth);
  const izq = 10 + 7 * Math.max(...marcas.map((m) => numero(m).length));
  const util = ancho - izq - MARGEN.derecha;
  const piso = ALTO - MARGEN.abajo;
  const y = (v) => piso - ((v - marcas[0]) / (marcas.at(-1) - marcas[0])) * (piso - MARGEN.arriba);
  const [t0, t1] = [dia(g.fechas[idx[0]]), dia(g.fechas[idx.at(-1)])];
  const banda = util / idx.length;
  const x = barras || t0 === t1
    ? (k) => izq + banda * (k + 0.5)
    : (k) => izq + ((dia(g.fechas[idx[k]]) - t0) / (t1 - t0)) * util;

  const dibujo = svg("svg", { viewBox: `0 0 ${ancho} ${ALTO}`, role: "img", tabindex: "0",
    "aria-label": `${g.titulo}. ${series.map((s) => `${s.nombre}: último dato ${numero(s.v[s.v.findLastIndex((v) => v !== null)])}`).join(". ")}. Los valores están en la tabla.` });

  for (const m of marcas) {
    dibujo.append(svg("line", { x1: izq, x2: ancho - MARGEN.derecha, y1: y(m), y2: y(m), stroke: m === 0 ? "var(--eje)" : "var(--linea)" }));
    dibujo.append(svg("text", { x: izq - 7, y: y(m) + 4, "text-anchor": "end" }, numero(m)));
  }
  const cuantos = Math.min(idx.length, Math.max(2, Math.floor(util / 110)));
  const rotulados = [...new Set(Array.from({ length: cuantos }, (_, n) => (cuantos === 1 ? 0 : Math.round((n * (idx.length - 1)) / (cuantos - 1)))))];
  for (const k of rotulados) {
    const [a, m] = g.fechas[idx[k]].split("-").map(Number);
    const ancla = idx.length === 1 || (barras && banda > 70) ? "middle" : k === 0 ? "start" : k === idx.length - 1 ? "end" : "middle";
    const px = ancla === "start" ? izq : ancla === "end" ? ancho - MARGEN.derecha : x(k);
    dibujo.append(svg("text", { x: px, y: ALTO - 6, "text-anchor": ancla }, /^(anual)$/.test(g.frecuencia) ? a : `${MESES[m - 1]} ${a}`));
  }

  series.forEach((s, n) => {
    if (barras) {
      const grueso = Math.max(1, Math.min(28, (banda - Math.min(2, banda * 0.25)) / series.length - (series.length > 1 ? 1 : 0)));
      idx.forEach((i, k) => {
        const v = s.v[i];
        if (v === null) return;
        const px = x(k) + (n - series.length / 2) * (grueso + (series.length > 1 ? 1 : 0));
        const alto = Math.abs(y(v) - y(0));
        const r = Math.min(4, grueso / 2, alto);
        const sig = v >= 0 ? 1 : -1;
        const punta = y(v);
        dibujo.append(svg("path", { fill: color(s.i),
          d: `M${px} ${y(0)}V${punta + sig * r}Q${px} ${punta} ${px + r} ${punta}H${px + grueso - r}Q${px + grueso} ${punta} ${px + grueso} ${punta + sig * r}V${y(0)}Z` }));
      });
      return;
    }
    // Un hueco de una serie que se publica menos seguido que otra se une; no se inventan valores.
    const puntos = idx.flatMap((i, k) => (s.v[i] === null ? [] : [[x(k), y(s.v[i])]]));
    if (puntos.length > 1) {
      dibujo.append(svg("polyline", { points: puntos.map((p) => p.join(",")).join(" "), fill: "none", stroke: color(s.i), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    }
    if (puntos.length) {
      const [px, py] = puntos.at(-1);
      dibujo.append(svg("circle", { cx: px, cy: py, r: 4, fill: color(s.i), stroke: "var(--tarjeta)", "stroke-width": 2 }));
    }
  });

  const guia = svg("line", { y1: MARGEN.arriba, y2: piso, stroke: "var(--eje)", visibility: "hidden" });
  dibujo.append(guia);
  const globo = el("div", { class: "globo", hidden: "" });
  lienzo.append(dibujo, globo);

  let actual = -1;
  const mostrar = (k) => {
    actual = k;
    const px = x(k);
    guia.setAttribute("x1", px);
    guia.setAttribute("x2", px);
    guia.setAttribute("visibility", "visible");
    globo.replaceChildren(el("strong", {}, rotulo(g.fechas[idx[k]], g.frecuencia)),
      ...series.map((s) => el("div", {}, muestra(s.i), s.nombre, el("b", {}, s.v[idx[k]] === null ? "sin dato" : numero(s.v[idx[k]])))));
    globo.hidden = false;
    const libre = lienzo.clientWidth - globo.offsetWidth;
    globo.style.left = `${Math.max(0, Math.min(libre, px > ancho / 2 ? px - globo.offsetWidth - 12 : px + 12))}px`;
  };
  const ocultar = () => { actual = -1; globo.hidden = true; guia.setAttribute("visibility", "hidden"); };
  const alApuntar = (e) => {
    const px = e.clientX - dibujo.getBoundingClientRect().left;
    let mejor = 0;
    for (let k = 1; k < idx.length; k++) if (Math.abs(x(k) - px) < Math.abs(x(mejor) - px)) mejor = k;
    mostrar(mejor);
  };
  dibujo.addEventListener("pointermove", alApuntar);
  dibujo.addEventListener("pointerdown", alApuntar);
  dibujo.addEventListener("pointerleave", ocultar);
  dibujo.addEventListener("blur", ocultar);
  dibujo.addEventListener("keydown", (e) => {
    const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!paso) return;
    e.preventDefault();
    mostrar(actual < 0 ? idx.length - 1 : Math.max(0, Math.min(idx.length - 1, actual + paso)));
  });
}

function tabla(g) {
  const cuerpo = el("tbody");
  for (let i = g.fechas.length - 1; i >= 0; i--) {
    cuerpo.append(el("tr", {}, el("td", {}, rotulo(g.fechas[i], g.frecuencia)),
      ...g.valores.map((v) => el("td", {}, v[i] === null ? "" : numero(v[i])))));
  }
  return el("div", { class: "tabla", tabindex: "0" }, el("table", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Fecha"), ...g.series.map((s) => el("th", {}, s.nombre)))), cuerpo));
}

function tarjeta(g, filtros, estado) {
  const caja = el("section", { class: "grafico" }, el("h2", {}, g.titulo));
  if (g.nota) caja.append(el("p", { class: "nota" }, g.nota));
  if (!g.series.length) {
    caja.append(el("p", { class: "vacio" }, "Todavía no hay datos de este gráfico. Si no aparecen con la próxima actualización, el motivo está en la pestaña Actions del repo."));
    return { caja, redibujar() {} };
  }
  const unicos = (campo) => [...new Set(g.series.map((s) => s[campo]).filter(Boolean))].join(", ");
  if (unicos("unidad")) caja.append(el("p", { class: "unidad" }, unicos("unidad")));

  const propio = { apagadas: new Set() };
  const lienzo = el("div", { class: "lienzo" });
  const redibujar = () => {
    try {
      dibujar(g, lienzo, { ...propio, anios: estado.anios });
    } catch (error) {
      console.error(g.titulo, error);
      lienzo.replaceChildren(el("p", { class: "vacio" }, "No se pudo dibujar este gráfico. Los datos están en la tabla."));
    }
  };
  if (g.series.length > 1) {
    caja.append(el("div", { class: "leyenda" }, ...g.series.map((s, i) => {
      if (!filtros.series) return el("span", {}, muestra(i), s.nombre);
      const boton = el("button", { type: "button", "aria-pressed": "true" }, muestra(i), s.nombre);
      boton.addEventListener("click", () => {
        const apagar = !propio.apagadas.has(i);
        propio.apagadas[apagar ? "add" : "delete"](i);
        boton.setAttribute("aria-pressed", String(!apagar));
        redibujar();
      });
      return boton;
    })));
  }
  const detalle = el("details", {}, el("summary", {}, "Ver los datos en una tabla"));
  detalle.addEventListener("toggle", () => { if (detalle.open && detalle.childElementCount === 1) detalle.append(tabla(g)); });
  const ultimos = g.series.map((s) => `${rotulo(s.ultimo_dato, s.frecuencia)}`);
  const ultimo = new Set(ultimos).size === 1 ? ultimos[0] : g.series.map((s, i) => `${s.nombre}, ${ultimos[i]}`).join("; ");
  for (const s of g.series) {
    if (s.estado === "discontinuada") caja.append(el("p", { class: "aviso" }, `⚠ La fuente dejó de publicar «${s.nombre}».`));
    if (s.estado === "atrasada") caja.append(el("p", { class: "aviso" }, `⚠ «${s.nombre}» está atrasada: hace más de lo habitual que no trae datos nuevos.`));
  }
  caja.append(lienzo, detalle, el("p", { class: "fuente" },
    `Fuente: ${unicos("fuente")}. Último dato: ${ultimo}. `,
    el("a", { href: `datos/${g.archivo}.csv`, download: "" }, "Descargar CSV")));
  return { caja, redibujar };
}

async function iniciar() {
  const destino = document.getElementById("graficos");
  let t;
  try {
    const respuesta = await fetch("tablero.json", { cache: "no-cache" });
    if (!respuesta.ok) throw new Error(String(respuesta.status));
    t = await respuesta.json();
  } catch {
    destino.replaceChildren(el("p", {}, "No se pudieron cargar los datos. Probá recargar la página en un rato."));
    return;
  }
  const estado = { anios: 0 };
  const tarjetas = t.graficos.map((g) => tarjeta(g, t.filtros, estado));
  destino.replaceChildren(...tarjetas.map((c) => c.caja));
  const todas = () => tarjetas.forEach((c) => c.redibujar());

  if (t.filtros.periodo) {
    const barra = document.getElementById("filtros");
    const botones = PERIODOS.map(([texto, anios]) => {
      const b = el("button", { type: "button", "aria-pressed": String(anios === estado.anios) }, texto);
      b.addEventListener("click", () => {
        estado.anios = anios;
        botones.forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
        todas();
      });
      return b;
    });
    barra.append(...botones);
    barra.hidden = false;
  }
  const pie = document.getElementById("pie");
  if (t.repo) pie.append(el("a", { href: `https://github.com/${t.repo}` }, "Ver cómo está hecho este tablero"));

  todas();
  let espera;
  addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(todas, 120); });
}

iniciar();
