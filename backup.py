"""Backup Pymes · copia semanal con Kopia y comprobación de lectura."""
import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from equipo import analizar, bloqueo, defender, hilos


def separar(a, b):
    if a == b or a in b.parents or b in a.parents:
        raise ValueError(f"Se necesitan ubicaciones separadas: {a} y {b}")


@contextmanager
def sesion(repo, clave, *, crear=False, lectura=False, trabajos=None):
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
        entorno.update(GOMAXPROCS=str(hilos(trabajos)), KOPIA_PASSWORD=clave,
                       KOPIA_CONFIG_PATH=str(Path(tmp) / "config"),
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
    comprobar_raiz(origen)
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
    datos = copia.get("stats") or {}
    resumen = copia.get("rootEntry", {}).get("summ") or {}
    if (copia.get("incomplete") or copia.get("incompleteReason") or datos.get("errorCount")
            or datos.get("ignoredErrorCount") or resumen.get("numFailed")
            or resumen.get("files", 0) < 1 or resumen.get("size", -1) < 0):
        raise ValueError("La copia está vacía, incompleta o tiene errores.")
    if resumen.get("symlinks"):
        raise ValueError("La copia contiene enlaces. Revisa el origen.")
    return resumen["files"], resumen["size"]


@dataclass(frozen=True)
class Inventario:
    archivos: int
    bytes: int
    mayor: int
    huella: bytes


def comprobar_raiz(carpeta):
    if not carpeta.is_dir() or carpeta.is_symlink() or os.path.isjunction(carpeta):
        raise ValueError("Se necesita una carpeta local existente y sin enlaces.")


def inventario(carpeta):
    """Metadatos en memoria acotada. No abre de nuevo el contenido de cada fichero."""
    comprobar_raiz(carpeta)
    cantidad = tamano = mayor = 0
    firma = hashlib.blake2b(digest_size=32)
    pendientes = [carpeta]
    while pendientes:
        with os.scandir(pendientes.pop()) as entradas:
            for entrada in entradas:
                info = entrada.stat(follow_symlinks=False)
                atributos = getattr(info, "st_file_attributes", 0)
                if atributos & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE):
                    raise ValueError(f"Enlace o archivo no disponible localmente: {entrada.path}")
                if stat.S_ISDIR(info.st_mode):
                    pendientes.append(entrada.path)
                elif stat.S_ISREG(info.st_mode):
                    cantidad += 1
                    tamano += info.st_size
                    mayor = max(mayor, info.st_size)
                else:
                    raise ValueError(f"Tipo de archivo incompatible: {entrada.path}")
                # El orden de enumeración debe permanecer estable entre pasadas.
                firma.update(os.fsencode(entrada.path))
                # NTFS puede actualizar con retraso la fecha de las carpetas.
                if stat.S_ISDIR(info.st_mode):
                    firma.update(b"\0directorio\0")
                else:
                    firma.update(f"\0{info.st_mtime_ns}/{info.st_size}\0".encode())
    return Inventario(cantidad, tamano, mayor, firma.digest())


def revisar(origen, eco=False):
    inicial = inventario(origen)
    if not inicial.archivos:
        raise ValueError("El origen no contiene archivos.")
    analizar(origen, eco=eco)
    if inventario(origen) != inicial:
        raise ValueError("La carpeta cambió durante el análisis. Cierra los archivos y repite.")
    return inicial


def espacio(carpeta, minimo):
    libre = shutil.disk_usage(carpeta).free
    if libre < minimo:
        raise ValueError(f"Falta espacio. Hay {libre:,} bytes libres y se requieren {minimo:,}.")
    return libre


def leer_plan(plan, repo=None):
    datos = json.loads(plan.read_text(encoding="utf-8-sig"))
    if (not isinstance(datos, dict) or not isinstance(datos.get("id"), str)
            or not re.fullmatch("[0-9a-f]{64}", datos["id"])
            or not all(isinstance(datos.get(k), str) and Path(datos[k]).is_absolute()
                       for k in ("origen", "repo"))):
        raise ValueError("Plan inválido. Comprueba las rutas absolutas y el identificador.")
    origen = Path(datos["origen"])
    comprobar_raiz(origen)
    origen = origen.resolve()
    repo = (repo or Path(datos["repo"])).resolve()
    separar(origen, repo)
    separar(origen, plan.resolve())
    separar(repo, plan.resolve())
    if not repo.is_dir():
        raise ValueError("Falta el disco de copia. Comprueba su letra y la ruta del repositorio.")
    return origen, repo, datos["id"]


def prever(plan, repo=None):
    origen, repo, _ = leer_plan(plan, repo)
    info = inventario(origen)
    libre = espacio(repo, 0)
    return dict(archivos=info.archivos, bytes=info.bytes, mayor_bytes=info.mayor,
                libres_bytes=libre, mismo_volumen=origen.stat().st_dev == repo.stat().st_dev,
                cabe_sin_deduplicar=info.bytes <= libre)


def comprobar_lectura(salida, esperados=None):
    lineas = salida.strip().splitlines()
    resumen = json.loads(lineas[-1]) if lineas else {}
    datos = resumen.get("stats", {})
    # Kopia puede leer una sola vez cada objeto con contenido idéntico.
    if (resumen.get("errorCount") != 0 or datos.get("readFileCount", 0) < 1
            or datos.get("expectedTotalFileCount", 0) < 1
            or (esperados and datos["expectedTotalFileCount"] != esperados)):
        raise ValueError("Kopia no confirmó la lectura de la versión esperada.")
    return datos


def buscar(ejecutar, codigo):
    # Consulta de un manifiesto, sin descargar el historial de todos los equipos.
    if not re.fullmatch("[0-9a-f]{32}", codigo):
        raise ValueError("Copia el ID completo de 32 caracteres que aparece en listar.")
    salida = ejecutar("manifest", "show", codigo)
    cabecera, inicio, resto = salida.partition("\n{")
    if (not inicio or f"// id: {codigo}" not in cabecera.splitlines()
            or "// label type:snapshot" not in cabecera.splitlines()):
        raise ValueError("Kopia no devolvió el manifiesto esperado.")
    return json.loads("{" + resto)


def comprobar_repo(ejecutar, esperado):
    if identificador(ejecutar) != esperado:
        raise ValueError("El identificador del repositorio no coincide con el plan.")


def verificar(repo, clave, codigo, trabajos=None, *, esperado=None, cantidad=None):
    n = hilos(trabajos)
    with sesion(repo.resolve(), clave, lectura=True, trabajos=n) as leer:
        if esperado:
            comprobar_repo(leer, esperado)
        if cantidad is None:
            cantidad, _ = validar(buscar(leer, codigo))
        salida = leer("snapshot", "verify", codigo, "--verify-files-percent=100",
                      f"--parallel={n}", f"--file-parallelism={n}", "--json")
        return comprobar_lectura(salida, cantidad)


def segundos(inicio):
    return round(time.perf_counter() - inicio, 3)


def copiar(plan, clave, repo=None, *, trabajos=None, eco=False, informe=None):
    inicio = time.perf_counter()
    n = hilos(trabajos, eco)
    origen, repo, esperado = leer_plan(plan, repo)
    with bloqueo(plan.resolve()):
        if origen.stat().st_dev == repo.stat().st_dev:
            print("AVISO: mismo volumen. Usa otro disco físico para copias reales.", file=sys.stderr)
        espacio(repo, 1)
        print("Analizando el origen con Microsoft Defender…", file=sys.stderr)
        previsto = revisar(origen, eco)
        antivirus_s = segundos(inicio)
        t = time.perf_counter()
        with sesion(repo, clave, trabajos=n) as ejecutar:
            comprobar_repo(ejecutar, esperado)
            print(f"Kopia · Archivos: {previsto.archivos} · Paralelismo: {n}…", file=sys.stderr)
            resultado = ejecutar("snapshot", "create", str(origen), "--fail-fast",
                                 f"--parallel={n}", "--json")
            codigo = json.loads(resultado)["id"]
            copia = buscar(ejecutar, codigo)
            cantidad, tamano = validar(copia)
            if (cantidad, tamano) != (previsto.archivos, previsto.bytes):
                raise ValueError("Recuento o tamaño distinto del origen. Revisa cambios y exclusiones.")
            if inventario(origen) != previsto:
                raise ValueError("El origen cambió durante la copia. Repite con los archivos cerrados.")
        copia_s = segundos(t)
        t = time.perf_counter()
        print("Verificando la versión desde otra sesión…", file=sys.stderr)
        lectura = verificar(repo, clave, codigo, n, esperado=esperado, cantidad=cantidad)
        if informe is not None:
            informe.update(id=codigo, archivos=cantidad, bytes=tamano, trabajadores=n,
                           reutilizados=copia["stats"]["cachedFiles"], verificacion="completa",
                           bytes_leidos=lectura.get("readBytes"), analisis_s=antivirus_s,
                           copia_s=copia_s, verificacion_s=segundos(t), total_s=segundos(inicio))
        return codigo


def listar(repo, clave):
    with sesion(repo.resolve(), clave, lectura=True) as ejecutar:
        return json.loads(ejecutar("snapshot", "list", "--all", "--show-identical", "--json"))


def filtrar(copias, desde=None, limite=None):
    if desde:
        fecha = date.fromisoformat(desde)
        copias = [c for c in copias if date.fromisoformat(c["startTime"][:10]) >= fecha]
    if limite is not None and limite < 1:
        raise ValueError("El límite debe ser positivo.")
    return sorted(copias, key=lambda c: c["startTime"], reverse=True)[:limite]


def recuperar(repo, clave, codigo, destino, *, trabajos=None, eco=False):
    inicio = time.perf_counter()
    if os.path.lexists(destino):
        raise ValueError("Elige una carpeta nueva para no sobrescribir archivos.")
    repo, destino = repo.resolve(), destino.resolve()
    separar(repo, destino)
    comprobar_raiz(destino.parent)
    n = hilos(trabajos, eco)
    with sesion(repo, clave, lectura=True, trabajos=n) as ejecutar:
        copia = buscar(ejecutar, codigo)
        cantidad, tamano = validar(copia)
        espacio(destino.parent, tamano)
        with tempfile.TemporaryDirectory(dir=destino.parent, prefix=".recuperando-") as tmp:
            carpeta = Path(tmp) / "datos"
            ejecutar("snapshot", "restore", copia["rootEntry"]["obj"], str(carpeta),
                     "--no-overwrite-files", "--no-overwrite-directories", "--no-overwrite-symlinks",
                     "--no-ignore-errors", f"--parallel={n}")
            info = revisar(carpeta, eco)
            if (info.archivos, info.bytes) != (cantidad, tamano):
                raise ValueError("La restauración no coincide con el manifiesto.")
            if os.path.lexists(destino):
                raise ValueError("El destino se ha ocupado durante la recuperación.")
            carpeta.rename(destino)
    return dict(archivos=cantidad, bytes=tamano, total_s=segundos(inicio))


def simular(repo, clave, codigo, carpeta, **opciones):
    comprobar_raiz(carpeta)
    if carpeta.resolve().is_relative_to(repo.resolve()):
        raise ValueError("Elige una carpeta de ensayo fuera del repositorio.")
    with tempfile.TemporaryDirectory(dir=carpeta, prefix=".simulacro-") as tmp:
        return recuperar(repo, clave, codigo, Path(tmp) / "ensayo", **opciones)


def opciones():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path.home() / ".backup-pymes" / "plan.json")
    acciones = parser.add_subparsers(dest="accion", required=True)

    def accion(nombre, ayuda, campos=(), rendimiento=False):
        sub = acciones.add_parser(nombre, help=ayuda)
        for campo in campos:
            sub.add_argument(campo, type=str if campo == "id" else Path)
        if rendimiento:
            perfil = sub.add_mutually_exclusive_group()
            perfil.add_argument("--eco", action="store_true", help="Un trabajador y menor presión de CPU")
            perfil.add_argument("--hilos", type=int, choices=range(1, 9), help="Paralelismo de Kopia")
        sub.add_argument("--json", action="store_true", help="Informe sin rutas en la salida estándar")
        return sub

    accion("diagnostico", "Comprueba herramientas y analiza un archivo ficticio")
    accion("analizar", "Examina una carpeta con Defender sin crear una copia", ["origen"]).add_argument(
        "--eco", action="store_true")
    accion("iniciar", "Prepara el disco externo una sola vez", ["origen", "repo"])
    for sub in (accion("prever", "Calcula volumen y espacio disponible sin escribir"),
                accion("copiar", "Analiza, copia y verifica", rendimiento=True)):
        sub.add_argument("--repo", type=Path, help="Ruta alternativa si cambió la letra del disco")
    lista = accion("listar", "Enumera versiones empezando por la más reciente", ["repo"])
    lista.add_argument("--desde", help="Fecha mínima AAAA-MM-DD")
    lista.add_argument("--limite", type=int, help="Número máximo de versiones")
    accion("verificar", "Relee una versión sin extraerla", ["repo", "id"], True)
    accion("recuperar", "Restaura y analiza una versión", ["repo", "id", "destino"], True)
    accion("simular", "Ensaya la recuperación sin conservar archivos",
           ["repo", "id", "carpeta"], True)
    return parser


def diagnostico():
    exe = shutil.which("kopia")
    if not exe:
        raise ValueError("Falta kopia.exe en el PATH.")
    version = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
    if version.returncode or not version.stdout.strip():
        raise RuntimeError("No se pudo consultar la versión de Kopia.")
    mp = defender()
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "prueba.txt").write_text("Backup Pymes", encoding="utf-8")
        analizar(Path(tmp))
    return dict(python=sys.version.split()[0], kopia=version.stdout.split()[0],
                defender=mp.parent.name, analisis="completado", trabajadores=hilos())


def mostrar(datos, formato):
    if formato:
        print(json.dumps(datos, ensure_ascii=False))
    else:
        for nombre, valor in datos.items():
            etiqueta = nombre.replace("_", " ").capitalize()
            if isinstance(valor, bool):
                valor = "sí" if valor else "no"
            print(f"{etiqueta}: {valor}")


def main(argv=None):
    args = opciones().parse_args(argv)
    accion = args.accion
    eco = getattr(args, "eco", False)
    n = hilos(getattr(args, "hilos", None), eco)
    if accion == "diagnostico":
        return mostrar(diagnostico(), args.json)
    if accion == "prever":
        return mostrar(prever(args.plan, args.repo), args.json)
    if accion == "analizar":
        inicio = time.perf_counter()
        info = revisar(args.origen.absolute(), eco)
        return mostrar(dict(analisis="Defender finalizó sin alertas notificadas",
                            archivos=info.archivos, bytes=info.bytes, total_s=segundos(inicio)), args.json)
    if not sys.stdin.isatty():
        raise ValueError("Usa una terminal interactiva para proteger la contraseña.")
    clave = getpass.getpass("Contraseña del repositorio: ")
    if accion == "iniciar":
        if clave != getpass.getpass("Repite la contraseña: "):
            raise ValueError("Las contraseñas no coinciden.")
        iniciar(args.origen, args.repo, args.plan, clave)
        mostrar(dict(plan="creado", siguiente="Ejecuta copiar para hacer la primera copia."), args.json)
    elif accion == "copiar":
        informe = {}
        copiar(args.plan, clave, args.repo, trabajos=n, eco=eco, informe=informe)
        mostrar(informe, args.json)
        print("Lectura verificada. Expulsa el disco desde Windows y espera su confirmación.",
              file=sys.stderr)
    elif accion == "listar":
        copias = filtrar(listar(args.repo, clave), args.desde, args.limite)
        if args.json:
            print(json.dumps([dict(fecha=c["startTime"], id=c["id"],
                                   archivos=c["rootEntry"]["summ"]["files"],
                                   bytes=c["rootEntry"]["summ"]["size"]) for c in copias]))
        else:
            for copia in copias:
                print(copia["startTime"], copia["id"], copia["source"]["path"])
    elif accion == "verificar":
        datos = verificar(args.repo, clave, args.id, n)
        mostrar(dict(verificacion="completa", archivos=datos["expectedTotalFileCount"],
                     bytes_leidos=datos["readBytes"]), args.json)
    elif accion == "simular":
        informe = simular(args.repo, clave, args.id, args.carpeta, trabajos=n, eco=eco)
        mostrar(dict(simulacro="completado", **informe), args.json)
    else:
        informe = recuperar(args.repo, clave, args.id, args.destino, trabajos=n, eco=eco)
        mostrar(dict(restauracion="completada", **informe), args.json)
        print("Abre los documentos recuperados y revisa sus fechas.", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, EOFError, KeyboardInterrupt,
            subprocess.TimeoutExpired) as error:
        sys.exit(f"Operación sin confirmar. {error}")
