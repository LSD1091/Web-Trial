"""Identidad de los pilotos: solo se unen nombres idénticos o alias confirmados a mano."""
import collections
import difflib

from .almacen import RAIZ, leer_csv
from .texto import huella_piloto, slug


class Pilotos:
    def __init__(self):
        filas = leer_csv(RAIZ / "manual/alias_pilotos.csv")
        self.alias = {slug(a["nombre_publicado"]): slug(a["nombre_correcto"]) for a in filas}
        self.nombres = {slug(a["nombre_correcto"]): a["nombre_correcto"] for a in filas}
        self.ocultos = {o["huella"].lower() for o in leer_csv(RAIZ / "manual/ocultos.csv")}

    def aplicar(self, filas):
        """Asigna piloto_id según el nombre publicado y retira el de quien haya pedido no aparecer."""
        for f in filas:
            pid = slug(f["piloto"])
            h = huella_piloto(self.alias.get(pid, pid))
            if h in self.ocultos:
                pid, f["piloto"], f["club"] = f"oculto-{h[:10]}", "Piloto oculto", ""
            f["piloto_id"] = pid
        return filas

    def unir(self, filas):
        """Aplica los alias al publicar. publicado_id conserva la identidad de la fuente: una general puede traer a alguien en dos filas."""
        for f in filas:
            f["publicado_id"] = f["piloto_id"]
            f["piloto_id"] = pid = self.alias.get(f["piloto_id"], f["piloto_id"])
            if pid in self.nombres and "piloto" in f:
                if slug(f["piloto"]) != pid:
                    f["nombre_publicado"] = f["piloto"]
                f["piloto"] = self.nombres[pid]

    def unidos(self):
        return {a: b for a, b in self.alias.items() if a != b and huella_piloto(b) not in self.ocultos}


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
