# SF-059 · Pruebas del DSX del ETL Anexo 2

Archivo probado: `datastage/ANEXO_2/ANEXO_2_SF059.dsx` (copia byte a byte de `ejemplo_ANEXO_2_SF059.dsx`, SHA-256 `e727068af5de0b271ab0b3414cb02f46acac11fd256595828f268349ff014bd3`).

## Qué se ejecutó
Validador de referencia `validar_dsx.ps1` con PowerShell 7.7.1 y `reglas_dsx_11.7.json` (no se usó `tools/validar_dsx.py`):

```
Archivo: datastage/ANEXO_2/ANEXO_2_SF059.dsx
Jobs: 4 -> JOB_EXT_ODS_ANX2, JOB_EXT_MDM_ANX2, JOB_TRF_OBLIGACIONES_ANX2, SEQ_ANEXO_2
Errores: 0
Avisos: 0
```

Comprobaciones que cubre el validador: CRLF, sin BOM, HEADER, BEGIN/END balanceados, identificadores únicos, referencias entre stages y links, atributos obligatorios, ningún atributo fuera de obligatorios más opcionales, sin DSPARAMETERSET y sin credenciales literales.

Comprobación adicional: el archivo tiene 8118 saltos CRLF, 0 LF sueltos, sin BOM y solo caracteres ASCII.

## Cambios respecto al ejemplo
Ninguno. El archivo es idéntico byte a byte (mismo SHA-256). Kora no define un valor distinto de tipo de cruce, normalización de llave, roles duplicados o conexión MDM; esos puntos quedan como decisiones provisionales en `LEERME.txt`.

## Qué no se probó
- Importación en DataStage 11.7.
- Compilación de los jobs y de la secuencia.
- Ejecución contra ODS y MDM, y el resultado de `DS_OBLIGACIONES_ANX2`.
- Creación de PSET_ADMMDM y PSET_ADMSARC (a cargo del usuario).

Estas pruebas quedan pendientes del usuario en DataStage.
