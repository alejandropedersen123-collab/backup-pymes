"""Casos de regresión de la copia semanal. Todos los datos son ficticios."""
import contextlib
import io
import json
import os
import secrets
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import backup
import equipo


class Entorno(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.origen = self.base / "origen"
        self.origen.mkdir()
        self.archivo = self.origen / "A.txt"
        self.archivo.write_bytes(b"uno")
        self.repo = self.base / "disco"
        self.plan = self.base / "plan.json"
        self.clave = secrets.token_urlsafe(24)


class Antivirus(Entorno):
    def test_plataforma_mas_reciente_y_alternativa(self):
        plataformas = self.base / "plataformas"
        fijo = self.base / "MpCmdRun.exe"
        with self.assertRaises(RuntimeError):
            equipo.localizar(plataformas, fijo)
        fijo.touch()
        self.assertEqual(equipo.localizar(plataformas, fijo), fijo)
        for version in ("4.18.9.0-0", "4.18.10.0-0", "invalida"):
            carpeta = plataformas / version
            carpeta.mkdir(parents=True)
            (carpeta / fijo.name).touch()
        self.assertEqual(equipo.localizar(plataformas, fijo).parent.name, "4.18.10.0-0")

    @patch("equipo.defender", return_value=Path("MpCmdRun.exe"))
    @patch("equipo.subprocess.run")
    def test_argumentos_y_codigos(self, ejecutar, _):
        ejecutar.return_value.returncode = 0
        equipo.analizar(self.origen, eco=True)
        args = ejecutar.call_args.args[0]
        self.assertIn("-DisableRemediation", args)
        self.assertIn("-CpuThrottling", args)
        self.assertEqual(args[args.index("-File") + 1], str(self.origen))
        self.assertEqual(args[args.index("-ScanType") + 1], "3")
        for codigo in (2, 1, 123):
            ejecutar.return_value.returncode = codigo
            with self.assertRaises(equipo.AnalisisFallido):
                equipo.analizar(self.origen)
        for fallo in (subprocess.TimeoutExpired("mp", 30), PermissionError()):
            ejecutar.side_effect = fallo
            with self.assertRaises(equipo.AnalisisFallido):
                equipo.analizar(self.origen)

    def test_deteccion_bloquea_antes_de_crear(self):
        with patch("backup.analizar", side_effect=equipo.AnalisisFallido("alerta")), \
             patch("backup.sesion") as sesion:
            self.repo.mkdir()
            self.plan.write_text(json.dumps(dict(origen=str(self.origen), repo=str(self.repo), id="b"*64)))
            with self.assertRaises(equipo.AnalisisFallido):
                backup.copiar(self.plan, self.clave)
            sesion.assert_not_called()

    def test_cambio_durante_analisis_mismo_tamano(self):
        def modificar(*args, **kwargs):
            self.archivo.write_bytes(b"dos")
            os.utime(self.archivo, (1600000000, 1600000000))

        with patch("backup.analizar", side_effect=modificar):
            with self.assertRaisesRegex(ValueError, "camb"):
                backup.revisar(self.origen)


class Controles(Entorno):
    def test_comprobar_lectura_valida_el_total(self):
        resumen = {"errorCount": 0, "stats": {"readFileCount": 1, "expectedTotalFileCount": 2}}
        with self.assertRaises(ValueError):
            backup.comprobar_lectura(json.dumps(resumen), 4)
        backup.comprobar_lectura(json.dumps(resumen), 2)

    def test_descarta_manifiesto_distinto(self):
        with self.assertRaises(ValueError):
            backup.buscar(lambda *a: "// id: otro\n// label type:snapshot\n{}", "a" * 32)

    def test_rechaza_destino_temporal_en_repositorio(self):
        self.repo.mkdir()
        with self.assertRaises(ValueError):
            backup.simular(self.repo, self.clave, "0" * 32, self.repo)

    def test_informe_listar_no_incluye_ruta(self):
        codigo = "a" * 32
        copia = {"id": codigo, "source": {"path": "privado"}, "startTime": "2026-03-01T10:00:00Z",
                 "rootEntry": {"summ": {"files": 4, "size": 20}}}
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), patch("getpass.getpass", return_value=self.clave), \
             patch("sys.stdin.isatty", return_value=True), patch("backup.listar", return_value=[copia]):
            backup.main(["listar", str(self.repo), "--json", "--limite", "1"])
        self.assertEqual(json.loads(salida.getvalue())[0]["id"], codigo)
        self.assertNotIn("privado", salida.getvalue())

    def test_datos_de_medicion(self):
        import medir
        carpeta = self.base / "medir"
        medir.generar(carpeta)
        info = backup.inventario(carpeta)
        self.assertEqual((info.archivos, info.bytes), (1024, 64 * 1024**2))
        with self.assertRaises(FileExistsError):
            medir.generar(carpeta)

    def test_trabajadores(self):
        for cpu, esperado in ((None, 1), (1, 1), (2, 1), (4, 2), (64, 4)):
            with patch("equipo.os.cpu_count", return_value=cpu):
                self.assertEqual(equipo.hilos(), esperado)
                self.assertEqual(equipo.hilos(eco=True), 1)
        for n in (0, 9):
            with self.assertRaises(ValueError):
                equipo.hilos(n)
        self.assertEqual(equipo.hilos(3), 3)

    def test_plan_mal_formado(self):
        for datos in ([], {}, {"origen": "relativo", "id": "123", "repo": "otra"}):
            self.plan.write_text(json.dumps(datos))
            with self.assertRaises(ValueError):
                backup.leer_plan(self.plan)

    def test_espacio_y_estimacion(self):
        with patch("backup.shutil.disk_usage", return_value=Mock(free=2)):
            with self.assertRaisesRegex(ValueError, "espacio"):
                backup.espacio(self.origen, 3)
        info = backup.inventario(self.origen)
        self.assertEqual((info.archivos, info.bytes, info.mayor), (1, 3, 3))

    def test_doble_ejecucion(self):
        with equipo.bloqueo(self.plan):
            with self.assertRaises(RuntimeError):
                with equipo.bloqueo(self.plan):
                    self.fail("Se consiguió dos veces el mismo bloqueo")
        with equipo.bloqueo(self.plan):
            pass

    def test_id_invalido(self):
        llamada = Mock()
        for codigo in ("--help", "../repo", "", "a"*31):
            with self.assertRaises(ValueError):
                backup.buscar(llamada, codigo)
        llamada.assert_not_called()

    def test_validacion_de_resumen(self):
        for datos in ({"numFailed": 1}, {"symlinks": 1}, {"files": 0}, {"size": -1}):
            copia = {"rootEntry": {"summ": {"files": 1, "size": 0, **datos}}, "stats": {}}
            with self.assertRaises(ValueError):
                backup.validar(copia)

    def test_vista_previa_sin_clave(self):
        self.repo.mkdir()
        self.plan.write_text(json.dumps(dict(origen=str(self.origen), repo=str(self.repo), id="a"*64)))
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), patch("getpass.getpass", side_effect=AssertionError):
            backup.main(["--plan", str(self.plan), "prever", "--json"])
        vista = json.loads(salida.getvalue())
        self.assertEqual(vista["archivos"], 1)
        self.assertNotIn(str(self.origen), salida.getvalue())

    def test_listado_limitado_por_fecha(self):
        ejemplos = [{"startTime": f"2026-03-0{d}T12:00:00Z"} for d in (1, 3, 2)]
        self.assertEqual(backup.filtrar(ejemplos, "2026-03-02", 1), [ejemplos[1]])
        self.assertEqual(backup.filtrar(ejemplos, "2026-03-04", None), [])


class Integracion(Entorno):
    def test_incrementales_simulacro_y_bloqueo_al_recuperar(self):
        backup.iniciar(self.origen, self.repo, self.plan, self.clave)
        (self.origen / "B.txt").write_bytes(b"dos")
        with patch("backup.analizar") as escanear:
            for cambio in (0, 0, 1):
                if cambio:
                    self.archivo.write_bytes(b"siguiente")
                datos = {}
                codigo = backup.copiar(self.plan, self.clave, informe=datos, trabajos=1)
                self.assertEqual(datos["archivos"], 2)
                self.assertEqual(datos["verificacion"], "completa")
                self.assertNotIn(self.clave, json.dumps(datos))
                if cambio:
                    self.assertEqual(datos["reutilizados"], 1)
            self.assertEqual(escanear.call_count, 3)
            backup.verificar(self.repo, self.clave, codigo)
            destino = self.base / "destino"
            escanear.side_effect = equipo.AnalisisFallido("detección simulada")
            with self.assertRaises(equipo.AnalisisFallido):
                backup.recuperar(self.repo, self.clave, codigo, destino)
            self.assertFalse(destino.exists())
            self.assertFalse(list(self.base.glob(".recuperando-*")))
            escanear.side_effect = None
            informe = backup.simular(self.repo, self.clave, codigo, self.base)
            self.assertEqual(informe["archivos"], 2)
            self.assertFalse(list(self.base.glob(".simulacro-*")))


if __name__ == "__main__":
    unittest.main()
