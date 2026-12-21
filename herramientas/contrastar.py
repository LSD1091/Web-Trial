"""Contrasta lo guardado con los PDF oficiales, por un camino distinto al del importador.

Busca a cada piloto en el texto del PDF y comprueba que junto a su nombre figura su total.
Uso: python herramientas/contrastar.py [edicion ...] [--pruebas N]   (N documentos de prueba por edición)
"""
import argparse
import io
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pdfplumber  # noqa: E402

from importadores.almacen import RAIZ, leer_edicion  # noqa: E402
from importadores.red import pedir  # noqa: E402
from importadores.texto import normalizar  # noqa: E402

TITULOS = {"es-trial": r"Trial - Campeonato de España</td>.*?href=\"([^\"]+)\"", "es-trial-clasicas": r"Trial Clásicas - Copa de España</td>.*?href=\"([^\"]+)\"",
           "ar-trial": r"Trial - Trial Campeonato Aragón</td>.*?href=\"([^\"]+)\""}


def lineas(contenido):
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        return [normalizar(l).split() for p in pdf.pages for l in (p.extract_text(x_tolerance=1.5) or "").split("\n")]


def comparar(filas, campo, lin, margen):
    """Mira solo los renglones que más palabras del nombre comparten (la RFME abrevia nombres)."""
    bien, mal = 0, []
    for f in filas:
        pal = {p for p in normalizar(f["piloto"]).replace("-", " ").split() if len(p) > 1}
        notas = [len(pal & {x for t in l for x in t.split("-")}) for l in lin]
        mejor = max(notas, default=0)
        cerca = [i for i, n in enumerate(notas) if n and n == mejor]
        if any(f[campo] in l for i in cerca for l in lin[max(0, i - margen):i + margen + 1]):
            bien += 1
        else:
            mal.append(f"{f['categoria_id']} {f['piloto']} {f[campo]}")
    return bien, mal


def falsear(filas, campo):
    """Control: los mismos pilotos con el total cambiado. Cuantos menos coincidan, más fiable es el contraste."""
    return [f | {campo: str(int(float(f[campo])) + 1 + i % 7)} for i, f in enumerate(filas)]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("ediciones", nargs="*", default=["ar-trial-2026", "es-trial-2026", "es-trial-clasicas-2026"])
    a.add_argument("--pruebas", type=int, default=1)
    o = a.parse_args()
    cfg = json.loads((RAIZ / "config/fuentes.json").read_text(encoding="utf-8"))
    fallos = 0
    for ed in o.ediciones:
        camp = next(c for c in cfg["campeonatos"] if c["id"] == ed.rsplit("-", 1)[0])
        d = leer_edicion(ed)
        pag = pedir(cfg["fuentes"][camp["fuente"]]["clasificaciones"]).decode("utf-8", "replace")
        enlace = re.search(TITULOS[camp["id"]], pag, re.S)
        if not enlace:
            print(f"{ed} | la página de clasificaciones llega vacía o ha cambiado; prueba más tarde")
            fallos += 1
            continue
        docs = [("general", enlace[1], d["clasificaciones"], "puntos", 0)]
        con = [p for p in d["pruebas"] if p["resultados_url"]][:o.pruebas]
        docs += [(p["nombre"], p["resultados_url"], [r for r in d["resultados"] if r["prueba_id"] == p["prueba_id"] and r["penalizacion"]], "penalizacion", 2 if camp["fuente"] == "faram" else 0) for p in con]
        for nombre, url, filas, campo, margen in docs:
            lin = lineas(pedir(url))
            bien, mal = comparar(filas, campo, lin, margen)
            colados = comparar(falsear(filas, campo), campo, lin, margen)[0]
            fallos += len(mal)
            print(f"{ed} | {nombre} | coinciden {bien} de {len(filas)} | con totales falsos pasarían {colados}" + (f" | no: {mal[:6]}" if mal else ""), flush=True)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
