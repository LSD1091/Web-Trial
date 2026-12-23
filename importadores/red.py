"""Descargas educadas: pausa entre peticiones, reintentos y cliente genérico."""
import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import brotli

AGENTE = "Mozilla/5.0 (compatible; calendario-trial/1.0)"
PAUSA = 1.0
PAUSA_AJAX = 4.0  # La RFME deja de responder si se le pide deprisa.
ESPERA_VACIO = 25
_ultima = [0.0]


class ErrorFuente(Exception):
    """La fuente no responde o ha cambiado de formato."""


class SinRespuesta(ErrorFuente):
    """La fuente no contesta o no deja entrar; no dice nada de su formato."""


def descomprimir(b, modo):
    """Algunos servidores comprimen aunque no se les pida."""
    try:
        return brotli.decompress(b) if modo == "br" else gzip.decompress(b) if modo == "gzip" else b
    except (brotli.error, OSError, EOFError) as e:
        raise ErrorFuente(f"respuesta comprimida ilegible: {e}") from e


def pedir(url, datos=None, intentos=3, espera=40, pausa=None, cabeceras=None):
    cuerpo = urllib.parse.urlencode(datos).encode() if datos is not None else None
    error = None
    for i in range(intentos):
        time.sleep(max(0, _ultima[0] + (pausa or PAUSA) - time.monotonic()))
        try:
            req = urllib.request.Request(url, data=cuerpo, headers={"User-Agent": AGENTE} | (cabeceras or {}))
            with urllib.request.urlopen(req, timeout=espera) as r:
                return descomprimir(r.read(), r.headers.get("Content-Encoding"))
        except urllib.error.HTTPError as e:
            error = e
            if e.code in (401, 403, 404, 410):
                break  # No se insiste ante un bloqueo o una página inexistente.
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            error = e
        finally:
            _ultima[0] = time.monotonic()
        time.sleep(2 * (i + 1))
    caida = getattr(error, "code", 0) not in (404, 410)
    raise (SinRespuesta if caida else ErrorFuente)(f"{url}: {error}")


def pedir_json(url, datos):
    """None si la respuesta llega vacía también tras esperar una vez."""
    b = pedir(url, datos, pausa=PAUSA_AJAX)
    if not b.strip():
        time.sleep(ESPERA_VACIO)
        b = pedir(url, datos, pausa=PAUSA_AJAX)
    if not b.strip():
        return None
    try:
        return json.loads(b)
    except ValueError as e:
        raise ErrorFuente(f"{url} ({datos.get('action')}): la respuesta no es JSON") from e
