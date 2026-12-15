# Plantilla para generar DSX importables en DataStage 11.7

**Uso:** norma obligatoria para toda petición de Smart Factory que genere archivos `.dsx` en los proyectos BOC – ETL (Volumen Mensual VISA, Modernización ETLs Anexo 2, Reporte Sostenibilidad).
**Fuente:** estructura del export real de DataStage 11.7 del servidor LDBOG284V, proyecto PRY_PLANOS_SALIDA (32 jobs de Volumen Mensual VISA). Exportado el 17/11/2026 y analizado el 15/12/2026.
**Archivos de esta plantilla:**

| Archivo | Qué es |
|---|---|
| `reglas_dsx_11.7.json` | Atributos obligatorios y opcionales de cada tipo de registro (OLEType). Se extrajeron del export real. Cualquier atributo que no esté aquí es inválido. |
| `validar_dsx.ps1` | Validador probado que aplica estas reglas. Devuelve 0 si el archivo cumple y 1 si no. |
| `ejemplo_ANEXO_2_SF059.dsx` | Ejemplo completo hecho con esta plantilla: 2 extracciones Oracle, 1 Join y 1 secuencia. Pasa el validador. **Todavía no se ha probado la importación en DataStage.** |
| `gen_anx2.ps1` | Script que generó el ejemplo. Sirve como implementación de referencia de cada registro. |

---

## 1. Regla principal

**No se inventa la estructura del DSX.** Cada registro se copia de un registro real del mismo tipo y solo se cambian nombres, SQL, columnas, rutas y parámetros.

- Si el proyecto ya tiene jobs en producción, se parte del export real de esos jobs y se aplican solo los cambios de la modernización.
- Si se necesita un stage que no está en el ejemplo, se pide al usuario un export real de un job que lo use. No se debe deducir su formato.

Los errores que salieron al importar los DSX anteriores son exactamente lo que esta plantilla evita:

| Error en DataStage | Causa | Regla |
|---|---|---|
| "expected to be in Windows format (CRLF)" | Saltos de línea LF | §2 |
| "No objects found for import!" | Bloque `DSPARAMETERSET` inventado | §4 |
| "Line 30: Missing Readonly for record ROOT" | Faltaban atributos obligatorios | §5 y `reglas_dsx_11.7.json` |

## 2. Formato del archivo

- Codificación **CP1252 sin BOM**. Se recomienda usar solo ASCII (sin tildes ni ñ) en nombres, descripciones y anotaciones.
- Saltos de línea **CRLF** en todas las líneas. En el repositorio hay que agregar un `.gitattributes` con `*.dsx text eol=crlf`.
- Sangría de 3 espacios por nivel: `BEGIN DSJOB` en la columna 0, `BEGIN DSRECORD` con 3 espacios y sus atributos con 6.
- Los valores van entre comillas dobles. Dentro de un valor, `\"` es una comilla y `\\` es una barra invertida. Ejemplos: `Category "\\Jobs\\ANEXO_2\\EXT"` y `Name "lookup\\type"`.
- Los valores de varias líneas (`FullDescription`, `AnnotationText`, `XMLProperties`) usan este formato:
  ```
        FullDescription =+=+=+=
  texto libre en varias lineas
  =+=+=+=
  ```
- Las fechas van como `"2026-12-15"`, y las horas con **puntos**: `"10.00.00"`.

## 3. HEADER (copiar tal cual)

```
BEGIN HEADER
   CharacterSet "CP1252"
   ExportingTool "IBM InfoSphere DataStage Export"
   ToolVersion "8"
   ServerName "LDBOG284V"
   ToolInstanceID "PRY_PLANOS_SALIDA"
   MDISVersion "1.0"
   Date "AAAA-MM-DD"
   Time "HH.MM.SS"
   ServerVersion "11.7"
END HEADER
```

Los únicos bloques de nivel superior permitidos son `HEADER` y `DSJOB`, uno por job o secuencia. **No se entregan ejecutables** (`DSEXECJOB`).

## 4. Grupos de parámetros (Parameter Sets)

- **No se generan.** El bloque `BEGIN DSPARAMETERSET` no se importa.
- Los grupos se referencian en `Parameters` dentro del ROOT de cada job:
  ```
        BEGIN DSSUBRECORD
           Name "PSET_RUTAS"
           Prompt "PSET_RUTAS parameters"
           Default "(As pre-defined)"
           ParamType "13"
           ParamLength "0"
           ParamScale "0"
        END DSSUBRECORD
  ```
- Un parámetro de texto normal lleva `ParamType "0"` y puede llevar `Default "valor"`.
- **Grupos que existen en el servidor:**

  | Grupo | Variables (nombre exacto) |
  |---|---|
  | `PSET_RUTAS` | `VAG_RUTA_DATASET`, `VAG_RUTA_TMP`, `VAG_RUTA_ENTRADA`, `VAG_RUTA_SALIDA` (**sin** `$`) |
  | `PSET_ADMODS` | `$VAG_ORA_URI_ADMODS`, `$VAG_ORA_USU_ADMODS`, `$VAG_ORA_PASS_ADMODS`, `VAG_ORA_SCHEMA_ADMODS` |

- Se usan así:
  - en atributos y en `XMLProperties`: `#PSET_RUTAS.VAG_RUTA_DATASET#` y `#PSET_ADMODS.$VAG_ORA_USU_ADMODS#`;
  - en los `ParameterValues` de las secuencias: `PSET_RUTAS`.
- Si se necesita un grupo nuevo (por ejemplo `PSET_ADMMDM` o `PSET_ADMSARC`), hay que ponerlo en el LEERME con sus variables y tipos, para que el usuario lo cree en el Designer antes de compilar.
- **Usuarios y contraseñas siempre como parámetro.** Nunca se escribe un valor literal. El validador lo rechaza.

## 5. Job paralelo (`JobType "3"`)

**Orden de registros dentro de `DSJOB`:**

1. `ROOT` (`CJobDefn`)
2. `V0` (`CContainerView`)
3. Cada stage, seguido de sus links (pines): `V0S0`, `V0S0P1`, …
4. La anotación (`CAnnotation`)

**ROOT.** Lleva los 43 atributos obligatorios de `reglas_dsx_11.7.json`, en este orden:

1. `Identifier`, `OLEType`, `Readonly "0"`, `Name`, `Description`, `NextID` (mayor que cualquier `V<n>` usado), `Container "V0"`.
2. `FullDescription` (multilínea), `JobVersion "56.0.0"`, `ControlAfterSubr "0"`.
3. `Parameters "CParameters"` + sus subrecords.
4. `MetaBag "CMetaProperty"` con estas propiedades APT: `AdvancedRuntimeOptions=#DSProjectARTOptions#`, `TraceMode=0`, `TraceSeq=1`, `TraceRecords=100`, `TraceSkip=0`, `TracePeriod=1`, `RecordJobPerformanceData=0`, `IdentList=<stages separados por |>`, `ClientCodePage=1252`.
5. `NULLIndicatorPosition "0"`, `IsTemplate "0"`, `NLSLocale ",,,,"`, `JobType "3"`, `Category "\\Jobs\\<PROYECTO>\\EXT|TRF|LOD"`.
6. El bloque fijo `CenturyBreakYear` … `RecordPerformanceResults` (ver el ejemplo).

`OrchestrateCode` es **opcional**: el export real tiene jobs sin él. Se omite y DataStage lo genera al compilar.

**CContainerView (V0).** Describe el lienzo. Las listas van separadas por `|`, con una posición por cada stage de `StageList` y en el mismo orden:

- `StageXPos`, `StageYPos`, `StageXSize`, `StageYSize`;
- `StageTypes` (OLEType del stage; para el Oracle Connector es `CCustomStage.CC_GUI`; para la anotación, `ID_PALETTEANNOTATION`);
- `StageTypeIDs` (`OracleConnectorPX`, `PxDataSet`, `PxJoin`…);
- `StageNames`.

Los atributos `Link*`, `TargetStageIDs` y `LinkSourcePinIDs` llevan una entrada por stage: el link de salida de ese stage, o `" "` si no tiene. Si un stage tiene varias salidas, se separan con comas.

**Oracle Connector (`StageType "OracleConnectorPX"`):**

- `Properties "CCustomProperty"` lleva los 20 subrecords fijos del ejemplo (ConnectorName, Variant…, Context=source, Engine=EE, …) y `XMLProperties`.
- `XMLProperties` es multilínea: `<?xml version='1.0' encoding='UTF-16'?><Properties version='1.1'>…`
  - Va con `Server`, `Username` y `Password` parametrizados.
  - El SQL va dentro de `<SelectStatement modified='1' type='string'><![CDATA[ … ]]><ReadFromFileSelect …/></SelectStatement>`.
  - El SQL va **sin comentarios `--`, sin `;` y sin `ORDER BY`**, y la fecha se parametriza (`'#VAP_FECHA#'`).
- El link de salida (`CCustomOutput`) lleva:
  - Properties del conector (ConnectorName, VariantLibrary, `lookup\\type`, …);
  - `Columns "COutputColumn"` con un subrecord por columna (formato en §6);
  - `MetaBag` APT (`SchemaFormat`, `DiskWriteInc`, `BufFreeRun`, `MaxMemBufSize`, `QueueUpperSize`);
  - `LeftTextPos`, `TopTextPos` y `LinkMinimised "0"`.

**Data Set destino:**

- Es un stage `PxDataSet` sin propiedades.
- Su link de entrada (`CCustomInput`) no lleva columnas, y sí lleva:
  - `dataset = #PSET_RUTAS.VAG_RUTA_DATASET#<NOMBRE>.ds` y `datasetmode = >| [ds`;
  - `MetaBag` (`RTColumnProp=0`, `Part/Col=same`, `SortAdv=-nonStable`, `SeqSort=0`);
  - `TransactionSize`, `TXNBehaviour`, `EnableTxGroup` y `LinkMinimised`.

**Data Set origen:**

- El stage `PxDataSet` lleva `MetaBag Preserve=0`.
- Su link de salida lleva `dataset`, `missingcolmode " "`, `Columns` y `MetaBag`.

**Join (`PxJoin`):**

- Propiedades: `operator` (`innerjoin` / `leftouterjoin` / `rightouterjoin` / `fullouterjoin`) y `key`, con el valor `\(2)\(2)0\(1)\(3)key\(2)<LLAVE>\(2)0`.
- **La llave debe llamarse igual en todas las entradas.** Si en el origen tiene otro nombre, hay que crear un alias en el SQL.
- Cada link de entrada lleva `MetaBag`:
  - `Part/Col = hash -key <LLAVE> -cs`;
  - `Sort = tsort -key <LLAVE> -cs -asc -nulls first`;
  - `_PartColSortColumns = <LLAVE>`.
- En el contenedor, esos links llevan `LinkSortMode 1` y `LinkPartColMode 3`.
- Cada columna del link de salida lleva `Derivation`, `ParsedDerivation` y `SourceColumn` = `<LINK_ENTRADA>.<COLUMNA>`. La llave aparece una sola vez.

## 6. Columnas (subrecord de `Columns "COutputColumn"`)

```
      BEGIN DSSUBRECORD
         Name "COLUMNA"
         SqlType "12"
         Precision "80"
         Scale "0"
         Nullable "1"
         KeyPosition "0"
         DisplaySize "0"
         Group "0"
         SortKey "0"
         SortType "0"
         AllowCRLF "0"
         LevelNo "0"
         Occurs "0"
         PadNulls "0"
         SignOption "0"
         SortingOrder "0"
         ArrayHandling "0"
         SyncIndicator "0"
         PadChar ""
         ExtendedPrecision "0"
         TaggedSubrec "0"
         OccursVarying "0"
         PKeyIsCaseless "0"
         SCDPurpose "0"
      END DSSUBRECORD
```

- `SqlType`: 12 = VarChar, 2 = Numeric/Decimal (`Precision 22`), 9 = Date (`Precision 0`).
- En la salida de un Join o un Transformer se agregan `Derivation`, `ParsedDerivation` y `SourceColumn` después de `DisplaySize`.

## 7. Secuencia (`JobType "2"`)

**ROOT.** Es igual al de un job paralelo, con estas diferencias:

- el `MetaBag` lleva solo `AdvancedRuntimeOptions` y `SequenceUseGridProperties=0`;
- lleva `Dependencies "CJobDepend"`, con un subrecord `Name`/`Type "0"` por cada job que llama;
- lleva `JobSeqCodeGenOpts "handleaborts,logjoberrors"`;
- `JobControlCode` es opcional (lo genera la compilación).

**Actividades** (atributos completos en el JSON):

- `CJSUserVarsActivity` (`StageType "CUserVarsActivity"`): variable `Hora = @DATE:\"-\":@TIME`, que se usa como id de invocación.
- `CJSJobActivity` (`StageType "CJobActivity"`):
  - `JobType "0"`, `ExecutionType "1"`, `Jobname`;
  - `JobInvocationID` con `<JOB>#Uva_Hora.Hora#` y `ValueType "4"`;
  - un subrecord de `ParameterValues` por parámetro (Name, Description, `ValueType "4"`, DisplayValue);
  - `CheckPoint "0"`.
- `CJSSequencer` (`StageType "CSequencer"`, `SequencerType "0"` = All).
- `CJSExceptionHandler` (`CExceptionHandler`, `ExceptionType "0"`) → `CJSTerminatorActivity` (`CTerminatorActivity`, `TerminationType "2"`).
- **Conectores entre actividades.** No existe un atributo `Triggers`. Cada conector es un par de registros:
  - `CJSActivityOutput` en el origen: `Partner`, `ConditionType` (`"0"` sin condición, `"6"` personalizada + `TriggerExpression "JOB.$JobStatus = 1 OR JOB.$JobStatus = 2"`), `LeftTextPos`, `TopTextPos` y `SourceID`;
  - `CJSActivityInput` en el destino: `Partner` y `LinkType "1"`.

## 8. Stages que no están en el ejemplo

Transformer, Aggregator, Lookup, Sequential File, Funnel, Filter, Sort, Pivot y Execute Command existen en el export real (sus atributos están en el JSON). Pero el ejemplo no trae un registro completo de ellos.

Para usarlos hay que copiar el registro de un job real que tenga ese stage. El usuario debe entregar ese export (solo diseños, sin credenciales). El Transformer tiene además código generado (`TrxGenCode`) que no se debe inventar.

## 9. Validación obligatoria antes de publicar en GitHub

1. Ejecutar `validar_dsx.ps1 -Dsx <archivo>`. Debe dar **0 errores**. Si SF valida en Python, debe implementar las mismas reglas leyendo `reglas_dsx_11.7.json`:
   - formato del archivo;
   - HEADER;
   - BEGIN/END balanceados;
   - Identifier únicos;
   - referencias Partner/Pins/StageList existentes;
   - atributos obligatorios, sin atributos inventados;
   - sin `DSPARAMETERSET`;
   - sin credenciales literales.
2. Comparar cada OLEType contra el JSON y reportar la tabla de diferencias, que debe quedar vacía.
3. En el resumen de la ronda, declarar:
   - lo que **no** se pudo verificar: la importación y la compilación en DataStage;
   - los grupos de parámetros que el usuario debe crear;
   - las decisiones provisionales.

## 10. Entrega en GitHub

- Rama: `feature/SF-<id>-<ddmmaa>`.
- Archivos:
  - `datastage/<PROYECTO>/<PROYECTO>_SF<id>.dsx`, un solo archivo con todos los jobs y la secuencia;
  - `datastage/<PROYECTO>/LEERME.txt`, con el orden de compilación, los grupos de parámetros y las decisiones;
  - `docs/SF-<id>_pruebas_unitarias.md`;
  - `.gitattributes`.
- No se suben exports con ejecutables ni con credenciales.
