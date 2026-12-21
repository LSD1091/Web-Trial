"""Lectura común de la plataforma Podium (la usan las webs de la RFME y la FARAM).

De la ficha solo se toman campos deportivos. Teléfonos, correos, licencias y listas
de inscritos llegan en la misma respuesta y se descartan aquí.
"""
import datetime as dt
import html
import re

from .red import ErrorFuente, pedir, pedir_json
from .texto import limpiar


class SinRespuesta(ErrorFuente):
    """La web contesta vacío: suele ser saturación, no un cambio de formato."""


_EVENTO = re.compile(
    r"\{\s*id: '(\d+)',\s*title: \"((?:[^\"\\]|\\.)*)\",\s*clubId: '(\d*)',\s*provaDataBaixa: '([^']*)',"
    r"\s*campionatId: '(\d+)',\s*modalitatId: '(\d+)',\s*start: '(\d{4}-\d\d-\d\d)[^']*',\s*end: '(\d{4}-\d\d-\d\d)", re.S)


def leer_calendario(pagina):
    eventos = [dict(id=m[1], titulo=limpiar(m[2]), club=m[3], baja=m[4], campeonato=m[5], inicio=m[7], fin=m[8])
               for m in _EVENTO.finditer(pagina)]
    if not eventos:
        raise ErrorFuente("El calendario no contiene pruebas reconocibles: ¿ha cambiado el formato?")
    return eventos


def leer_campeonatos(pagina):
    """Opciones del desplegable: {id: '2026 - Trial - ...'} (solo la FARAM lo tiene)."""
    return {i: html.unescape(n).strip() for i, n in re.findall(r'<option value="(\d+)">([^<]+)', pagina)}


def descargar_calendario(fuente):
    return pedir(fuente["calendario"]).decode("utf-8", "replace")


def _fecha(s):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", s or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def ficha(fuente, evento):
    try:
        r = pedir_json(fuente["ajax"], {"action": "provaData", "ProvaId": evento["id"], "ClubId": evento["club"]})
    except ErrorFuente as e:  # Un fallo en una ficha no debe frenar el resto del campeonato.
        raise SinRespuesta(str(e)) from e
    if r is None:
        raise SinRespuesta(f"la ficha de la prueba {evento['id']} llega vacía")
    if not isinstance(r, dict) or not isinstance(r.get("prova"), dict):
        raise ErrorFuente(f"Ficha de la prueba {evento['id']} con formato inesperado")
    p = r["prova"]
    org = r.get("organitzador") or {}
    abierta = str(p.get("ProvaWebInscripcio")) == "1"
    return {
        "inicio": _fecha(p.get("ProvaDataInici")) or evento["inicio"],
        "fin": _fecha(p.get("ProvaDataFi")) or evento["fin"],
        "organizador": limpiar(org.get("ClubNom")),
        "horario_texto": limpiar(p.get("ProvaRPHorari")),
        "inscripcion_desde": _fecha(p.get("ProvaDataInscripcioOberta")) if abierta else "",
        "inscripcion_hasta": _fecha(p.get("ProvaDataInscripcioTancaReal")) if abierta else "",
        "cartel_url": p.get("Cartel") or "",
        "horarios_url": p.get("Horari") or "",
        "resultados_url": p.get("ClassificacioProva") or "",
    }


def estado(evento, titulo, hoy=None):
    t = titulo.upper()
    if evento["baja"] or "SUSPENDID" in t or "CANCELAD" in t or "ANULAD" in t:
        return "suspendida"
    if "APLAZAD" in t:
        return "aplazada"
    if "PENDIENTE DE CONFIRM" in t:
        return "por_confirmar"
    hoy = hoy or dt.date.today().isoformat()
    return "finalizada" if evento["fin"] < hoy else "prevista"
