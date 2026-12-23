"""Busca en las páginas oficiales de la RFME reglamentos que aún no estén en config/fuentes.json.

Uso: python -m importadores.reglamentos
Escribe una línea «NUEVO<tab>título<tab>url» por documento. No cambia ningún dato: el resumen de normas se revisa a mano.
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

from .red import ErrorFuente, pedir

RAIZ = Path(__file__).resolve().parent.parent
ENLACE = re.compile(r'<a\b[^>]*?\bhref="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.S | re.I)
REGLAMENTO = re.compile(r"regla|normativa|manual", re.I)


def documentos(pagina, base):
    """PDF de normas enlazados en la página: {url: título}."""
    out = {}
    for u, t in ENLACE.findall(pagina):
        u = urljoin(base, html.unescape(u))
        t = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split())
        if REGLAMENTO.search(t) or REGLAMENTO.search(u.rsplit("/", 1)[-1]):
            out.setdefault(u, t or u.rsplit("/", 1)[-1])
    return out


def nuevos(config, leer=pedir):
    vistos = {r["url"] for r in config["reglamentos"]}
    out = {}
    for web in dict.fromkeys(c["web"] for c in config["campeonatos"] if c["fuente"] == "rfme"):
        d = documentos(leer(web).decode("utf-8", "replace"), web)
        if not d:
            raise ErrorFuente(f"{web}: no se encuentra ningún reglamento; puede haber cambiado la página")
        out |= {u: t for u, t in d.items() if u not in vistos}
    return out


def main():
    try:
        l = nuevos(json.loads((RAIZ / "config/fuentes.json").read_text(encoding="utf-8")))
    except ErrorFuente as e:
        print(f"ERROR reglamentos: {e}")
        return 1
    for u, t in l.items():
        print(f"NUEVO\t{t}\t{u}")
    if not l:
        print("Sin reglamentos nuevos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
