# Carga del catálogo de monedas (TBL_MONEDA) en AWS Glue

Reescribe el paquete ODI `PAQ_MRA_TBL_MONEDA` como un job de Glue Python Shell 3.9. Iniciativa SF-059, historias HU_MON_01 a HU_MON_07.

**Estado:** 20 pruebas unitarias en verde con datos sintéticos. No se ha ejecutado en AWS ni contra Oracle.

## Archivos

| Archivo | Contenido |
|---|---|
| `glue_mra_tbl_moneda.py` | Job |
| `test_glue_mra_tbl_moneda.py` | Pruebas unitarias |
| `plantilla_glue_job.yaml` | Plantilla de CloudFormation que crea el job (sin validar en AWS) |

## Flujo

1. Trae las monedas de SAM a `STG_MRA_SAM_MONEDA` y registra la extracción en `TBL_CARGAS`.
2. Limpia y valida, reemplaza `TBL_MONEDA` y registra la carga.
3. Guarda los rechazos en `TBL_INCONSISTENCIAS`.
4. Copia `TBL_MONEDA` a `STG_TBL_MONEDA`.

Se detiene en el primer error y el job termina como fallido.

**Por qué Python Shell y no Spark:** es un catálogo pequeño y `TBL_MONEDA` se debe borrar e insertar en una sola transacción de Oracle.

## Parámetros

| Parámetro | Obligatorio | Descripción |
|---|---|---|
| `--secreto_mra`, `--secreto_stg` | Sí | Secretos de Secrets Manager con `username`, `password`, `host`, `port` y `service_name` |
| `--esquema_mra`, `--esquema_stg` | Sí | Esquemas de las tablas finales y del área intermedia |
| `--secreto_sam`, `--consulta_sam` | Para extraer | Conexión a SAM y SELECT que devuelve código y descripción, en ese orden |
| `--omitir_extraccion` | No | `true` usa lo que ya hay en `STG_MRA_SAM_MONEDA`. Solo para pruebas; no registra la extracción |
| `--usuario` | No | Usuario que se guarda en `TBL_CARGAS`. Por defecto `GLUE` |

## Supuestos por confirmar

| N.° | Supuesto | Diferencia con ODI |
|---|---|---|
| S1 | La consulta a SAM llega por parámetro, porque el export de ODI no la trae. Sin ella, el job registra `FALLO` y se detiene. | Falta información |
| S2 | Si SAM no devuelve datos o ninguna moneda es válida, el job falla y conserva el catálogo anterior. | Sí: ODI dejaba la tabla vacía con `EXITO` |
| S3 | `NUM_NRO_REGISTROS` guarda la cantidad real: extraídos o cargados. | Sí: ODI guardaba 0 |
| S4 | Si fallan los rechazos o la copia, `TBL_CARGAS` conserva la carga con `EXITO` y el job termina fallido. | No |
| S5 | Un código repetido rechaza todas sus copias; los registros sin código quedan en un solo rechazo. | No |
| S6 | `STR_ETAPA` se guarda como `CARGA`, sin salto de línea. | Sí: ODI agregaba un salto de línea |
| S7 | `STG_TBL_MONEDA` se reemplaza en una transacción: si falla, conserva los datos anteriores. | Sí: ODI la vaciaba antes |
| S8 | Todo error de extracción, incluida la conexión a SAM, registra `FALLO`. Si no hay conexión a MRA o a staging, no queda registro y el job falla. | En parte: ODI no registraba si la extracción no arrancaba |
| S9 | Las tablas siguen en Oracle con la misma estructura, en dos conexiones: MRA y área intermedia. | No |
| S10 | La red, el rol, los secretos, la conexión de Glue y la programación los define el equipo de infraestructura. | No aplica |

## Pruebas

```
python -m unittest -v test_glue_mra_tbl_moneda
```

Solo necesita Python 3.9 o superior. Ejecuta el SQL en SQLite en memoria; `SYSDATE` se simula.

| Historia o supuesto | Qué se prueba |
|---|---|
| HU_MON_01, S1 | Carga desde SAM; sin consulta definida falla; usar staging actual |
| HU_MON_02 | Espacios, mayúsculas, repetidos, vacíos, nulos y doble motivo |
| HU_MON_03, S2 | Reemplazo completo; un error conserva el catálogo anterior; origen vacío o todo rechazado |
| HU_MON_04 | Contenido del rechazo; se conservan los anteriores |
| HU_MON_05, S7 | Copia igual; un error conserva la copia anterior |
| HU_MON_06, S3 | Registros de `TBL_CARGAS` completos, con cantidad real |
| HU_MON_07 | Orden, detención ante error y nueva ejecución después de una falla |

**Sin cubrir:** conexión real a Oracle y SAM, Secrets Manager, permisos, red y la plantilla en AWS.
