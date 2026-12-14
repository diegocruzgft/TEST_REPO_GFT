#!/usr/bin/env python3
"""Genera el DSX (DataStage 11.7) del ETL Anexo 2 (SF-059).
Fuente unica: definiciones de Kora (proyecto ETL Modernizacion Anexo 2) y los dos queries
transcritos en tools/consultas. Solo se implementa lo que Kora especifica.
Uso: python3 tools/generar_dsx.py datastage/ANEXO_2/ANEXO_2_SF059.dsx
NO importado ni ejecutado en DataStage (no hay servidor disponible)."""
import os, re, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
FECHA, HORA = "2026-12-14", "12:00:00"
CATEGORIA = "ANEXO_2"
# Valores heredados del export de SF-043 (mismo cliente); son informativos y no vinculantes.
SERVER, PROJECT = "LDBOG284V", "PRY_PLANOS_SALIDA"

# ---------------------------------------------------------------- SQL
def aplanar_sql(txt):
    """Quita comentarios '--', espacios sobrantes y el ';' final (Kora: sin ';' ni ORDER BY)."""
    lineas = [re.sub(r"--.*$", "", l) for l in txt.split("\n")]
    s = re.sub(r"\s+", " ", " ".join(lineas)).strip()
    s = re.sub(r"\s*;\s*$", "", s)
    return s

def leer(nombre):
    return open(os.path.join(AQUI, "consultas", nombre), encoding="utf-8").read()

def sql_ods():
    s = aplanar_sql(leer("query_ods_kora.sql"))
    # Fecha de operacion parametrizada (Kora: la fecha fija 20260423 se parametriza)
    assert s.count("TO_DATE('20260423','YYYYMMDD')") == 2
    s = s.replace("TO_DATE('20260423','YYYYMMDD')", "TO_DATE('#VAP_FECHA_OPERACION#','YYYYMMDD')")
    # Adaptacion tecnica: el DSX guarda el valor entre comillas dobles; el XPath de XMLTABLE usa
    # comillas dobles ("X"). Se expresa con comilla simple duplicada dentro del literal SQL ('' = '),
    # que Oracle entrega al XPath como 'X' (equivalente).
    s = re.sub(r'="([A-Z_]+)"\]', r"=''\1'']", s)
    assert '"' not in s
    return s

def sql_mdm():
    s = aplanar_sql(leer("query_mdm_kora.sql"))
    # Kora: quitar ORDER BY y el filtro de prueba por identificacion.
    s = re.sub(r"\s*ORDER BY.*$", "", s)
    assert "AND I.REF_NUM IN ('1102853948')" in s
    s = s.replace(" AND I.REF_NUM IN ('1102853948')", "")
    # Alias unicos (Kora: definir alias unicos para LAST_UPDATE_USER repetida y para las que no tienen alias).
    # PROVISIONAL: los nombres de alias no estan definidos en Kora.
    for a, b in [("C.LAST_UPDATE_USER,", "C.LAST_UPDATE_USER AS LAST_UPDATE_USER,"),
                 ("C.LAST_UPDATE_DT,", "C.LAST_UPDATE_DT AS LAST_UPDATE_DT,"),
                 ("cr.START_DT,", "cr.START_DT AS START_DT,"),
                 ("CR.end_dt,", "CR.end_dt AS END_DT,"),
                 ("cr.LAST_UPDATE_USER FROM", "cr.LAST_UPDATE_USER AS LAST_UPDATE_USER_CR FROM")]:
        assert s.count(a) == 1, a
        s = s.replace(a, b)
    return s

def columnas_de_sql(sql):
    """Nombres de las columnas del SELECT de primer nivel (alias, o ultimo identificador)."""
    ini = sql.index("SELECT") + 6
    if sql.lstrip().upper().startswith("SELECT DISTINCT"):
        ini = sql.upper().index("DISTINCT") + 8
    prof, quote, partes, actual = 0, False, [], ""
    # el SELECT de primer nivel termina en el primer ' FROM ' a profundidad 0
    i = ini
    while i < len(sql):
        ch = sql[i]
        if ch == "'": quote = not quote
        if not quote:
            if ch == "(": prof += 1
            elif ch == ")": prof -= 1
            elif prof == 0 and sql[i:i+6] == " FROM ":
                break
            elif prof == 0 and ch == ",":
                partes.append(actual.strip()); actual = ""; i += 1; continue
        actual += ch; i += 1
    partes.append(actual.strip())
    nombres = []
    for p in partes:
        m = re.search(r"(?:\s+AS\s+|\s+)([A-Za-z0-9_]+)$", p)
        m2 = re.search(r"\.([A-Za-z0-9_]+)$", p)
        if re.search(r"\)\s*$", p) and not m:
            nombres.append("?")
        elif m and not re.search(r"[\(\)]$", p) and (" AS " in p.upper() or (m2 is None and " " in p)
                                                       or re.search(r"\s[A-Za-z0-9_]+$", p) and "." in p.split()[-2] if len(p.split()) > 1 else False):
            nombres.append(m.group(1))
        elif m2:
            nombres.append(m2.group(1))
        else:
            nombres.append(m.group(1) if m else p)
    return nombres

COLS_ODS = """STR_CODIGO_PRODUCTO STR_DESCRIPCION_PRODUCTO DTM_FECHA_TRANSACCION DTM_FECHA_COBRO STR_MSG_MSGID
STR_CONSECUTIVO_TRANSACCION NUM_VALOR_TRANSACCION NUM_VALOR_EFECTIVO NUM_VALOR_CHEQUE NUM_VALOR_DATAFONO
NUM_VALOR_CUENTA NUM_VALOR_EXCEPCION STR_TIPO_MONEDA NUM_VLR_MONETIZADO STR_TIPO_MON_MONETIZADA STR_COD_OFICINA
STR_TAG_MOVIMIENTO STR_CUENTA_AFECTADA STR_NATURALEZA_TTP STR_NATURALEZA_TRX STR_MEDIO_TRX STR_TIPO_CTA_ORIGEN
STR_TIPO_CTA_DESTINO NUM_DEB_CTA STR_UDFTRACK NRO_PRODUCTO STR_NARRATIVE NUM_CTA_DESTINO NUM_CTA_ORIGEN
NUMERO_CREDITO NUM_CREDITO STR_NRO_CTA_CREDITO STR_TIPO_IDEN_ORI STR_TIPO_IDEN_DEST STR_NUM_IDEN_DEST
STR_NUM_IDEN_ORI NUM_ID_CLIENTE NUM_COD_MUNICIPIO STR_CANAL_TRX STR_MEDIO_PAGO STR_REFERENCIA_EXTERNA
STR_NOMBRE_OTRO_BANCO STR_ENTIDAD_ADQUIRIENTE STR_ENTIDAD_AUTORIZADORA STR_COD_BINES_FCT NUM_DIM_CLIENTE_SK
STR_NO_REF_FC STR_ESTADO STR_TIPO_CONSULTA STR_DIM_OFI_OFICINA_NK STR_DIM_NUMERO_CUENTA_T
DTM_DIM_TIE_DIA_NK""".split()
COLS_MDM = """ID_IDENTIFICACION ROLETYPE ID_TYPE NUM_DOC NOMBRE_CLIENTE CFTE_PRD PRDTYPE TIP_PRODUCTO NUM_PRODUCTO
C_END_DT FECHA_TERMINACION_CONTRATO CEST_PRD ESTADO_PRODUCTO CEST_BLQ EST_BLQ CEST_BLQ2 ESTADO_BLOQUEO
FEC_ULTIMO_ESTADO LAST_UPDATE_USER LAST_UPDATE_DT START_DT END_DT LAST_UPDATE_USER_CR""".split()

# ---------------------------------------------------------------- piezas DSX
def col(name, desc=""):
    # Kora: todas las columnas de salida en varchar(80), con el alias del query. SqlType 12 = VarChar.
    return dict(name=name, sql=12, prec=80, scale=0, nullable=1, desc=desc)

def sub(c):
    return f"""      BEGIN DSSUBRECORD
         Name "{c['name']}"
         Description "{c['desc']}"
         SqlType "{c['sql']}"
         Precision "{c['prec']}"
         Scale "{c['scale']}"
         Nullable "{c['nullable']}"
         KeyPosition "0"
         DisplaySize "{c['prec']}"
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
"""

def q(s):
    assert '"' not in s, s
    return '"' + s + '"'

def rec(ident, oletype, body, cols=None):
    out = f'   BEGIN DSRECORD\n      Identifier "{ident}"\n      OLEType "{oletype}"\n'
    for k, v in body:
        out += f"      {k} {v}\n"
    for c in (cols or []):
        out += sub(c)
    out += "   END DSRECORD\n"
    return out

def job(name, desc, params, stages, jobtype="3"):
    """params: (nombre, default, tipo) ; stages: dicts con id, oletype, name, stagetype, props, pins"""
    out = f'BEGIN DSJOB\n   Identifier "{name}"\n   DateModified "{FECHA}"\n   TimeModified "{HORA}"\n'
    root = [("Name", q(name)), ("Description", q(desc)), ("JobType", q(jobtype)),
            ("NextID", f'"{len(stages)+1}"'), ("ValidationStatus", '"0"'),
            ("Category", q("\\\\Jobs\\\\" + CATEGORIA)),
            ("OrchestrateCode", '""'), ("ParameterNames", q(",".join(p[0] for p in params))),
            ("ParameterDefaults", q(",".join(p[1] for p in params))),
            ("ParameterTypes", q(",".join(p[2] for p in params))),
            ("NULLIndicatorPosition", '"0"'), ("RowIDGenerationMode", '"0"')]
    out += rec("ROOT", "CJobDefn", root)
    out += rec("V0", "CContainerView", [("Name", q("V0")), ("NextID", f'"{len(stages)+1}"')])
    for s in stages:
        body = [("Name", q(s["name"])), ("StageType", q(s["stagetype"])),
                ("NextID", f'"{len(s["pins"])+1}"')]
        for k, v in s.get("props", []):
            body.append((k, q(v)))
        body.append(("InputPins", q("|".join(p["id"] for p in s["pins"] if p["dir"] == "in"))))
        body.append(("OutputPins", q("|".join(p["id"] for p in s["pins"] if p["dir"] == "out"))))
        out += rec(s["id"], s["oletype"], body)
        for p in s["pins"]:
            pb = [("Name", q(p["name"])), ("Partner", q(p["partner"]))]
            for k, v in p.get("props", []):
                pb.append((k, q(v)))
            out += rec(p["id"], p["oletype"], pb, p.get("cols"))
    out += "END DSJOB\n"
    return out

PSET = "13"   # tipo de parametro: grupo de parametros (PROVISIONAL; verificar al importar)
TXT = "0"

# ---------------------------------------------------------------- JOB_EXT_ODS_ANX2
C_ODS = [col(n) for n in COLS_ODS]
job_ods = job("JOB_EXT_ODS_ANX2",
    "SF-059: extrae transacciones en efectivo de ODS (ADMODS) por fecha de operacion y escribe DS_EXT_ODS_ANX2 (52 columnas varchar 80).",
    [("PSET_ADMODS", "", PSET), ("PSET_RUTAS", "", PSET), ("VAP_FECHA_OPERACION", "20260423", TXT)],
    [
     dict(id="V0S0", oletype="CCustomStage", name="ORA_EXT_ODS_ANX2", stagetype="CustomStage",
          props=[("StageSubType", "OracleConnectorPX"),
                 ("Server", "#PSET_ADMODS.$VAG_ORA_URI_ADMODS#"),
                 ("UserName", "#PSET_ADMODS.$VAG_ORA_USU_ADMODS#"),
                 ("Password", "#PSET_ADMODS.$VAG_ORA_PASS_ADMODS#"),
                 ("SelectStatement", sql_ods())],
          pins=[dict(id="V0S0P1", dir="out", oletype="CCustomOutput", name="LNK_ORA_DS_ODS_ANX2",
                     partner="V0S1|V0S1P1", cols=C_ODS)]),
     dict(id="V0S1", oletype="CCustomStage", name="DS_EXT_ODS_ANX2", stagetype="PxDataSet",
          props=[("File", "#PSET_RUTAS.$VAG_RUTA_DATASET#DS_EXT_ODS_ANX2")],
          pins=[dict(id="V0S1P1", dir="in", oletype="CCustomInput", name="LNK_ORA_DS_ODS_ANX2",
                     partner="V0S0|V0S0P1", cols=C_ODS)]),
    ])

# ---------------------------------------------------------------- JOB_EXT_MDM_ANX2
C_MDM = [col(n) for n in COLS_MDM]
job_mdm = job("JOB_EXT_MDM_ANX2",
    "SF-059: extrae participantes activos con productos, estados y bloqueos de MDM (ADMMDM) y escribe DS_EXT_MDM_ANX2 (23 columnas varchar 80).",
    [("PSET_ADMMDM", "", PSET), ("PSET_ADMSARC", "", PSET), ("PSET_RUTAS", "", PSET)],
    [
     dict(id="V0S0", oletype="CCustomStage", name="ORA_EXT_MDM_ANX2", stagetype="CustomStage",
          props=[("StageSubType", "OracleConnectorPX"),
                 # Literal del documento fuente; Kora lo marca como pregunta abierta (mezcla ADMSARC/ADMODMDM).
                 ("Server", "#PSET_ADMSARC.$VAG_ODBC_URI_ADMSARC#"),
                 ("UserName", "#PSET_ADMMDM.$VAG_ORA_USU_ADMODMDM#"),
                 ("Password", "#PSET_ADMMDM.$VAG_ORA_PASS_ADMODMDM#"),
                 ("SelectStatement", sql_mdm())],
          pins=[dict(id="V0S0P1", dir="out", oletype="CCustomOutput", name="LNK_ORA_DS_MDM_ANX2",
                     partner="V0S1|V0S1P1", cols=C_MDM)]),
     dict(id="V0S1", oletype="CCustomStage", name="DS_EXT_MDM_ANX2", stagetype="PxDataSet",
          props=[("File", "#PSET_RUTAS.$VAG_RUTA_DATASET#DS_EXT_MDM_ANX2")],
          pins=[dict(id="V0S1P1", dir="in", oletype="CCustomInput", name="LNK_ORA_DS_MDM_ANX2",
                     partner="V0S0|V0S0P1", cols=C_MDM)]),
    ])

# ---------------------------------------------------------------- JOB_TRF_OBLIGACIONES_ANX2
# Nombres de la etapa de cruce y de los dos enlaces de entrada: PENDIENTES en Kora (provisionales).
LK_O, LK_M = "LNK_DS_JN_ODS_ANX2", "LNK_DS_JN_MDM_ANX2"
C_OUT = [col(n, f"{LK_O}.{n}") for n in COLS_ODS] + [col(n, f"{LK_M}.{n}") for n in COLS_MDM]
job_trf = job("JOB_TRF_OBLIGACIONES_ANX2",
    "SF-059: cruza DS_EXT_ODS_ANX2 y DS_EXT_MDM_ANX2 por NRO_PRODUCTO = NUM_PRODUCTO y escribe DS_OBLIGACIONES_ANX2 (75 columnas). Tipo de cruce, normalizacion de llaves y tratamiento de roles pendientes en Kora.",
    [("PSET_RUTAS", "", PSET)],
    [
     dict(id="V0S0", oletype="CCustomStage", name="DS_EXT_ODS_ANX2", stagetype="PxDataSet",
          props=[("File", "#PSET_RUTAS.$VAG_RUTA_DATASET#DS_EXT_ODS_ANX2")],
          pins=[dict(id="V0S0P1", dir="out", oletype="CCustomOutput", name=LK_O, partner="V0S2|V0S2P1", cols=C_ODS)]),
     dict(id="V0S1", oletype="CCustomStage", name="DS_EXT_MDM_ANX2", stagetype="PxDataSet",
          props=[("File", "#PSET_RUTAS.$VAG_RUTA_DATASET#DS_EXT_MDM_ANX2")],
          pins=[dict(id="V0S1P1", dir="out", oletype="CCustomOutput", name=LK_M, partner="V0S2|V0S2P2", cols=C_MDM)]),
     dict(id="V0S2", oletype="CCustomStage", name="JN_OBLIGACIONES_ANX2", stagetype="PxJoin",
          props=[("KeyLeft", "NRO_PRODUCTO"), ("KeyRight", "NUM_PRODUCTO"),
                 ("JoinType", "inner"),   # valor por defecto de la etapa; NO es decision de negocio (pendiente en Kora)
                 ("InputLinkOrder", f"{LK_O}|{LK_M}")],
          pins=[dict(id="V0S2P1", dir="in", oletype="CCustomInput", name=LK_O, partner="V0S0|V0S0P1", cols=C_ODS,
                     props=[("PartitionType", "Hash"), ("PartitionKey", "NRO_PRODUCTO"), ("SortKey", "NRO_PRODUCTO")]),
                dict(id="V0S2P2", dir="in", oletype="CCustomInput", name=LK_M, partner="V0S1|V0S1P1", cols=C_MDM,
                     props=[("PartitionType", "Hash"), ("PartitionKey", "NUM_PRODUCTO"), ("SortKey", "NUM_PRODUCTO")]),
                dict(id="V0S2P3", dir="out", oletype="CCustomOutput", name="LNK_FN_DS_OBLIGACIONES_ANX2",
                     partner="V0S3|V0S3P1", cols=C_OUT)]),
     dict(id="V0S3", oletype="CCustomStage", name="DS_OBLIGACIONES_ANX2", stagetype="PxDataSet",
          props=[("File", "#PSET_RUTAS.$VAG_RUTA_DATASET#DS_OBLIGACIONES_ANX2")],
          pins=[dict(id="V0S3P1", dir="in", oletype="CCustomInput", name="LNK_FN_DS_OBLIGACIONES_ANX2",
                     partner="V0S2|V0S2P3", cols=C_OUT)]),
    ])

# ---------------------------------------------------------------- Secuenciador
# Nombre PROVISIONAL (Kora: nombre del secuenciador y sufijo definitivo pendientes).
# Extracciones en paralelo (diagrama de sandbox aprobado); el cruce solo corre si ambas terminan OK.
def act(i, nombre, trabajo, params, pins):
    return dict(id=f"V0S{i}", oletype="CJSJobActivity", name=nombre, stagetype="JobActivity",
                props=[("JobName", trabajo), ("ParameterValues", params)], pins=pins)

seq = job("SEQ_ANEXO_2",
    "SF-059: secuenciador del ETL Anexo 2. Ejecuta JOB_EXT_ODS_ANX2 y JOB_EXT_MDM_ANX2 y, si ambas terminan bien, JOB_TRF_OBLIGACIONES_ANX2.",
    [("PSET_ADMODS", "", PSET), ("PSET_ADMMDM", "", PSET), ("PSET_ADMSARC", "", PSET), ("PSET_RUTAS", "", PSET),
     ("VAP_FECHA_OPERACION", "20260423", TXT)],
    [
     act(0, "JOB_ACT_EXT_ODS_ANX2", "JOB_EXT_ODS_ANX2",
         "PSET_ADMODS=PSET_ADMODS,PSET_RUTAS=PSET_RUTAS,VAP_FECHA_OPERACION=VAP_FECHA_OPERACION",
         [dict(id="V0S0P1", dir="out", oletype="CJSActivityOutput", name="TRG_ODS_OK", partner="V0S3|V0S3P1",
               props=[("TriggerType", "Conditional"), ("Expression", "JOB_ACT_EXT_ODS_ANX2.$JobStatus = DSJS.RUNOK Or JOB_ACT_EXT_ODS_ANX2.$JobStatus = DSJS.RUNWARN")])]),
     act(1, "JOB_ACT_EXT_MDM_ANX2", "JOB_EXT_MDM_ANX2",
         "PSET_ADMMDM=PSET_ADMMDM,PSET_ADMSARC=PSET_ADMSARC,PSET_RUTAS=PSET_RUTAS",
         [dict(id="V0S1P1", dir="out", oletype="CJSActivityOutput", name="TRG_MDM_OK", partner="V0S3|V0S3P2",
               props=[("TriggerType", "Conditional"), ("Expression", "JOB_ACT_EXT_MDM_ANX2.$JobStatus = DSJS.RUNOK Or JOB_ACT_EXT_MDM_ANX2.$JobStatus = DSJS.RUNWARN")])]),
     act(2, "JOB_ACT_TRF_OBLIGACIONES_ANX2", "JOB_TRF_OBLIGACIONES_ANX2", "PSET_RUTAS=PSET_RUTAS",
         [dict(id="V0S2P1", dir="in", oletype="CJSActivityInput", name="TRG_SEQ_TO_TRF", partner="V0S3|V0S3P3")]),
     dict(id="V0S3", oletype="CJSSequencer", name="SEQ_AMBAS_OK", stagetype="Sequencer",
          props=[("Mode", "All")],
          pins=[dict(id="V0S3P1", dir="in", oletype="CJSActivityInput", name="TRG_ODS_OK", partner="V0S0|V0S0P1"),
                dict(id="V0S3P2", dir="in", oletype="CJSActivityInput", name="TRG_MDM_OK", partner="V0S1|V0S1P1"),
                dict(id="V0S3P3", dir="out", oletype="CJSActivityOutput", name="TRG_SEQ_TO_TRF", partner="V0S2|V0S2P1",
                     props=[("TriggerType", "Unconditional")])]),
    ], jobtype="2")

HEADER = f"""BEGIN HEADER
   CharacterSet "CP1252"
   ExportingTool "IBM InfoSphere DataStage Export"
   ToolVersion "8"
   ServerName "{SERVER}"
   ToolInstanceID "{PROJECT}"
   MDISVersion "1.0"
   Date "{FECHA}"
   Time "{HORA}"
   ServerVersion "11.7.1.0"
END HEADER
"""

def construir():
    return HEADER + job_ods + job_mdm + job_trf + seq

if __name__ == "__main__":
    with open(sys.argv[1], "w", encoding="cp1252", newline="\n") as f:
        f.write(construir())
