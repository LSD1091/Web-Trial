"""Importador de la FARAM: calendario de Podium y clasificaciones en PDF."""
import io
import re

import pdfplumber

from . import podium
from .red import ErrorFuente, pedir
from .texto import limpiar, nombre_natural, normalizar, slug


def eventos(fuente, camp, temporada, pagina):
    patron = re.compile(camp["patron"].format(temporada=temporada))
    ids = {i for i, n in podium.leer_campeonatos(pagina).items() if patron.search(n)}
    return [e for e in podium.leer_calendario(pagina) if e["campeonato"] in ids and e["inicio"].startswith(str(temporada))]


def nombre(titulo, camp):
    t = re.sub(r"^C\. Aragón\s*", "", limpiar(titulo))
    return re.sub(r"\s*-S[AÁ]BADO-\s*$", "", t).strip()


def lugar(titulo, camp):
    return nombre(titulo, camp)


def lineas(pagina_pdf, tol=3):
    """Agrupa las palabras de una página por renglones."""
    filas = []
    for w in sorted(pagina_pdf.extract_words(x_tolerance=1.5), key=lambda w: (w["top"], w["x0"])):
        if filas and abs(filas[-1][0]["top"] - w["top"]) <= tol:
            filas[-1].append(w)
        else:
            filas.append([w])
    return [sorted(f, key=lambda w: w["x0"]) for f in filas]


def bloques(palabras, hueco):
    """Une palabras contiguas; un hueco grande separa columnas."""
    out = []
    for w in palabras:
        if out and w["x0"] - out[-1]["x1"] <= hueco:
            out[-1]["x1"] = w["x1"]
            out[-1]["text"] += " " + w["text"]
        else:
            out.append(dict(x0=w["x0"], x1=w["x1"], text=w["text"]))
    return out


def _centro(w):
    return (w["x0"] + w["x1"]) / 2


def leer_general(contenido, pruebas):
    """General del campeonato. `pruebas`: [(prueba_id, texto donde buscar la cabecera)]."""
    cats, clas, puntos = [], [], []
    cat = cols = None
    provisional = False
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            for f in lineas(pag):
                texto = " ".join(w["text"] for w in f)
                m = re.fullmatch(r"(TR-\S+)( C\.A\..*)?", texto)
                if m:
                    cat, cols = m[1], None
                    if cat in cats:
                        raise ErrorFuente(f"General de Aragón: la categoría {cat} aparece dos veces")
                    cats.append(cat)
                i = next((k for k, w in enumerate(f) if w["text"] == "C.A."), None)
                if cat and i is not None:
                    cols = [("total", _centro(f[i]))]
                    for b in bloques(f[i + 1:], 5):
                        ids = [pid for pid, t in pruebas if normalizar(b["text"]) in normalizar(t)]
                        if len(ids) != 1:
                            raise ErrorFuente(f"General de Aragón: la columna «{b['text']}» no corresponde a una única prueba")
                        cols.append((ids[0], _centro(b)))
                if m or i is not None:
                    continue
                if "PROVISIONAL" in texto:
                    provisional = True
                    continue
                if not cols or not re.fullmatch(r"\d+", f[0]["text"]):
                    continue
                corte = cols[0][1] - 20
                izq = bloques([w for w in f[1:] if _centro(w) < corte], 5)
                der = [w for w in f[1:] if _centro(w) >= corte]
                if not izq:
                    continue  # Renglón numerado sin piloto.
                quien, club = limpiar(izq[0]["text"]), limpiar(izq[1]["text"]) if len(izq) > 1 else ""
                val = {}
                for w in der:
                    col, dist = min(((c, abs(_centro(w) - x)) for c, x in cols), key=lambda t: t[1])
                    if dist > 20 or col in val or not re.fullmatch(r"\d+([.,]\d+)?|[A-Z]{2,3}", w["text"]):
                        raise ErrorFuente(f"General de Aragón, {cat}, puesto {f[0]['text']}: valor inesperado «{w['text']}»")
                    val[col] = w["text"]
                if "total" not in val:
                    raise ErrorFuente(f"General de Aragón, {cat}, puesto {f[0]['text']}: sin total")
                cid = slug(cat)
                clas.append(dict(categoria_id=cid, posicion=f[0]["text"], piloto=quien, club=club,
                                 puntos=val["total"].replace(",", "."), puntos_publicados=val["total"]))
                for pid, _ in cols[1:]:
                    if pid in val:
                        num = val[pid][0].isdigit()
                        puntos.append(dict(categoria_id=cid, piloto=quien, prueba_id=pid, jornada="1",
                                           puntos=val[pid].replace(",", ".") if num else "", incidencia="" if num else val[pid]))
    if not clas:
        raise ErrorFuente("General de Aragón: el PDF no contiene pilotos reconocibles")
    return {"categorias": cats, "clasificaciones": clas, "puntos": puntos, "resultados": [], "provisional": provisional}


def clasificacion(fuente, camp, temporada, evs, pagina):
    p = pedir(fuente["clasificaciones"]).decode("utf-8", "replace")
    m = re.search(r'href="([^"]+)"\s+title="Descargar Clasificación del Trial Campeonato Aragón %s"' % temporada, p)
    if not m:
        if "Trial Campeonato Aragón" not in p:
            raise ErrorFuente("La página de campeonatos de la FARAM ya no menciona el trial")
        return None
    d = leer_general(pedir(m[1]), [(e["id"], e["titulo"]) for e in evs])
    d["url"] = m[1]
    return d


def resultados_prueba(contenido, prueba):
    """Resultados de una prueba: puesto, piloto, club y penalización total."""
    filas = []
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        cat = actual = None
        x_dorsal = x_total = 0
        for pag in pdf.pages:
            for f in lineas(pag):
                texto = " ".join(w["text"] for w in f)
                if re.fullmatch(r"TR-?\s?[A-Z0-9+]+", texto):
                    cat, actual = texto, None
                    continue
                if "TOTAL" in texto and "Zona" in texto:
                    x_total = next((w["x0"] for w in f if w["text"].startswith("Penali")), 0)
                    actual = None
                    continue
                if texto.startswith("Posición"):
                    x_dorsal = next((w["x0"] for w in f if w["text"] == "Dorsal"), 0)
                    continue
                if not cat:
                    continue
                coma = next((k for k, w in enumerate(f) if w["text"].endswith(",")), None)
                if coma is not None and f[0]["text"].isdigit():
                    pos = f[0]["text"] if f[0]["x0"] < x_dorsal - 3 else ""
                    resto = [w for w in f[2 if pos else 1:]]
                    corte = next((k for k, w in enumerate(resto) if w["text"].startswith("Vuelta")), len(resto))
                    bl = bloques(resto[:corte], 6)
                    actual = dict(prueba_id=prueba["prueba_id"], jornada="1", categoria_id=slug(cat), posicion=pos,
                                  piloto=nombre_natural(bl[0]["text"]), club="", penalizacion="", incidencia="", _b=bl[1:], _t=[])
                    filas.append(actual)
                if actual is not None and re.search("retir", texto, re.I):
                    actual["incidencia"] = "Retirado"  # A veces aparece escrito «Retirdo».
                if actual is not None and "No Part" in texto:
                    actual["incidencia"] = "No participó"
                if actual is not None and x_total:
                    actual["_t"] += [w["text"] for w in f if w["x0"] >= x_total - 8]
    if not filas:
        raise ErrorFuente(f"Resultados de {prueba['nombre']}: el PDF no contiene pilotos reconocibles")
    # Marca y club ocupan columnas distintas; con las dos presentes se sabe dónde empieza el club.
    xs = [r["_b"][1]["x0"] for r in filas if len(r["_b"]) > 1]
    for r in filas:
        b, tot = r.pop("_b"), " ".join(r.pop("_t"))
        if xs and b and b[-1]["x0"] >= min(xs) - 5:
            r["club"] = limpiar(b[-1]["text"])
        m = re.search(r"(?:^| )(\d+) (\d+)$", tot)  # Penalización adicional y total.
        if r["incidencia"]:
            continue
        if m:
            r["penalizacion"] = m[2]
        else:
            r["incidencia"] = "Sin total publicado"
    return filas
