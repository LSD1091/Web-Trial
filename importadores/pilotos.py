"""Identidad de los pilotos: solo se unen nombres idénticos o alias confirmados a mano."""
import collections
import difflib

from .almacen import RAIZ, leer_csv
from .texto import huella_piloto, normalizar, slug


class Pilotos:
    def __init__(self):
        self.alias = {normalizar(a["nombre_publicado"]): slug(a["nombre_correcto"]) for a in leer_csv(RAIZ / "manual/alias_pilotos.csv")}
        self.ocultos = {o["huella"].lower() for o in leer_csv(RAIZ / "manual/ocultos.csv")}

    def aplicar(self, filas):
        """Asigna piloto_id y retira el nombre de quien haya pedido no aparecer."""
        for f in filas:
            pid = self.alias.get(normalizar(f["piloto"])) or slug(f["piloto"])
            h = huella_piloto(pid)
            if h in self.ocultos:
                pid, f["piloto"], f["club"] = f"oculto-{h[:10]}", "Piloto oculto", ""
            f["piloto_id"] = pid
        return filas


def dudosos(nombres):
    """Parejas de nombres parecidos entre sí, para revisar. nombres: {piloto_id: (nombre, contextos)}."""
    ids = sorted(i for i in nombres if not i.startswith("oculto-"))
    tk = {i: collections.Counter(i.split("-")) for i in ids}
    out = []
    for n, a in enumerate(ids):
        for b in ids[n + 1:]:
            sa, sb = tk[a], tk[b]
            if len(set(sa) & set(sb)) < 2:
                continue
            if sa == sb:
                motivo = "mismas palabras en otro orden"
            elif sa <= sb or sb <= sa:
                motivo = "falta un nombre o apellido"
            elif difflib.SequenceMatcher(None, a, b).ratio() >= 0.88:
                motivo = "grafía parecida"
            else:
                continue
            out.append(dict(nombre_a=nombres[a][0], nombre_b=nombres[b][0], motivo=motivo,
                            aparece_a=" / ".join(sorted(nombres[a][1])), aparece_b=" / ".join(sorted(nombres[b][1]))))
    return out
