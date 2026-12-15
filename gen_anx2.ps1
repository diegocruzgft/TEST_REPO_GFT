param([string]$Consultas,[string]$Out)
# Genera ANEXO_2_SF059.dsx (DataStage 11.7) copiando la estructura de la exportacion real
# SEQ_PPAL_VOLUMEN_MENSUAL.dsx (jobs JOB_EXT_CUENTA_PLASTICO_VOLM, JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03,
# SEQ_PPAL_VOLUMEN_MENSUAL y SEQ_LOD_VOLUMEN_MENSUAL).
$ErrorActionPreference='Stop'
$FECHA='2026-12-15'; $HORA='10.00.00'
$CAT='\\Jobs\\ANEXO_2'
$script:o = New-Object System.Collections.Generic.List[string]
function W([string]$s){ foreach($l in ($s -split "`r?`n")){ $script:o.Add($l) } }
function Q([string]$s){ if($s.Contains('"')){ throw "comilla doble en valor: $s" }; '"' + $s + '"' }

# ------------------------------------------------------------------ SQL
function Remove-SqlComments([string]$sql){
  $lines = foreach($l in ($sql -split "`r?`n")){ $x = ($l -replace '--.*$','').TrimEnd(); if($x.Trim() -ne ''){ $x } }
  ($lines -join "`n")
}
$ods = Remove-SqlComments ([IO.File]::ReadAllText((Join-Path $Consultas 'query_ods_kora.sql'),[Text.Encoding]::UTF8))
$ods = $ods.TrimEnd().TrimEnd(';').TrimEnd()
if(([regex]::Matches($ods,"TO_DATE\('20260423','YYYYMMDD'\)")).Count -ne 2){ throw 'fecha ODS' }
$ods = $ods.Replace("TO_DATE('20260423','YYYYMMDD')","TO_DATE('#VAP_FECHA_OPERACION#','YYYYMMDD')")

$mdm = Remove-SqlComments ([IO.File]::ReadAllText((Join-Path $Consultas 'query_mdm_kora.sql'),[Text.Encoding]::UTF8))
$mdm = ($mdm -split "`n" | ?{ $_ -notmatch "^\s*AND I\.REF_NUM IN \('1102853948'\)" -and $_ -notmatch '^\s*ORDER BY' -and $_.Trim() -ne ';' }) -join "`n"
$rep = @(
  @('C.ADMIN_CONTRACT_ID NUM_PRODUCTO,', "C.ADMIN_CONTRACT_ID NUM_PRODUCTO,`nC.ADMIN_CONTRACT_ID AS NRO_PRODUCTO,"),
  @('C.LAST_UPDATE_USER,', 'C.LAST_UPDATE_USER AS LAST_UPDATE_USER,'),
  @('C.LAST_UPDATE_DT,', 'C.LAST_UPDATE_DT AS LAST_UPDATE_DT,'),
  @('cr.START_DT,', 'cr.START_DT AS START_DT,'),
  @('CR.end_dt,', 'CR.end_dt AS END_DT,'),
  @("cr.LAST_UPDATE_USER`nFROM", "cr.LAST_UPDATE_USER AS LAST_UPDATE_USER_CR`nFROM"))
foreach($r in $rep){ if(([regex]::Matches($mdm,[regex]::Escape($r[0]))).Count -ne 1){ throw "MDM: $($r[0])" }; $mdm=$mdm.Replace($r[0],$r[1]) }
$mdm = $mdm.TrimEnd()

$COLS_ODS = @'
STR_CODIGO_PRODUCTO STR_DESCRIPCION_PRODUCTO DTM_FECHA_TRANSACCION DTM_FECHA_COBRO STR_MSG_MSGID
STR_CONSECUTIVO_TRANSACCION NUM_VALOR_TRANSACCION NUM_VALOR_EFECTIVO NUM_VALOR_CHEQUE NUM_VALOR_DATAFONO
NUM_VALOR_CUENTA NUM_VALOR_EXCEPCION STR_TIPO_MONEDA NUM_VLR_MONETIZADO STR_TIPO_MON_MONETIZADA STR_COD_OFICINA
STR_TAG_MOVIMIENTO STR_CUENTA_AFECTADA STR_NATURALEZA_TTP STR_NATURALEZA_TRX STR_MEDIO_TRX STR_TIPO_CTA_ORIGEN
STR_TIPO_CTA_DESTINO NUM_DEB_CTA STR_UDFTRACK NRO_PRODUCTO STR_NARRATIVE NUM_CTA_DESTINO NUM_CTA_ORIGEN
NUMERO_CREDITO NUM_CREDITO STR_NRO_CTA_CREDITO STR_TIPO_IDEN_ORI STR_TIPO_IDEN_DEST STR_NUM_IDEN_DEST
STR_NUM_IDEN_ORI NUM_ID_CLIENTE NUM_COD_MUNICIPIO STR_CANAL_TRX STR_MEDIO_PAGO STR_REFERENCIA_EXTERNA
STR_NOMBRE_OTRO_BANCO STR_ENTIDAD_ADQUIRIENTE STR_ENTIDAD_AUTORIZADORA STR_COD_BINES_FCT NUM_DIM_CLIENTE_SK
STR_NO_REF_FC STR_ESTADO STR_TIPO_CONSULTA STR_DIM_OFI_OFICINA_NK STR_DIM_NUMERO_CUENTA_T DTM_DIM_TIE_DIA_NK
'@ -split '\s+' | ?{$_}
$COLS_MDM = @'
ID_IDENTIFICACION ROLETYPE ID_TYPE NUM_DOC NOMBRE_CLIENTE CFTE_PRD PRDTYPE TIP_PRODUCTO NUM_PRODUCTO NRO_PRODUCTO
C_END_DT FECHA_TERMINACION_CONTRATO CEST_PRD ESTADO_PRODUCTO CEST_BLQ EST_BLQ CEST_BLQ2 ESTADO_BLOQUEO
FEC_ULTIMO_ESTADO LAST_UPDATE_USER LAST_UPDATE_DT START_DT END_DT LAST_UPDATE_USER_CR
'@ -split '\s+' | ?{$_}
$KEY='NRO_PRODUCTO'

# ------------------------------------------------------------------ piezas comunes (copiadas del export real)
function ColSub([string]$name,[string]$deriv){
  W "      BEGIN DSSUBRECORD"
  W "         Name $(Q $name)"
  W "         SqlType ""12"""
  W "         Precision ""80"""
  W "         Scale ""0"""
  W "         Nullable ""1"""
  W "         KeyPosition ""0"""
  W "         DisplaySize ""0"""
  if($deriv){ W "         Derivation $(Q $deriv)"; W "         Group ""0"""; W "         ParsedDerivation $(Q $deriv)"; W "         SourceColumn $(Q $deriv)" } else { W "         Group ""0""" }
  W @'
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
'@
}
function ParamSub($p){
  W "      BEGIN DSSUBRECORD"
  W "         Name $(Q $p.Name)"
  if($p.Pset){ W "         Prompt $(Q ($p.Name+' parameters'))"; W "         Default ""(As pre-defined)"""; W "         ParamType ""13""" }
  else { W "         Prompt $(Q $p.Name)"; if($p.Default){ W "         Default $(Q $p.Default)" }; W "         ParamType ""0""" }
  W "         ParamLength ""0"""
  W "         ParamScale ""0"""
  W "      END DSSUBRECORD"
}
function MultiLine([string]$attr,[string]$text){ W "      $attr =+=+=+="; W $text; W "=+=+=+=" }
function RootTail([string]$jobType,[string]$cat,[bool]$seq){
  W "      IsTemplate ""0"""
  W "      NLSLocale "",,,,"""
  W "      JobType ""$jobType"""
  W "      Category $(Q $cat)"
  W @'
      CenturyBreakYear "30"
      NextAliasID "2"
      ParameterFileDDName "DD00001"
      ReservedWordCheck "1"
      TransactionSize "0"
      ValidationStatus "0"
      Uploadable "0"
      PgmCustomizationFlag "0"
      JobReportFlag "0"
      AllowMultipleInvocations "1"
'@
  if($seq){ W '      JobSeqCodeGenOpts "handleaborts,logjoberrors"' }
  W @'
      Act2ActOverideDefaults "0"
      Act2ActEnableRowBuffer "0"
      Act2ActUseIPC "0"
      Act2ActBufferSize "0"
      Act2ActIPCTimeout "0"
      ExpressionSemanticCheckFlag "0"
      TraceOption "0"
      EnableCacheSharing "0"
      RuntimeColumnPropagation "0"
      RelStagesInJobStatus "-1"
      WebServiceEnabled "0"
      MFProcessMetaData "0"
      MFProcessMetaDataXMLFileExchangeMethod "0"
      IMSProgType "0"
      CopyLibPrefix "ARDT"
      RecordPerformanceResults "0"
   END DSRECORD
'@
}
function FullDesc([string]$job,[string]$desc,[string]$origen,[string]$destino,[string]$tipo){
@"
Job: $job

Descripcion: $desc

Origen: $origen
Destino: $destino
Tipo de Proceso: $tipo

Generado para SF-059 (Modernizacion ETLs Anexo 2) a partir de la estructura del export real de DataStage 11.7.
Fecha de creacion: 15/12/2026. Version 1.0.
"@
}
function JobStart([string]$job,[string]$desc,[string]$full,[object[]]$params,[string]$nextId){
  W "BEGIN DSJOB"
  W "   Identifier $(Q $job)"
  W "   DateModified ""$FECHA"""
  W "   TimeModified ""$HORA"""
  W "   BEGIN DSRECORD"
  W "      Identifier ""ROOT"""
  W "      OLEType ""CJobDefn"""
  W "      Readonly ""0"""
  W "      Name $(Q $job)"
  W "      Description $(Q $desc)"
  W "      NextID ""$nextId"""
  W "      Container ""V0"""
  MultiLine 'FullDescription' $full
  W "      JobVersion ""56.0.0"""
  W "      ControlAfterSubr ""0"""
  W "      Parameters ""CParameters"""
  foreach($p in $params){ ParamSub $p }
}
function ParallelMetaBag([string]$identList){
  W '      MetaBag "CMetaProperty"'
  foreach($kv in @(@('AdvancedRuntimeOptions','#DSProjectARTOptions#'),@('TraceMode','0'),@('TraceSeq','1'),@('TraceRecords','100'),@('TraceSkip','0'),@('TracePeriod','1'),@('RecordJobPerformanceData','0'),@('IdentList',$identList),@('ClientCodePage','1252'))){
    W "      BEGIN DSSUBRECORD"; W "         Owner ""APT"""; W "         Name ""$($kv[0])"""; W "         Value $(Q $kv[1])"; W "      END DSSUBRECORD" }
  W '      NULLIndicatorPosition "0"'
}
function OutLinkMetaBag([string]$left,[string]$top){
  W @'
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "DiskWriteInc"
         Value "1048576"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "BufFreeRun"
         Value "50"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "MaxMemBufSize"
         Value "3145728"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "QueueUpperSize"
         Value "0"
      END DSSUBRECORD
'@
  W "      LeftTextPos ""$left"""
  W "      TopTextPos ""$top"""
  W '      LinkMinimised "0"'
  W '   END DSRECORD'
}
function DsTargetInput([string]$id,[string]$name,[string]$partner,[string]$file){
  W '   BEGIN DSRECORD'
  W "      Identifier ""$id"""
  W '      OLEType "CCustomInput"'
  W '      Readonly "0"'
  W "      Name $(Q $name)"
  W "      Partner ""$partner"""
  W @'
      LinkType "1"
      ConditionNotMet "fail"
      LookupFail "fail"
      Properties "CCustomProperty"
      BEGIN DSSUBRECORD
         Name "dataset"
'@
  W "         Value $(Q $file)"
  W @'
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "datasetmode"
         Value ">| [ds"
      END DSSUBRECORD
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "RTColumnProp"
         Value "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "Part/Col"
         Value "same"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "SortAdv"
         Value "-nonStable"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "SeqSort"
         Value "0"
      END DSSUBRECORD
      TransactionSize "0"
      TXNBehaviour "0"
      EnableTxGroup "0"
      LinkMinimised "0"
   END DSRECORD
'@
}
function Annotation([string]$id,[string]$text,[string]$vjust,[string]$bg){
  W '   BEGIN DSRECORD'
  W "      Identifier ""$id"""
  W '      OLEType "CAnnotation"'
  W '      Readonly "0"'
  W "      Name ""$id"""
  W '      NextID "0"'
  W '      AnnotationType "0"'
  MultiLine 'AnnotationText' $text
  W '      TextFont "Century Gothic\\10\\0\\0\\0\\400\\0"'
  W '      TextHorizontalJustification "0"'
  W "      TextVerticalJustification ""$vjust"""
  W '      TextColor "0"'
  W "      BackgroundColor ""$bg"""
  W '      BackgroundTransparent "0"'
  W '      BorderVisible "1"'
  W '   END DSRECORD'
}
function P($n,$pset,$def){ [pscustomobject]@{Name=$n;Pset=$pset;Default=$def} }
$DSRUTA='#PSET_RUTAS.VAG_RUTA_DATASET#'

# ------------------------------------------------------------------ job de extraccion (molde JOB_EXT_CUENTA_PLASTICO_VOLM)
function ExtJob($job,$desc,$origen,$ora,$lnk,$ds,$server,$user,$pass,$sql,$cols,$params){
  $file="$DSRUTA$ds.ds"
  JobStart $job $desc (FullDesc $job $desc $origen "$ds.ds" 'Extraccion') $params '10'
  ParallelMetaBag $ora
  RootTail '3' "$CAT\\EXT" $false
  W @"
   BEGIN DSRECORD
      Identifier "V0"
      OLEType "CContainerView"
      Readonly "0"
      Name "Job"
      NextID "1"
      IsTopLevel "0"
      StageList "V0S0|V0S1|V9A0"
      StageXPos "140|498|1"
      StageYPos "256|256|1"
      StageTypes "CCustomStage.CC_GUI|CCustomStage|ID_PALETTEANNOTATION"
      NextStageID "2"
      SnapToGrid "2"
      GridLines "0"
      ZoomValue "100"
      StageXSize "48|48|329"
      StageYSize "48|48|173"
      ContainerViewSizing "0000 0000 0564 0253 0000 0001 0000 0000"
      StageNames "$ora|$ds| "
      StageTypeIDs "OracleConnectorPX|PxDataSet| "
      LinkNames "$lnk| | "
      LinkHasMetaDatas "True| | "
      LinkTypes "1| | "
      LinkNamePositionXs "216| | "
      LinkNamePositionYs "280| | "
      TargetStageIDs "V0S1| | "
      SourceStageEffectiveExecutionModes "2| | "
      SourceStageRuntimeExecutionModes "2| | "
      TargetStageEffectiveExecutionModes "2| | "
      TargetStageRuntimeExecutionModes "2| | "
      LinkIsSingleOperatorLookup "False| | "
      LinkIsSortSequential "False| | "
      LinkSortMode "0| | "
      LinkPartColMode "8| | "
      LinkSourcePinIDs "V0S0P1| | "
   END DSRECORD
   BEGIN DSRECORD
      Identifier "V0S0"
      OLEType "CCustomStage"
      Readonly "0"
      Name "$ora"
      NextID "2"
      OutputPins "V0S0P1"
      StageType "OracleConnectorPX"
      AllowColumnMapping "0"
      Properties "CCustomProperty"
"@
  foreach($kv in @(@('Username','/Connection/Username'),@('ConnectorName','OracleConnector'),@('xaoDbName','/Connection/xaoDbName'),@('RejectUsesPercentage','false'),@('SupportedVariantsLibraries','ccora11g,ccora12c'),@('VariantLibrary','ccora11g'),@('VariantVersion','42'),@('RejectThreshold','0'),@('SupportedVariantsVersions','1.0,1.0'),@('VariantName','11g'),@('Password','/Connection/Password'),@('Context','source'),@('SupportedVariants','V1;11:\"11g\":ccora11g;12:\"12c\":ccora12c'),@('Engine','EE'),@('OSLevelAuthentication','/Connection/OSLevelAuthentication'),@('Orientation','link'),@('RejectNumber','0'),@('ConnectionString','/Connection/Server'),@('RACName','/Connection/RACName'),@('RejectFromLink','-1'))){
    W "      BEGIN DSSUBRECORD"; W "         Name ""$($kv[0])"""; W "         Value ""$($kv[1])"""; W "      END DSSUBRECORD" }
  $xml = "<?xml version='1.0' encoding='UTF-16'?><Properties version='1.1'><Common><Context type='int'>1</Context><Variant type='string'>11g</Variant><DescriptorVersion type='string'>1.0</DescriptorVersion><PartitionType type='int'>-1</PartitionType><RCP type='int'>0</RCP></Common><Connection><Server modified='1' type='string'><![CDATA[$server]]></Server><Username modified='1' type='string'><![CDATA[$user]]></Username><Password modified='1' type='string'><![CDATA[$pass]]></Password><OSLevelAuthentication type='bool'><![CDATA[0]]></OSLevelAuthentication><Version type='string'><![CDATA[11g]]></Version><UseConnectionString type='bool'><![CDATA[0]]></UseConnectionString></Connection><Usage><ReadMode type='int'><![CDATA[0]]></ReadMode><GenerateSQL type='bool'><![CDATA[0]]></GenerateSQL><EnableQuotedIDs type='bool'><![CDATA[0]]></EnableQuotedIDs><SQL><SelectStatement modified='1' type='string'><![CDATA[" + $sql + "]]><ReadFromFileSelect type='bool'><![CDATA[0]]></ReadFromFileSelect></SelectStatement></SQL><EnablePartitionedReads collapsed='1' type='bool'><![CDATA[0]]></EnablePartitionedReads><Transaction><IsolationLevel modified='1' type='int'><![CDATA[2]]></IsolationLevel><RecordCount type='int'><![CDATA[2000]]></RecordCount><EndOfWave type='int'><![CDATA[0]]></EndOfWave></Transaction><Session><ArraySize type='int'><![CDATA[2000]]></ArraySize><PrefetchRowCount type='int'><![CDATA[1]]></PrefetchRowCount><PrefetchMemorySize type='int'><![CDATA[0]]></PrefetchMemorySize><PassLobLocator collapsed='1' type='bool'><![CDATA[0]]></PassLobLocator><BFILEasBLOB type='bool'><![CDATA[0]]></BFILEasBLOB><TreatWarningsAsErrors type='bool'><![CDATA[0]]></TreatWarningsAsErrors><TreatFetchTruncateAsError type='bool'><![CDATA[1]]></TreatFetchTruncateAsError></Session><BeforeAfter collapsed='1' type='bool'><![CDATA[0]]></BeforeAfter><ApplicationFailoverControl collapsed='1' type='bool'><![CDATA[0]]></ApplicationFailoverControl><LimitRows collapsed='1' type='bool'><![CDATA[0]]></LimitRows></Usage></Properties >"
  if($sql.Contains(']]>')){ throw 'SQL contiene ]]>' }
  W '      BEGIN DSSUBRECORD'
  W '         Name "XMLProperties"'
  W '         Value =+=+=+='
  W $xml
  W '=+=+=+='
  W '      END DSSUBRECORD'
  W '      NextRecordID "0"'
  W '   END DSRECORD'
  W @"
   BEGIN DSRECORD
      Identifier "V0S0P1"
      OLEType "CCustomOutput"
      Readonly "0"
      Name "$lnk"
      Partner "V0S1|V0S1P1"
      Properties "CCustomProperty"
      BEGIN DSSUBRECORD
         Name "ConnectorName"
         Value "OracleConnector"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "RejectUsesPercentage"
         Value "false"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "VariantLibrary"
         Value "ccora11g"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "VariantVersion"
         Value "1.0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "RejectThreshold"
         Value "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "lookup\\type"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "VariantName"
         Value "11"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "RejectNumber"
         Value "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "RejectFromLink"
         Value "-1"
      END DSSUBRECORD
      Columns "COutputColumn"
"@
  foreach($c in $cols){ ColSub $c $null }
  W @'
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "SchemaFormat"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "DiskWriteInc"
         Value "1048576"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "BufFreeRun"
         Value "50"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "MaxMemBufSize"
         Value "3145728"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "QueueUpperSize"
         Value "0"
      END DSSUBRECORD
      LeftTextPos "216"
      TopTextPos "280"
      LinkMinimised "0"
   END DSRECORD
'@
  W @"
   BEGIN DSRECORD
      Identifier "V0S1"
      OLEType "CCustomStage"
      Readonly "0"
      Name "$ds"
      NextID "2"
      InputPins "V0S1P1"
      StageType "PxDataSet"
      AllowColumnMapping "0"
      NextRecordID "0"
   END DSRECORD
"@
  DsTargetInput 'V0S1P1' $lnk 'V0S0|V0S0P1' $file
  Annotation 'V9A0' "Job: $job`n`nDescripcion: $desc`n`nGenerado para SF-059 (Anexo 2).`nFecha Creacion: 15/12/2026" '0' '12713983'
  W 'END DSJOB'
}

# ------------------------------------------------------------------ HEADER
W @"
BEGIN HEADER
   CharacterSet "CP1252"
   ExportingTool "IBM InfoSphere DataStage Export"
   ToolVersion "8"
   ServerName "LDBOG284V"
   ToolInstanceID "PRY_PLANOS_SALIDA"
   MDISVersion "1.0"
   Date "$FECHA"
   Time "$HORA"
   ServerVersion "11.7"
END HEADER
"@

ExtJob 'JOB_EXT_ODS_ANX2' 'Extrae de ADMODS las transacciones en efectivo de la fecha de operacion y escribe DS_EXT_ODS_ANX2.' 'ADMODS.FCT_DETALLE_CONTABLE_PASIVO y dimensiones' `
  'ORA_EXT_ODS_ANX2' 'LNK_ORA_DS_EXT_ODS_ANX2' 'DS_EXT_ODS_ANX2' `
  '#PSET_ADMODS.$VAG_ORA_URI_ADMODS#' '#PSET_ADMODS.$VAG_ORA_USU_ADMODS#' '#PSET_ADMODS.$VAG_ORA_PASS_ADMODS#' `
  $ods $COLS_ODS @((P 'VAP_FECHA_OPERACION' $false '20260423'),(P 'PSET_RUTAS' $true $null),(P 'PSET_ADMODS' $true $null))

ExtJob 'JOB_EXT_MDM_ANX2' 'Extrae de ADMMDM los participantes activos con productos, estados y bloqueos y escribe DS_EXT_MDM_ANX2.' 'ADMMDM.CONTRACT, CONTRACTCOMPONENT, CONTRACTROLE, CONTACT, IDENTIFIER' `
  'ORA_EXT_MDM_ANX2' 'LNK_ORA_DS_EXT_MDM_ANX2' 'DS_EXT_MDM_ANX2' `
  '#PSET_ADMSARC.$VAG_ODBC_URI_ADMSARC#' '#PSET_ADMMDM.$VAG_ORA_USU_ADMODMDM#' '#PSET_ADMMDM.$VAG_ORA_PASS_ADMODMDM#' `
  $mdm $COLS_MDM @((P 'PSET_RUTAS' $true $null),(P 'PSET_ADMMDM' $true $null),(P 'PSET_ADMSARC' $true $null))

# ------------------------------------------------------------------ job de cruce (molde JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03)
$job='JOB_TRF_OBLIGACIONES_ANX2'; $desc='Cruza DS_EXT_ODS_ANX2 y DS_EXT_MDM_ANX2 por NRO_PRODUCTO (inner join) y escribe DS_OBLIGACIONES_ANX2.'
$L1='LNK_DS_EXT_ODS_ANX2'; $L2='LNK_DS_EXT_MDM_ANX2'; $L3='LNK_JN_DS_OBLIGACIONES_ANX2'
JobStart $job $desc (FullDesc $job $desc 'DS_EXT_ODS_ANX2.ds, DS_EXT_MDM_ANX2.ds' 'DS_OBLIGACIONES_ANX2.ds' 'Transformacion') @((P 'PSET_RUTAS' $true $null)) '10'
ParallelMetaBag 'JN_OBLIGACIONES_ANX2'
RootTail '3' "$CAT\\TRF" $false
W @"
   BEGIN DSRECORD
      Identifier "V0"
      OLEType "CContainerView"
      Readonly "0"
      Name "Job"
      NextID "1"
      IsTopLevel "0"
      StageList "V9A0|V0S0|V0S1|V0S2|V0S3"
      StageXPos "10|137|137|399|645"
      StageYPos "3|275|470|275|275"
      StageTypes "ID_PALETTEANNOTATION|CCustomStage|CCustomStage|CCustomStage|CCustomStage"
      NextStageID "4"
      SnapToGrid "2"
      GridLines "0"
      ZoomValue "80"
      StageXSize "329|48|48|48|48"
      StageYSize "173|48|48|48|48"
      ContainerViewSizing "0078 0078 0646 0317 0000 0001 0000 0245"
      StageNames " |DS_EXT_ODS_ANX2|DS_EXT_MDM_ANX2|JN_OBLIGACIONES_ANX2|DS_OBLIGACIONES_ANX2"
      StageTypeIDs " |PxDataSet|PxDataSet|PxJoin|PxDataSet"
      LinkNames " |$L1|$L2|$L3| "
      LinkHasMetaDatas " |True|True|True| "
      LinkTypes " |1|1|1| "
      LinkNamePositionXs " |201|318|483| "
      LinkNamePositionYs " |304|437|307| "
      TargetStageIDs " |V0S2|V0S2|V0S3| "
      SourceStageEffectiveExecutionModes " |2|2|2| "
      SourceStageRuntimeExecutionModes " |2|2|2| "
      TargetStageEffectiveExecutionModes " |2|2|2| "
      TargetStageRuntimeExecutionModes " |2|2|2| "
      LinkIsSingleOperatorLookup " |False|False|False| "
      LinkIsSortSequential " |False|False|False| "
      LinkSortMode " |1|1|0| "
      LinkPartColMode " |3|3|8| "
      LinkSourcePinIDs " |V0S0P1|V0S1P1|V0S2P3| "
   END DSRECORD
"@
function DsSource($sid,$name,$lnk,$partner,$file,$cols,$left,$top){
  W @"
   BEGIN DSRECORD
      Identifier "$sid"
      OLEType "CCustomStage"
      Readonly "0"
      Name "$name"
      NextID "2"
      OutputPins "${sid}P1"
      StageType "PxDataSet"
      AllowColumnMapping "0"
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "Preserve"
         Value "0"
      END DSSUBRECORD
      NextRecordID "0"
   END DSRECORD
   BEGIN DSRECORD
      Identifier "${sid}P1"
      OLEType "CCustomOutput"
      Readonly "0"
      Name "$lnk"
      Partner "$partner"
      Properties "CCustomProperty"
      BEGIN DSSUBRECORD
         Name "dataset"
         Value "$file"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "missingcolmode"
         Value " "
      END DSSUBRECORD
      Columns "COutputColumn"
"@
  foreach($c in $cols){ ColSub $c $null }
  OutLinkMetaBag $left $top
}
DsSource 'V0S0' 'DS_EXT_ODS_ANX2' $L1 'V0S2|V0S2P1' "${DSRUTA}DS_EXT_ODS_ANX2.ds" $COLS_ODS '201' '304'
DsSource 'V0S1' 'DS_EXT_MDM_ANX2' $L2 'V0S2|V0S2P2' "${DSRUTA}DS_EXT_MDM_ANX2.ds" $COLS_MDM '318' '437'
W @"
   BEGIN DSRECORD
      Identifier "V0S2"
      OLEType "CCustomStage"
      Readonly "0"
      Name "JN_OBLIGACIONES_ANX2"
      NextID "4"
      InputPins "V0S2P1|V0S2P2"
      OutputPins "V0S2P3"
      StageType "PxJoin"
      AllowColumnMapping "0"
      Properties "CCustomProperty"
      BEGIN DSSUBRECORD
         Name "operator"
         Value "innerjoin"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "key"
         Value "\(2)\(2)0\(1)\(3)key\(2)$KEY\(2)0"
      END DSSUBRECORD
      NextRecordID "0"
   END DSRECORD
"@
foreach($pin in @(@('V0S2P1',$L1,'V0S0|V0S0P1'),@('V0S2P2',$L2,'V0S1|V0S1P1'))){
  W @"
   BEGIN DSRECORD
      Identifier "$($pin[0])"
      OLEType "CCustomInput"
      Readonly "0"
      Name "$($pin[1])"
      Partner "$($pin[2])"
      LinkType "1"
      ConditionNotMet "fail"
      LookupFail "fail"
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "RTColumnProp"
         Value "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "Part/Col"
         Value "hash -key $KEY -cs"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "Sort"
         Value "tsort -key $KEY -cs -asc -nulls first"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "SortAdv"
         Value "-nonStable"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "_PartColSortColumns"
         Value "$KEY"
      END DSSUBRECORD
      TransactionSize "0"
      TXNBehaviour "0"
      EnableTxGroup "0"
      LinkMinimised "0"
   END DSRECORD
"@ }
$outCols = @(); foreach($c in $COLS_ODS){ $outCols += ,@($c,"$L1.$c") }; foreach($c in $COLS_MDM){ if($c -ne $KEY){ $outCols += ,@($c,"$L2.$c") } }
W @"
   BEGIN DSRECORD
      Identifier "V0S2P3"
      OLEType "CCustomOutput"
      Readonly "0"
      Name "$L3"
      Partner "V0S3|V0S3P1"
      Columns "COutputColumn"
"@
foreach($c in $outCols){ ColSub $c[0] $c[1] }
OutLinkMetaBag '483' '307'
W @"
   BEGIN DSRECORD
      Identifier "V0S3"
      OLEType "CCustomStage"
      Readonly "0"
      Name "DS_OBLIGACIONES_ANX2"
      NextID "2"
      InputPins "V0S3P1"
      StageType "PxDataSet"
      AllowColumnMapping "0"
      NextRecordID "0"
   END DSRECORD
"@
DsTargetInput 'V0S3P1' $L3 'V0S2|V0S2P3' "${DSRUTA}DS_OBLIGACIONES_ANX2.ds"
Annotation 'V9A0' "Job: $job`n`nDescripcion: $desc`n`nGenerado para SF-059 (Anexo 2).`nFecha Creacion: 15/12/2026" '0' '12713983'
W 'END DSJOB'

# ------------------------------------------------------------------ secuencia (molde SEQ_PPAL_VOLUMEN_MENSUAL / SEQ_LOD_VOLUMEN_MENSUAL)
$job='SEQ_ANEXO_2'; $desc='Sequence principal del ETL Anexo 2: extrae ODS y MDM en paralelo y, si ambas terminan OK o con warnings, ejecuta el cruce.'
JobStart $job $desc (FullDesc $job $desc 'ADMODS, ADMMDM' 'DS_OBLIGACIONES_ANX2.ds' 'Secuencia principal') @((P 'VAP_FECHA_OPERACION' $false '20260423'),(P 'PSET_RUTAS' $true $null),(P 'PSET_ADMODS' $true $null),(P 'PSET_ADMMDM' $true $null),(P 'PSET_ADMSARC' $true $null)) '10'
W @'
      MetaBag "CMetaProperty"
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "AdvancedRuntimeOptions"
         Value "#DSProjectARTOptions#"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Owner "APT"
         Name "SequenceUseGridProperties"
         Value "0"
      END DSSUBRECORD
      NULLIndicatorPosition "0"
      Dependencies "CJobDepend"
      BEGIN DSSUBRECORD
         Name "JOB_EXT_ODS_ANX2"
         Type "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "JOB_EXT_MDM_ANX2"
         Type "0"
      END DSSUBRECORD
      BEGIN DSSUBRECORD
         Name "JOB_TRF_OBLIGACIONES_ANX2"
         Type "0"
      END DSSUBRECORD
'@
RootTail '2' "$CAT\\Sequence" $true
W @'
   BEGIN DSRECORD
      Identifier "V0"
      OLEType "CContainerView"
      Readonly "0"
      Name "Job"
      NextID "1"
      IsTopLevel "0"
      StageList "V0S0|V0S1|V0S2|V0S3|V0S4|V0S5|V0S6|V0S7|V9A0"
      StageXPos "48|216|432|432|648|864|48|264|4"
      StageYPos "312|312|192|432|312|312|552|552|2"
      StageTypes "CJSUserVarsActivity|CJSSequencer|CJSJobActivity|CJSJobActivity|CJSSequencer|CJSJobActivity|CJSExceptionHandler|CJSTerminatorActivity|ID_PALETTEANNOTATION"
      NextStageID "8"
      SnapToGrid "1"
      GridLines "0"
      ZoomValue "80"
      StageXSize "48|48|48|48|48|48|48|48|391"
      StageYSize "48|48|48|48|48|48|48|48|193"
      ContainerViewSizing "0052 0052 0620 0288 0000 0001 0000 0000"
      StageNames "Uva_Hora|SEQ_INI_ANX2|JOB_EXT_ODS_ANX2|JOB_EXT_MDM_ANX2|SEQ_FIN_EXT_ANX2|JOB_TRF_OBLIGACIONES_ANX2|EXH_CAPTURA_EXCEPCION|TEA_EXH_CAPTURA_EXCEPCION| "
      StageTypeIDs "CUserVarsActivity|CSequencer|CJobActivity|CJobActivity|CSequencer|CJobActivity|CExceptionHandler|CTerminatorActivity| "
      LinkNames "LNK_Uva_Hora|LNK_SEQ_INI_EXT_ODS,LNK_SEQ_INI_EXT_MDM|LNK_JOB_EXT_ODS_ANX2|LNK_JOB_EXT_MDM_ANX2|LNK_SEQ_FIN_TRF_OBLIGACIONES| |LNK_EXH_CAPTURA_EXCEPCION| | "
      LinkHasMetaDatas "False|False,False|False|False|False| |False| | "
      LinkTypes "1|1,1|1|1|1| |1| | "
      LinkNamePositionXs "111|300,300|520|520|740| |130| | "
      LinkNamePositionYs "336|250,400|250|400|336| |576| | "
      TargetStageIDs "V0S1|V0S2,V0S3|V0S4|V0S4|V0S5| |V0S7| | "
      SourceStageEffectiveExecutionModes "0|0,0|0|0|0| |0| | "
      SourceStageRuntimeExecutionModes "0|0,0|0|0|0| |0| | "
      TargetStageEffectiveExecutionModes "0|0,0|0|0|0| |0| | "
      TargetStageRuntimeExecutionModes "0|0,0|0|0|0| |0| | "
      LinkIsSingleOperatorLookup "False|False,False|False|False|False| |False| | "
      LinkIsSortSequential "False|False,False|False|False|False| |False| | "
      LinkSortMode "0|0,0|0|0|0| |0| | "
      LinkPartColMode "0|0,0|0|0|0| |0| | "
      LinkSourcePinIDs "V0S0P1|V0S1P2,V0S1P3|V0S2P2|V0S3P2|V0S4P3| |V0S6P1| | "
   END DSRECORD
   BEGIN DSRECORD
      Identifier "V0S0"
      OLEType "CJSUserVarsActivity"
      Readonly "0"
      Name "Uva_Hora"
      NextID "2"
      OutputPins "V0S0P1"
      Variables "CParamValues"
      BEGIN DSSUBRECORD
         Name "Hora"
         Description "@DATE:\"-\":@TIME"
         ValueType "0"
      END DSSUBRECORD
      StageType "CUserVarsActivity"
   END DSRECORD
'@
function ActOut($id,$name,$partner,$cond,$expr,$left,$top,$src){
  W '   BEGIN DSRECORD'; W "      Identifier ""$id"""; W '      OLEType "CJSActivityOutput"'; W '      Readonly "0"'
  W "      Name ""$name"""; W "      Partner ""$partner"""; W "      ConditionType ""$cond"""
  if($expr){ W "      TriggerExpression $(Q $expr)" }
  W "      LeftTextPos ""$left"""; W "      TopTextPos ""$top"""; W "      SourceID ""$src"""; W '   END DSRECORD'
}
function ActIn($id,$name,$partner){
  W '   BEGIN DSRECORD'; W "      Identifier ""$id"""; W '      OLEType "CJSActivityInput"'; W '      Readonly "0"'
  W "      Name ""$name"""; W "      Partner ""$partner"""; W '      LinkType "1"'; W '   END DSRECORD'
}
function JobAct($id,$jobname,$inPins,$outPins,$nextId,$params){
  W '   BEGIN DSRECORD'; W "      Identifier ""$id"""; W '      OLEType "CJSJobActivity"'; W '      Readonly "0"'
  W "      Name ""$jobname"""; W "      NextID ""$nextId"""; W "      InputPins ""$inPins"""
  if($outPins){ W "      OutputPins ""$outPins""" }
  W '      JobType "0"'; W '      ExecutionType "1"'; W "      Jobname ""$jobname"""
  W '      JobInvocationID "CParamValues"'; W '      BEGIN DSSUBRECORD'; W "         Description ""$jobname#Uva_Hora.Hora#"""; W '         ValueType "4"'; W "         DisplayValue ""$jobname#Uva_Hora.Hora#"""; W '      END DSSUBRECORD'
  W '      ParameterValues "CParamValues"'
  foreach($p in $params){ W '      BEGIN DSSUBRECORD'; W "         Name ""$p"""; W "         Description ""$p"""; W '         ValueType "4"'; W "         DisplayValue ""$p"""; W '      END DSSUBRECORD' }
  W '      CheckPoint "0"'; W '      StageType "CJobActivity"'; W '   END DSRECORD'
}
function Sequencer($id,$name,$in,$out,$nextId){
  W '   BEGIN DSRECORD'; W "      Identifier ""$id"""; W '      OLEType "CJSSequencer"'; W '      Readonly "0"'; W "      Name ""$name"""
  W "      NextID ""$nextId"""; W "      InputPins ""$in"""; W "      OutputPins ""$out"""; W '      SequencerType "0"'; W '      StageType "CSequencer"'; W '   END DSRECORD'
}
$OK = '{0}.$JobStatus = 1 OR {0}.$JobStatus = 2'
ActOut 'V0S0P1' 'LNK_Uva_Hora' 'V0S1|V0S1P1' '0' $null '111' '336' 'V0S0'
Sequencer 'V0S1' 'SEQ_INI_ANX2' 'V0S1P1' 'V0S1P2|V0S1P3' '4'
ActIn 'V0S1P1' 'LNK_Uva_Hora' 'V0S0|V0S0P1'
ActOut 'V0S1P2' 'LNK_SEQ_INI_EXT_ODS' 'V0S2|V0S2P1' '0' $null '300' '250' 'V0S1'
ActOut 'V0S1P3' 'LNK_SEQ_INI_EXT_MDM' 'V0S3|V0S3P1' '0' $null '300' '400' 'V0S1'
JobAct 'V0S2' 'JOB_EXT_ODS_ANX2' 'V0S2P1' 'V0S2P2' '3' @('VAP_FECHA_OPERACION','PSET_RUTAS','PSET_ADMODS')
ActIn 'V0S2P1' 'LNK_SEQ_INI_EXT_ODS' 'V0S1|V0S1P2'
ActOut 'V0S2P2' 'LNK_JOB_EXT_ODS_ANX2' 'V0S4|V0S4P1' '6' ($OK -f 'JOB_EXT_ODS_ANX2') '520' '250' 'V0S2'
JobAct 'V0S3' 'JOB_EXT_MDM_ANX2' 'V0S3P1' 'V0S3P2' '3' @('PSET_RUTAS','PSET_ADMMDM','PSET_ADMSARC')
ActIn 'V0S3P1' 'LNK_SEQ_INI_EXT_MDM' 'V0S1|V0S1P3'
ActOut 'V0S3P2' 'LNK_JOB_EXT_MDM_ANX2' 'V0S4|V0S4P2' '6' ($OK -f 'JOB_EXT_MDM_ANX2') '520' '400' 'V0S3'
Sequencer 'V0S4' 'SEQ_FIN_EXT_ANX2' 'V0S4P1|V0S4P2' 'V0S4P3' '4'
ActIn 'V0S4P1' 'LNK_JOB_EXT_ODS_ANX2' 'V0S2|V0S2P2'
ActIn 'V0S4P2' 'LNK_JOB_EXT_MDM_ANX2' 'V0S3|V0S3P2'
ActOut 'V0S4P3' 'LNK_SEQ_FIN_TRF_OBLIGACIONES' 'V0S5|V0S5P1' '0' $null '740' '336' 'V0S4'
JobAct 'V0S5' 'JOB_TRF_OBLIGACIONES_ANX2' 'V0S5P1' $null '2' @('PSET_RUTAS')
ActIn 'V0S5P1' 'LNK_SEQ_FIN_TRF_OBLIGACIONES' 'V0S4|V0S4P3'
W @'
   BEGIN DSRECORD
      Identifier "V0S6"
      OLEType "CJSExceptionHandler"
      Readonly "0"
      Name "EXH_CAPTURA_EXCEPCION"
      NextID "2"
      OutputPins "V0S6P1"
      ExceptionType "0"
      StageType "CExceptionHandler"
   END DSRECORD
'@
ActOut 'V0S6P1' 'LNK_EXH_CAPTURA_EXCEPCION' 'V0S7|V0S7P1' '0' $null '130' '576' 'V0S6'
W @'
   BEGIN DSRECORD
      Identifier "V0S7"
      OLEType "CJSTerminatorActivity"
      Readonly "0"
      Name "TEA_EXH_CAPTURA_EXCEPCION"
      NextID "2"
      InputPins "V0S7P1"
      TerminationType "2"
      StageType "CTerminatorActivity"
   END DSRECORD
'@
ActIn 'V0S7P1' 'LNK_EXH_CAPTURA_EXCEPCION' 'V0S6|V0S6P1'
Annotation 'V9A0' "Job: $job`n`nDescripcion: $desc`n`nGenerado para SF-059 (Anexo 2).`nFecha Creacion: 15/12/2026" '1' '8454143'
W 'END DSJOB'

# ------------------------------------------------------------------ escritura CP1252 + CRLF
$text = ($script:o -join "`r`n") + "`r`n"
foreach($ch in $text.ToCharArray()){ if([int]$ch -gt 126 -and [int]$ch -ne 160){ throw "caracter no ASCII: $ch" } }
[IO.File]::WriteAllText($Out,$text,[Text.Encoding]::GetEncoding(1252))
"escrito $Out ($($script:o.Count) lineas); ODS=$($COLS_ODS.Count) cols, MDM=$($COLS_MDM.Count) cols, salida join=$($outCols.Count) cols"
