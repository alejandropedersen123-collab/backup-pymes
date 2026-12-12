"""Pruebas con carpetas temporales. Requieren la CLI real de Kopia."""
import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backup


class Ensayo(unittest.TestCase):
    def setUp(self):
        if os.environ.get("SIMULAR_DEFENDER_EN_TESTS") == "1":
            self.enterContext(patch("backup.analizar"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.origen = base / "Mi despacho"
        self.origen.mkdir()
        self.archivo = self.origen / "Año 2026.txt"
        self.archivo.write_bytes(b"primera version")
        self.repo = base / "Disco externo"
        self.plan = base / "plan.json"
        self.destino = base / "Recuperado"
        self.clave = secrets.token_urlsafe(24)

    def iniciar(self):
        backup.iniciar(self.origen, self.repo, self.plan, self.clave)

    def test_dos_viernes_y_recuperacion_sin_plan(self):
        self.iniciar()
        self.assertNotIn(self.clave, self.plan.read_text(encoding="utf-8"))
        primera = backup.copiar(self.plan, self.clave)
        self.archivo.write_bytes(b"nuevo contenido de la semana")
        otro = self.repo.rename(self.repo.with_name("Otra letra"))
        segunda = backup.copiar(self.plan, self.clave, otro)
        self.plan.unlink()
        ids = {c["id"] for c in backup.listar(otro, self.clave)}
        self.assertEqual(ids, {primera, segunda})
        backup.recuperar(otro, self.clave, primera, self.destino)
        self.assertEqual((self.destino / self.archivo.name).read_bytes(), b"primera version")
        self.assertEqual(self.archivo.read_bytes(), b"nuevo contenido de la semana")

    def test_rechaza_destino_existente(self):
        self.iniciar()
        copia = backup.copiar(self.plan, self.clave)
        with self.assertRaises(ValueError):
            backup.recuperar(self.repo, self.clave, copia, self.origen)
        self.assertEqual(self.archivo.read_bytes(), b"primera version")

    def test_subcarpetas_duplicados_y_archivo_vacio(self):
        sub = self.origen / "2026"
        sub.mkdir()
        (sub / "copia.txt").write_bytes(self.archivo.read_bytes())
        (sub / "vacio.txt").touch()
        self.iniciar()
        copia = backup.copiar(self.plan, self.clave)
        backup.recuperar(self.repo, self.clave, copia, self.destino)
        self.assertEqual((self.destino / "2026" / "copia.txt").read_bytes(), self.archivo.read_bytes())
        self.assertEqual((self.destino / "2026" / "vacio.txt").read_bytes(), b"")

    def test_carpeta_vacia_no_da_exito(self):
        self.archivo.unlink()
        self.iniciar()
        with self.assertRaises((ValueError, RuntimeError)):
            backup.copiar(self.plan, self.clave)

    def test_no_acepta_exclusiones_silenciosas(self):
        (self.origen / ".kopiaignore").write_text("*.txt\n", encoding="utf-8")
        (self.origen / "incluido.csv").write_bytes(b"datos")
        self.iniciar()
        with self.assertRaises(ValueError):
            backup.copiar(self.plan, self.clave)

    def test_disco_incorrecto_con_la_misma_clave(self):
        self.iniciar()
        otro = self.repo.with_name("otro")
        backup.iniciar(self.origen, otro, self.plan.with_name("otro.json"), self.clave)
        with self.assertRaisesRegex(ValueError, "identificador"):
            backup.copiar(self.plan, self.clave, otro)
        self.assertFalse(backup.listar(otro, self.clave))

    def test_sin_disco_no_crea_repositorio(self):
        self.iniciar()
        self.repo.rename(self.repo.with_name("desconectado"))
        with self.assertRaises(ValueError):
            backup.copiar(self.plan, self.clave)
        self.assertFalse(self.repo.exists())

    def test_clave_erronea_no_da_exito(self):
        self.iniciar()
        with self.assertRaises(RuntimeError):
            backup.copiar(self.plan, secrets.token_urlsafe(24))

    def test_no_inicializa_en_el_origen_o_en_carpeta_existente(self):
        for ruta in (self.origen / "copia", self.origen, self.origen.parent):
            with self.assertRaises(ValueError):
                backup.iniciar(self.origen, ruta, self.plan, self.clave)
        self.assertFalse(self.plan.exists())

    def test_rechaza_resultado_incompleto_o_con_errores(self):
        for cambio in ({"incomplete": "checkpoint"}, {"stats": {"errorCount": 1}},
                       {"stats": {"ignoredErrorCount": 1}}, {"stats": {"fileCount": 0}}):
            with self.assertRaises(ValueError):
                backup.validar({"stats": {"fileCount": 1}, **cambio})

    def test_rechaza_verificacion_parcial_o_ambigua(self):
        for salida in ({}, {"errorCount": 1}, {"errorCount": 0, "stats": {"readFileCount": 0}}):
            with self.assertRaises(ValueError):
                backup.comprobar_lectura(json.dumps(salida))


if __name__ == "__main__":
    unittest.main(verbosity=2)
