#!/usr/bin/env python3
"""Genera el DSX (DataStage 11.7) con los jobs desarrollados para SF-043.
Fuente: definiciones de Kora (el export original del 17/11/2026 no estaba disponible).
Uso: python3 generar_dsx.py salida.dsx
"""
import sys

SERVER = "LDBOG284V"
PROJECT = "PRY_PLANOS_SALIDA"
FECHA, HORA = "2026-12-14", "12:00:00"

# tipos SQL de DataStage: 1 Char, 3 Decimal, 4 Integer, 12 VarChar
def col(name, sql, prec, scale=0, nullable=0, desc=""):
    return dict(name=name, sql=sql, prec=prec, scale=scale, nullable=nullable, desc=desc)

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

def rec(ident, oletype, body, cols=None):
    out = f'   BEGIN DSRECORD\n      Identifier "{ident}"\n      OLEType "{oletype}"\n'
    for k, v in body:
        out += f"      {k} {v}\n"
    for c in (cols or []):
        out += sub(c)
    out += "   END DSRECORD\n"
    return out

def q(s):
    return '"' + s.replace('"', "'") + '"'

def job(name, desc, params, stages):
    """stages: lista de dicts con id, oletype, name, stagetype, props, pins=[dict]"""
    out = f'BEGIN DSJOB\n   Identifier "{name}"\n   DateModified "{FECHA}"\n   TimeModified "{HORA}"\n'
    root = [("Name", q(name)), ("Description", q(desc)), ("JobType", '"3"'),
            ("NextID", f'"{len(stages)+1}"'), ("ValidationStatus", '"0"'),
            ("Category", '"\\\\Jobs\\\\VOLUMEN_MENSUAL_VISA"'),
            ("OrchestrateCode", '""'), ("ParameterNames", q(",".join(p[0] for p in params))),
            ("ParameterDefaults", q(",".join(p[1] for p in params))),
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

# ---------------------------------------------------------------- JOB 1
C_EXT = [
    col("NUM_DIM_CUENTA_TC_SK", 3, 38),
    col("STR_TIPO_OPERACION", 12, 10),
    col("NUM_VALOR_TRX", 3, 18, 2),
    col("NUM_DIM_TTR_MODULO_LOGICO_NK", 3, 10),
    col("STR_NUM_REFERENCIA", 12, 30, 0, 1),
    col("STR_NUM_TARJETA", 12, 30, 0, 1),
    col("STR_CANAL_TRX", 12, 5, 0, 1),
    col("NUM_PLAN_TRX", 3, 10, 0, 1),
]
SQL_EXT = (
    "select FCT_TRX_MONETARIA.NUM_DIM_CUENTA_TC_SK, CODTRX_TASA.STR_TIPO_OPERACION, "
    "FCT_TRX_MONETARIA.NUM_VALOR_TRX, DIM_TIPO_TRANSACCION.NUM_DIM_TTR_MODULO_LOGICO_NK, "
    "FCT_TRX_MONETARIA.STR_NUM_REFERENCIA, FCT_TRX_MONETARIA.STR_NUM_TARJETA, "
    "FCT_TRX_MONETARIA.STR_CANAL_TRX, FCT_TRX_MONETARIA.NUM_PLAN_TRX "
    "from FCT_TRX_MONETARIA, DIM_TIPO_TRANSACCION, "
    "(select distinct STR_CODIGO_TRANSACCION, STR_TIPO_OPERACION from TBL_PARAMETROS_CODTRX_TASA "
    "where STR_ESTADO = 'A' and STR_RANGO_VALOR IN ('VMV')) CODTRX_TASA, DIM_TIEMPO "
    "where DIM_TIEMPO.NUM_DIM_TIE_MES_NK = TO_NUMBER(SUBSTR('#VAP_ETL_FECHA_ULT_CORTE#',1,6)) "
    "and FCT_TRX_MONETARIA.NUM_DIM_TIPO_TRANSACCION_SK = DIM_TIPO_TRANSACCION.NUM_DIM_TIPO_TRANSACCION_SK "
    "and DIM_TIPO_TRANSACCION.NUM_DIM_TTR_TIPO_TRANSACCIO_NK = TO_NUMBER(CODTRX_TASA.STR_CODIGO_TRANSACCION) "
    "and FCT_TRX_MONETARIA.NUM_DIM_TIEMPO_APLCCNTRX_SK = DIM_TIEMPO.NUM_DIM_TIEMPO_SK"
)
job1 = job("JOB_EXT_VOLUMEN_TRX_VOLM",
    "SF-043 GAP-047: extrae transacciones monetarias del mes; el cruce con TBL_PARAMETROS_CODTRX_TASA usa DISTINCT para evitar duplicar transacciones.",
    [("VAP_ETL_FECHA_ULT_CORTE", "20260930"), ("VAP_EJECUCION", "1")],
    [
     dict(id="V0S0", oletype="CCustomStage", name="ORA_EXT_VOLUMEN_TRX", stagetype="CustomStage",
          props=[("StageSubType", "OracleConnectorPX"), ("Schema", "#PSET_ADMODS.VAG_ORA_SCHEMA_ADMODS#"), ("SelectStatement", SQL_EXT)],
          pins=[dict(id="V0S0P1", dir="out", oletype="CCustomOutput", name="LNK_ORA_TO_DS", partner="V0S1|V0S1P1", cols=C_EXT)]),
     dict(id="V0S1", oletype="CCustomStage", name="DS_EXT_VOLUMEN_TRX_VOLM", stagetype="PxDataSet",
          props=[("File", "DS_EXT_VOLUMEN_TRX_VOLM.ds")],
          pins=[dict(id="V0S1P1", dir="in", oletype="CCustomInput", name="LNK_ORA_TO_DS", partner="V0S0|V0S0P1", cols=C_EXT)]),
    ])

# ---------------------------------------------------------------- JOB 2
# (metrica, tipos de operacion o condicion). Los tipos salen de la definicion en Kora.
METRICAS = [
    ("FACT_COMP_ELECTR", "CVE"), ("FACT_COMP_MANUAL", "CVM"),
    ("INTX_COMP_PROPIO_ELECTR", "CPE"), ("INTX_COMP_PROPIO_MANUAL", "CPM"),
    ("INTX_COMP_NAL_ELECTR", "CNI"), ("INTX_COMP_NAL_MANUAL", "CEN"),
    ("INTX_COMP_INTNAL_ELECTR", "CIE"), ("INTX_COMP_INTNAL_MANUAL", "CEI"),
    ("FACT_AVAN_ATMPROPIO", "AVP"), ("FACT_AVAN_ATMNOPROPIO", "AVM"), ("FACT_AVAN_MANUAL", "AVQ"),
    ("INTX_AVAN_PROPIO_ELECTR", "AVP"), ("INTX_AVAN_PROPIO_MANUAL", "AVQ"),
    ("INTX_AVAN_NAL_ELECTR", "AEN"), ("INTX_AVAN_NAL_MANUAL", "AIN"),
    ("INTX_AVAN_INTNAL_ELECTR", "AEI"), ("INTX_AVAN_INTNAL_MANUAL", "ACI"),
    ("FACT_IMPU_ELECTR", "VIM_E"), ("FACT_IMPU_MANUAL", "VIM_M"),
    # nombres de cartera reconstruidos (Kora no los da literalmente): verificar contra el export
    ("CART_AJUSTES_CR", "ACM"), ("CART_AJUSTES_DB", "ADM"), ("CART_CUOTA_MANEJO", "CMM"),
    ("CART_PAGOS", "PVM"), ("CART_PAGOS_CASTIGOS", "PCC"),
    ("INTERESCTE", "CIM_CTE"), ("INTERESMORA", "CIM_MORA"),
]
CANAL_E = "('10','11','12','13','60','61','62','63','64')"
CANAL_M = "('-','07','16','17','57','66','67','69')"

def cond(tipo):
    if tipo == "VIM_E": return f"In.STR_TIPO_OPERACION = 'VIM' And In.STR_CANAL_TRX In {CANAL_E}"
    if tipo == "VIM_M": return f"In.STR_TIPO_OPERACION = 'VIM' And In.STR_CANAL_TRX In {CANAL_M}"
    if tipo == "CIM_CTE": return "In.STR_TIPO_OPERACION = 'CIM' And In.NUM_PLAN_TRX <> 10500 And In.NUM_PLAN_TRX <> 10501"
    if tipo == "CIM_MORA": return "In.STR_TIPO_OPERACION = 'CIM' And (In.NUM_PLAN_TRX = 10500 Or In.NUM_PLAN_TRX = 10501)"
    return f"In.STR_TIPO_OPERACION = '{tipo}'"

C_IN = C_EXT
C_TRX_OUT = [col("NUM_DIM_CUENTA_TC_SK", 3, 38)]
C_AGG_OUT = [col("NUM_DIM_CUENTA_TC_SK", 3, 38)]
DERIV = {}
for m, t in METRICAS:
    C_TRX_OUT += [col(m + "_CONTEO", 3, 10), col(m + "_TOTAL", 3, 20, 2)]
    C_AGG_OUT += [col(m + "_CONTEO", 3, 10), col(m + "_TOTAL", 3, 20, 2)]
    DERIV[m + "_CONTEO"] = f"If {cond(t)} Then 1 Else 0"
    # GAP-014: redondeo hacia arriba (Ceil) del valor; reversos/signos/precision NO definidos
    DERIV[m + "_TOTAL"] = f"If {cond(t)} Then Ceil(In.NUM_VALOR_TRX) Else 0"
DERIV["NUM_DIM_CUENTA_TC_SK"] = "In.NUM_DIM_CUENTA_TC_SK"

def with_deriv(cols, d):
    return [dict(c, desc=d[c["name"]]) for c in cols]
C_TRX_OUT_D = with_deriv(C_TRX_OUT, DERIV)

job2 = job("JOB_TRF_VOLUMEN_TRX_VOLM",
    "SF-043 GAP-014: clasifica transacciones en metricas CONTEO/TOTAL por cuenta; los TOTAL se aproximan hacia arriba (Ceil) segun respuesta del 14/12/2026.",
    [("VAP_EJECUCION", "1")],
    [
     dict(id="V0S0", oletype="CCustomStage", name="DS_EXT_VOLUMEN_TRX_VOLM", stagetype="PxDataSet",
          props=[("File", "DS_EXT_VOLUMEN_TRX_VOLM.ds")],
          pins=[dict(id="V0S0P1", dir="out", oletype="CCustomOutput", name="LNK_IN", partner="V0S1|V0S1P1", cols=C_IN)]),
     dict(id="V0S1", oletype="CTransformerStage", name="TFM_CLASIFICA_TRX", stagetype="CTransformerStage",
          pins=[dict(id="V0S1P1", dir="in", oletype="CTrxInput", name="LNK_IN", partner="V0S0|V0S0P1", cols=C_IN),
                dict(id="V0S1P2", dir="out", oletype="CTrxOutput", name="LNK_TFM_TO_AGG", partner="V0S2|V0S2P1", cols=C_TRX_OUT_D)]),
     dict(id="V0S2", oletype="CCustomStage", name="AGG_POR_CUENTA", stagetype="PxAggregator",
          props=[("KeyColumn", "NUM_DIM_CUENTA_TC_SK"), ("AggregationType", "Sum")],
          pins=[dict(id="V0S2P1", dir="in", oletype="CCustomInput", name="LNK_TFM_TO_AGG", partner="V0S1|V0S1P2", cols=C_TRX_OUT),
                dict(id="V0S2P2", dir="out", oletype="CCustomOutput", name="LNK_AGG_TO_DS", partner="V0S3|V0S3P1", cols=C_AGG_OUT)]),
     dict(id="V0S3", oletype="CCustomStage", name="DS_TRF_VOLUMEN_TRX_VOLM", stagetype="PxDataSet",
          props=[("File", "DS_TRF_VOLUMEN_TRX_VOLM.ds")],
          pins=[dict(id="V0S3P1", dir="in", oletype="CCustomInput", name="LNK_AGG_TO_DS", partner="V0S2|V0S2P2", cols=C_AGG_OUT)]),
    ])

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

if __name__ == "__main__":
    with open(sys.argv[1], "w", encoding="cp1252", newline="\n") as f:
        f.write(HEADER + job1 + job2)
