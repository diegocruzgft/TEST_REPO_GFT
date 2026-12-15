# Pruebas unitarias SF-043 — DSX Volumen Mensual VISA (DataStage 11.7)

**Proyecto:** BOC - ETL - Conciliación Volumen Mensual VISA · **Petición SF:** e6ee746b-0962-4e1b-8d6f-017c5fbd5cb9 · **Rama:** `feature/SF-043-151226`
**Entregables bajo prueba:** `datastage/VOLUMEN_VISA/VOLUMEN_MENSUAL_VISA_SF043.dsx` (30 jobs paralelos y 2 secuencias) y `datastage/VOLUMEN_VISA/VOLUMEN_VISA_PSETS.dsx` (Parameter Sets), generados por `datastage/VOLUMEN_VISA/herramientas/generar_dsx.py`.

## 1. Advertencia de alcance (leer primero)

- **Ningún DSX se importó, compiló ni ejecutó en DataStage 11.7.** No se verificó nada contra DataStage ni contra Oracle. Las pruebas de este documento trabajan sobre el **texto** de los DSX.
- El export original (`SEQ_PPAL_VOLUMEN_MENSUAL.dsx`, 4,3 MB) **no está disponible como archivo**: solo su inventario y las definiciones por nodo en Kora. Por eso los jobs son una **reconstrucción estructural** desde Kora: etapas, enlaces, archivos y parámetros según Kora; tipos de dato, columnas no nombradas y SQL de extracción no publicado en Kora son **supuestos** (sección 8).
- Los formatos de **secuencias** (actividades y disparadores), **Parameter Sets** (`DSPARAMETERSET`) y de los registros de **Filter/Lookup/Funnel/Pivot** **no están verificados**: no hay un export de referencia de esos objetos. Si DataStage rechaza la importación, el generador es el único lugar que hay que ajustar.
- Los jobs sin corrección no llevan lógica inventada: donde Kora solo describe una regla en texto, la derivación queda como texto marcado `SUPUESTO` en la descripción de la columna.

## 2. Cómo se ejecuta y resultado real (en este entorno)

```
python3 -m unittest discover -s tests
python3 datastage/VOLUMEN_VISA/herramientas/validar_dsx.py datastage/VOLUMEN_VISA/VOLUMEN_MENSUAL_VISA_SF043.dsx datastage/VOLUMEN_VISA/VOLUMEN_VISA_PSETS.dsx
```

- Pruebas automáticas (`tests/test_sf043_dsx.py`): **48 pruebas, 47 ejecutadas y OK, 1 omitida** (la conciliación de septiembre, prueba del equipo). Resultado: `OK (skipped=1)`.
- Validador estructural: **34/34 chequeos OK** sobre los dos DSX del repositorio.
- `herramientas/pruebas_logica.py` (del punto de partida, ajustado al DSX nuevo): 15/15 OK; queda como utilidad, las pruebas oficiales son las de `tests/`.

## 3. Validación estructural (`validar_dsx.py`)

| ID | Qué verifica |
|---|---|
| T01–T03 | Cabecera, ToolVersion 8, ServerVersion 11.7.x |
| T04 | `BEGIN/END` balanceados y anidados |
| T05–T06 | Hay objetos; identificadores de job únicos |
| T07–T08 | Registros únicos por job; ROOT y V0 presentes; nombre de ROOT = identificador |
| T09–T11 | `InputPins`/`OutputPins` existen; `Partner` existe y es simétrico; toda etapa tiene pines |
| T12–T13 | Columnas sin repetir, no vacías e iguales en ambos extremos del enlace; mismo nombre de enlace en ambos extremos |
| T14, T14b | Parámetros y defaults consistentes; toda variable `#X#` y todo `#PSET_X.Y#` declarados en el job |
| T20 | Están los **32 objetos**: 14 EXT + 15 TRF + 1 LOD (30 jobs paralelos) + 2 secuencias |
| T21 | JobType 3 en jobs, 2 en secuencias |
| T22 | Etapas por job = inventario de Kora (conector/dataset y transformadores); +1 etapa en `VISA_VOLM_01` y `ANT4_VOLM_03` por GAP-017/018 |
| T23 | Cada EXT = 1 conector Oracle + 1 DataSet |
| T24 | Secuencias: disparadores y `JobName` existen, sin ciclos, todo alcanzable (incluye el manejador de excepciones) |
| T25–T27 | `SEQ_PPAL`: 30 actividades de job, 5 comandos, 6 sincronizadores, 3 variables de usuario, 1 manejador, terminadores, comando de consolidación; `SEQ_LOD`: 1 variable, 1 job, 1 terminador |
| T30–T34 | Reglas de las correcciones (047 DISTINCT, 017 filtro, 018 LEFT JOIN, 018 salida de excepciones, 014 `Ceil`) |
| T35–T38 | Canales VIM, 15 tipos de operación, nombres de DataSet y de la carga según Kora |
| T40–T41 | Parameter Sets en DSX aparte, defaults vacíos, y todo `#PSET_X.Y#` usado existe en ese DSX |

## 4. Pruebas negativas (copias dañadas que el validador debe rechazar)

Cada prueba daña una copia en memoria y exige que falle el chequeo indicado (las 19 pasan, es decir, el validador rechaza el daño).

| Daño | Chequeo que debe fallar |
|---|---|
| Se quita un job / una secuencia | T20 |
| `Partner` roto | T10 |
| Falta un `END DSRECORD` | T04 |
| Columna distinta entre los extremos de un enlace | T12 |
| Parámetro `VAP_*` usado sin declarar / `PSET_ADMODS` sin declarar en el job | T14 / T14b |
| Se quita `select distinct` | T30 |
| Se quita el filtro de fecha | T31 |
| `leftouterjoin` cambiado a `innerjoin` en ANT4_VOLM_03 | T32 |
| Se renombra el enlace de excepciones | T33 |
| Un `_TOTAL` sin `Ceil` | T34 |
| Secuencia con `JobName` inexistente / disparador roto | T24 |
| Sincronizador convertido en otro tipo / comando de consolidación sin un archivo | T25 / T26 |
| Falta `PSET_RUTAS` / default no vacío / parámetro de `PSET_RUTAS` renombrado | T40 / T40 / T40–T41 |

## 5. Una prueba por corrección

Emulación en Python/SQLite sobre las expresiones tomadas del propio DSX. No es Oracle ni DataStage.

| Gap | Qué se prueba | Resultado |
|---|---|---|
| **047** DISTINCT | Con la tabla de parámetros repetida (código 2025 dos y tres veces, 8211 activo, 2333 inactivo) el SQL del DSX devuelve **una fila por transacción del mes**; el control negativo sin `DISTINCT` duplica (3 filas); la suma de valores no se infla; el **límite** (un código activo con dos tipos de operación distintos sigue duplicando) queda documentado | OK |
| **017** filtro de fecha | El predicado `DTM_FCHA_CORTE = StringToDate('#VAP_ETL_FECHA_ULT_CORTE#',…)` conserva las cuentas del corte y excluye las de otras fechas; el filtro está entre `DS_EXT_CUENTA_PLASTICO` y `JN_CPLA_VOLSALD`; los 5 joins siguen siendo left outer por cuenta | OK |
| **018** LEFT JOIN + excepciones | El join por `STR_DIM_CUE_BIN_NK` es `leftouterjoin`; existe el enlace `LNK_EXC_BIN_SIN_CRUCE` (restricción `IsNull(In.IND_UPDATE)`) hacia `EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt`; un BIN sin cruce (400608) llega a excepciones, la salida principal conserva 100+200+50 = 350 y los totales cuadran; el control negativo (inner) pierde el BIN y baja a 300; **límite**: un BIN solo en la rama de plásticos no se conserva con LEFT JOIN | OK |
| **014** redondeo | 100,01 → 101; 100,00 → 100; 0,01 → 1; 99,99 → 100; 0,50 → 1; 1.234.567,10 → 1.234.568; 88.794.176,01 → 88.794.177; las 26 métricas `_TOTAL` usan `Ceil`, los 26 `_CONTEO` no cambian; impuestos e intereses también; tipo no listado suma 0. **Supuestos probados:** negativo −100,5 → −100 (hacia +∞) y redondeo por transacción antes de sumar (2 × 10,2 → 22, no 21) | OK |

## 6. Conciliación de septiembre de 2026 contra la HU — **PRUEBA DEL EQUIPO con datos reales (NO ejecutada)**

Requiere el ODS (ADMODS) o sus extractos y la corrida real. En `tests/test_sf043_dsx.py` existe como prueba omitida (`skip`).

| Elemento | Esperado según la HU (registro_gaps) |
|---|---|
| Diferencia de **Compras** (VISA vs Diario) | $88.794.177 (8211 explica $88.174.149; residual de GAP-017 $620.028) |
| Diferencia de **Impuestos** | $983.278.420 (VISAX por encima de Diario; sigue GAP-049 en el área funcional) |
| **Avances** | $0 (confirmar la cifra de septiembre: $41.122.792.975 en la figura 1 vs $3.245.560.496 en la tabla de la sección 4) |
| Excepciones de GAP-018 | Listar los BIN en `EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt` y cuantificar con la consulta Q4 |
| Redondeo GAP-014 | Registrar la diferencia total de Compras e Impuestos entre la versión con y sin `Ceil` |

No se afirma que las correcciones cierren estas diferencias: la diferencia de Impuestos depende de GAP-049 (VOLUMEN_DIARIO) y la de Compras de GAP-003 (8211), ambos fuera de este desarrollo.

## 7. Pruebas que debe correr el equipo en DataStage 11.7 (**NO ejecutadas aquí**)

Requisito: proyecto de pruebas (no producción), esquema ADMODS o su copia, y valores de los dos Parameter Sets.

| ID | Pasos | Esperado |
|---|---|---|
| E01 | Importar **primero** `VOLUMEN_VISA_PSETS.dsx` y completar los valores (`VAG_ORA_SCHEMA_ADMODS`, `VAG_RUTA_SALIDA`) | Se importan los 2 Parameter Sets (formato no verificado: si falla, reportar el error exacto) |
| E02 | Importar `VOLUMEN_MENSUAL_VISA_SF043.dsx` (Designer > Import > DataStage Components) en una carpeta de pruebas | 30 jobs y 2 secuencias sin errores de importación |
| E03 | Compilar los 30 jobs y las 2 secuencias | Sin errores; revisar advertencias de columnas y de tipos (los tipos son supuestos) |
| E04 | Comparar cada job con el original: SQL, tipos, columnas, nombres de enlace | Registrar diferencias; completar los esqueletos marcados `SUPUESTO` (CAN1, CAN2, EMI1, EMI2, CNTPLA1, CNTPLA2_SUB, SALDO) |
| E05 | Ejecutar `JOB_EXT_VOLUMEN_TRX_VOLM` con corte 20260930; consulta Q1b previa | Sin duplicados por parámetros repetidos; conteo menor o igual al original |
| E06 | Ejecutar `JOB_TRF_VOLUMEN_TRX_VOLM` con valores con decimales y un reverso negativo | `_TOTAL` es el techo a peso entero; **validar con funcional** el tratamiento de reversos y la precisión |
| E07 | Ejecutar `VISA_VOLM_01` y consulta Q3 (cuentas fuera de la foto) | Confirmar que el predicado del filtro (supuesto) es el que pidió el área; verificar el residual de $620.028 |
| E08 | Ejecutar `ANT4_VOLM_03` con un BIN solo en facturación y uno solo en plásticos | El primero sale en la salida principal y en `EXC_…txt`; el segundo no se conserva (límite del LEFT JOIN): decidir con el equipo |
| E09 | Verificar que el Oracle Connector acepta `Schema` con el Parameter Set y los SQL con comentarios `/* … */` | Ejecuta sin error |
| E10 | Ejecutar `SEQ_PPAL_VOLUMEN_MENSUAL` completa: fechas, variables de usuario, `orchadmin dump`, consolidación, `SEQ_LOD` | Genera `VOLUMEN_VISAX.TXT`; revisar los comandos (supuestos) |
| E11 | Provocar un fallo en un job para probar `EXH_CAPTURA_EXCEPCION` | Termina por el terminador de excepción |
| E12 | Caso de septiembre de 2026 (sección 6) | Registrar diferencias de Compras, Impuestos y Avances |

Registrar para cada prueba: fecha, ejecutor, resultado y evidencia (conteos, log del job).

## 8. Supuestos (nada de esto consta en Kora)

| # | Supuesto | Dónde |
|---|---|---|
| S1 | Tipos de dato de todas las columnas: `NUM_*` Decimal(38,0); `*_TOTAL` y montos Decimal(20,2); `*_CONTEO` Decimal(10,0); `DTM_*` Timestamp; `STR_*` VarChar(100). Solo se conservaron los del punto de partida para `JOB_EXT_VOLUMEN_TRX_VOLM` | generador, `tipo_col` |
| S2 | Nombres de etapas y enlaces que Kora no lista (p. ej. `ORA_<job>`, `LNK_*`, `TFM_*`, `AGG_*`); se conservaron los que Kora sí da (jobs, `JN_*`, `PVT_GRUPOS_VOLM`, `TRF_NOM_VOLM`, `EXH_CAPTURA_EXCEPCION`, `SEQ_INI_*`, `SEQ_FIN_1`, `TEA_JOB_LOD_VOLUMEN_MENSUAL`, archivos) | generador |
| S3 | **GAP-014:** redondeo a **peso entero** con `Ceil` **por transacción antes de sumar**; en negativos/reversos `Ceil` va hacia +∞ (−100,5 → −100); sin tratamiento especial de signos | transformer TRX |
| S4 | **GAP-017:** el filtro de fecha se interpreta como `DTM_FCHA_CORTE = fecha del último corte` sobre la foto de cuentas, en un Filter `FLT_FECHA_CORTE` antes del primer join. Kora dice solo "añadir un filtro de fecha" | VISA_VOLM_01 |
| S5 | **GAP-018:** "BIN sin cruce" = fila sin `IND_UPDATE` (columna de la rama ANT4_02) tras el LEFT JOIN; archivo de excepciones `EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt` en `#PSET_RUTAS.VAG_RUTA_SALIDA#` con encabezado; la salida principal conserva todos los BIN | ANT4_VOLM_03 |
| S6 | SQL de extracción **no publicado en Kora** (CAN1, CAN2, EMI1, EMI2, CNTPLA1, CNTPLA2_SUB, SALDO): esqueletos con filtros de corte y nombres de columnas supuestos (`STR_NUM_PLASTICO`, `STR_DIM_CUE_COD_CUENTA_NK`, `NUM_PLAN`, `DTM_FCHA_CORTE` en FCT_COMPONENTE_SALDO); reglas de cuenta vigente sin completar | EXT_* |
| S7 | Jobs TRF intermedios (VISA_VOLM_02, ANT4_*, NIVEL_ACTIVIDAD, CIUDAD, GENERO, CNTPLA_*): solo las columnas que Kora nombra; sin las ~100 columnas de VISA_VOLM_02, sin las columnas chip ni `COMP_ELECTR_*`; colisión de columnas `INTERESCTE_*`/`INTERESMORA_*` entre SALDO y TRX resuelta conservando la de TRX | generador |
| S8 | Salida del Lookup de CAN/EMI hacia el dataset intermedio (`DS_VOL_CNTPLA_*`) como segundo enlace del Lookup; condición del Filter de CNTPLA_SUB (`STR_IND_MES In ('M','A')`) | CNTPLA_* |
| S9 | Archivos secuenciales: delimitador `;` también en intermedios, sin encabezado (Kora: los intermedios no tienen encabezado; la carga sí lo lleva); las 7 columnas de salida con nombres supuestos (`STR_BIN`, `STR_PASO`, `STR_INDICADOR`, `NUM_CONTEO`, `NUM_TOTAL`, `NUM_CONTEO_CHIP`, `NUM_TOTAL_CHIP`) | SF_* |
| S10 | Parameter Sets: solo `VAG_ORA_SCHEMA_ADMODS` y `VAG_RUTA_SALIDA` (los únicos que Kora nombra); defaults vacíos; tipo `0` (cadena); formato `DSPARAMETERSET` **no verificado**. Defaults de los parámetros de job también vacíos (el punto de partida traía 20260930) | PSETS |
| S11 | `SEQ_PPAL`: **30** actividades de job (una por job, `SEQ_LOD` incluida) frente a las **39** del original: Kora no dice qué jobs se repiten ni con qué parámetros. Las dependencias, la ubicación de los 6 sincronizadores (`SEQ_INI_1/2/3`, `SEQ_FIN_1/2/3`; Kora solo nombra `SEQ_INI_1/2/3` y `SEQ_FIN_1…`) y los nombres de actividades de usuario/comando/terminador son un orden lógico derivado del texto de Kora | SEQ_PPAL |
| S12 | Comandos: sintaxis de `orchadmin dump` y rutas de los temporales (`TMP_FECHA_ULT_CORTE*.txt` bajo `VAG_RUTA_SALIDA`) y ubicación de los DataSet; el comando de consolidación sigue el texto de `analisis_dsx` (GAP-021), que Kora marca como no confirmado | SEQ_PPAL |
| S13 | `VAP_EJECUCION = 1` y `VAP_CONTADOR = 1` (Kora: contador fijo en 1, GAP-023); `VAP_ETL_VISA_MES = Left(fecha de corte, 6)`; el manejador de excepciones captura y termina con `Abort` | SEQ_PPAL |
| S14 | `SEQ_GEN_INVOCAR_PAQ_GENERICO` no se genera (decisión 03/12/2026, GAP-022: no aplica) | — |

## 9. Gaps que siguen con el área funcional (NO implementados) y GAP-003

| Gap | Tema | Estado |
|---|---|---|
| 049 | Código de VOLUMEN_DIARIO (bloquea el diagnóstico de Impuestos) | Pendiente funcional |
| 005 | PASO 12 vacío | Pendiente funcional |
| 025 | Primer periodo de reproceso | Pendiente funcional |
| 026 | Reproceso idempotente | Pendiente funcional |
| 036 | Ambientes, versionado y despliegue | Pendiente funcional |
| 039 | HU-01 en borrador (v0.3) | Pendiente funcional |
| 048 | `rejects=continue` y archivos vacíos (el JOB_LOD conserva el comportamiento original) | Pendiente funcional |
| 011 | Esquema fijo `ADMODS.` en CAN2 (se conserva como el original) | Pendiente funcional |
| 044 | Corte anterior sin excluir el día 15 (se conserva como el original) | Pendiente funcional |
| 003 | Clasificación del 8211 (falta el tipo de operación de PASO 05: CPE, CPM, CNI, CEN, CIE o CEI) | **No implementado** |
| 014 (parcial) | Tratamiento de reversos y signos, y precisión del redondeo | Falta definición funcional; se aplicó el supuesto S3 |

## 10. Diferencias entre la petición y Kora que conviene saber

- La petición habla de "32 jobs (14 de extracción, 14 de transformación, 1 de carga)". Kora (inventario y `analisis_dsx` GAP-024) da **14 EXT + 15 TRF + 1 LOD = 30 jobs paralelos + 2 secuencias = 32 objetos**. El DSX sigue Kora (15 TRF; `JOB_TRF_NIVEL_ACTIVIDAD_VOLM` es el que completa los 15).
- Las 39 actividades de job de `SEQ_PPAL` no se reproducen (S11).
- El archivo `docs/SF-043_prueba_unitaria.md` (nombre anterior, del punto de partida) queda reemplazado por este documento.
