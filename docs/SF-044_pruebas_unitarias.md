# SF-044 - Pruebas unitarias del DSX de Reporte de Sostenibilidad

Archivo: `datastage/SOSTENIBILIDAD/SOSTENIBILIDAD_SF044.dsx` (5 disenos).
**Estado:** la importacion y la compilacion en DataStage 11.7 **no se han probado**. Las pruebas de
"Validacion estatica" se ejecutaron sobre el archivo; las de DataStage y Oracle las debe ejecutar el usuario.

## 1. Validacion estatica (ejecutada)

| # | Prueba | Resultado esperado | Estado |
|---|---|---|---|
| E1 | `validar_dsx.ps1` sobre `reglas_dsx_11.7.json` | Jobs: 5; `Errores: 0`; `Avisos: 0` | Ejecutada, cumple |
| E2 | Formato | CP1252 sin BOM, solo CRLF, solo ASCII | Ejecutada, cumple |
| E3 | Sin `DSPARAMETERSET`, `DSEXECJOB`, `OrchestrateCode`, `JobControlCode` | Ausentes | Ejecutada, cumple |
| E4 | Columnas de las 3 entradas del Funnel | 60 columnas, mismo orden, SqlType 12, Precision 80 | Ejecutada, cumple |
| E5 | Alias del SELECT de cada extraccion | Los 60 alias, mismo orden que el slot main de Kora | Ejecutada, cumple |
| E6 | SQL sin `;`, sin `ORDER BY`, sin `'30092026'` | Cumple; `'#VAP_FECHA_CORTE#'` aparece 2 veces en ODS | Ejecutada, cumple |

## 2. Importacion y compilacion (pendiente, usuario)

| # | Prueba | Resultado esperado |
|---|---|---|
| I1 | Crear PSET_ADMTRADE y PSET_ADMSARC (ver LEERME.txt) | Grupos disponibles en el proyecto |
| I2 | Importar el DSX (disenos) | 5 objetos importados sin errores |
| I3 | Compilar los 4 jobs y la secuencia | Sin errores de compilacion |

## 3. Extracciones (pendiente, usuario)

| # | Job | Entrada | Resultado esperado |
|---|---|---|---|
| X1 | JOB_EXT_BANKTRADE_SOST | PSET_ADMTRADE | DS_EXT_BANKTRADE_SOST.ds con 60 columnas; FUENTE = 'BANKTRADE'; columnas ajenas = ' ' |
| X2 | JOB_EXT_ODS_SOST | VAP_FECHA_CORTE = fecha con saldos | DS_EXT_ODS_SOST.ds con 60 columnas; FUENTE = 'ODS' |
| X3 | JOB_EXT_ODS_SOST | Fecha sin saldos | 0 filas, sin error |
| X4 | JOB_EXT_SARC_SOST | PSET_ADMSARC | DS_EXT_SARC_SOST.ds con 60 columnas; FUENTE = 'SARC'; tablas TBL* resueltas sin prefijo |
| X5 | Los 3 EXT | Cualquiera | Sin errores de truncamiento (valores <= 80 caracteres); formato de fechas legible |
| X6 | Los 3 EXT | Conteo | Filas del dataset = filas del SQL ejecutado a mano en cada origen |

## 4. Transformacion y secuencia (pendiente, usuario)

| # | Job | Resultado esperado |
|---|---|---|
| T1 | JOB_TRF_OBLIGACIONES_SOST | DS_OBLIGACIONES_SOST.ds con 60 columnas y filas = suma de los 3 datasets |
| T2 | JOB_TRF_OBLIGACIONES_SOST | Todas las filas tienen FUENTE informada; cuenta por FUENTE = filas de cada dataset |
| T3 | SEQ_SOSTENIBILIDAD, caso feliz | Las 3 extracciones en paralelo; el sequencer All espera las 3; luego corre el TRF |
| T4 | SEQ_SOSTENIBILIDAD, falla una extraccion | El TRF no se ejecuta; el Exception Handler llega al Terminator |
| T5 | SEQ_SOSTENIBILIDAD | VAP_FECHA_CORTE llega a JOB_EXT_ODS_SOST; PSET_RUTAS, PSET_ADMTRADE, PSET_ADMODS y PSET_ADMSARC llegan a cada job |
