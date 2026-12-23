"""Lectura de los documentos oficiales del Mundial (results.trialgp.com) y de su calendario (trialgp.com)."""
import io
import re

import pdfplumber

from .faram import bloques, lineas
from .red import ErrorFuente
from .texto import limpiar, normalizar, slug

_MESES = {m: i for i, m in enumerate("JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split(), 1)}
SIGLA = re.compile(r"DSQ|DNF|DNS|DQ|NC|EXC")  # Descalificado, abandono, no salió, no clasificado, excluido.
PUESTO = re.compile(r"\d+|" + SIGLA.pattern)


def _centro(w):
    return (w["x0"] + w["x1"]) / 2


def nombre_natural(s):
    """'GARCIA CAMPANO Oriol' -> 'Oriol GARCIA CAMPANO'."""
    p = limpiar(s).split(" ")
    ape = [w for w in p if w == w.upper()]
    return " ".join([w for w in p if w != w.upper()] + ape)


# ---------- Menús de la web de resultados ----------
def temporada(pagina):
    m = re.search(r"<title>\s*[^<]*?(20\d\d)[^<]*TRIAL WORLD CHAMPIONSHIP", pagina, re.I)
    if not m:
        raise ErrorFuente("Mundial: la portada de resultados no indica la temporada")
    return int(m[1])


def jornadas(pagina):
    """[(events, stages)] de cada día con enlace en el menú."""
    l = [(m[1], m[2]) for m in re.finditer(r'class="[^"]*\bev-link\b[^"]*"\s+data-events="(\d+)"\s+data-stages="(\d+)"', pagina)]
    if not l:
        raise ErrorFuente("Mundial: el menú de pruebas ha cambiado de formato")
    return l


def menu_jornada(texto):
    """Título, país, sede, ronda y documentos de clasificación de un día. None si aún no hay documentos."""
    m = re.search(r'class="evnc"><p>(.*?)</p>', texto, re.S)
    docs = re.findall(r'data-events="(ev\d+)" data-stages="(day\d)" data-filename="([^"]+\.pdf)"', texto)
    if not m or not docs:
        return None
    t = limpiar(m[1])
    r = re.fullmatch(r"Round (\d+) - TRIALGP OF (.+?) \((.+?)\)(?: ?- DAY (\d))?", t, re.I)
    n = re.fullmatch(r"FIM TRIAL DE[S]? NATIONS \((.+?)\)", t, re.I)
    if not r and not n:
        raise ErrorFuente(f"Mundial: título de prueba inesperado «{t}»")
    ficheros = {}
    for f in dict.fromkeys(x[2] for x in docs):
        c = re.fullmatch(r"A\d\d(TrialGP|Trial2|Trial3|TrialGP_Women|Trial2_Women|World_Championship|Womens_Championship|International_Trophy|TDN_Challenge)\.pdf", f)
        if c:
            ficheros[c[1].replace("_", " ")] = f
    return {"prueba_id": docs[0][0], "dia": docs[0][1], "jornada": docs[0][1][3:], "ronda": r[1] if r else "", "pais": r[2] if r else "",
            "sede": r[3] if r else n[1], "naciones": not r, "ficheros": ficheros}


def menu_generales(texto):
    """{categoría: archivo} de las generales."""
    d = {c.replace("_", " "): f for f, c in re.findall(r'data-filename="(\d\d([^"]+)\.pdf)"', texto)}
    if "TrialGP" not in d:
        raise ErrorFuente("Mundial: el menú de clasificaciones ha cambiado de formato")
    return d


# ---------- Documentos ----------
def _corto(s):
    return normalizar(s).replace("THE ", "").replace("GREAT BRITAIN", "G BRITAIN").replace(" ", "")


def general(contenido, categoria, pruebas):
    """General de pilotos. `pruebas`: {prueba_id: país en inglés}. Puntos por carrera, tal como se publican."""
    filas, cols, x = [], None, {}
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            ren = lineas(pag, tol=1.5)
            for i, f in enumerate(ren):
                t = [w["text"] for w in f]
                if "POS" in t and "RIDER" in t and "NAT" in t:
                    x = {w["text"]: _centro(w) for w in f}
                    dias, ev = [], -1
                    for a, b in zip(f, f[1:]):
                        if a["text"] == "Day" and b["text"].isdigit():
                            n = int(b["text"])
                            ev += not dias or n <= dias[-1][2]
                            dias.append(((a["x0"] + b["x1"]) / 2, ev, n))
                    paises = [b["text"] for b in bloques(ren[i - 1], 6)]
                    if len(paises) != ev + 1:
                        raise ErrorFuente(f"General {categoria}: {len(paises)} países para {ev + 1} pruebas")
                    ids = []
                    for p in paises:
                        c = [k for k, v in pruebas.items() if _corto(v) == _corto(p)]
                        if len(c) != 1:
                            raise ErrorFuente(f"General {categoria}: no se reconoce la prueba «{p}»")
                        ids.append(c[0])
                    r = ren[i + 1]
                    carr = [((a["x0"] + b["x1"]) / 2, b["text"]) for a, b in zip(r, r[1:]) if a["text"] == "Race" and b["text"].isdigit()]
                    cols = []
                    for cx, n in carr:
                        d = min(dias, key=lambda d: abs(d[0] - cx))
                        cols.append((cx, ids[d[1]], str(d[2]), n))
                    if len({c[1:] for c in cols}) != len(cols) or len(cols) < 2 * len(dias) - len(dias):
                        raise ErrorFuente(f"General {categoria}: columnas de carreras inesperadas")
                    continue
                if not cols or not t[0].isdigit() or f[0]["x0"] > x["POS"] + 8:
                    continue
                nat = next((w for w in f if re.fullmatch(r"[A-Z]{3}", w["text"]) and abs(_centro(w) - x["NAT"]) < 6), None)
                if not nat or len(t) < 4:
                    raise ErrorFuente(f"General {categoria}: renglón ilegible «{' '.join(t)}»")
                # El nombre va en el mismo renglón o, si hay equipo, en el de encima.
                def rider(g):
                    return [w["text"] for w in g if nat["x0"] > w["x0"] > x["NO"] + 8]
                arriba = ren[i - 1] if i and f[0]["top"] - ren[i - 1][0]["top"] < 7 else []
                quien = rider(f) or rider(arriba)
                if not quien:
                    raise ErrorFuente(f"General {categoria}, puesto {t[0]}: sin nombre")
                val, total = {}, ""
                for w in f:
                    c = _centro(w)
                    if c < cols[0][0] - 8:
                        continue
                    if abs(c - x["TOTAL"]) < min(abs(c - k[0]) for k in cols):
                        total = w["text"]
                        continue
                    k = min(cols, key=lambda k: abs(k[0] - c))
                    if abs(k[0] - c) > 6 or k[1:] in val or not re.fullmatch(r"\d+|-", w["text"]):
                        raise ErrorFuente(f"General {categoria}, puesto {t[0]}: valor inesperado «{w['text']}»")
                    val[k[1:]] = w["text"]
                if len(val) != len(cols) or not re.fullmatch(r"\d*", total):
                    raise ErrorFuente(f"General {categoria}, puesto {t[0]}: faltan columnas")
                moto = " ".join(w["text"] for w in f if w["x0"] > nat["x1"] and _centro(w) < cols[0][0] - 8)
                filas.append(dict(categoria_id=slug(categoria), posicion=t[0], piloto=" ".join(quien), dorsal=t[1], pais=nat["text"], moto=moto, puntos=total,
                                  carreras=[dict(prueba_id=k[0], jornada=k[1], carrera=k[2], puntos=v) for k, v in val.items()]))
    if not filas:
        raise ErrorFuente(f"General {categoria}: el PDF no contiene pilotos reconocibles")
    return filas



def marcas(contenido, pruebas):
    """General de marcas. `pruebas`: {prueba_id: (país en inglés, [jornadas])}. Puntos por día, tal como se publican."""
    filas = []
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            ws = pag.extract_words(x_tolerance=1)
            cab = {w["text"]: w for w in ws if w["text"] in ("POS", "MANUFACTURER", "TOTAL")}
            if len(cab) < 3:
                raise ErrorFuente("Marcas: cabecera desconocida")
            y = cab["POS"]["top"]
            franja = sorted((w for w in ws if abs(w["top"] - y) < 8 and cab["MANUFACTURER"]["x1"] < w["x0"] and w["x1"] < cab["TOTAL"]["x0"]), key=lambda w: w["x0"])
            # Los países van casi pegados: se toma cada palabra y, si no es un país, se une a la siguiente.
            cols, grupo = [], []
            for w in franja:
                grupo.append(w)
                ids = [k for k, v in pruebas.items() if _corto(v[0]) == _corto(" ".join(g["text"] for g in grupo))]
                if len(ids) == 1:
                    cols.append(((grupo[0]["x0"] + w["x1"]) / 2, ids[0]))
                    grupo = []
            if grupo:
                raise ErrorFuente(f"Marcas: no se reconoce la prueba «{' '.join(g['text'] for g in grupo)}»")
            if not cols or len({c[1] for c in cols}) != len(cols):
                raise ErrorFuente("Marcas: columnas de pruebas inesperadas")
            for p in (w for w in ws if w["text"].isdigit() and w["top"] > y + 8 and w["x1"] < cab["MANUFACTURER"]["x0"]):
                f = sorted((w for w in ws if abs(w["top"] - p["top"]) < 5 and w["x0"] > p["x1"]), key=lambda w: w["x0"])
                marca = " ".join(w["text"] for w in f if w["x0"] < cols[0][0] - 25)
                total = [w["text"] for w in f if w["x0"] >= cab["TOTAL"]["x0"] - 2]
                dias = []
                for w in (w for w in f if cols[0][0] - 25 <= w["x0"] < cab["TOTAL"]["x0"] - 2):
                    x, k = min(cols, key=lambda c: abs(c[0] - _centro(w)))
                    j = pruebas[k][1]
                    dias.append(dict(prueba_id=k, jornada=j[0] if len(j) == 1 or _centro(w) < x else j[-1], puntos=w["text"]))
                if not marca or len(total) != 1 or not all(t.isdigit() for t in total + [d["puntos"] for d in dias]) or len({(d["prueba_id"], d["jornada"]) for d in dias}) != len(dias):
                    raise ErrorFuente(f"Marcas, puesto {p['text']}: renglón ilegible")
                filas.append(dict(posicion=p["text"], marca=marca, puntos=total[0], dias=dias))
    if not filas:
        raise ErrorFuente("Marcas: el PDF no contiene marcas reconocibles")
    return filas


def _fecha(texto):
    m = re.search(r"CLASSIFICATION\s+(\d\d)/(\d\d)/(\d{4})", texto)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def resultado(contenido, categoria, m):
    """Clasificación de un día. Devuelve (fecha del documento, filas)."""
    filas, fecha = [], ""
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            fecha = fecha or _fecha(pag.extract_text() or "")
            ws = pag.extract_words(x_tolerance=3)
            cab = next((w for w in ws if w["text"] == "RIDER"), None)
            if not cab:
                raise ErrorFuente(f"Resultado de {categoria}: cabecera desconocida")
            # Los nombres largos llegan a tocar la columna de zonas: se leen recortando la página.
            corte = min((w["x0"] for w in ws if re.match(r"S1$|SCORE", w["text"]) and w["top"] > cab["top"] + 5), default=0)
            if not corte:
                raise ErrorFuente(f"Resultado de {categoria}: no se encuentran las columnas")
            nombres = pag.crop((0, 0, corte - 1, pag.height)).extract_words(x_tolerance=3)
            # Cada piloto empieza en el renglón de su dorsal; los que no clasifican no llevan puesto.
            ini = sorted((w for w in nombres if w["text"].isdigit() and 25 < w["x0"] < 48 and w["top"] > cab["top"] + 5
                          and any(abs(n["top"] - w["top"]) < 2 and 50 < n["x0"] < 60 for n in nombres)), key=lambda w: w["top"])
            puestos = [w for w in nombres if w["text"].isdigit() and w["x0"] <= 25 and w["top"] > cab["top"] + 5]
            leidos = 0
            for n, p in enumerate(ini):
                fin = ini[n + 1]["top"] - 4 if n + 1 < len(ini) else pag.height
                b = [w for w in ws if p["top"] - 4 <= w["top"] < fin]
                quien = [w["text"] for w in sorted((w for w in nombres if abs(w["top"] - p["top"]) < 2 and w["x0"] > 50), key=lambda w: w["x0"])]
                pos = [w["text"] for w in puestos if abs(w["top"] - p["top"]) < 2]
                pts = [w["text"] for w in b if w["x0"] > 558 and w["text"].isdigit()]
                inc = [(w["text"], x["text"][1:]) for w in b if w["x0"] < 28 and SIGLA.fullmatch(w["text"]) for x in b
                       if abs(x["top"] - w["top"]) < 2 and 25 < x["x0"] < 40 and re.fullmatch(r"R\d", x["text"])]
                leidos += len(pos)
                if len(pos) > 1 or len(pts) > 1 or len(inc) != sum(w["x0"] < 28 and bool(SIGLA.fullmatch(w["text"])) for w in b):
                    raise ErrorFuente(f"Resultado de {categoria}, dorsal {p['text']}: renglón ilegible")
                filas.append(dict(prueba_id=m["prueba_id"], jornada=m["jornada"], categoria_id=slug(categoria), posicion=pos[0] if pos else "",
                                  piloto=" ".join(quien), dorsal=p["text"], puntos=pts[0] if pts else "", incidencias={c: s for s, c in inc}))
            if leidos != len(puestos):
                raise ErrorFuente(f"Resultado de {categoria}: hay puestos sin piloto")
    if not filas or not fecha:
        raise ErrorFuente(f"Resultado de {categoria}: el PDF no contiene pilotos reconocibles")
    return fecha, filas


def naciones(contenido, categoria, m):
    filas, fecha = [], ""
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        for pag in pdf.pages:
            fecha = fecha or _fecha(pag.extract_text() or "")
            ws = pag.extract_words(x_tolerance=3)
            cab = {w["text"]: w for w in ws if w["text"] in ("POS", "NATION/RIDERS", "TOTAL")}
            if len(cab) < 3:
                raise ErrorFuente(f"{categoria}: cabecera desconocida")
            s1 = sorted((w for w in ws if w["text"] == "S1"), key=lambda w: w["top"])
            for n, s in enumerate(s1):
                fin = s1[n + 1]["top"] - 4 if n + 1 < len(s1) else pag.height
                b = [w for w in ws if s["top"] - 4 <= w["top"] < fin and w["x1"] < s["x0"]]
                pos = next((w["text"] for w in b if PUESTO.fullmatch(w["text"]) and abs(_centro(w) - _centro(cab["POS"])) < 10 and w["top"] < s["top"] + 5), None)
                tot = [m2[1] for w in ws if abs(w["top"] - s["top"]) < 6 and abs(w["x1"] - cab["TOTAL"]["x1"]) < 9
                       for m2 in [re.fullmatch(r"(?:\d+:\d\d:\d\d)?(\d+)", w["text"])] if m2]  # Con tres cifras, el total sale pegado al tiempo.
                nac = " ".join(w["text"] for w in sorted(b, key=lambda w: w["x0"]) if w["top"] < s["top"] + 4 and w["x0"] >= cab["NATION/RIDERS"]["x0"] - 4 and not PUESTO.fullmatch(w["text"]))
                filas.append(dict(prueba_id=m["prueba_id"], jornada=m["jornada"], categoria_id=slug(categoria), posicion=pos or "", nacion=nac, penalizacion=tot[0] if len(tot) == 1 else ""))
                if not pos or not nac or len(tot) != 1:
                    raise ErrorFuente(f"{categoria}: renglón ilegible ({filas[-1]})")
    if not filas or not fecha:
        raise ErrorFuente(f"{categoria}: el PDF no contiene selecciones reconocibles")
    return fecha, filas


# ---------- Calendario ----------
def calendario(pagina):
    """[(temporada, ronda, inicio, fin, país tal como aparece)]. ronda «TDN» es el Trial de las Naciones."""
    t = limpiar(re.sub(r"(?s)<(script|style).*?</\1>", " ", pagina))
    if "CALENDAR" not in t.upper():
        raise ErrorFuente("Mundial: la página del calendario ha cambiado de formato")
    out = []
    for m in re.finditer(r"(?:#(\d+) )?(\d\d?)(?: ([A-Z][a-z]+))? ?[-–] ?(\d\d?) ([A-Z][a-z]+) (20\d\d) (?:\* )?(.+?) [A-Z]{2,6} FIM ", t):
        if m[5].upper() not in _MESES or (m[3] and m[3].upper() not in _MESES):
            continue
        mes, mes0 = _MESES[m[5].upper()], _MESES[(m[3] or m[5]).upper()]
        out.append((int(m[6]), m[1] or "TDN", f"{m[6]}-{mes0:02}-{int(m[2]):02}", f"{m[6]}-{mes:02}-{int(m[4]):02}", m[7]))
    if len({(o[0], o[1]) for o in out}) != len(out) or not out:
        raise ErrorFuente("Mundial: el calendario ha cambiado de formato")
    return out
