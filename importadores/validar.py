"""Comprobaciones previas a guardar. `errores` bloquea el guardado; `avisos` solo informa."""
import collections

from .almacen import CLAVES, clave

CAIDA_MAXIMA = 0.2


def _repetidas(tabla, filas):
    n = collections.Counter(clave(tabla, f) for f in filas)
    return [k for k, v in n.items() if v > 1]


def clasificacion(nuevo, antes, camp, pruebas):
    errores, avisos = [], []
    for t in ("clasificaciones", "puntos", "resultados"):
        if _repetidas(t, nuevo[t]):
            errores.append(f"{t}: {len(_repetidas(t, nuevo[t]))} filas repetidas para {'+'.join(CLAVES[t])}")
    cats = {c["categoria_id"] for c in nuevo["categorias"]}
    perdidas = {c["categoria_id"] for c in antes["categorias"]} - cats
    if perdidas:
        errores.append("han desaparecido categorías: " + ", ".join(sorted(perdidas)))
    a, n = len(antes["clasificaciones"]), len(nuevo["clasificaciones"])
    if n < a * (1 - CAIDA_MAXIMA):
        errores.append(f"los pilotos bajan de {a} a {n}")
    desconocidas = [c["nombre"] for c in nuevo["categorias"] if c["nombre"] not in camp["categorias"]]
    if desconocidas:
        avisos.append("categorías nuevas, revisar config/fuentes.json: " + ", ".join(desconocidas))
    ids = {p["prueba_id"] for p in pruebas}
    ajenas = {f["prueba_id"] for t in ("puntos", "resultados") for f in nuevo[t]} - ids
    if ajenas:
        errores.append("hay puntos de pruebas que no están en el calendario: " + ", ".join(sorted(ajenas)))
    suma = collections.defaultdict(float)
    for p in nuevo["puntos"]:
        suma[p["categoria_id"], p["piloto_id"]] += float(p["puntos"] or 0)
    mal = [c for c in nuevo["clasificaciones"] if c["puntos"] and abs(float(c["puntos"]) - suma[c["categoria_id"], c["piloto_id"]]) > 0.01]
    if mal:  # Puede haber descartes: se guarda lo publicado y se avisa.
        avisos.append(f"{len(mal)} totales no coinciden con la suma de sus pruebas (se conserva el oficial)")
    por_cat = collections.defaultdict(list)
    for c in nuevo["clasificaciones"]:
        if not c["posicion"].isdigit():
            errores.append(f"posición no numérica en {c['categoria_id']}: {c['posicion']!r}")
        else:
            por_cat[c["categoria_id"]].append((int(c["posicion"]), float(c["puntos"] or 0)))
    for cat, v in por_cat.items():
        v.sort()
        if any(x[1] < y[1] for x, y in zip(v, v[1:])):
            avisos.append(f"{cat}: los puestos no siguen el orden de puntos")
    return errores, avisos


def resultados(nuevas, antes):
    errores = []
    if _repetidas("resultados", nuevas):
        errores.append("pilotos repetidos en una misma categoría")
    if len(nuevas) < len(antes) * (1 - CAIDA_MAXIMA):
        errores.append(f"los pilotos bajan de {len(antes)} a {len(nuevas)}")
    return errores


def pruebas(nuevas, antes):
    """Lo que desaparece de la fuente se conserva marcado como no vigente."""
    avisos, ids = [], {p["prueba_id"] for p in nuevas}
    faltan = [dict(p, vigente="0") for p in antes if p["prueba_id"] not in ids]
    recien = [p["nombre"] for p in antes if p["prueba_id"] not in ids and p["vigente"] != "0"]
    if recien:
        avisos.append("pruebas retiradas del calendario oficial: " + ", ".join(recien))
    viejas = {p["prueba_id"]: p for p in antes}
    for p in nuevas:
        v = viejas.get(p["prueba_id"])
        if v and (v["inicio"], v["fin"]) != (p["inicio"], p["fin"]):
            avisos.append(f"cambio de fecha en {p['nombre']}: {v['inicio']} -> {p['inicio']}")
    return nuevas + faltan, avisos
