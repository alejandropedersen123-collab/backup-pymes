"""Mide tres copias locales con Defender real en un directorio temporal."""
import argparse
import json
import random
import secrets
import tempfile
from pathlib import Path

import backup


def generar(carpeta):
    carpeta.mkdir()
    aleatorio = random.Random(42)
    for grupo in range(16):
        sub = carpeta / str(grupo)
        sub.mkdir()
        for indice in range(64):
            (sub / f"{indice}.bin").write_bytes(aleatorio.randbytes(65536))


def medir(eco):
    with tempfile.TemporaryDirectory(prefix="medicion-pymes-") as tmp:
        base = Path(tmp)
        origen, plan = base / "origen", base / "plan.json"
        clave = secrets.token_urlsafe(24)
        generar(origen)
        backup.iniciar(origen, base / "disco", plan, clave)
        for prueba in ("primera", "sin cambios", "un cambio"):
            if prueba == "un cambio":
                (origen / "0" / "0.bin").write_bytes(b"X" * 65536)
            resultado = {"prueba": prueba}
            backup.copiar(plan, clave, informe=resultado, eco=eco)
            resultado.pop("id")
            print(json.dumps(resultado), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eco", action="store_true")
    medir(parser.parse_args().eco)
