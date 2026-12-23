"""Mundial de Trial: calendario de trialgp.com y documentos de results.trialgp.com. Va aparte de los campeonatos de Aragón y España."""
import datetime as dt
import re

from . import trialgp
from .almacen import RAIZ, escribir_json, leer_csv, leer_json
from .pilotos import Pilotos
from .red import ErrorFuente, SinRespuesta, pedir
from .texto import slug

PAUSA, PAUSA_TRIALGP = 3.0, 10.0  # trialgp.com pide 10 segundos en su robots.txt.
DIAS_REVISION = 30  # Tras una prueba se sigue leyendo a diario este tiempo; después, solo en la lectura completa.
DIAS_SIN_CALENDARIO = 30  # trialgp.com a veces no contesta a los servidores de GitHub: solo es un fallo si pasa este tiempo sin comprobarse.
CAIDA_MAXIMA = 0.2
CATEGORIAS = ["TrialGP", "Trial2", "Trial3", "TrialGP Women", "Trial2 Women"]
NACIONES = {"World Championship": "Mundial por selecciones", "Womens Championship": "Mundial femenino por selecciones",
            "International Trophy": "Trofeo Internacional", "TDN Challenge": "Challenge"}
PAISES = {"SPAIN": "España", "GREAT BRITAIN": "Gran Bretaña", "UNITED KINGDOM": "Reino Unido", "ITALY": "Italia", "FRANCE": "Francia", "JAPAN": "Japón", "ANDORRA": "Andorra", "NETHERLANDS": "Países Bajos",
          "GERMANY": "Alemania", "NORWAY": "Noruega", "SWEDEN": "Suecia", "AUSTRIA": "Austria", "AUSTRALIA": "Australia", "CANADA": "Canadá", "IRELAND": "Irlanda", "UNITED STATES": "Estados Unidos", "USA": "Estados Unidos",
          "POLAND": "Polonia", "CZECH REPUBLIC": "República Checa", "PORTUGAL": "Portugal", "BELGIUM": "Bélgica", "SWITZERLAND": "Suiza", "DENMARK": "Dinamarca", "FINLAND": "Finlandia", "SLOVENIA": "Eslovenia", "SLOVAKIA": "Eslovaquia"}


def pais(s):
    return PAISES.get(s.upper().replace(".", ""), s.title())


def lugar(s):
    return re.sub(r"\b(De|Las|La|Los|Do|Del)\b", lambda m: m[0].lower(), s.title()).replace("Sant Julia de Loria", "Sant Julià de Lòria")


def ruta(temporada):
    return RAIZ / f"datos/mundial-{temporada}.json"


def vacia(temporada):
    return {"temporada": temporada, "calendario": [], "pruebas": [], "clasificaciones": [], "resultados": [], "naciones": [], "marcas": [], "actas": {}}


def guardadas():
    return sorted(int(p.stem[8:]) for p in (RAIZ / "datos").glob("mundial-*.json"))


def importar_calendario(fuente, avisos, leer):
    """Devuelve {temporada: [pruebas]}. Las sedes se escriben a mano en config/mundial_sedes.csv: el calendario solo da el país."""
    sedes = {(int(s["temporada"]), s["ronda"]): s for s in leer_csv(RAIZ / "config/mundial_sedes.csv")}
    pagina = leer(fuente["portada"]).decode("utf-8", "replace")
    m = max(re.findall(r'href="(https://trialgp\.com/calendar-(20\d\d)/)"', pagina), key=lambda x: x[1], default=None)
    if not m:
        raise ErrorFuente("Mundial: la portada de trialgp.com ya no enlaza el calendario")
    out = {}
    texto = leer(m[0]).decode("utf-8", "replace")
    provisional = "PROVISIONAL CALENDAR" in texto.upper()
    for t, ronda, ini, fin, nombre in trialgp.calendario(texto):
        s = sedes.get((t, ronda))
        if s and nombre not in s["pais_publicado"].split("|"):
            avisos.append(f"Mundial {t}, prueba {ronda}: el calendario dice «{nombre}» y la sede anotada es de {s['pais']}; se quita la sede, revisa config/mundial_sedes.csv")
            s = None
        elif not s:
            avisos.append(f"Mundial {t}, prueba {ronda} ({nombre}): sin sede en config/mundial_sedes.csv")
        out.setdefault(t, []).append(dict(prueba_id=ronda, ronda="" if ronda == "TDN" else ronda, naciones=ronda == "TDN", pais=s["pais"] if s else pais(nombre), sede=s["sede"] if s else "",
                                          inicio=ini, fin=fin, provisional=provisional, url=s["url"] if s else m[0]))
    return out, m[0]


def toca_leer(d, completo):
    if completo or not d["clasificaciones"] and not d["calendario"]:
        return True
    hoy = dt.date.today()
    return any(p["inicio"] <= hoy.isoformat() <= (dt.date.fromisoformat(p["fin"]) + dt.timedelta(days=DIAS_REVISION)).isoformat() for p in d["calendario"] + d["pruebas"])


def importar_resultados(fuente, temporada, portada, antes, completo, leer, avisos):
    """Generales y resultados de cada día. Se guarda todo o nada."""
    web, limite = fuente["resultados"], (dt.date.today() - dt.timedelta(days=DIAS_REVISION)).isoformat()
    dias = [d for d in (trialgp.menu_jornada(leer(web + "pages/getLeftmenu.aspx", {"events": e, "stages": s}).decode("utf-8", "replace")) for e, s in trialgp.jornadas(portada)) if d]
    dias = [d for d in dias if d["ficheros"]]
    if not dias:
        if antes["resultados"]:
            raise ErrorFuente("los resultados han desaparecido de la fuente")
        return antes
    paises = {d["prueba_id"]: d["pais"] for d in dias if not d["naciones"]}
    d = vacia(temporada) | {"calendario": antes["calendario"]}
    fechas, viejas = {}, {p["prueba_id"]: p for p in antes["pruebas"]}
    for x in dias:
        k = f"{x['prueba_id']}.{x['jornada']}"
        vieja = viejas.get(x["prueba_id"], {}).get("dias", {}).get(x["jornada"])
        rutas = {slug(c): f"images/results/{x['prueba_id']}/{x['dia']}/pdf/{f}" for c, f in x["ficheros"].items()}
        d["actas"][k] = rutas
        if vieja and vieja < limite and not completo and antes["actas"].get(k) == rutas:
            fechas[k] = vieja
            for t in ("resultados", "naciones"):
                d[t] += [r for r in antes[t] if (r["prueba_id"], r["jornada"]) == (x["prueba_id"], x["jornada"])]
            continue
        for c, f in x["ficheros"].items():
            contenido = leer(web + rutas[slug(c)])
            fecha, filas = (trialgp.naciones if x["naciones"] else trialgp.resultado)(contenido, c, x)
            if not fecha.startswith(str(temporada)):
                raise ErrorFuente(f"el acta de {c} ({x['sede']}) no es de {temporada}")
            fechas[k] = min(fechas.get(k, fecha), fecha)  # Una corrección posterior lleva otra fecha.
            d["naciones" if x["naciones"] else "resultados"] += filas
    for x in dias:
        p = next((p for p in d["pruebas"] if p["prueba_id"] == x["prueba_id"]), None)
        if not p:
            p = dict(prueba_id=x["prueba_id"], ronda=x["ronda"], naciones=x["naciones"], pais=pais(x["pais"]) if x["pais"] else "", sede=lugar(x["sede"]), dias={})
            d["pruebas"].append(p)
        p["dias"][x["jornada"]] = fechas[f"{x['prueba_id']}.{x['jornada']}"]
    for p in d["pruebas"]:
        p["inicio"], p["fin"] = min(p["dias"].values()), max(p["dias"].values())
    d["pruebas"].sort(key=lambda p: p["inicio"])
    for c, f in trialgp.menu_generales(leer(web + "pages/getLeftmenuStandings.aspx", {}).decode("utf-8", "replace")).items():
        if c in CATEGORIAS:
            d["actas"].setdefault("general", {})[slug(c)] = f"images/results/std/{f}"
            d["clasificaciones"] += trialgp.general(leer(web + d["actas"]["general"][slug(c)]), c, paises)
        elif c == "MANUFACTURERS":
            d["actas"].setdefault("general", {})["marcas"] = f"images/results/std/{f}"
            jor = {p["prueba_id"]: (paises[p["prueba_id"]], sorted(p["dias"])) for p in d["pruebas"] if not p["naciones"]}
            d["marcas"] = trialgp.marcas(leer(web + d["actas"]["general"]["marcas"]), jor)
    comprobar(d, antes, avisos)
    return d


def identificar(d, pil):
    """Nombre en orden natural e identificador; quien haya pedido no aparecer se quita ya al guardar."""
    for t in ("clasificaciones", "resultados"):
        for f in d[t]:
            f["piloto"], f["club"] = trialgp.nombre_natural(f["piloto"]), ""
        for f in pil.aplicar(d[t]):
            del f["club"]


def comprobar(d, antes, avisos):
    er = []
    for t, k in (("clasificaciones", ("categoria_id", "dorsal")), ("resultados", ("prueba_id", "jornada", "categoria_id", "dorsal"))):
        claves = [tuple(f[x] for x in k) for f in d[t]]
        if len(set(claves)) != len(claves):
            er.append(f"{t}: hay dorsales repetidos")
        if len(d[t]) < len(antes[t]) * (1 - CAIDA_MAXIMA):
            er.append(f"{t}: las filas bajan de {len(antes[t])} a {len(d[t])}")
        perdidas = {f["categoria_id"] for f in antes[t]} - {f["categoria_id"] for f in d[t]}
        if perdidas:
            er.append("han desaparecido categorías: " + ", ".join(sorted(perdidas)))
    if {p["prueba_id"] for p in antes["pruebas"]} - {p["prueba_id"] for p in d["pruebas"]}:
        er.append("han desaparecido pruebas ya leídas")
    if len(d["marcas"]) < len(antes.get("marcas", [])) * (1 - CAIDA_MAXIMA):
        er.append("han desaparecido marcas")
    if er:
        raise ErrorFuente("; ".join(er))
    num = lambda s: int(s) if s.isdigit() else 0
    gen = {(c["categoria_id"], c["dorsal"]): c for c in d["clasificaciones"]}
    mal = sum(num(c["puntos"]) != sum(num(x["puntos"]) for x in c["carreras"]) for c in d["clasificaciones"])
    mal += sum(num(m["puntos"]) != sum(num(x["puntos"]) for x in m["dias"]) for m in d["marcas"])
    for r in d["resultados"]:
        c = gen.get((r["categoria_id"], r["dorsal"]))
        mal += num(r["puntos"]) != sum(num(x["puntos"]) for x in c["carreras"] if (x["prueba_id"], x["jornada"]) == (r["prueba_id"], r["jornada"])) if c else num(r["puntos"]) > 0
    if mal:
        avisos.append(f"Mundial {d['temporada']}: {mal} puntos no cuadran entre las actas y la general (se conserva lo publicado)")


def importar(config, est, completo, marcar, leer=None):
    """Devuelve (errores, avisos)."""
    fuente, errores, avisos = config["mundial"], [], []
    if leer is None:
        def leer(url, datos=None):
            # La web de resultados solo contesta a sus menús con la cabecera que envía su propia página.
            r = pedir(url, datos, pausa=PAUSA if url.startswith(fuente["resultados"]) else PAUSA_TRIALGP, cabeceras={"X-Requested-With": "XMLHttpRequest"} if datos is not None else None)
            if not r.strip():
                raise ErrorFuente(f"{url}: respuesta vacía")
            return r
    try:
        cal, url = importar_calendario(fuente, avisos, leer)
        for t, pruebas in cal.items():
            d = leer_json(ruta(t), vacia(t))
            if len(pruebas) < len(d["calendario"]) * (1 - CAIDA_MAXIMA):
                raise ErrorFuente(f"el calendario de {t} baja de {len(d['calendario'])} a {len(pruebas)} pruebas")
            viejas = {p["prueba_id"]: p for p in d["calendario"]}
            for p in pruebas:
                v = viejas.get(p["prueba_id"])
                if v and (v["inicio"], v["fin"]) != (p["inicio"], p["fin"]):
                    avisos.append(f"Mundial {t}, prueba {p['prueba_id']}: cambio de fecha, {v['inicio']} -> {p['inicio']}")
            escribir_json(ruta(t), d | {"calendario": pruebas})
            marcar(est.setdefault(f"mundial-{t}", {}), "calendario", url, pruebas)
    except SinRespuesta as e:
        visto = max((v.get("calendario", {}).get("comprobado", "") for k, v in est.items() if k.startswith("mundial-")), default="")
        if visto[:10] >= (dt.date.today() - dt.timedelta(days=DIAS_SIN_CALENDARIO)).isoformat():
            avisos.append(f"Mundial, calendario sin comprobar desde el {visto[:10]}: {e}")
        else:
            errores.append(f"Mundial, calendario: sin comprobar desde hace más de {DIAS_SIN_CALENDARIO} días ({e}). Léelo a mano desde un ordenador: python -m importadores --solo mundial")
    except ErrorFuente as e:
        errores.append(f"Mundial, calendario: {e}. Se conservan los últimos datos válidos")
    try:
        portada = leer(fuente["resultados"]).decode("utf-8", "replace")
        t = trialgp.temporada(portada)
        est["mundial_web"] = t  # Los enlaces a las actas solo valen para la temporada que la web tiene publicada.
        d = leer_json(ruta(t), vacia(t))
        if toca_leer(d, completo):
            nuevo = importar_resultados(fuente, t, portada, d, completo, leer, avisos)
            identificar(nuevo, Pilotos())
            escribir_json(ruta(t), nuevo)
            marcar(est.setdefault(f"mundial-{t}", {}), "clasificacion", fuente["resultados"], nuevo)
    except ErrorFuente as e:
        errores.append(f"Mundial, resultados: {e}. Se conservan los últimos datos válidos")
    return errores, avisos


def publicar(config, est, corregir, avisos):
    """Genera publicado/mundial-<año>.json y devuelve su índice."""
    out, pil = [], Pilotos()
    for t in guardadas():
        d, info = leer_json(ruta(t), None), est.get(f"mundial-{t}", {})
        identificar(d, pil)
        tablas = {"pruebas": d["calendario"] or d["pruebas"], "clasificaciones": d["clasificaciones"], "resultados": d["resultados"], "puntos": [], "categorias": []}
        corregir(f"mundial-{t}", tablas, avisos)
        for r in d["naciones"]:
            r["nacion"] = pais(r["nacion"])
        # Pruebas: manda el calendario; de lo ya disputado, el acta. Se emparejan por ronda.
        def clave(p):
            return "TDN" if p["naciones"] else p["ronda"]
        leidas = {clave(p): p for p in d["pruebas"]}
        pruebas = [dict(p, acta_id=leidas[clave(p)]["prueba_id"] if clave(p) in leidas else "") for p in d["calendario"]]
        pruebas += [dict(p, acta_id=p["prueba_id"], url=config["mundial"]["resultados"]) for p in d["pruebas"] if clave(p) not in {clave(x) for x in d["calendario"]}]
        for p in pruebas:
            p.pop("dias", None)
            p.pop("provisional", None)
        con = {c["categoria_id"] for c in d["clasificaciones"]} | {r["categoria_id"] for r in d["resultados"]}
        web = config["mundial"]["resultados"]
        datos = {"temporada": t, "pruebas": sorted(pruebas, key=lambda p: p["inicio"]), "categorias": [{"categoria_id": slug(c), "nombre": c} for c in CATEGORIAS if slug(c) in con],
                 "categorias_naciones": [{"categoria_id": slug(c), "nombre": n} for c, n in NACIONES.items() if any(r["categoria_id"] == slug(c) for r in d["naciones"])],
                 "clasificaciones": d["clasificaciones"], "resultados": d["resultados"], "naciones": d["naciones"], "marcas": d.get("marcas", []),
                 "provisional": any(p.get("provisional") for p in d["calendario"]), "dias": {p["prueba_id"]: p["dias"] for p in d["pruebas"]},
                 "actas": {k: {c: web + u for c, u in v.items()} for k, v in d["actas"].items()} if est.get("mundial_web") == t else {},
                 "fuentes": {k: {x: v.get(x, "") for x in ("url", "comprobado", "cambiado")} for k, v in info.items() if isinstance(v, dict)}}
        escribir_json(RAIZ / f"publicado/mundial-{t}.json", datos)
        out.append({"temporada": t, "archivo": f"mundial-{t}.json", "n_pruebas": len(pruebas), "n_clasificados": len(d["clasificaciones"])})
    return out
