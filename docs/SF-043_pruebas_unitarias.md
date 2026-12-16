# SF-043 - Pruebas unitarias del DSX VOLUMEN_MENSUAL_VISA_SF043

## Que se ejecuto
- `pwsh -NoProfile -File validar_dsx.ps1 -Dsx datastage/VISA/VOLUMEN_MENSUAL_VISA_SF043.dsx` tras cada commit (copia base, normalizacion, GAP-047, GAP-018): siempre Errores: 0, Avisos: 0.
- Comparacion linea a linea (python, lineas decodificadas CP1252) contra VOLUMEN_MENSUAL_VISA_REAL.dsx: solo se movieron las lineas 6550, 6801 y 39104. Mismo numero de lineas (87392 al partir por CRLF).
- Verificacion de formato: sin BOM, 87391 CRLF = 87391 LF, sin CR sueltos, decodifica como CP1252, mismos 365 bytes no ASCII que la base.
- No se uso tools/validar_dsx.py ni validadores de rondas previas.

## Salida completa del validador (archivo final)
```
Archivo: datastage/VISA/VOLUMEN_MENSUAL_VISA_SF043.dsx
Jobs: 32 -> JOB_EXT_CUENTA_PLASTICO_VOLM, JOB_EXT_FECHA_ULT_CORTE_ANT, JOB_EXT_FECHA_ULT_CORTE_VOLM, JOB_EXT_VOLUMEN_AUT_VOLM, JOB_EXT_VOLUMEN_CNTPLA_CAN1_VOLM, JOB_EXT_VOLUMEN_CNTPLA_CAN2_VOLM, JOB_EXT_VOLUMEN_CNTPLA_EMI1_VOLM, JOB_EXT_VOLUMEN_CNTPLA_EMI2_VOLM, JOB_EXT_VOLUMEN_CNTPLA1_VOLM, JOB_EXT_VOLUMEN_CNTPLA2_SUB_VOLM, JOB_EXT_VOLUMEN_SALDO_VOLM, JOB_EXT_VOLUMEN_TRX_VOLM, JOB_EXT_VOLUMEN_VISA_CIUDAD_VOLM, JOB_EXT_VOLUMEN_VISA_GENERO_VOLM, JOB_LOD_VOLUMEN_MENSUAL, JOB_TRF_NIVEL_ACTIVIDAD_VOLM, JOB_TRF_VOLUMEN_AUT_VOLM, JOB_TRF_VOLUMEN_CIUDAD_VOLM, JOB_TRF_VOLUMEN_CNTPLA_CAN_VOLM, JOB_TRF_VOLUMEN_CNTPLA_EMI_VOLM, JOB_TRF_VOLUMEN_CNTPLA_SUB_VOLM, JOB_TRF_VOLUMEN_GENERO_VOLM, JOB_TRF_VOLUMEN_MENSUAL_VOLM_01, JOB_TRF_VOLUMEN_SALDO_VOLM, JOB_TRF_VOLUMEN_TRX_VOLM, JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01, JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02, JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03, JOB_TRF_VOLUMEN_VISA_VOLM_01, JOB_TRF_VOLUMEN_VISA_VOLM_02, SEQ_LOD_VOLUMEN_MENSUAL, SEQ_PPAL_VOLUMEN_MENSUAL
Errores: 0
Avisos: 0
```

## Cambios aplicados
| Gap | Job | Stage | Valor anterior | Valor nuevo |
|---|---|---|---|---|
| GAP-047 | JOB_EXT_VOLUMEN_TRX_VOLM | conector Oracle de transacciones (SQL, lineas 6550 y 6801) | `TBL_PARAMETROS_CODTRX_TASA CODTRX_TASA_SRC_RM` | `(select distinct STR_CODIGO_TRANSACCION, STR_ESTADO, STR_RANGO_VALOR, STR_TIPO_OPERACION from <esquema>.TBL_PARAMETROS_CODTRX_TASA) CODTRX_TASA_SRC_RM` |
| GAP-018 | JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03 | JN_VOLUMEN_VISA (linea 39104) | `operator = innerjoin` | `operator = leftouterjoin` |

## No aplicado
| Gap | Motivo |
|---|---|
| GAP-018 (reporte de excepcion) | Requiere stage/link/archivo nuevo; no existe en el export. |
| GAP-017 | VOLM_01 solo tiene Joins y DataSets, no hay stage de filtro; Kora no define el filtro exacto. |
| GAP-014 | Kora: falta definir precision del redondeo y tratamiento de reversos y signos; el DSX no tiene redondeo que modificar. |
| GAP-003, 004, 016, 030, 035, 038 | Sin cambio tecnico definido en el DSX (valor funcional, documentacion o datos). |
| 049, 005, 025, 026, 036, 039, 048, 011, 040-042, 044 | Trasladados a funcional / pendientes. |

## Lo que no se probo
- Importacion y compilacion en DataStage 11.7: no es posible aqui; pendiente de la prueba del usuario.
- Ejecucion de los SQL contra Oracle ADMODS ni comparacion con septiembre de 2026 (sin acceso al ODS).
- Comportamiento en ejecucion de nulos tras el LEFT JOIN (columnas Nullable en el DSX, sin correr el job).
