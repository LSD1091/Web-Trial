"""Uso: python -m importadores [--completo] [--solo es-trial] [--sin-red]"""
import argparse
import datetime as dt
import hashlib
import json
import sys

from . import faram, mundial, podium, rfme, validar
from .almacen import RAIZ, escribir_json, guardar_edicion, leer_csv, leer_edicion, leer_json
from .pilotos import Pilotos
from .publicar import publicar
from .red import ErrorFuente, pedir
from .texto import normalizar, slug

IMPORTADORES = {"rfme": rfme, "faram": faram}
DIAS_REVISION = 45  # Una prueba terminada se sigue consultando a diario este tiempo.


def ahora():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def marcar(est, bloque, url, contenido, **extra):
    h = hashlib.sha256(json.dumps(contenido, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    b = est.setdefault(bloque, {})
    if b.get("huella") != h:
        b.update(huella=h, cambiado=ahora())
    b.update(url=url, comprobado=ahora(), **extra)
    b.pop("error", None)


def situar(texto, lugares):
    n = f" {normalizar(texto)} "
    c = [l for l in lugares if f" {l['busca']} " in n]
    return max(c, key=lambda l: len(l["busca"])) if c else None


def importar_pruebas(imp, fuente, camp, evs, antes, completo, avisos, leidas):
    lugares = leer_csv(RAIZ / "config/lugares.csv")
    viejas = {p["prueba_id"]: p for p in antes}
    limite = (dt.date.today() - dt.timedelta(days=DIAS_REVISION)).isoformat()
    out, vacias = [], 0
    for e in evs:
        v = viejas.get(e["id"])
        p = {"prueba_id": e["id"], "nombre": imp.nombre(e["titulo"], camp), "reglamento_url": "", "fuente_url": fuente["calendario"], "vigente": "1"}
        if v and e["id"] in leidas and e["fin"] < limite and not completo:
            p = v | p
        else:
            p |= {"inicio": e["inicio"], "fin": e["fin"]}
            try:
                if vacias >= 2:
                    raise podium.SinRespuesta("se deja de preguntar en esta ejecución")
                p |= podium.ficha(fuente, e)
                leidas.add(e["id"])
            except podium.SinRespuesta:  # La prueba se guarda igual; la ficha se completará otro día.
                vacias += 1
                p = {k: x for k, x in (v or {}).items() if k not in ("inicio", "fin")} | p
                avisos.append(f"ficha pendiente de leer: {p['nombre']}")
        p["estado"] = podium.estado(e | {"fin": p["fin"]}, e["titulo"])
        l = situar(imp.lugar(e["titulo"], camp), lugares)
        if l:
            p |= {k: l[k] for k in ("localidad", "provincia", "latitud", "longitud", "precision")}
        else:
            avisos.append(f"lugar sin situar en config/lugares.csv: {p['nombre']}")
        out.append(p)
    return out


def tabla_categorias(nombres, camp):
    def grupo(k, n):
        return next((g for g, l in camp.get(k, {}).items() if n in l), "")
    orden = {n: i for i, n in enumerate(camp["categorias"], 1)}
    return [dict(categoria_id=slug(n), nombre=n, titulo=grupo("titulos", n), nivel=grupo("niveles", n), orden=str(orden.get(n, 90)))
            for n in sorted(nombres, key=lambda n: (orden.get(n, 90), n))]


def importar_edicion(config, camp, temporada, calendario, est, completo):
    """Cada bloque (calendario, clasificación, resultados) se guarda entero o se queda como estaba."""
    ed, errores, avisos = f"{camp['id']}-{temporada}", [], []
    fuente, imp = config["fuentes"][camp["fuente"]], IMPORTADORES[config["fuentes"][camp["fuente"]]["importador"]]
    antes = leer_edicion(ed)
    info = est.setdefault(ed, {})
    pil = Pilotos()
    pruebas = antes["pruebas"]

    def fallo(bloque, e):
        errores.append(f"{ed}, {bloque}: {e}. Se conservan los últimos datos válidos")
        info.setdefault(bloque, {})["error"] = f"{ahora()} {e}"

    try:
        if isinstance(calendario, Exception):
            raise calendario
        evs = imp.eventos(fuente, camp, temporada, calendario)
        if not evs and any(p["vigente"] != "0" for p in antes["pruebas"]):
            raise ErrorFuente("el calendario se ha quedado sin pruebas")
        leidas = set(info.get("fichas", []))
        nuevas = importar_pruebas(imp, fuente, camp, evs, antes["pruebas"], completo, avisos, leidas)
        info["fichas"] = sorted(leidas)
        pruebas, av = validar.pruebas(nuevas, antes["pruebas"])
        avisos += av
        guardar_edicion(ed, {"pruebas": pruebas})
        marcar(info, "calendario", fuente["calendario"], pruebas)
    except ErrorFuente as e:
        fallo("calendario", e)
        return errores, [f"{ed}: {a}" for a in avisos]

    if camp["clasificacion"] and evs:
        try:
            d = imp.clasificacion(fuente, camp, temporada, evs, calendario)
            if d is None:
                if antes["clasificaciones"]:
                    raise ErrorFuente("la clasificación ha desaparecido de la fuente")
                marcar(info, "clasificacion", fuente["clasificaciones"], None, publicada=False)
            else:
                nuevo = {"categorias": tabla_categorias(d["categorias"], camp)} | {t: pil.aplicar(d[t]) for t in ("clasificaciones", "puntos", "resultados")}
                er, av = validar.clasificacion(nuevo, antes, camp, pruebas)
                avisos += av
                if er:
                    raise ErrorFuente("; ".join(er))
                if not d["resultados"]:
                    nuevo.pop("resultados")
                guardar_edicion(ed, nuevo)
                marcar(info, "clasificacion", d["url"], nuevo, provisional=d["provisional"], publicada=True)
        except ErrorFuente as e:
            fallo("clasificacion", e)

    # Resultados que se publican en un documento por prueba.
    guardados, vistos = antes["resultados"], info.get("documentos", {})
    for p in pruebas:
        url = p.get("resultados_url")
        if imp is rfme or not url or p["vigente"] == "0":
            continue
        previas = [r for r in guardados if r["prueba_id"] == p["prueba_id"]]
        if previas and vistos.get(p["prueba_id"]) == url and not completo:
            continue
        try:
            filas = pil.aplicar(imp.resultados_prueba(pedir(url), p))
            er = validar.resultados(filas, previas)
            if er:
                raise ErrorFuente("; ".join(er))
            guardados = [r for r in guardados if r["prueba_id"] != p["prueba_id"]] + filas
            guardar_edicion(ed, {"resultados": guardados})
            info.setdefault("documentos", {})[p["prueba_id"]] = url
        except ErrorFuente as e:
            errores.append(f"{ed}, resultados de {p['nombre']}: {e}. Se conservan los últimos datos válidos")
    return errores, [f"{ed}: {a}" for a in avisos]


def main(argv=None):
    a = argparse.ArgumentParser(prog="importadores")
    a.add_argument("--completo", action="store_true", help="vuelve a leer también las pruebas antiguas")
    a.add_argument("--solo", help="un campeonato, por ejemplo es-trial")
    a.add_argument("--sin-red", action="store_true", help="solo aplica los cambios manuales y publica")
    o = a.parse_args(argv)
    config = json.loads((RAIZ / "config/fuentes.json").read_text(encoding="utf-8"))
    est = leer_json(RAIZ / "datos/estado.json", {})
    errores, avisos, cal = [], [], {}
    for camp in [] if o.sin_red else config["campeonatos"]:
        if o.solo and camp["id"] != o.solo:
            continue
        if camp["fuente"] not in cal:
            try:
                cal[camp["fuente"]] = podium.descargar_calendario(config["fuentes"][camp["fuente"]])
            except ErrorFuente as e:
                cal[camp["fuente"]] = e
        for temporada in config["temporadas"]:
            try:
                e, v = importar_edicion(config, camp, temporada, cal[camp["fuente"]], est, o.completo)
            except Exception as ex:  # Un fallo imprevisto en una edición no debe frenar las demás.
                e, v = [f"{camp['id']}-{temporada}: error inesperado {type(ex).__name__}: {ex}"], []
            errores += e
            avisos += v
    if not o.sin_red and o.solo in (None, "mundial") and "mundial" in config:
        try:
            e, v = mundial.importar(config, est, o.completo, marcar)
        except Exception as ex:
            e, v = [f"Mundial: error inesperado {type(ex).__name__}: {ex}"], []
        errores += e
        avisos += v
    escribir_json(RAIZ / "datos/estado.json", est)
    av, dudas = publicar(config)
    avisos += av
    for x in errores:
        print("ERROR", x)
    for x in avisos:
        print("AVISO", x)
    print(f"Terminado: {len(errores)} errores, {len(avisos)} avisos, {dudas} parejas de nombres por revisar")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
