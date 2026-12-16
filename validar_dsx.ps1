param(
  [Parameter(Mandatory)][string]$Dsx,
  [string]$Reglas
)
if (-not $Reglas) { $Reglas = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'reglas_dsx_11.7.json' }
# Validador de archivos .dsx para DataStage 11.7 segun la plantilla (reglas_dsx_11.7.json).
# Uso:  powershell -File validar_dsx.ps1 -Dsx ruta\archivo.dsx
# Sale con codigo 0 si no hay errores, 1 si hay errores.
$ErrorActionPreference = 'Stop'
$errores = New-Object System.Collections.Generic.List[string]
$avisos  = New-Object System.Collections.Generic.List[string]
function Add-Err([string]$m){ $errores.Add($m) }

$rules = Get-Content $Reglas -Raw -Encoding UTF8 | ConvertFrom-Json
$bytes  = [IO.File]::ReadAllBytes($Dsx)

# 1. Formato de archivo
if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { Add-Err 'El archivo tiene BOM UTF-8 (debe ser CP1252 sin BOM).' }
$lfSuelto = 0; for ($i = 0; $i -lt $bytes.Length; $i++) { if ($bytes[$i] -eq 10 -and ($i -eq 0 -or $bytes[$i-1] -ne 13)) { $lfSuelto++ } }
if ($lfSuelto -gt 0) { Add-Err "Hay $lfSuelto saltos de linea LF sin CR (DataStage exige CRLF)." }
$utf8Multi = 0; for ($i = 0; $i -lt $bytes.Length - 1; $i++) { if (($bytes[$i] -eq 0xC3 -or $bytes[$i] -eq 0xC2) -and $bytes[$i+1] -ge 0x80 -and $bytes[$i+1] -le 0xBF) { $utf8Multi++ } }
if ($utf8Multi -gt 0) { $avisos.Add("Posibles $utf8Multi caracteres UTF-8 (tildes/enie mal codificadas); el archivo debe estar en CP1252.") }

$L = [IO.File]::ReadAllLines($Dsx, [Text.Encoding]::GetEncoding(1252))
if ($L.Count -lt 12 -or $L[0] -ne 'BEGIN HEADER') { Add-Err 'La primera linea debe ser BEGIN HEADER.' }
$hdr = ($L[0..([Math]::Min(12,$L.Count-1))] -join "`n")
foreach ($h in 'CharacterSet "CP1252"','ExportingTool "IBM InfoSphere DataStage Export"','ToolVersion "8"','MDISVersion "1.0"') { if (-not $hdr.Contains($h)) { Add-Err "HEADER sin $h" } }
if ($hdr -match 'Time "\d\d:\d\d:\d\d"') { Add-Err 'HEADER: la hora debe usar puntos (HH.MM.SS), no dos puntos.' }

# 2. Recorrido de bloques y registros
$okTop = 'HEADER','DSJOB','DSEXECJOB'
$stack = New-Object System.Collections.Stack
$multi = $false; $job = ''; $ids = @{}; $refs = @(); $rec = $null; $sub = 0
$jobsNombres = @()
for ($n = 0; $n -lt $L.Count; $n++) {
  $x = $L[$n]; $ln = $n + 1
  if ($multi) { if ($x -match '^=\+=\+=\+=') { $multi = $false }; continue }
  $t = $x.Trim()
  if ($t -match '^BEGIN (\w+)$') {
    $b = $Matches[1]
    if ($stack.Count -eq 0 -and $okTop -notcontains $b) { Add-Err "Linea ${ln}: bloque de nivel superior no valido BEGIN $b (solo HEADER y DSJOB; los Parameter Sets no se exportan como DSPARAMETERSET)." }
    if ($stack.Count -eq 0 -and $b -eq 'DSEXECJOB' -and -not $avisoExec) { $avisos.Add('El archivo trae ejecutables (DSEXECJOB); para la entrega basta con los disenos (Export job designs only). No se validan.'); $avisoExec = $true }
    $stack.Push($b)
    if ($b -eq 'DSRECORD' -and $stack.ToArray()[-1] -eq 'DSEXECJOB') { $stack.Pop() | Out-Null; $stack.Push('DSRECORD_EXEC'); $rec = $null; continue }
    if ($b -eq 'DSRECORD') { $rec = [ordered]@{ attrs = New-Object System.Collections.Generic.List[string]; ole=''; id=''; stagetype=''; linea=$ln; params=@() } }
    if ($b -eq 'DSSUBRECORD') { $sub++ }
    continue
  }
  if ($t -match '^END (\w+)$') {
    $b = $Matches[1]
    if ($stack.Count -eq 0) { Add-Err "Linea ${ln}: END $b sin BEGIN."; continue }
    $top = $stack.Pop(); if ($top -eq 'DSRECORD_EXEC' -and $b -eq 'DSRECORD') { continue }
    if ($top -ne $b) { Add-Err "Linea ${ln}: se esperaba END $top y llego END $b." }
    if ($b -eq 'DSSUBRECORD') { $sub-- }
    if ($b -eq 'DSRECORD' -and $rec) {
      $r = $rules.oletypes.($rec.ole)
      if (-not $r) { Add-Err "Linea $($rec.linea) [$job/$($rec.id)]: OLEType '$($rec.ole)' no existe en DataStage 11.7 (segun la plantilla)." }
      else {
        foreach ($a in $r.obligatorios) { if (-not $rec.attrs.Contains($a)) { Add-Err "Linea $($rec.linea) [$job/$($rec.id) $($rec.ole)]: falta el atributo obligatorio $a." } }
        foreach ($a in $rec.attrs) { if (($r.obligatorios -notcontains $a) -and ($r.opcionales -notcontains $a)) { Add-Err "Linea $($rec.linea) [$job/$($rec.id) $($rec.ole)]: atributo inventado $a (no existe en el export real)." } }
        if ($rec.stagetype -and $r.stagetypes_validos.Count -gt 0 -and ($r.stagetypes_validos -notcontains $rec.stagetype)) { $avisos.Add("Linea $($rec.linea) [$job/$($rec.id)]: StageType '$($rec.stagetype)' no aparece en el export de referencia; confirmar con un export real de ese stage.") }
      }
      $rec = $null
    }
    continue
  }
  if ($stack.Count -eq 1 -and $stack.Peek() -eq 'DSJOB' -and $t -match '^Identifier "(.+)"$') { $job = $Matches[1]; $jobsNombres += $job; continue }
  if ($rec -and $sub -eq 0 -and $t -match '^(\w+)\s+(.*)$') {
    $a = $Matches[1]; $v = $Matches[2]
    if ($v -match '^=\+=\+=\+=' -and $v -notmatch '^=\+=\+=\+=.*=\+=\+=\+=$') { $multi = $true }
    if ($rec.attrs.Contains($a)) { Add-Err "Linea ${ln} [$job]: atributo $a repetido en el mismo registro." } else { $rec.attrs.Add($a) }
    switch ($a) {
      'OLEType'    { $rec.ole = $v.Trim('"') }
      'Identifier' { $rec.id = $v.Trim('"'); $k = "$job/$($rec.id)"; if ($ids.ContainsKey($k)) { Add-Err "Linea ${ln}: Identifier duplicado $k." }; $ids[$k] = 1 }
      'StageType'  { $rec.stagetype = $v.Trim('"') }
    }
    if ($a -in 'Partner','InputPins','OutputPins','LinkSourcePinIDs','TargetStageIDs','StageList') {
      foreach ($p in ($v.Trim('"') -split '[|,]')) { if ($p.Trim()) { $refs += [pscustomobject]@{ k = "$job/$($p.Trim())"; ln = $ln } } }
    }
    continue
  }
  if ($t -match '<Password[^>]*><!\[CDATA\[(.*?)\]\]>' ) { $pw = $Matches[1]; if ($pw -and $pw -notmatch '^(#.+#|\[&".+"\])$') { Add-Err "Linea ${ln} [$job]: contrasena escrita en el archivo; debe ser un parametro #PSET_xxx.`$VAG_...#." } }
  if ($t -match '^\w+ =\+=\+=\+=$' -or $t -match '^Value =\+=\+=\+=$') { $multi = $true }
}
if ($stack.Count -ne 0) { Add-Err "Quedaron $($stack.Count) bloques sin cerrar." }
foreach ($r in $refs) { if (-not $ids.ContainsKey($r.k)) { Add-Err "Linea $($r.ln): referencia a $($r.k) que no existe en el job." } }

# 3. Reglas de contenido
$txt = [Text.Encoding]::GetEncoding(1252).GetString($bytes)
$credLit = 0
foreach ($m in [regex]::Matches($txt, '<(Password|Username)[^>]*><!\[CDATA\[(.*?)\]\]>')) { $val = $m.Groups[2].Value; if ($val -and $val -notmatch '^(#.+#|\[&".+"\])$') { $credLit++ } }
if ($credLit -gt 0) { Add-Err "Hay $credLit usuarios/contrasenas escritos directamente en el archivo (no parametrizados). Usar #PSET_xxx.`$VAG_...# y no publicar el archivo hasta corregirlo." }
if ($txt -match 'BEGIN DSPARAMETERSET') { Add-Err 'No generar Parameter Sets (BEGIN DSPARAMETERSET no se importa). Referenciarlos con ParamType "13".' }
if ($txt -match '#PSET_RUTAS\.\$VAG_RUTA') { Add-Err 'La variable de rutas es PSET_RUTAS.VAG_RUTA_... (sin $).' }

"Archivo: $Dsx"
"Jobs: $($jobsNombres.Count) -> $($jobsNombres -join ', ')"
"Errores: $($errores.Count)"; $errores | Select-Object -First 200 | ForEach-Object { "  ERROR  $_" }
"Avisos: $($avisos.Count)";   $avisos  | Select-Object -First 50  | ForEach-Object { "  AVISO  $_" }
if ($errores.Count -gt 0) { exit 1 } else { exit 0 }
