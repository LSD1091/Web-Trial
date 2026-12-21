"""Normalización de textos. Nunca une nombres parecidos: solo coincidencias exactas."""
import hashlib
import html
import re
import unicodedata


def normalizar(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", " ", s).strip()


def slug(s):
    # "+" distingue TR-3 de TR-3+50.
    return normalizar((s or "").replace("+", " MAS ")).lower().replace(" ", "-")


def limpiar(s):
    """Quita etiquetas HTML y espacios sobrantes."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def nombre_natural(s):
    """'APELLIDOS, NOMBRE' -> 'NOMBRE APELLIDOS'."""
    s = limpiar(s)
    if s.count(",") == 1:
        ape, nom = (x.strip() for x in s.split(","))
        return f"{nom} {ape}".strip()
    return s


def huella_piloto(piloto_id):
    """Huella que se escribe en manual/ocultos.csv para no publicar el nombre."""
    return hashlib.sha256(piloto_id.encode()).hexdigest()


def numero(s):
    """Número tal como se publica: '20.0' -> '20', '7,5' -> '7.5'. None si no lo es."""
    s = str(s if s is not None else "").strip().replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    f = float(s)
    return str(int(f)) if f == int(f) else str(f)
