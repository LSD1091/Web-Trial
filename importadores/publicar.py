"""Une lo importado con lo manual, aplica correcciones y genera los JSON que leerá la web."""
import collections
import datetime as dt

from . import mundial
from .almacen import COLUMNAS, RAIZ, clave, escribir_csv, escribir_json, leer_csv, leer_edicion, leer_json
from .pilotos import Pilotos, dudosos
from .texto import slug

TABLAS_MANUALES = ("pruebas", "clasificaciones", "puntos", "resultados")


def anadir_manual(edicion, tablas, avisos):
    pil = Pilotos()
    for t in TABLAS_MANUALES:
        filas = [f for f in leer_csv(RAIZ / f"manual/{t}.csv") if f.get("edicion") == edicion]
        if t != "pruebas":
            filas = pil.aplicar(filas)
        hay = {clave(t, f) for f in tablas[t]}
        for f in filas:
            if clave(t, f) in hay:
                avisos.append(f"{edicion}: la fila manual de {t} {clave(t, f)} ya viene de la fuente; se usa la importada")
                continue
            if t == "pruebas":
                f["vigente"] = f.get("vigente") or "1"
                gemela = [p["nombre"] for p in tablas[t] if f["inicio"] and p["inicio"] == f["inicio"]]
                if gemela:
                    avisos.append(f"{edicion}: la prueba manual «{f['nombre']}» coincide en fecha con «{gemela[0]}»; ¿sobra?")
            tablas[t].append({c: f.get(c, "") for c in COLUMNAS[t]} | {"manual": "1"})


def corregir(edicion, tablas, avisos):
    for c in leer_csv(RAIZ / "manual/correcciones.csv"):
        if c.get("edicion") != edicion or c.get("activa", "1") == "0":
            continue
        donde = f"{edicion}: corrección de {c['tabla']} [{c['clave']}] {c['campo']}"
        if c["tabla"] not in COLUMNAS or c["campo"] not in COLUMNAS[c["tabla"]]:
            avisos.append(f"{donde}: tabla o campo inexistente")
            continue
        cond = dict(x.split("=", 1) for x in c["clave"].split("|") if "=" in x)
        filas = [f for f in tablas[c["tabla"]] if cond and all(f.get(k) == v for k, v in cond.items())]
        if len(filas) != 1:
            avisos.append(f"{donde}: coincide con {len(filas)} filas; no se aplica")
            continue
        f = filas[0]
        if c["campo"] not in f:
            avisos.append(f"{donde}: ese dato no existe aquí; no se aplica")
            continue
        if f[c["campo"]] == c["valor"]:
            avisos.append(f"{donde}: la fuente ya publica ese valor; se puede retirar")
        elif f[c["campo"]] != c.get("valor_importado", ""):
            avisos.append(f"{donde}: la fuente ahora dice «{f[c['campo']]}» y antes «{c.get('valor_importado', '')}»; se mantiene la corrección, revísala")
        f[c["campo"]] = c["valor"]
        f.setdefault("corregido", []).append(c["campo"])


def _orden(f):
    p = f.get("posicion", "")
    return (int(p) if p.isdigit() else 9999, f.get("piloto", ""))


def publicar(config):
    avisos, indice, nombres, pil = [], [], {}, Pilotos()
    est = leer_json(RAIZ / "datos/estado.json", {})
    amb = {a["id"]: a for a in config["ambitos"]}
    for camp in config["campeonatos"]:
        for temporada in config["temporadas"]:
            ed = f"{camp['id']}-{temporada}"
            t = leer_edicion(ed)
            anadir_manual(ed, t, avisos)
            corregir(ed, t, avisos)
            for x in ("clasificaciones", "puntos", "resultados"):
                pil.unir(t[x])
            info = est.get(ed, {})
            for f in t["clasificaciones"] + t["resultados"]:
                nombres.setdefault(f["piloto_id"], (f["piloto"], set()))[1].add(f"{ed}:{f['categoria_id']}")
            conocidas = {c["categoria_id"] for c in t["categorias"]}
            for f in t["clasificaciones"] + t["resultados"]:  # Carga manual de una edición sin importar.
                if f["categoria_id"] not in conocidas:
                    conocidas.add(f["categoria_id"])
                    t["categorias"].append(dict(categoria_id=f["categoria_id"], nombre=f["categoria_id"], titulo="", nivel="", orden="99"))
            puntos = collections.defaultdict(list)
            for p in t["puntos"]:
                puntos[p["categoria_id"], p["publicado_id"]].append({k: p[k] for k in ("prueba_id", "jornada", "puntos", "incidencia")})
            for c in t["clasificaciones"]:
                c["pruebas"] = puntos[c["categoria_id"], c.pop("publicado_id")]
            for r in t["resultados"]:
                r.pop("vigente", None)
                r.pop("publicado_id")
            if camp.get("actas_con_fotos"):  # Hay menores: la web no enlaza actas con fotos de pilotos.
                for p in t["pruebas"]:
                    if p["resultados_url"]:
                        p["resultados_url"], p["acta_con_fotos"] = "", "1"
            datos = {
                "edicion": ed, "campeonato": camp["nombre"], "campeonato_id": camp["id"], "temporada": temporada, "ambito": camp["ambito"],
                "ambito_nombre": amb[camp["ambito"]]["nombre"], "federacion": amb[camp["ambito"]]["federacion"], "modalidad": camp["modalidad"],
                "web": camp["web"], "provisional": bool(info.get("clasificacion", {}).get("provisional")),
                "fuentes": {k: {x: v.get(x, "") for x in ("url", "comprobado", "cambiado")} for k, v in info.items() if isinstance(v, dict)},
                "categorias": sorted(t["categorias"], key=lambda c: int(c["orden"] or 99)),
                "pruebas": sorted((p for p in t["pruebas"] if p["vigente"] != "0"), key=lambda p: (p["inicio"] or "9999", p["nombre"])),
                "clasificaciones": sorted(t["clasificaciones"], key=lambda c: (c["categoria_id"],) + _orden(c)),
                "resultados": sorted(t["resultados"], key=lambda r: (r["prueba_id"], r["jornada"], r["categoria_id"]) + _orden(r)),
            }
            escribir_json(RAIZ / f"publicado/{ed}.json", datos)
            indice.append({k: datos[k] for k in ("edicion", "campeonato", "campeonato_id", "temporada", "ambito", "ambito_nombre", "federacion", "modalidad", "provisional", "web")}
                          | {"archivo": f"{ed}.json", "n_pruebas": len(datos["pruebas"]), "n_clasificados": len(datos["clasificaciones"]),
                             "categorias": [c["nombre"] for c in datos["categorias"]]})
    pares = dudosos(nombres)
    escribir_json(RAIZ / "publicado/indice.json", {"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "ediciones": indice, "mundial": mundial.publicar(config, est, corregir, avisos) if "mundial" in config else [],
                                                   "reglamentos": config.get("reglamentos", []), "unidos": pil.unidos(), "dudosos": [[slug(p["nombre_a"]), slug(p["nombre_b"])] for p in pares]})
    escribir_csv(RAIZ / "revision/pilotos_dudosos.csv", ["nombre_a", "nombre_b", "motivo", "aparece_a", "aparece_b"], pares)
    return avisos, len(pares)
