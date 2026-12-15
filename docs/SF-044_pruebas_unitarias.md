# SF-044 · Pruebas unitarias · DSX Reporte de Sostenibilidad (DataStage 11.7)

Archivo bajo prueba: `datastage/SOSTENIBILIDAD/SOSTENIBILIDAD_SF044.dsx` (5 trabajos: `JOB_EXT_BANKTRADE_SOST`, `JOB_EXT_SARC_SOST`, `JOB_EXT_FLEXCUBE_SOST`, `JOB_TRF_OBLIGACIONES_SOST`, `SEQ_REPORTE_SOSTENIBILIDAD`).

**Alcance honesto.** El DSX **no se importó ni se ejecutó en DataStage** (no hay motor disponible en esta corrida). Las pruebas marcadas **EJECUTADA** son estructurales y se corrieron con `tools/validar_dsx.py`. Las marcadas **EQUIPO** debe correrlas el equipo en DataStage 11.7 cuando Kora entregue lo pendiente. Las consultas SQL, las columnas, la regla de homologación y el modo de unión **no existen en Kora**: las pruebas que dependen de ellos quedan condicionadas y no se inventaron datos de prueba.

## 1. Pruebas ejecutadas aquí (estructurales)

Comando: `python3 tools/generar_dsx.py datastage/SOSTENIBILIDAD/SOSTENIBILIDAD_SF044.dsx && python3 tools/validar_dsx.py datastage/SOSTENIBILIDAD/SOSTENIBILIDAD_SF044.dsx`

| Id | Trabajo | Entrada | Resultado esperado | Estado |
|---|---|---|---|---|
| T01 | todos | cabecera | existe BEGIN/END HEADER | EJECUTADA, OK |
| T02 | todos | cabecera | ToolVersion 8 y ServerVersion 11.7.x | EJECUTADA, OK |
| T03 | todos | archivo | BEGIN/END balanceados y anidados | EJECUTADA, OK |
| T04 | todos | identificadores | identificadores de job únicos | EJECUTADA, OK |
| T05 | todos | identificadores | están los 5 trabajos esperados | EJECUTADA, OK |
| T06 | todos | registros | identificadores de registro y nombres de etapa únicos por trabajo | EJECUTADA, OK |
| T07 | todos | ROOT/V0 | existen y el nombre de ROOT es el del trabajo | EJECUTADA, OK |
| T08 | todos | pines | InputPins/OutputPins existen; toda etapa tiene pin | EJECUTADA, OK |
| T09 | todos | enlaces | cada enlace tiene las dos etapas y el Partner es simétrico | EJECUTADA, OK |
| T10 | todos | enlaces | mismo nombre de enlace en ambos extremos, direcciones coherentes | EJECUTADA, OK |
| T11 | todos | parámetros | nombres, valores y tipos consistentes; extracción = PSET de su fuente + PSET_RUTAS (RF-05) | EJECUTADA, OK |
| T12 | todos | referencias | todo `#PSET_X...#` usado está declarado | EJECUTADA, OK |
| T13 | extracción y consolidación | columnas | las columnas que existan son varchar(80) (RF-06); hoy no hay ninguna | EJECUTADA, OK (vacío) |
| T14 | extracción y consolidación | nombres | etapa `ORA_EXT_<F>_SOST`, enlace `LNK_ORA_DS_<F>_SOST`, dataset `DS_EXT_<F>_SOST`, unión con 3 entradas y salida `DS_OBLIGACIONES_SOST` / `LNK_FN_DS_OBLIGACIONES_SOST` | EJECUTADA, OK |
| T15 | extracción | conexión | servidor, usuario y contraseña con el texto de Kora por fuente | EJECUTADA, OK |
| T16 | extracción y consolidación | ruta | datasets en `#PSET_RUTAS.VAG_RUTA_DATASET#` + nombre | EJECUTADA, OK |
| T17 | extracción y consolidación | pendientes | consulta marcada PENDIENTE_KORA; modo de unión no fijado | EJECUTADA, OK |
| T18 | secuenciador | secuencia | 4 actividades; la consolidación depende solo del Sequencer que espera las 3 extracciones; hay Terminator y ExceptionHandler | EJECUTADA, OK |
| N1 | validador | DSX con un cierre END borrado | el validador falla | EJECUTADA, falla como se espera (T01, T02, T05) |
| N2 | validador | Partner apuntando a una etapa inexistente | falla T09 y T18 | EJECUTADA, falla como se espera |
| N3 | validador | variable de usuario SARC distinta a Kora | falla T15 | EJECUTADA, falla como se espera |
| N4 | validador | identificador de job duplicado | falla T04, T05, T07 | EJECUTADA, falla como se espera |
| N5 | validador | PSET_RUTAS no declarado en la consolidación | falla T12 | EJECUTADA, falla como se espera |

Resultado: 18 de 18 chequeos OK sobre el DSX generado; las 5 pruebas negativas fallan como se espera. Esto prueba la forma del archivo, no que DataStage lo acepte ni que los trabajos corran.

## 2. Pruebas que debe correr el equipo en DataStage 11.7

Cómo correrlas: importar el `.dsx` en Designer (Import > DataStage Components, marcar "Overwrite without query" solo en un proyecto de pruebas); compilar cada trabajo; ejecutar desde Director o con `dsjob -run -wait -jobstatus <proyecto> <trabajo>`; revisar el log en Director y los datasets con Data Set Management (`orchadmin` o la herramienta de Designer). Antes: crear/verificar los conjuntos de parámetros `PSET_ADMTRADE`, `PSET_ADMSARC`, `PSET_ADMFCPGG` y `PSET_RUTAS` con valores del entorno de pruebas (el DSX solo los referencia como parámetros; sus valores no están en Kora ni en el archivo).

| Id | Trabajo | Entrada | Resultado esperado y criterio de aprobación | Depende de |
|---|---|---|---|---|
| IMP-01 | todos | importar el DSX en un proyecto de pruebas | importa sin errores y los 5 trabajos aparecen en `\Jobs\SOSTENIBILIDAD` | nada |
| EXT-B1 | JOB_EXT_BANKTRADE_SOST | compilar | compila sin errores ni advertencias de propiedades vacías, salvo la consulta pendiente | consulta de BankTrade |
| EXT-B2 | JOB_EXT_BANKTRADE_SOST | pegar la consulta de Querys_BANKTRADE.txt y definir columnas varchar(80) con el alias del query | la etapa se conecta con `PSET_ADMTRADE` y devuelve filas | consulta y credenciales |
| EXT-B3 | JOB_EXT_BANKTRADE_SOST | ejecutar | termina OK; el dataset `DS_EXT_BANKTRADE_SOST` existe en la ruta de `PSET_RUTAS`; filas del dataset = filas de la consulta contra la base; mismas columnas y alias | consulta |
| EXT-B4 | JOB_EXT_BANKTRADE_SOST | credencial inválida | el trabajo falla con error de conexión visible en el log (no crea dataset parcial) | credenciales de prueba |
| EXT-S1 | JOB_EXT_SARC_SOST | compilar | compila; confirmar con el equipo si el conector es ODBC u Oracle y ajustar la etapa (hoy ODBC provisional) | decisión de conector SARC |
| EXT-S2 | JOB_EXT_SARC_SOST | consulta de Querys_SARC.txt, columnas varchar(80) | conecta por el DSN indicado en `PSET_ADMSARC` y devuelve filas | consulta, DSN |
| EXT-S3 | JOB_EXT_SARC_SOST | ejecutar | igual criterio que EXT-B3 con `DS_EXT_SARC_SOST` | consulta |
| EXT-S4 | JOB_EXT_SARC_SOST | credencial inválida | falla con error de conexión en el log | credenciales de prueba |
| EXT-F1 | JOB_EXT_FLEXCUBE_SOST | compilar | compila sin errores | consulta de Flexcube |
| EXT-F2 | JOB_EXT_FLEXCUBE_SOST | consulta de Querys_FC.txt, columnas varchar(80) | conecta con `PSET_ADMFCPGG` y devuelve filas | consulta y credenciales |
| EXT-F3 | JOB_EXT_FLEXCUBE_SOST | ejecutar | igual criterio que EXT-B3 con `DS_EXT_FLEXCUBE_SOST` | consulta |
| EXT-F4 | JOB_EXT_FLEXCUBE_SOST | credencial inválida | falla con error de conexión en el log | credenciales de prueba |
| TRF-1 | JOB_TRF_OBLIGACIONES_SOST | compilar | compila; la unión exige igual estructura en las 3 entradas | columnas definidas |
| TRF-2 | JOB_TRF_OBLIGACIONES_SOST | los 3 datasets de EXT-B3, EXT-S3, EXT-F3 con la misma estructura | filas de `DS_OBLIGACIONES_SOST` = suma de filas de los 3 datasets; ninguna fila perdida ni duplicada | regla de homologación y modo de unión |
| TRF-3 | JOB_TRF_OBLIGACIONES_SOST | un dataset de entrada con distinta estructura | el trabajo falla o homologa según la regla que defina Kora (hoy no definida) | regla de homologación |
| TRF-4 | JOB_TRF_OBLIGACIONES_SOST | valores largos, montos y fechas | confirmar si varchar(80) trunca o pierde tipo (riesgo abierto en Kora); criterio lo fija el equipo | decisión de riesgo |
| SEQ-1 | SEQ_REPORTE_SOSTENIBILIDAD | ejecutar con las tres extracciones en OK | corren las 3 extracciones y solo después la consolidación (revisar hora de inicio en el log) | los 4 trabajos listos |
| SEQ-2 | SEQ_REPORTE_SOSTENIBILIDAD | forzar fallo en una extracción | la secuencia termina con el Terminator y la consolidación no corre | los 4 trabajos listos |
| SEQ-3 | SEQ_REPORTE_SOSTENIBILIDAD | provocar una excepción (por ejemplo un trabajo inexistente) | actúa el ExceptionHandler y termina abortando | los 4 trabajos listos |
| SEQ-4 | SEQ_REPORTE_SOSTENIBILIDAD | revisar el log de la corrida | queda registro de cada actividad; la notificación y la ubicación de logs adicionales no están definidas en Kora | definición de errores y logs |

Total de pruebas del documento: 44 (23 ejecutadas aquí, 21 para el equipo).

## 3. Lo que ninguna prueba cubre todavía

Rendimiento y volumen, conexión real a las tres bases, contenido de las consultas y comprobación de la sintaxis del secuenciador al importar (se escribió sin un export de referencia de una secuencia; puede requerir ajuste o rehacerse en Designer).
