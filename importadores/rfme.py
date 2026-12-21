"""Importador de la RFME: calendario y clasificaciones en datos estructurados."""
import datetime as dt
import re

from . import podium
from .red import ErrorFuente, pedir_json
from .texto import limpiar, numero, slug


def eventos(fuente, camp, temporada, pagina):
    patron = re.compile(camp["patron"])
    return [e for e in podium.leer_calendario(pagina) if patron.search(e["titulo"]) and e["inicio"].startswith(str(temporada))]


def lugar(titulo, camp):
    """'... - SIGÜENZA - Guadalajara - Dos días -' -> 'SIGÜENZA'."""
    return limpiar(re.sub(camp["patron"], "", titulo).split(" - ")[0].split(" (")[0])


def nombre(titulo, camp):
    return limpiar(titulo).rstrip("- ").strip()


def _jornada(tipo):
    t = tipo.lower()
    return "2" if "día 2" in t or "manga 2" in t else "1"


def _incidencia(valor):
    """La RFME escribe RET, R, RETIRADO o NP en el lugar del total. Lo desconocido se guarda tal cual."""
    if numero(valor):
        return ""
    v = limpiar(str(valor or ""))
    return {"RET": "Retirado", "R": "Retirado", "RETIRADO": "Retirado", "NP": "No participó", "": "Sin total publicado"}.get(v.upper().rstrip("."), v)


def leer_clasificacion(r):
    """Convierte la respuesta de 'Mostrar clasificación' en categorías, clasificación, puntos y resultados."""
    if r is None:
        return None
    if not isinstance(r, dict) or not isinstance(r.get("palmares"), list) or not isinstance(r.get("proves"), list):
        raise ErrorFuente("Clasificación de la RFME con formato inesperado")
    if not r["palmares"]:
        return None

    def persona(f):
        return limpiar(" ".join(str(f.get(k) or "") for k in ("FederatNom", "FederatCognom1", "FederatCognom2")))

    cats, clas, puntos, resul = {}, [], [], []
    try:
        for p in r["palmares"]:
            c = p["campionat_categoria"]
            cats[str(c["CampionatCategoriaId"])] = limpiar(c["CampionatCategoriaDesc"])
            cid, quien = slug(c["CampionatCategoriaDesc"]), persona(p["federat"])
            clas.append(dict(categoria_id=cid, posicion=str(p["PalmaresCampionatPosicio"]), piloto=quien, club="",
                             puntos=numero(p["PalmaresCampionatPunts"]) or "", puntos_publicados=str(p["PalmaresCampionatPunts"])))
            for x in p["palmares_prova"]:
                puntos.append(dict(categoria_id=cid, piloto=quien, prueba_id=str(x["prova"]["ProvaId"]),
                                   jornada=_jornada(x["tipus_palmares"]["TipusPalmaresDesc"]),
                                   puntos=numero(x["PalmaresProvaPunts"]) or "", incidencia=""))
        for pr in r["proves"]:
            for x in pr["palmares_prova"]:
                cat = cats.get(str(x["CampionatCategoriaId"]))
                if not cat:
                    continue  # Categoría sin clasificación general.
                resul.append(dict(prueba_id=str(pr["ProvaId"]), jornada=_jornada(x["tipus_palmares"]["TipusPalmaresDesc"]),
                                  categoria_id=slug(cat), posicion=str(x["PalmaresProvaPosicio"] or ""), piloto=persona(x["federat"]),
                                  club="", penalizacion=numero(x["PalmaresProvaVoltaRapida"]) or "",
                                  incidencia=_incidencia(x["PalmaresProvaVoltaRapida"])))
    except (KeyError, TypeError) as e:
        raise ErrorFuente(f"Clasificación de la RFME: falta el campo {e}") from e
    return {"categorias": sorted(set(cats.values())), "clasificaciones": clas, "puntos": puntos, "resultados": resul, "provisional": False}


def clasificacion(fuente, camp, temporada, evs, pagina):
    ids = {e["campeonato"] for e in evs}
    if len(ids) != 1:
        raise ErrorFuente(f"{camp['id']} {temporada}: se esperaba un campeonato y hay {len(ids)}")
    r = pedir_json(fuente["ajax"], {"action": "palmaresCampionat", "EspecialId": ids.pop(),
                                    "MostrarNumeroLicencia": "false", "MostrarNombreClub": "false"})
    if r is None and any(e["fin"] < dt.date.today().isoformat() for e in evs):
        # Con pruebas ya celebradas, vacío no significa «sin clasificación».
        raise ErrorFuente(f"{camp['id']} {temporada}: la clasificación llega vacía")
    d = leer_clasificacion(r)
    if d:
        if str((r.get("campionat") or {}).get("CampionatAny")) != str(temporada):
            raise ErrorFuente(f"{camp['id']}: la clasificación recibida no es de {temporada}")
        d["url"] = fuente["clasificaciones"]
    return d


def resultados_prueba(contenido, prueba):
    return None  # Ya vienen en la clasificación.
