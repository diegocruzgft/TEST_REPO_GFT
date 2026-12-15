# Pruebas unitarias SF-059 - DSX ETL Anexo 2 (DataStage 11.7)

**Proyecto:** BOC - ETL - Modernización ETLs Anexo 2 · **Petición:** d2a9addb (desarrollo) · **Fecha:** 14/12/2026
**Entregable bajo prueba:** `datastage/ANEXO_2/ANEXO_2_SF059.dsx` (rama `feature/SF-059-141226`)

## 1. Alcance y advertencia

El DSX contiene cuatro objetos construidos solo con lo que Kora especifica: `JOB_EXT_ODS_ANX2`, `JOB_EXT_MDM_ANX2`, `JOB_TRF_OBLIGACIONES_ANX2` y el secuenciador `SEQ_ANEXO_2`. No había un export original de DataStage para tomar como base (no consta en Kora, en la carpeta de entregas ni en el repositorio, que estaba vacío).

**Lo que NO se hizo:** el DSX no fue importado, compilado ni ejecutado en DataStage (no hay servidor). Lo único ejecutado aquí es la validación estructural de la sección 2. Las propiedades internas del conector Oracle, del Join y de las actividades del secuenciador, y el tipo de los grupos de parámetros se escribieron con nombres razonables pero sin poder compararlos con un export real: deben verificarse al importar (pruebas E01 a E03).

## 2. Pruebas ejecutadas en este entorno (resultado real)

Script: `tools/validar_dsx.py` (lee el DSX y el generador `tools/generar_dsx.py`). Resultado: **36/36 chequeos OK**.

| ID | Qué prueba | Resultado |
|---|---|---|
| T01-T03 | Cabecera BEGIN/END HEADER, ToolVersion 8, ServerVersion 11.7.x | OK |
| T04 | Bloques BEGIN/END balanceados y bien anidados | OK |
| T05-T06 | Cuatro jobs esperados, identificadores únicos | OK |
| T07-T08 | Identificadores de registro únicos por job; ROOT y V0 presentes; nombre de ROOT igual al identificador | OK |
| T09-T11 | Pines de cada etapa existen; Partner simétrico (cada enlace tiene etapa origen y destino); toda etapa tiene pines | OK |
| T12-T13 | Mismas columnas y mismo nombre de enlace en ambos extremos; sin columnas repetidas | OK |
| T14 | Parámetros, valores por defecto y tipos del mismo tamaño; todo `#PARAM#` usado está declarado en el job | OK |
| T15-T16 | ODS con 52 columnas y MDM con 23 columnas en el enlace de salida | OK |
| T17-T18 | Las columnas del enlace coinciden en orden y alias con el SELECT de cada query (se extraen del texto SQL del DSX) | OK |
| T19 | Todas las columnas de salida son varchar(80) (450 definiciones de columna) | OK |
| T20 | ODS: fecha de operación parametrizada (dos usos) y sin la fecha fija 20260423 | OK |
| T21-T22 | MDM: sin el filtro de prueba por identificación; roles 1000001, 1000003, 1000017 y filtros de activos presentes | OK |
| T23 | Ambos SQL sin ';' final ni ORDER BY | OK |
| T24 | ODS: filtros de Kora presentes (etiqueta, medio TLR, agrupaciones 179, J061/J070/J073 con cuenta 21051501, B236/B307/W309, exclusión del acuerdo) | OK |
| T25 | El SQL ODS del DSX equivale al query fuente de Kora salvo la fecha parametrizada y las comillas del XPath | OK |
| T26 | La regla de NRO_PRODUCTO y el LPAD de Kora se conservan sin cambios (su corrección está pendiente en Kora) | OK |
| T27 | Nomenclatura de etapas, enlaces y datasets según Kora | OK |
| T28 | Los cinco dataset usan `#PSET_RUTAS.$VAG_RUTA_DATASET#` más el nombre | OK |
| T29-T30 | Conexión ODS según Kora; conexión MDM literal del documento fuente (variables en duda) | OK |
| T31-T33 | Cruce: 75 columnas de salida sin repetir; llave NRO_PRODUCTO = NUM_PRODUCTO con partición hash y orden en ambas entradas; entradas y salida coherentes con los datasets | OK |
| T34-T36 | Secuenciador: ejecuta los tres jobs; extracciones sin entrada y cruce solo tras un Sequencer en modo All con ambas extracciones OK; parámetros pasados existen en el job llamado | OK |
| N01 | Prueba del validador: se cambió a propósito un Partner | El validador falló en T10 (detecta el defecto) |
| N02 | Prueba del validador: se quitó el filtro de participante activo del MDM | El validador falló en T22 |
| N03 | Prueba del validador: se borró el cierre de un subregistro | El validador falló en T04 |

Cómo repetirlas: `python3 tools/generar_dsx.py datastage/ANEXO_2/ANEXO_2_SF059.dsx` y luego `python3 tools/validar_dsx.py datastage/ANEXO_2/ANEXO_2_SF059.dsx`.

## 3. Pruebas que debe ejecutar el equipo en DataStage 11.7 (NO ejecutadas aquí)

Requisitos: proyecto de pruebas (no producción); grupos de parámetros `PSET_ADMODS`, `PSET_ADMMDM`, `PSET_ADMSARC` y `PSET_RUTAS` existentes con sus variables; acceso a ADMODS y ADMMDM (o a copias de prueba con datos sintéticos, ver sandbox aprobado en Kora).

### 3.1 Instalación y compilación

| ID | Job | Pasos | Esperado / criterio de aprobación |
|---|---|---|---|
| E01 | Todos | Importar el DSX con Designer (Import > DataStage Components) en el proyecto de pruebas. | Se importan 4 objetos sin errores. Si falla, anotar el mensaje y el objeto (indica diferencias de formato por corregir en el generador). |
| E02 | Todos | Abrir cada job y revisar propiedades del conector Oracle, del Join y del secuenciador; compilar (F7). | Compila sin errores. Si el conector pide propiedades faltantes, completarlas y registrar cuáles. |
| E03 | Todos | Revisar que los grupos de parámetros aparecen como tales en la pestaña de parámetros de cada job. | Aparecen `PSET_*` como grupos y `VAP_FECHA_OPERACION` como texto. |

### 3.2 JOB_EXT_ODS_ANX2

| ID | Entrada | Esperado | Criterio |
|---|---|---|---|
| E04 | `VAP_FECHA_OPERACION=20260423` (aaaammdd), ADMODS con al menos una transacción de cada tipo: medio TLR; código en agrupación 179_CODIGOS_PRODUCTOS_TRX_EFECTIVO; J061/J070/J073 con cuenta 21051501; B236/B307/W309 | DS_EXT_ODS_ANX2 con esas transacciones, 52 columnas varchar(80) con los alias del query | Conteo del dataset = conteo del query ejecutado directamente en Oracle con la misma fecha |
| E05 | Transacciones de otra fecha, etiqueta distinta de TXN_AMOUNT, código excluido (179_CODIGOS_PRODUCTOS_EXCLUIDOS), acuerdo 01401814018 | No aparecen en el dataset | Ninguna fila de esos casos en el dataset |
| E06 | Misma ejecución con fecha distinta (p. ej. 20260424) | El resultado cambia con la fecha | El parámetro gobierna el filtro; sin fecha fija |
| E07 | Transacción con UDFTRACK de menos de 16 caracteres antes del primer signo igual | NRO_PRODUCTO queda con '-' (comportamiento actual del query, pendiente de regla en Kora) | Registrar el resultado; no se aprueba ni rechaza, queda como evidencia para la decisión |
| E08 | Valores monetarios, fechas y NUM_DIM_CLIENTE_SK de muestra | Se leen como texto (varchar 80) | Sin errores de conversión; registrar truncamientos o fallos del CAST |
| E09 | Datos de ADMODS vacíos para la fecha | Dataset vacío y job termina bien | Job en estado OK con cero filas |

### 3.3 JOB_EXT_MDM_ANX2

| ID | Entrada | Esperado | Criterio |
|---|---|---|---|
| E10 | ADMMDM con participantes, contratos, roles e identificaciones activos | DS_EXT_MDM_ANX2 con 23 columnas varchar(80) | Conteo = query ejecutado en Oracle sin filtro de identificación |
| E11 | Participante inactivo, relación terminada, contrato terminado, identificación no vigente | No aparecen | Ninguna fila de esos casos |
| E12 | Roles 1000001, 1000003, 1000017 y otro rol | Solo los tres roles | Ninguna fila con otro rol |
| E13 | Conexión | El job conecta con los valores de PSET_ADMMDM y PSET_ADMSARC | Si no conecta, registrar qué variable falta (pregunta abierta en Kora sobre las variables correctas y sobre Oracle u ODBC) |
| E14 | Columnas con alias provisionales (LAST_UPDATE_USER, LAST_UPDATE_DT, START_DT, END_DT, LAST_UPDATE_USER_CR) | Valores del contrato vs. de la relación en la columna que corresponde | Validar con el área funcional los alias definitivos |

### 3.4 JOB_TRF_OBLIGACIONES_ANX2

| ID | Entrada | Esperado | Criterio |
|---|---|---|---|
| E15 | Datasets de E04 y E10 con un NRO_PRODUCTO igual a un NUM_PRODUCTO | Una fila en DS_OBLIGACIONES_ANX2 con las 75 columnas | La fila trae datos de ODS y de MDM |
| E16 | Transacción cuyo NRO_PRODUCTO no existe en MDM | Con la etapa por defecto (cruce interno) no aparece | Registrar resultado; el tipo de cruce está pendiente en Kora |
| E17 | NRO_PRODUCTO de 16 caracteres frente a NUM_PRODUCTO de 9 con ceros a la izquierda | No cruzan (no hay normalización definida) | Registrar el efecto; es el hallazgo de normalización de llaves pendiente |
| E18 | Un producto con los tres roles | Una fila por rol (el cruce no filtra rol) | Registrar el conteo; decisión de titular vs. todos pendiente |
| E19 | Particionado | Entradas con partición hash y orden por la llave | Revisar en el log del job que no se agregan reparticiones ni se avisa de orden |

### 3.5 SEQ_ANEXO_2

| ID | Escenario | Esperado | Criterio |
|---|---|---|---|
| E20 | Ambas extracciones terminan bien | El cruce se ejecuta | Los tres jobs en OK en el Director |
| E21 | Forzar fallo en JOB_EXT_ODS_ANX2 (conexión inválida) | El cruce NO se ejecuta | JOB_TRF no aparece iniciado |
| E22 | Forzar fallo en JOB_EXT_MDM_ANX2 | El cruce NO se ejecuta | Idem |
| E23 | Código de retorno de cada job | Visible en el log del secuenciador/Director | Registrar dónde se ve; la persistencia del registro no está especificada |
| E24 | Paralelismo | Las dos extracciones arrancan a la vez | Horas de inicio casi iguales; confirmar si el equipo las quiere en serie (pendiente en Kora) |

Registrar para cada prueba: fecha, ejecutor, resultado (aprobada/falla) y evidencia (conteos, capturas del log).

## 4. Cobertura y límites
- Ejecutadas aquí: 36 chequeos estructurales y 3 pruebas negativas del validador (39 pruebas).
- Pendientes en DataStage: 24 pruebas (E01 a E24).
- Lo que Kora deja abierto (cruce, tipos de datos, conexión MDM, secuenciador, consumo del dataset final) no tiene criterio de aprobación definido; las pruebas E07, E13 a E18 y E24 solo recogen evidencia para esa decisión.

## 5. Grupos de parámetros (Parameter Sets) — SF-044, 15/12/2026

Archivo: `datastage/ANEXO_2/ANEXO_2_PSETS.dsx` (se genera con `python3 tools/generar_parameter_sets.py datastage/ANEXO_2/ANEXO_2_PSETS.dsx`). **El formato del registro de grupo de parámetros se escribió sin un export de referencia y NO está verificado**: si DataStage lo rechaza al importar, crear los cuatro grupos a mano en Designer con esta tabla. Los valores por defecto quedan vacíos (no constan en Kora).

| Grupo | Variable | Tipo | Quién la usa |
|---|---|---|---|
| PSET_ADMODS | $VAG_ORA_URI_ADMODS | texto | JOB_EXT_ODS_ANX2 (servidor) |
| PSET_ADMODS | $VAG_ORA_USU_ADMODS | texto | JOB_EXT_ODS_ANX2 (usuario) |
| PSET_ADMODS | $VAG_ORA_PASS_ADMODS | cifrado | JOB_EXT_ODS_ANX2 (contraseña) |
| PSET_ADMMDM | $VAG_ORA_USU_ADMODMDM | texto | JOB_EXT_MDM_ANX2 (usuario; nombre del documento fuente, en duda en Kora) |
| PSET_ADMMDM | $VAG_ORA_PASS_ADMODMDM | cifrado | JOB_EXT_MDM_ANX2 (contraseña; en duda en Kora) |
| PSET_ADMSARC | $VAG_ODBC_URI_ADMSARC | texto | JOB_EXT_MDM_ANX2 (origen; hoy así en el documento fuente, en duda en Kora) |
| PSET_RUTAS | $VAG_RUTA_DATASET | texto | los cinco datasets (ruta base) |

No hay variables de esquema: Kora no define esquemas ni parámetros de esquema, y no se inventaron.

## 6. Casos de datos adicionales para el equipo (no ejecutados aquí)

| ID | Job | Entrada | Esperado | Criterio |
|---|---|---|---|---|
| E25 | JOB_EXT_ODS_ANX2 | Transacción con columnas nulas (por ejemplo monto o fecha vacíos) | La fila llega al dataset con la columna vacía, sin error de conversión | Conteo igual al query; registrar columnas nulas |
| E26 | JOB_EXT_MDM_ANX2 | Producto con contrato sin identificación vigente o con columnas nulas | Solo las filas que cumplen los filtros de activos; los nulos pasan vacíos | Conteo igual al query; sin filas inactivas |
| E27 | JOB_TRF_OBLIGACIONES_ANX2 | 3 productos en ODS y 2 en MDM (1 sin pareja) | Con cruce interno: filas = productos con pareja; el que no tiene pareja no aparece | Conteo esperado documentado por el equipo; el tipo de cruce está pendiente en Kora |
| E28 | JOB_TRF_OBLIGACIONES_ANX2 | Llave nula en una entrada | La fila no cruza | Registrar si se pierde o se rechaza |
| E29 | JOB_TRF_OBLIGACIONES_ANX2 | Conteos | Filas de DS_OBLIGACIONES_ANX2 = filas con pareja; columnas = 75 | Comparar contra una consulta de control del equipo |

## 7. Pruebas automatizadas en el repositorio

`tests/test_sf059_dsx.py` (16 pruebas unittest): 7 sobre el DSX válido (36 chequeos del validador, 4 jobs, 52+23+75 columnas, llave del cruce, rutas parametrizadas, secuenciador), 3 sobre los grupos de parámetros (variables usadas declaradas, valores vacíos, tamaños) y 6 negativas con copias dañadas. Comando: `python3 -m unittest discover -s tests -v`. Resultado el 15/12/2026: 16 de 16 pasan.

## 8. Supuestos que siguen abiertos (marcados en el DSX, sin inventar)
Nombre y tipo de unión de la etapa de cruce (cruce interno provisional); normalización de las llaves (sin normalizar); conector Oracle u ODBC para MDM (provisional); nombre y modo del secuenciador (SEQ_ANEXO_2, paralelo provisional); consumidor del dataset final; alias de cinco columnas de MDM; tipo de parámetro del grupo (13) a verificar al importar.

## 9. Orden de importación en DataStage 11.7

1. `datastage/ANEXO_2/ANEXO_2_PSETS.dsx`: primero, porque los jobs referencian los grupos de parámetros (si el formato del grupo es rechazado, crearlos a mano según la sección 5).
2. `datastage/ANEXO_2/ANEXO_2_SF059.dsx`: los tres jobs (JOB_EXT_ODS_ANX2, JOB_EXT_MDM_ANX2, JOB_TRF_OBLIGACIONES_ANX2) y el secuenciador SEQ_ANEXO_2.
3. Compilar los tres jobs y luego el secuenciador; después correr las pruebas E01 a E03 de la sección 3.
