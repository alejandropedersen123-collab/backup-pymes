# 50 mejoras de Backup Pymes

Cinco categorías de cambios incorporados a la herramienta. La [guía de uso](README.md) explica cómo probarlos. Las cifras de rendimiento corresponden al [ensayo local](RENDIMIENTO.md).

## 1. Análisis de malware

| N.º | Mejora |
| ---: | --- |
| 01 | Búsqueda de la plataforma más reciente de Defender por versión numérica. |
| 02 | Búsqueda alternativa en la carpeta de instalación de Windows Defender. |
| 03 | Diagnóstico con un archivo ficticio para comprobar que Defender puede ejecutarse. |
| 04 | Orden `analizar` para examinar una carpeta sin conectar el disco de copia. |
| 05 | Análisis obligatorio del origen antes de abrir la sesión de escritura de Kopia. |
| 06 | Análisis personalizado que incluye comprimidos y no solicita modificar los originales. |
| 07 | Bloqueo ante un resultado distinto de cero, incluso si es un fallo del antivirus. |
| 08 | Mensaje específico para el código ambiguo 2 con detalle local de Defender. |
| 09 | Interrupción del proceso de espera si Defender supera las 24 horas. |
| 10 | Análisis de los archivos recuperados antes de entregarlos en la carpeta final. |

## 2. Procesador y velocidad

| N.º | Mejora |
| ---: | --- |
| 11 | Selección automática de uno a cuatro trabajadores según los procesadores lógicos disponibles. |
| 12 | Perfil `--eco` con un trabajador para poder seguir usando el equipo. |
| 13 | Petición de moderación de CPU a Defender en modo económico. |
| 14 | Ajuste manual de uno a ocho trabajadores mediante `--hilos`. |
| 15 | Ajuste de `GOMAXPROCS` en los procesos de Kopia sin alterar el entorno del sistema. |
| 16 | Paralelismo ajustado durante la creación de la copia. |
| 17 | Paralelismo ajustado tanto para objetos como para archivos durante la verificación. |
| 18 | Restauración con paralelismo ajustado al equipo. |
| 19 | Consulta directa de un manifiesto por ID sin cargar todo el historial para recuperarlo. |
| 20 | Inventario iterativo que reutiliza los atributos obtenidos al recorrer cada directorio. |

## 3. Fiabilidad de la copia

| N.º | Mejora |
| ---: | --- |
| 21 | Validación de estructura, rutas absolutas e identificador del plan local. |
| 22 | Comprobación de que el plan sigue separado del repositorio al cambiar la letra del disco. |
| 23 | Bloqueo de ejecuciones simultáneas sobre el mismo plan de Windows. |
| 24 | Rechazo de enlaces en la raíz del origen antes de resolver la ruta. |
| 25 | Detección de archivos marcados como desconectados y puntos de reanálisis de Windows. |
| 26 | Huella de rutas, tamaños y fechas para detectar cambios durante el análisis. |
| 27 | Segunda comparación del inventario tras crear la versión. |
| 28 | Recuento del árbol completo para aceptar versiones con archivos reutilizados, incluso sin cambios. |
| 29 | Comprobación del tamaño lógico completo cuando solo cambia parte del contenido. |
| 30 | Contraste del total esperado durante la lectura con el número de archivos del manifiesto. |

## 4. Recuperación y simulacros

| N.º | Mejora |
| ---: | --- |
| 31 | Orden `verificar` para releer una versión existente sin extraerla. |
| 32 | Validación del formato del ID antes de consultarlo. |
| 33 | Comprobación del ID devuelto y del tipo de manifiesto. |
| 34 | Rechazo de versiones con enlaces simbólicos declarados. |
| 35 | Comprobación de espacio libre antes de extraer la versión. |
| 36 | Extracción en un directorio temporal junto al destino. |
| 37 | Comparación de cantidad de archivos y bytes recuperados con el manifiesto. |
| 38 | Nueva comprobación de que el destino sigue libre antes de renombrar la carpeta. |
| 39 | Orden `simular` para probar la recuperación completa sin conservar los documentos. |
| 40 | Impedimento de simulacros dentro del propio repositorio. |

## 5. Información y medición

| N.º | Mejora |
| ---: | --- |
| 41 | Orden `prever` para contar archivos y calcular el volumen sin pedir contraseña ni escribir. |
| 42 | Tamaño del archivo más grande para planificar la operación. |
| 43 | Comparación del espacio disponible con el tamaño original antes de deduplicar. |
| 44 | Historial ordenado de más reciente a más antiguo. |
| 45 | Filtro de versiones por fecha con `--desde`. |
| 46 | Límite de versiones visibles con `--limite`. |
| 47 | Informes JSON sin las rutas de los documentos en la salida estándar. |
| 48 | Medición separada de análisis, copia, verificación y duración total. |
| 49 | Informe de archivos reutilizados y de bytes leídos por el verificador. |
| 50 | Ensayo reproducible con 1.024 archivos y tres patrones de cambio en `medir.py`. |

Los controles se implementan en [backup.py](backup.py) y [equipo.py](equipo.py). Los casos de regresión están en [test_backup.py](test_backup.py) y [test_mejoras.py](test_mejoras.py).
