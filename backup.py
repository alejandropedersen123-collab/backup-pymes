"""Backup Pymes · copia semanal con Kopia y comprobación de lectura."""
import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


def separar(a, b):
    if a == b or a in b.parents or b in a.parents:
        raise ValueError(f"Se necesitan ubicaciones separadas: {a} y {b}")


@contextmanager
def sesion(repo, clave, *, crear=False, lectura=False):
    """Cada sesión tiene configuración y caché propias y efímeras."""
    if not clave:
        raise ValueError("La contraseña está vacía.")
    if not crear and not repo.is_dir():
        raise ValueError("No se encuentra el repositorio. Revisa el disco y su letra.")
    exe = shutil.which("kopia")
    if not exe:
        raise ValueError("Instala la CLI de Kopia y comprueba 'kopia --version'.")
    with tempfile.TemporaryDirectory(prefix="backup-pymes-") as tmp:
        entorno = {k: v for k, v in os.environ.items() if not k.upper().startswith("KOPIA_")}
        entorno.update(KOPIA_PASSWORD=clave, KOPIA_CONFIG_PATH=str(Path(tmp) / "config"),
                       KOPIA_CACHE_DIRECTORY=str(Path(tmp) / "cache"),
                       KOPIA_LOG_DIR=tmp, KOPIA_CHECK_FOR_UPDATES="false")

        def ejecutar(*args):
            cmd = [exe, "--no-persist-credentials", "--no-progress", "--disable-file-logging"]
            if os.name == "nt":
                cmd.append("--no-use-credential-manager")
            resultado = subprocess.run([*cmd, *args], env=entorno, stdin=subprocess.DEVNULL,
                                       capture_output=True, encoding="utf-8", errors="replace")
            if resultado.returncode:
                raise RuntimeError(f"Kopia ({resultado.returncode}): {resultado.stderr.strip()}")
            return resultado.stdout

        if crear:
            ejecutar("repository", "create", "filesystem", "--path", str(repo))
        else:
            opciones = ["--readonly"] if lectura else []
            ejecutar("repository", "connect", "filesystem", "--path", str(repo),
                     "--no-enable-actions", *opciones)
        yield ejecutar


def identificador(ejecutar):
    valor = json.loads(ejecutar("repository", "status", "--json")).get("uniqueIDHex")
    if not valor:
        raise ValueError("Kopia no ha identificado el repositorio.")
    return valor


def iniciar(origen, repo, plan, clave):
    origen, repo, plan = origen.resolve(), repo.resolve(), plan.resolve()
    separar(origen, repo)
    separar(origen, plan)
    separar(repo, plan)
    if not origen.is_dir() or repo.exists() or plan.exists() or not repo.parent.is_dir():
        raise ValueError("Usa un origen existente y rutas nuevas para el repositorio y el plan. "
                         "La carpeta superior del repositorio debe existir.")
    if len(clave) < 12:
        raise ValueError("Elige una frase de contraseña de al menos 12 caracteres.")
    plan.parent.mkdir(parents=True, exist_ok=True)
    repo.mkdir()
    with sesion(repo, clave, crear=True) as ejecutar:
        datos = {"origen": str(origen), "repo": str(repo), "id": identificador(ejecutar)}
    with plan.open("x", encoding="utf-8") as archivo:
        json.dump(datos, archivo, indent=2, ensure_ascii=False)


def validar(copia):
    datos = copia.get("stats", {})
    if (copia.get("incomplete") or datos.get("errorCount") or datos.get("ignoredErrorCount")
            or datos.get("fileCount", 0) < 1 or copia.get("rootEntry", {}).get("summ", {}).get("numFailed")):
        raise ValueError("La copia está vacía, incompleta o tiene errores.")


def inventario(carpeta):
    cantidad = tamano = 0
    with os.scandir(carpeta) as entradas:
        for entrada in entradas:
            if entrada.is_symlink() or os.path.isjunction(entrada.path):
                raise ValueError(f"Revisa el enlace antes de copiar: {entrada.path}")
            if entrada.is_dir():
                n, total = inventario(entrada.path)
                cantidad += n
                tamano += total
            elif entrada.is_file():
                cantidad += 1
                tamano += entrada.stat().st_size
            else:
                raise ValueError(f"Tipo de archivo incompatible: {entrada.path}")
    return cantidad, tamano


def comprobar_lectura(salida):
    # Kopia emite líneas de progreso antes del resumen final en JSON.
    lineas = salida.strip().splitlines()
    resumen = json.loads(lineas[-1]) if lineas else {}
    datos = resumen.get("stats", {})
    # Kopia lee una sola vez cada objeto duplicado, aunque tenga varios nombres.
    if (resumen.get("errorCount") != 0 or datos.get("readFileCount", 0) < 1
            or datos.get("expectedTotalFileCount", 0) < 1):
        raise ValueError("Kopia no confirmó la lectura completa de la copia.")


def instantaneas(ejecutar):
    return json.loads(ejecutar("snapshot", "list", "--all", "--show-identical", "--json"))


def buscar(ejecutar, codigo):
    for copia in instantaneas(ejecutar):
        if copia["id"] == codigo:
            return copia
    raise ValueError("No se encontró esa versión completa. Comprueba el ID con listar.")


def copiar(plan, clave, repo=None):
    datos = json.loads(plan.read_text(encoding="utf-8"))
    origen = Path(datos["origen"]).resolve()
    repo = (repo or Path(datos["repo"])).resolve()
    separar(origen, repo)
    separar(origen, plan.resolve())
    if not origen.is_dir():
        raise ValueError("No se encuentra la carpeta de origen.")
    with sesion(repo, clave) as ejecutar:
        if identificador(ejecutar) != datos["id"]:
            raise ValueError("El identificador del repositorio no coincide con el plan.")
        if origen.stat().st_dev == repo.stat().st_dev:
            print("AVISO: origen y copia parecen compartir volumen. Úsalo solo para pruebas.",
                  file=sys.stderr)
        previsto = inventario(origen)
        if not previsto[0]:
            raise ValueError("El origen no contiene archivos.")
        resultado = json.loads(ejecutar("snapshot", "create", str(origen), "--fail-fast", "--json"))
        codigo = resultado["id"]
        copia = buscar(ejecutar, codigo)
        validar(copia)
        datos_copia = copia["stats"]
        if (datos_copia["fileCount"], datos_copia["totalSize"]) != previsto:
            raise ValueError("El recuento o tamaño difiere del origen. Revisa cambios y exclusiones.")
        print(f"Versión {codigo} · {copia['stats']['fileCount']} archivos. Comprobando lectura…")
    # Una sesión nueva obliga a releer el repositorio sin la caché de escritura.
    with sesion(repo, clave, lectura=True) as leer:
        if identificador(leer) != datos["id"]:
            raise ValueError("El disco cambió durante la comprobación.")
        comprobar_lectura(leer("snapshot", "verify", codigo, "--verify-files-percent=100", "--json"))
    return codigo


def listar(repo, clave):
    with sesion(repo.resolve(), clave, lectura=True) as ejecutar:
        return instantaneas(ejecutar)


def recuperar(repo, clave, codigo, destino):
    if os.path.lexists(destino):
        raise ValueError("Elige una carpeta nueva para no sobrescribir archivos.")
    repo, destino = repo.resolve(), destino.resolve()
    separar(repo, destino)
    if not destino.parent.is_dir():
        raise ValueError("La carpeta superior del destino debe existir.")
    with sesion(repo, clave, lectura=True) as ejecutar:
        copia = buscar(ejecutar, codigo)
        validar(copia)
        ejecutar("snapshot", "restore", copia["rootEntry"]["obj"], str(destino),
                 "--no-overwrite-files", "--no-overwrite-directories", "--no-overwrite-symlinks",
                 "--no-ignore-errors")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path.home() / ".backup-pymes" / "plan.json")
    acciones = parser.add_subparsers(dest="accion", required=True)
    nuevo = acciones.add_parser("iniciar", help="Prepara el disco externo una sola vez")
    nuevo.add_argument("origen", type=Path)
    nuevo.add_argument("repo", type=Path)
    semanal = acciones.add_parser("copiar", help="Crea y verifica la copia")
    semanal.add_argument("--repo", type=Path, help="Nueva ruta si cambió la letra del disco")
    acciones.add_parser("listar", help="Muestra las versiones").add_argument("repo", type=Path)
    restaurar = acciones.add_parser("recuperar", help="Restaura una versión en otra carpeta")
    restaurar.add_argument("repo", type=Path)
    restaurar.add_argument("id")
    restaurar.add_argument("destino", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise ValueError("Usa una terminal interactiva para proteger la contraseña.")
    clave = getpass.getpass("Contraseña del repositorio: ")
    if args.accion == "iniciar":
        if clave != getpass.getpass("Repite la contraseña: "):
            raise ValueError("Las contraseñas no coinciden.")
        iniciar(args.origen, args.repo, args.plan, clave)
        print(f"Plan creado en {args.plan}. Ejecuta copiar para hacer la primera copia.")
    elif args.accion == "copiar":
        copiar(args.plan, clave, args.repo)
        print("Lectura verificada. Expulsa el disco desde el sistema y espera su confirmación.")
    elif args.accion == "listar":
        for copia in listar(args.repo, clave):
            print(copia["startTime"], copia["id"], copia["source"]["path"])
    else:
        recuperar(args.repo, clave, args.id, args.destino)
        print(f"Restauración terminada. Abre y revisa los documentos en {args.destino}.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, EOFError, KeyboardInterrupt) as error:
        sys.exit(f"Operación sin confirmar. {error}")
