# Prueba unitaria SF-043 — DSX Volumen Mensual VISA (DataStage 11.7)

**Proyecto:** BOC - ETL - Conciliación Volumen Mensual VISA · **Petición:** af8ad42e (desarrollo) · **Fecha:** 14/12/2026
**Entregable bajo prueba:** `datastage/VOLUMEN_MENSUAL_VISA/VOLUMEN_MENSUAL_VISA_SF043.dsx` (rama `feature/SF-043-141226`)

## 1. Alcance y advertencia

El DSX contiene dos jobs reconstruidos a partir de la definición de Kora, porque el export original del 17/11/2026 no estaba disponible para el desarrollo (no consta en Kora, en la carpeta de entregas ni en el repositorio):

| Job | Gap | Cambio |
|---|---|---|
| `JOB_EXT_VOLUMEN_TRX_VOLM` | GAP-047 | El cruce con `TBL_PARAMETROS_CODTRX_TASA` usa `select distinct` de código y tipo de operación (estado `A`, rango `VMV`). |
| `JOB_TRF_VOLUMEN_TRX_VOLM` | GAP-014 | Los 26 `_TOTAL` se aproximan hacia arriba con `Ceil(NUM_VALOR_TRX)` (respuesta del 14/12/2026). Los 26 `_CONTEO` y las reglas de clasificación se mantienen como en Kora. |

**Lo que NO se hizo:** el DSX no fue importado ni ejecutado en DataStage (no hay servidor). Los tipos de dato de las columnas y los nombres de las métricas de cartera (`CART_*`) son reconstruidos y deben verificarse contra el export original.

## 2. Pruebas ejecutadas en este entorno (resultado real)

### 2.1 Validación estructural — `herramientas/validar_dsx.py` — 19/19 OK
Verifica cabecera (ToolVersion 8, ServerVersion 11.7.x), bloques BEGIN/END balanceados y anidados, identificadores de job y de registro únicos, ROOT/V0 presentes, pines de cada etapa existentes, Partner simétrico entre etapas, mismas columnas en ambos extremos de cada enlace, parámetros declarados, `select distinct` presente, `Ceil()` en los 26 `_TOTAL`, listas de canales VIM y tipos de operación.
Prueba del validador: se rompió a propósito un Partner y un cierre de subregistro; el validador falló en T10 y T04 (detecta defectos).

### 2.2 Pruebas de lógica — `herramientas/pruebas_logica.py` — 15/15 OK
Emulación en Python/SQLite sobre el texto real del DSX (no es DataStage ni Oracle).

| ID | Qué prueba | Entrada | Esperado | Resultado |
|---|---|---|---|---|
| P01 | Derivaciones leídas del DSX | DSX | 26 métricas × 2 = 52 | OK |
| P02 | CVM en Compras manuales | tipo CVM, 100 | MANUAL=1, ELECTR=0 | OK |
| P03 | GAP-014 aproximación hacia arriba | CVM, 100,01 | TOTAL=101 | OK |
| P04 | GAP-014 entero | CVM, 100,00 | TOTAL=100 | OK |
| P05 | GAP-014 negativo (reverso) | CVM, -100,5 | TOTAL=-100 (hacia +infinito) | OK — comportamiento no definido por funcional |
| P06 | Impuestos electrónicos | VIM, canal 10 | IMPU_ELECTR=1, MANUAL=0 | OK |
| P07 | Impuestos manuales | VIM, canal 07 | IMPU_MANUAL=1 | OK |
| P08 | Canal fuera de lista | VIM, canal 7 o vacío | descartado (riesgo ya conocido) | OK |
| P09 | Avances propios | AVP | FACT_AVAN_ATMPROPIO=1 e INTX_AVAN_PROPIO_ELECTR=1 | OK |
| P10 | Intereses por plan | CIM plan 10500 / 999 / 10501 | MORA / CTE / no CTE | OK |
| P11 | Tipo no listado | ZZZ | ninguna métrica | OK |
| P12 | GAP-047 parámetro duplicado | código 2025 dos veces, septiembre | 2 filas (una por transacción) | OK |
| P13 | Filtros de estado y mes | código inactivo, transacción de agosto | fuera del resultado | OK |
| P14 | Control negativo | mismo SQL sin DISTINCT | 3 filas (duplica) | OK — la prueba detecta el defecto |
| P15 | Límite | código activo con dos tipos de operación distintos | sigue duplicando (2 filas) | OK — límite documentado |

## 3. Pruebas que debe ejecutar el equipo en DataStage 11.7 (NO ejecutadas aquí)

Requisito general: proyecto de pruebas (no producción) con los parámetros `VAP_ETL_FECHA_ULT_CORTE` (aaaammdd, p. ej. 20260930) y los conjuntos `PSET_ADMODS` y `PSET_RUTAS` ya existentes, y acceso al esquema ADMODS (o a su copia de pruebas).

| ID | Gap | Pasos del probador | Esperado |
|---|---|---|---|
| E01 | — | Importar el DSX con Designer (Import > DataStage Components) en el proyecto de pruebas. | Los 2 jobs se importan sin errores. Si hay conflicto con los jobs existentes, importar a una carpeta distinta. |
| E02 | — | Abrir cada job y compilar (F7). | Compilación sin errores ni advertencias de columnas. Si el conector Oracle pide propiedades adicionales, completarlas con las del job original. |
| E03 | GAP-047 | Ejecutar la consulta Q1b del análisis (`select STR_CODIGO_TRANSACCION, count(*) ... where STR_ESTADO='A' and STR_RANGO_VALOR='VMV' group by ... having count(*)>1`) y registrar los códigos con más de una fila. | Lista de códigos duplicados (puede ser vacía). |
| E04 | GAP-047 | Ejecutar `JOB_EXT_VOLUMEN_TRX_VOLM` con corte 20260930 y contar filas del dataset de salida. Ejecutar la versión original del job y contar. | Si E03 trajo duplicados con el mismo tipo de operación, el DSX nuevo tiene menos filas y la diferencia coincide con las repeticiones. Si E03 salió vacío, ambos conteos son iguales. |
| E05 | GAP-047 | Sumar `NUM_VALOR_TRX` del dataset nuevo y compararlo con la suma directa en ADMODS del mes. | Coinciden. |
| E06 | GAP-014 | Ejecutar `JOB_TRF_VOLUMEN_TRX_VOLM` sobre el dataset de E04. Tomar 5 cuentas con valores con decimales. | Cada `_TOTAL` es el techo del valor; `_CONTEO` sin cambios respecto a la versión original. |
| E07 | GAP-014 | Comparar los totales por métrica contra la versión original. | La diferencia por cuenta es menor a 1 unidad por transacción; registrar la diferencia total de Compras e Impuestos de septiembre de 2026. |
| E08 | GAP-014 | Incluir una transacción con valor negativo (reverso). | El resultado queda registrado y se valida con el área funcional: queda abierto el tratamiento de reversos y signos y la precisión del redondeo. |
| E09 | CA-01 | Correr la cadena completa con septiembre de 2026 hasta VOLUMEN_VISAX.TXT y comparar contra Volumen Diario. | Registrar las diferencias de Compras, Impuestos y Avances. No se espera cierre total: faltan los cambios sobre VISA_VOLM_01 y ANT4_VOLM_03 (ver informe). |

Registrar para cada prueba: fecha, ejecutor, resultado (aprobada/falla) y evidencia (conteos, capturas del log del job).

## 4. Cobertura
- Gaps con prueba: 047 y 014 (ejecutadas en emulación; pendientes en DataStage).
- Gaps con solución definida sin desarrollo en este DSX: 017, 018 (ver informe, sección No especificado y Qué no se hizo).
