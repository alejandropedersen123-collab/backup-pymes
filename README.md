# Backup Pymes · La copia del viernes

[![Pruebas en Windows](https://github.com/alejandropedersen123-collab/backup-pymes/actions/workflows/pruebas.yml/badge.svg)](https://github.com/alejandropedersen123-collab/backup-pymes/actions/workflows/pruebas.yml)

**¿Qué versión de tus expedientes podrías recuperar si mañana fallase el ordenador del despacho?**

En una oficina de tres personas, cuatro semanas de ocho horas al día y cinco días por semana suman **480 horas de trabajo**. Si la última copia útil tiene un mes, parte de ese trabajo puede quedar en riesgo. La forma de saber qué puedes recuperar es probarlo.

Backup Pymes es una herramienta en español para Windows. Examina los documentos con Microsoft Defender, crea una copia cifrada en un disco externo con [Kopia](https://github.com/kopia/kopia) y verifica su lectura. La siguiente vez reutiliza archivos sin cambios.

**[50 mejoras por categoría](MEJORAS.md)** · [Rendimiento medido](RENDIMIENTO.md) · [Guía de recuperación](#3--recuperar-en-otro-ordenador)

| Cuándo | Qué haces | Qué comprueba el programa |
| --- | --- | --- |
| Primera vez | Eliges origen y disco | Las rutas están separadas y el repositorio es nuevo |
| Cada viernes | Conectas el disco y ejecutas `copiar` | Identidad del repositorio, recuento, tamaño y lectura de la versión |
| En un simulacro | Eliges una versión y una carpeta nueva | El destino está libre y la versión existe |

> Mantén copias diarias independientes. Si necesitas recuperar hasta ayer, una copia semanal aislada por sí sola resulta insuficiente.

## Prueba sin tocar tus documentos

Necesitas Windows x64, Microsoft Defender activo y actualizado, [Python 3.12 o posterior](https://www.python.org/downloads/windows/) y la [CLI de Kopia 0.23.1](https://github.com/kopia/kopia/releases/tag/v0.23.1). Se ha probado con Python 3.14. El lector de manifiestos depende del formato de esta versión de Kopia. Extrae el ZIP de la CLI para Windows x64 y añade a tu PATH la carpeta que contiene `kopia.exe`. No necesitas instalar paquetes con pip.

[Descarga el proyecto](https://github.com/alejandropedersen123-collab/backup-pymes/archive/refs/heads/main.zip), descomprímelo y abre PowerShell en la carpeta que contiene `backup.py`. También puedes clonarlo con Git.

```powershell
python --version
kopia --version
python backup.py diagnostico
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
python backup.py prever
python backup.py copiar
```

`prever` cuenta archivos, suma bytes y muestra el espacio disponible. La estimación compara tamaños sin deduplicar y no incluye metadatos ni temporales. En equipos modestos usa `python backup.py copiar --eco`. Para fijar el paralelismo de Kopia usa, por ejemplo, `python backup.py copiar --hilos 2`. Ambos modos mantienen el análisis y la verificación completos.

Si ahora el disco aparece como `F:`, indica la nueva ruta solo para esta ejecución.

```powershell
python backup.py copiar --repo "F:\Viernes"
```

El programa compara el identificador del repositorio con el del plan. Revisa el número de ficheros y sus bytes, vuelve a abrir la copia sin la caché anterior y pide a Kopia que verifique el 100 % de los archivos de esa versión. Los contenidos duplicados pueden leerse una sola vez. La duración depende del volumen y de la velocidad del disco.

- Cuando aparezca **Lectura verificada**, usa la expulsión segura de Windows. Espera la confirmación antes de desconectar el disco. Guárdalo en un lugar seguro y separado de la oficina.
- Si aparece un error, considera la operación pendiente. Conserva las copias anteriores, revisa la causa y repite la prueba. Una versión puede figurar en el historial aunque la verificación posterior haya fallado.
- Si sospechas una infección, mantén el disco desconectado y solicita ayuda. Haz la recuperación desde un equipo limpio.

### Análisis de malware

Puedes comprobar el origen antes de conectar el disco, incluso sin un plan de copia.

```powershell
python backup.py analizar "C:\Despacho\Expedientes"
```

La orden de copia vuelve a ejecutar el análisis. Si Defender falla, falta o devuelve una incidencia, la operación se detiene. Un código 2 puede significar amenaza o error. Lee el detalle local. Las rutas pueden contener información privada.

Usamos el [análisis personalizado de Microsoft Defender](https://learn.microsoft.com/es-es/defender-endpoint/command-line-arguments-microsoft-defender-antivirus) con `-DisableRemediation`. Esta orden analiza también archivos comprimidos, omite exclusiones y no solicita que se borren o desinfecten los originales. Las detecciones del análisis personalizado pueden aparecer solo en la consola. La protección residente y las políticas de nube del equipo siguen en vigor. Algunos equipos requieren permisos elevados según Microsoft. Si falla el diagnóstico, consulta con el administrador.

Ningún análisis garantiza ausencia de malware. Los controles de ruta, fecha y tamaño detectan cambios habituales durante el proceso. No ofrecen una instantánea atómica ni detectan necesariamente cambios que preserven los metadatos. Cierra las aplicaciones que escriben en la carpeta.

## 3 · Recuperar en otro ordenador

Bastan el programa, Kopia, el disco y su contraseña. El plan original es prescindible. En un equipo de confianza, lista las versiones y copia el identificador de la fecha elegida.

```powershell
python backup.py listar "E:\Viernes" --limite 10
$idCopia = Read-Host "Pega el ID completo de la versión"
python backup.py recuperar "E:\Viernes" $idCopia "$HOME\Simulacro-viernes"
```

El destino debe ser una carpeta **que aún no exista** y tener espacio para la versión completa. El programa extrae archivos en claro en un directorio temporal vecino, los analiza y comprueba su cantidad y tamaño antes de entregar la carpeta. Usa una ubicación privada, comprueba las fechas y abre varios expedientes. Un apagado inesperado puede dejar restos temporales. No abras archivos de una recuperación interrumpida.

### Comprobaciones periódicas

```powershell
python backup.py listar "E:\Viernes" --desde 2026-01-01 --json
python backup.py verificar "E:\Viernes" $idCopia
python backup.py simular "E:\Viernes" $idCopia "$HOME" --eco
```

`verificar` relee la versión cifrada sin extraerla ni realizar un análisis antivirus. `simular` recupera todos los archivos, ejecuta Defender y elimina la carpeta temporal al terminar. El último argumento es una carpeta privada existente y debe tener espacio para toda la versión.

Añade `--json` al final de una orden para obtener resultados sin rutas en la salida estándar. Los avisos y errores van por separado. El código de salida distinto de cero indica una operación sin confirmar. No publiques registros que contengan nombres de clientes.

## Límites y decisiones

- La herramienta requiere intervención. No programa copias nocturnas ni expulsa el dispositivo. Para las copias diarias puedes configurar otro repositorio con [KopiaUI](https://kopia.io/docs/getting-started/).
- Utiliza un disco físico distinto. El aviso de volumen compartido no identifica todas las particiones del mismo dispositivo. Mientras esté conectado, un programa malicioso con permisos de escritura podría dañar el repositorio.
- Pensada para carpetas locales estables. Evita bases de datos abiertas, enlaces, carpetas virtuales y archivos que solo estén en la nube. El recuento y la verificación de lectura no garantizan que los documentos de origen fueran correctos. Haz simulacros periódicos.
- Se aplican las [políticas de conservación de Kopia](https://kopia.io/docs/getting-started/). Las versiones antiguas pueden caducar. Comprueba el espacio disponible y la conservación que necesita el negocio.
- Para ensayar otro plan, antepón `--plan "C:\ruta\otro.json"` a `iniciar` y a `copiar`. Usa un repositorio nuevo para cada plan.

## Para contribuir

Ejecuta `python -m unittest -v` para probar todo el flujo con Kopia real y datos temporales. Si informas de un error, incluye las versiones de Windows, Python y Kopia. Sustituye los nombres de clientes y las rutas privadas por ejemplos ficticios.
