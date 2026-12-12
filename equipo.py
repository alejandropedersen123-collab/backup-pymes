"""Recursos locales, exclusión de ejecuciones simultáneas y análisis de Defender."""
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path


class AnalisisFallido(RuntimeError):
    """El análisis ha detectado una incidencia o no se ha podido completar."""


def hilos(numero=None, eco=False):
    if numero is not None and not 1 <= numero <= 8:
        raise ValueError("Elige entre 1 y 8 trabajadores.")
    if eco:
        return 1
    return numero or min(4, max(1, (os.cpu_count() or 1) // 2))


@contextmanager
def bloqueo(plan):
    """El sistema libera el bloqueo al cerrar el proceso, incluso si se interrumpe."""
    import msvcrt

    with plan.with_suffix(plan.suffix + ".lock").open("a+b") as archivo:
        archivo.seek(0)
        try:
            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError("No se pudo bloquear el plan. ¿Hay otra copia en marcha?") from error
        yield


def localizar(plataformas, fijo):
    candidatos = []
    if plataformas.is_dir():
        for carpeta in plataformas.iterdir():
            if re.fullmatch(r"\d+\.\d+\.\d+\.\d+-\d+", carpeta.name):
                version = tuple(map(int, re.split("[.-]", carpeta.name)))
                candidatos.append((version, carpeta / "MpCmdRun.exe"))
    for _, ruta in sorted(candidatos, reverse=True):
        if ruta.is_file():
            return ruta
    if fijo.is_file():
        return fijo
    raise AnalisisFallido("Microsoft Defender no está disponible. Comprueba su instalación.")


def defender():
    if os.name != "nt":
        raise AnalisisFallido("Se requiere Windows con Microsoft Defender activo.")
    datos = Path(os.environ["ProgramData"]) / "Microsoft" / "Windows Defender" / "Platform"
    programas = Path(os.environ.get("ProgramW6432") or os.environ["ProgramFiles"])
    return localizar(datos, programas / "Windows Defender" / "MpCmdRun.exe")


def analizar(carpeta, eco=False):
    """Pide una exploración personalizada sin acciones automáticas de esta orden."""
    try:
        cmd = [str(defender()), "-Scan", "-ScanType", "3", "-File", str(carpeta),
               "-DisableRemediation"]
        if eco:
            cmd.append("-CpuThrottling")
        resultado = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=24 * 3600)
    except subprocess.TimeoutExpired as error:
        raise AnalisisFallido("Defender superó el plazo de 24 horas. Revisa su estado.") from error
    except OSError as error:
        raise AnalisisFallido("Defender no pudo ejecutarse. Revisa instalación y permisos.") from error
    if resultado.returncode:
        # Con -DisableRemediation el detalle puede aparecer solo en la consola.
        detalle = resultado.stdout + resultado.stderr
        motivo = ("posible amenaza o error de análisis" if resultado.returncode == 2
                  else "análisis no completado")
        texto = detalle.decode("utf-8", errors="replace")[-2000:] if isinstance(detalle, bytes) else ""
        raise AnalisisFallido(f"Defender ({resultado.returncode}): {motivo}. "
                              f"No abras los archivos. Revisa el equipo.\n{texto.strip()}")
