# Cuánto tarda una copia

Prueba de referencia en Windows x64, con 12 procesadores lógicos disponibles, Python 3.14.7, Kopia 0.23.1 y Microsoft Defender activo. Se crearon 1.024 archivos binarios de 64 KiB, repartidos en 16 carpetas. En total sumaban 64 MiB. El origen y el repositorio de pruebas estaban en el **mismo volumen local**.

| Perfil | Cambio | Archivos reutilizados | Análisis e inventario | Copia | Verificación | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Automático, 4 trabajadores | Primera copia | 0 | 2,12 s | 2,87 s | 5,75 s | **10,74 s** |
| Automático | Sin cambios | 1.024 | 2,20 s | 2,80 s | 5,17 s | **10,17 s** |
| Automático | Un archivo | 1.023 | 2,20 s | 2,74 s | 5,34 s | **10,28 s** |
| Económico, 1 trabajador | Primera copia | 0 | 3,81 s | 3,66 s | 13,42 s | **20,88 s** |
| Económico | Sin cambios | 1.024 | 4,48 s | 2,42 s | 12,43 s | **19,33 s** |
| Económico | Un archivo | 1.023 | 4,08 s | 2,52 s | 12,53 s | **19,12 s** |

Cada fila corresponde a una ejecución. Se probó primero el perfil económico. La caché del sistema y la carga del equipo pueden influir. Los tiempos excluyen la preparación de los datos y la inicialización del repositorio. La verificación releyó 64 MiB en los seis casos.

## Cómo interpretar las cifras

Kopia reutilizó los 1.024 archivos cuando no hubo cambios. Aun así, el antivirus recibió la carpeta completa y Kopia volvió a leer los datos guardados. Así se conserva la comprobación de integridad. La verificación tardó más que la escritura en esta prueba.

El modo automático es el punto de partida. Si tu ordenador responde con lentitud mientras trabajas, prueba `--eco`. El número de trabajadores controla el paralelismo de Kopia y no equivale a un porcentaje garantizado de uso de CPU. Un equipo de 12 procesadores lógicos ejecutando un solo trabajador tampoco reproduce el rendimiento de un procesador antiguo.

## Repetir la medición

Desde la carpeta del proyecto, con espacio temporal suficiente para los datos y las copias:

```powershell
python backup.py diagnostico
python medir.py --eco
python medir.py
```

Cada ejecución crea datos ficticios y un repositorio temporal independiente, realiza tres copias con sus análisis y verificaciones y elimina el entorno de ensayo al terminar. La advertencia de volumen compartido es esperable. Las mediciones salen en JSON, una línea por copia. Para evaluar tu disco externo, ensaya con datos ficticios representativos y usa `python backup.py copiar --json` con un plan de prueba independiente.

El tiempo real depende del número y tipo de archivos, la velocidad de lectura del disco, la conexión USB, las firmas del antivirus y la carga del equipo. No extrapoles estos resultados directamente a un despacho completo.
