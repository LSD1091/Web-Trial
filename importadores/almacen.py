"""Lectura y escritura de los CSV. Una edición es una carpeta: datos/<campeonato>-<año>/."""
import csv
import io
import json
import os
import pathlib

RAIZ = pathlib.Path(os.environ.get("TRIAL_RAIZ") or pathlib.Path(__file__).resolve().parent.parent)

COLUMNAS = {
    "pruebas": ["prueba_id", "nombre", "localidad", "provincia", "latitud", "longitud", "precision", "inicio", "fin", "estado", "organizador",
                "horario_texto", "inscripcion_desde", "inscripcion_hasta", "cartel_url", "horarios_url", "resultados_url",
                "reglamento_url", "fuente_url", "vigente"],
    "categorias": ["categoria_id", "nombre", "titulo", "nivel", "orden"],
    "clasificaciones": ["categoria_id", "posicion", "piloto_id", "piloto", "club", "puntos", "puntos_publicados"],
    "puntos": ["categoria_id", "piloto_id", "prueba_id", "jornada", "puntos", "incidencia"],
    "resultados": ["prueba_id", "jornada", "categoria_id", "posicion", "piloto_id", "piloto", "club", "penalizacion", "incidencia"],
}
CLAVES = {
    "pruebas": ["prueba_id"], "categorias": ["categoria_id"], "clasificaciones": ["categoria_id", "piloto_id"],
    "puntos": ["categoria_id", "piloto_id", "prueba_id", "jornada"],
    "resultados": ["prueba_id", "jornada", "categoria_id", "piloto_id"],
}


def leer_csv(ruta):
    ruta = pathlib.Path(ruta)
    if not ruta.exists():
        return []
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        cab = f.readline()
        f.seek(0)
        sep = ";" if cab.count(";") > cab.count(",") else ","  # Excel en español guarda con punto y coma.
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f, delimiter=sep)
                if any((v or "").strip() for v in r.values() if isinstance(v, str))]


def escribir_texto(ruta, texto):
    """Escribe por sustitución: un fallo a medias nunca deja un archivo roto."""
    ruta = pathlib.Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists() and ruta.read_text(encoding="utf-8") == texto:
        return False
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)
    return True


def escribir_csv(ruta, columnas, filas):
    b = io.StringIO()
    w = csv.DictWriter(b, columnas, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows({c: f.get(c, "") for c in columnas} for f in filas)
    return escribir_texto(ruta, b.getvalue())


def escribir_json(ruta, datos):
    return escribir_texto(ruta, json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def leer_json(ruta, defecto):
    ruta = pathlib.Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto


def leer_edicion(edicion):
    return {t: leer_csv(RAIZ / "datos" / edicion / f"{t}.csv") for t in COLUMNAS}


def guardar_edicion(edicion, tablas):
    return [t for t, filas in tablas.items() if escribir_csv(RAIZ / "datos" / edicion / f"{t}.csv", COLUMNAS[t], filas)]


def clave(tabla, fila):
    return tuple(fila.get(c, "") for c in CLAVES[tabla])
