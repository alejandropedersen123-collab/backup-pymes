# Backup Pymes · La copia del viernes

[![Pruebas en Windows](https://github.com/alejandropedersen123-collab/backup-pymes/actions/workflows/pruebas.yml/badge.svg)](https://github.com/alejandropedersen123-collab/backup-pymes/actions/workflows/pruebas.yml)

**¿Qué versión de tus expedientes podrías recuperar si mañana fallase el ordenador del despacho?**

En una oficina de tres personas, cuatro semanas de ocho horas al día y cinco días por semana suman **480 horas de trabajo**. Si la última copia útil tiene un mes, parte de ese trabajo puede quedar en riesgo. La forma de saber qué puedes recuperar es probarlo.

Backup Pymes es una pequeña herramienta en español para Windows. Con un comando crea una copia cifrada de una carpeta en un disco externo, comprueba el contenido y te recuerda que expulses el disco. Usa [Kopia](https://github.com/kopia/kopia) para el cifrado, las versiones y la recuperación.

| Cuándo | Qué haces | Qué comprueba el programa |
| --- | --- | --- |
| Primera vez | Eliges origen y disco | Las rutas están separadas y el repositorio es nuevo |
| Cada viernes | Conectas el disco y ejecutas `copiar` | Identidad del repositorio, recuento, tamaño y lectura de la versión |
| En un simulacro | Eliges una versión y una carpeta nueva | El destino está libre y la versión existe |

> **Alcance de esta primera versión** · Es una copia adicional para documentos locales. Mantén las copias diarias independientes. Si solo puedes recuperar hasta ayer, una copia semanal aislada por sí sola resulta insuficiente.

## Prueba sin tocar tus documentos

Necesitas Windows x64, [Python 3.12 o posterior](https://www.python.org/downloads/windows/) y la [CLI de Kopia](https://github.com/kopia/kopia/releases/tag/v0.23.1). Se ha probado con Python 3.14 y Kopia 0.23.1. Extrae el ZIP de la CLI para Windows x64 y añade a tu PATH la carpeta que contiene `kopia.exe`. No necesitas instalar paquetes con pip.

[Descarga el proyecto](https://github.com/alejandropedersen123-collab/backup-pymes/archive/refs/heads/main.zip), descomprímelo y abre PowerShell en la carpeta que contiene `backup.py`. También puedes clonarlo con Git.

```powershell
python --version
kopia --version
python -m unittest -v test_backup.Ensayo.test_dos_viernes_y_recuperacion_sin_plan
```

El ensayo crea un expediente ficticio, guarda dos versiones, cambia la ruta del disco simulado y elimina su plan temporal. Después recupera la primera versión y comprueba que la segunda sigue intacta en el origen. Si ves `OK`, el ensayo ha pasado. El aviso de que ambas carpetas comparten volumen es normal en esta prueba.

## 1 · Preparar el disco

Cierra los archivos que vayas a copiar. En este ejemplo, `C:\Despacho\Expedientes` ya existe y `E:` es el disco externo. Sustituye ambas rutas por las tuyas. La carpeta `Viernes` debe ser nueva.

```powershell
python backup.py iniciar "C:\Despacho\Expedientes" "E:\Viernes"
python backup.py copiar
```

El primer comando prepara el repositorio. El segundo crea la primera copia. Elige una frase de contraseña larga y única y guárdala en un gestor de contraseñas que puedas recuperar desde otro equipo. **Si la pierdes, puedes perder el acceso a todas las versiones.**

El plan local queda en `%USERPROFILE%\.backup-pymes\plan.json`. Contiene rutas y el identificador del repositorio. La clave se pide en la terminal y se pasa a Kopia en el entorno del proceso. No se guarda en el plan ni en los argumentos. Mantén las rutas, los planes y los datos de clientes fuera de GitHub.

## 2 · Cada viernes

Conecta el disco, revisa que los documentos estén disponibles localmente y ejecuta desde la carpeta del proyecto:

```powershell
python backup.py copiar
```

Si ahora el disco aparece como `F:`, indica la nueva ruta solo para esta ejecución.

```powershell
python backup.py copiar --repo "F:\Viernes"
```

El programa compara el identificador del repositorio con el del plan. Revisa el número de ficheros y sus bytes, vuelve a abrir la copia sin la caché anterior y pide a Kopia que verifique el 100 % de los archivos de esa versión. Los contenidos duplicados pueden leerse una sola vez. La duración depende del volumen y de la velocidad del disco.

- Cuando aparezca **Lectura verificada**, usa la expulsión segura de Windows. Espera la confirmación antes de desconectar el disco. Guárdalo en un lugar seguro y separado de la oficina.
- Si aparece un error, considera la operación pendiente. Conserva las copias anteriores, revisa la causa y repite la prueba. Una versión puede figurar en el historial aunque la verificación posterior haya fallado.
- Si sospechas una infección, mantén el disco desconectado y solicita ayuda. Haz la recuperación desde un equipo limpio.

## 3 · Recuperar en otro ordenador

Bastan el programa, Kopia, el disco y su contraseña. El plan original es prescindible. En un equipo de confianza, lista las versiones y copia el identificador de la fecha elegida.

```powershell
python backup.py listar "E:\Viernes"
$idCopia = Read-Host "Pega el ID completo de la versión"
python backup.py recuperar "E:\Viernes" $idCopia "$HOME\Simulacro-viernes"
```

El destino debe ser una carpeta **que aún no exista** y tener espacio para la versión completa. Se recuperan documentos en claro. Usa una ubicación privada, comprueba las fechas y abre varios expedientes. Mide cuánto tardarías en reanudar el trabajo. Si se interrumpe la restauración, el destino puede estar incompleto.

## Límites y decisiones

- La herramienta requiere intervención. No programa copias nocturnas ni expulsa el dispositivo. Para las copias diarias puedes configurar otro repositorio con [KopiaUI](https://kopia.io/docs/getting-started/).
- Utiliza un disco físico distinto. El aviso de volumen compartido no identifica todas las particiones del mismo dispositivo. Mientras esté conectado, un programa malicioso con permisos de escritura podría dañar el repositorio.
- Pensada para carpetas locales estables. Evita bases de datos abiertas, enlaces, carpetas virtuales y archivos que solo estén en la nube. El recuento y la verificación de lectura no garantizan que los documentos de origen fueran correctos. Haz simulacros periódicos.
- Se aplican las [políticas de conservación de Kopia](https://kopia.io/docs/getting-started/). Las versiones antiguas pueden caducar. Comprueba el espacio disponible y la conservación que necesita el negocio.
- Para ensayar otro plan, antepón `--plan "C:\ruta\otro.json"` a `iniciar` y a `copiar`. Usa un repositorio nuevo para cada plan.

## Para contribuir

Ejecuta `python -m unittest -v` para probar todo el flujo con Kopia real y datos temporales. Si informas de un error, incluye las versiones de Windows, Python y Kopia. Sustituye los nombres de clientes y las rutas privadas por ejemplos ficticios.
