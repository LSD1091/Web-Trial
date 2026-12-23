"""Pruebas con datos inventados: no se guardan aquí documentos oficiales ni nombres reales."""
import copy
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from importadores import __main__ as cli  # noqa: E402
from importadores import almacen, faram, pilotos, podium, publicar, reglamentos, rfme, validar  # noqa: E402
from importadores.red import ErrorFuente  # noqa: E402
from importadores.texto import huella_piloto, nombre_natural, numero, slug  # noqa: E402

CONFIG = json.loads((RAIZ / "config/fuentes.json").read_text(encoding="utf-8"))
CAMP = {c["id"]: c for c in CONFIG["campeonatos"]}


def evento(i, titulo, inicio, fin=None, camp="50"):
    return f"""{{ id: '{i}', title: " {titulo}", clubId: '7', provaDataBaixa: '', campionatId: '{camp}', modalitatId: '1',
      start: '{inicio}T00:00:00', end: '{fin or inicio}T00:01:00', }},"""


CAL = (evento(1, "Campeonato de España de Trial - PUEBLO UNO - León (SÁBADO)", "2026-03-07")
       + evento(2, "Campeonato de España de Trial - PUEBLO DOS - Jaén", "2026-04-11", "2026-04-12")
       + evento(3, "FIM Campeonato del Mundo de Trial - OTRO", "2026-05-01", camp="99"))


def palmares(personas):
    """personas: [(nombre, ape1, ape2, categoria, [puntos por prueba])]"""
    pal, prov = [], {1: [], 2: []}
    for pos, (n, a, b, cat, pts) in enumerate(personas, 1):
        f = {"FederatNom": n, "FederatCognom1": a, "FederatCognom2": b}
        filas = []
        for i, x in enumerate(pts, 1):
            base = {"PalmaresProvaPunts": f"{x}.0", "PalmaresProvaPosicio": str(pos), "PalmaresProvaVoltaRapida": "12",
                    "CampionatCategoriaId": cat, "tipus_palmares": {"TipusPalmaresDesc": "Carrera"}}
            filas.append(base | {"prova": {"ProvaId": i}})
            prov[i].append(base | {"federat": f})
        pal.append({"PalmaresCampionatPunts": f"{sum(pts)}.0", "PalmaresCampionatPosicio": str(pos), "federat": f,
                    "campionat_categoria": {"CampionatCategoriaId": cat, "CampionatCategoriaDesc": cat}, "palmares_prova": filas})
    return {"campionat": {"CampionatAny": "2026"}, "palmares": pal, "proves": [{"ProvaId": i, "palmares_prova": v} for i, v in prov.items()]}


GENTE = [("Ana", "Inventada", "Uno", "TR1", [20, 17]), ("Luis", "Inventado", "Dos", "TR1", [17, 15]), ("Eva", "Ficticia", "", "TR2", [20, 20])]


class Texto(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(nombre_natural("PÉREZ GIL, ANA"), "ANA PÉREZ GIL")
        self.assertNotEqual(slug("TR-3"), slug("TR-3+50"))
        self.assertEqual([numero("20.0"), numero("7,5"), numero("NT"), numero(None)], ["20", "7.5", None, None])

    def test_apellidos_en_otro_orden_no_se_unen(self):
        self.assertNotEqual(slug("Juan Gil Mora"), slug("Juan Mora Gil"))


class Calendario(unittest.TestCase):
    def test_filtra_campeonato_y_temporada(self):
        e = rfme.eventos(None, CAMP["es-trial"], 2026, CAL)
        self.assertEqual([x["id"] for x in e], ["1", "2"])
        self.assertEqual(rfme.lugar(e[0]["titulo"], CAMP["es-trial"]), "PUEBLO UNO")
        self.assertEqual(rfme.eventos(None, CAMP["es-trial"], 2027, CAL), [])

    def test_retirados_de_la_rfme(self):
        self.assertEqual([rfme._incidencia(v) for v in ("12", "0", "ret", "R", "RETIRADO", "NP", None, "DSQ")],
                         ["", "", "Retirado", "Retirado", "Retirado", "No participó", "Sin total publicado", "DSQ"])

    def test_formato_cambiado(self):
        with self.assertRaises(ErrorFuente):
            podium.leer_calendario("<html>rediseño</html>")

    def test_estados(self):
        e = {"baja": "", "fin": "2027-01-01"}
        self.assertEqual(podium.estado(e, "APLAZADO- Trial", "2026-12-01"), "aplazada")
        self.assertEqual(podium.estado(e, "Trial (Pendiente de confirmación)", "2026-12-01"), "por_confirmar")
        self.assertEqual(podium.estado(e, "Trial", "2026-12-01"), "prevista")
        self.assertEqual(podium.estado(e, "Trial", "2027-02-01"), "finalizada")

    def test_ficha_descarta_datos_personales(self):
        r = {"prova": {"ProvaDataInici": "07/03/2026", "ProvaDataFi": "07/03/2026", "ProvaRPTelefon": "600", "ProvaRPEmail": "a@b.c"},
             "organitzador": {"ClubNom": "MC X", "ClubTelefon1": "600"}, "inscripcions": [{"FederatNomComplet": "X", "LlicenciaNumero": "9"}]}
        with mock.patch.object(podium, "pedir_json", return_value=r):
            f = podium.ficha({"ajax": ""}, {"id": "1", "club": "7", "inicio": "", "fin": ""})
        self.assertNotIn("600", str(f))
        self.assertEqual((f["inicio"], f["organizador"]), ("2026-03-07", "MC X"))


class Columnas(unittest.TestCase):
    def test_general_de_aragon(self):
        def fila(*w):
            return [dict(text=t, x0=x, x1=x + 6, top=0) for t, x in w]
        filas = [fila(("TR-3+50", 130)), fila(("C.A.", 360), ("Uno", 400), ("Dos", 440)), fila(("PROVISIONAL", 130)),
                 fila(("1", 120), ("ANA", 135), ("GIL", 143), ("M.C.", 270), ("X", 278), ("20", 360), ("20", 440)),
                 fila(("2", 120), ("LUIS", 135), ("0", 360), ("NT", 400)), fila(("3", 120), ("0", 360))]
        with mock.patch.object(faram.pdfplumber, "open") as o, mock.patch.object(faram, "lineas", return_value=filas):
            o.return_value.__enter__.return_value.pages = [None]
            d = faram.leer_general(b"", [("a", "Trial Uno"), ("b", "Trial Dos")])
            self.assertEqual([(c["piloto"], c["club"], c["puntos"]) for c in d["clasificaciones"]], [("ANA GIL", "M.C. X", "20"), ("LUIS", "", "0")])
            self.assertEqual([(p["prueba_id"], p["puntos"], p["incidencia"]) for p in d["puntos"]], [("b", "20", ""), ("a", "", "NT")])
            self.assertTrue(d["provisional"])
            with self.assertRaises(ErrorFuente):
                faram.leer_general(b"", [("a", "Trial Uno")])


class Pilotos(unittest.TestCase):
    def test_dudosos(self):
        n = {slug(x): (x, {"e"}) for x in ("Ana Gil Mora", "Ana Gil Morra", "Ana Gil", "Ana Mora Gil", "Luis Paz Rey")}
        d = {(x["nombre_a"], x["nombre_b"]) for x in pilotos.dudosos(n)}
        self.assertIn(("Ana Gil", "Ana Gil Mora"), d)
        self.assertIn(("Ana Gil Mora", "Ana Gil Morra"), d)
        self.assertIn(("Ana Gil Mora", "Ana Mora Gil"), d)
        self.assertFalse(any("Luis Paz Rey" in x for x in d))


class Ciclo(unittest.TestCase):
    """Importación completa en una carpeta temporal, sin red."""

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        shutil.copytree(RAIZ / "config", self.dir / "config")
        (self.dir / "manual").mkdir()
        self.config = copy.deepcopy(CONFIG)
        self.config["campeonatos"], self.config["temporadas"] = [CAMP["es-trial"]], [2026]
        (self.dir / "config/fuentes.json").write_text(json.dumps(self.config), encoding="utf-8")
        for m in (almacen, pilotos, publicar, cli):
            p = mock.patch.object(m, "RAIZ", self.dir)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("builtins.print")
        self.salida = p.start()
        self.addCleanup(p.stop)

    def importar(self, gente=GENTE, cal=CAL, respuesta="datos"):
        ficha = {"inicio": "2026-03-07", "fin": "2026-03-07", "organizador": "MC X"}
        r = palmares(gente) if respuesta == "datos" else respuesta
        c = mock.Mock(return_value=cal) if isinstance(cal, str) else mock.Mock(side_effect=cal)
        with mock.patch.object(podium, "descargar_calendario", c), mock.patch.object(podium, "ficha", return_value=ficha), \
                mock.patch.object(rfme, "pedir_json", return_value=r):
            return cli.main([])

    def foto(self):
        return {str(p.relative_to(self.dir)): p.read_text() for p in (self.dir / "datos").rglob("*.csv")}

    def web(self):
        return json.loads((self.dir / "publicado/es-trial-2026.json").read_text())

    def textos(self):
        return " ".join(str(c.args) for c in self.salida.call_args_list)

    def test_repetir_no_duplica(self):
        self.assertEqual(self.importar(), 0)
        f = self.foto()
        self.assertEqual(self.importar(), 0)
        self.assertEqual(f, self.foto())
        self.assertEqual(len(self.web()["clasificaciones"]), 3)

    def test_fallos_conservan_lo_anterior(self):
        self.importar()
        f = self.foto()
        casos = [dict(cal=ErrorFuente("caída")), dict(cal="<html></html>"), dict(respuesta=None), dict(respuesta={"otra": 1}),
                 dict(gente=GENTE[:2]), dict(gente=GENTE + [GENTE[0]]), dict(respuesta={"palmares": [], "proves": []})]
        for c in casos:
            with self.subTest(str(c)[:50]):
                self.assertEqual(self.importar(**c), 1)
                self.assertEqual(f, self.foto())

    def test_correccion_sobrevive_y_avisa(self):
        self.importar()
        (self.dir / "manual/correcciones.csv").write_text(
            "edicion;tabla;clave;campo;valor_importado;valor;motivo;activa\n"
            "es-trial-2026;clasificaciones;categoria_id=tr1|piloto_id=luis-inventado-dos;puntos;32;35;acta;1\n", encoding="utf-8-sig")
        self.importar()
        c = next(x for x in self.web()["clasificaciones"] if x["piloto_id"] == "luis-inventado-dos")
        self.assertEqual((c["puntos"], c["corregido"]), ("35", ["puntos"]))
        self.salida.reset_mock()
        self.importar([GENTE[0], ("Luis", "Inventado", "Dos", "TR1", [17, 13]), GENTE[2]])
        self.assertIn("la fuente ahora dice", self.textos())
        self.assertEqual(next(x for x in self.web()["clasificaciones"] if x["piloto_id"] == "luis-inventado-dos")["puntos"], "35")

    def test_oculto_no_deja_rastro(self):
        (self.dir / "manual/ocultos.csv").write_text(f"huella,fecha\n{huella_piloto('eva-ficticia')},2026-12-21\n")
        self.importar()
        todo = " ".join(self.foto().values()) + json.dumps(self.web())
        self.assertNotIn("Ficticia", todo)
        self.assertNotIn("eva-ficticia", todo)
        self.assertIn("Piloto oculto", todo)

    def test_alias_confirmado_une(self):
        (self.dir / "manual/alias_pilotos.csv").write_text("nombre_publicado,nombre_correcto,motivo\nEva Ficticia,Eva Ficticia Gil,confirmado\n")
        self.importar()
        self.assertIn("eva-ficticia-gil", json.dumps(self.web()))

    def test_alias_no_mezcla_dos_filas_oficiales(self):
        self.importar([GENTE[0], ("Luis", "Inventado", "Dos", "TR1", [17, 13]), GENTE[2]])
        antes = {c["piloto_id"]: (c["puntos"], c["pruebas"]) for c in self.web()["clasificaciones"]}
        a, b = list(antes)[:2]
        (self.dir / "manual/alias_pilotos.csv").write_text(f"nombre_publicado,nombre_correcto,motivo\n{b.replace('-', ' ')},{a.replace('-', ' ')},confirmado\n")
        self.assertEqual(cli.main(["--sin-red"]), 0)
        filas = [c for c in self.web()["clasificaciones"] if c["piloto_id"] == a]
        self.assertEqual([(c["puntos"], c["pruebas"]) for c in filas], [antes[a], antes[b]])
        self.importar([GENTE[0], ("Luis", "Inventado", "Dos", "TR1", [17, 13]), GENTE[2]])
        self.assertEqual(sum(c["piloto_id"] == a for c in self.web()["clasificaciones"]), 2)

    def test_prueba_retirada_y_manual(self):
        self.importar()
        (self.dir / "manual/pruebas.csv").write_text("edicion,prueba_id,nombre,inicio,fin,estado\nes-trial-2026,m1,Manual,,,por_confirmar\n")
        solo = CAL.split("},", 1)[1]
        self.importar(cal=solo)
        self.assertIn("retiradas del calendario", self.textos())
        self.assertEqual([p["nombre"] for p in self.web()["pruebas"]][-1], "Manual")
        self.assertEqual({r["prueba_id"]: r["vigente"] for r in almacen.leer_edicion("es-trial-2026")["pruebas"]}, {"1": "0", "2": "1"})

    def test_descuadre_avisa_pero_guarda_el_oficial(self):
        r = palmares(GENTE)
        r["palmares"][0]["PalmaresCampionatPunts"] = "30.0"
        self.assertEqual(self.importar(respuesta=r), 0)
        self.assertIn("no coinciden con la suma", self.textos())
        self.assertEqual(next(x for x in self.web()["clasificaciones"] if x["piloto"].startswith("Ana"))["puntos"], "30")

    def test_temporada_vacia(self):
        self.config["temporadas"] = [2027]
        (self.dir / "config/fuentes.json").write_text(json.dumps(self.config), encoding="utf-8")
        self.assertEqual(self.importar(), 0)
        d = json.loads((self.dir / "publicado/es-trial-2027.json").read_text())
        self.assertEqual((d["pruebas"], d["clasificaciones"]), ([], []))


class Reglamentos(unittest.TestCase):
    CONFIG = {"campeonatos": [{"fuente": "rfme", "web": "https://x.es/a/"}, {"fuente": "faram", "web": "https://y.es/"}],
              "reglamentos": [{"url": "https://x.es/viejo-reglamento.pdf"}]}

    def leer(self, pagina):
        return lambda url: pagina.encode()

    def test_solo_avisa_de_los_nuevos(self):
        web = ('<a href="https://x.es/viejo-reglamento.pdf">Reglas 2026</a><a class="b" href="/2027/r.pdf" target="_blank"><b>Reglas de la  Competición</b> 2027</a>'
               '<a href="/2027/Normativa_2.pdf"></a><a href="/calendario.pdf">Calendario</a><a href="/reglas/">Reglas</a>')
        self.assertEqual(reglamentos.nuevos(self.CONFIG, self.leer(web)),
                         {"https://x.es/2027/r.pdf": "Reglas de la Competición 2027", "https://x.es/2027/Normativa_2.pdf": "Normativa_2.pdf"})

    def test_pagina_sin_reglamentos_es_un_fallo(self):
        with self.assertRaises(ErrorFuente):
            reglamentos.nuevos(self.CONFIG, self.leer("<p>En obras</p>"))


if __name__ == "__main__":
    unittest.main()
