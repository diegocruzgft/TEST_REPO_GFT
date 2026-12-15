#!/usr/bin/env python3
"""Genera los DSX (DataStage 11.7) de SF-043 - Volumen Mensual VISA.
Fuente: definiciones de Kora (el export original del 17/11/2026 no esta disponible como archivo).
Salidas: (1) jobs + secuencias con las correcciones GAP-047/017/018/014; (2) Parameter Sets en un DSX aparte.
Uso: python3 generar_dsx.py [jobs.dsx [psets.dsx]]   (por defecto escribe en datastage/VOLUMEN_VISA/)

Convenciones de este archivo:
  SUPUESTO = dato que Kora NO indica (tipos de dato, rutas, comandos, nombres de enlace/etapa no listados,
             columnas no nombradas). Cada uno esta listado en docs/SF-043_pruebas_unitarias.md.
  NO VERIFICADO = formato DSX sin export de referencia (secuencias, Parameter Sets, filtros): no se importo en DataStage.
"""
import os
import re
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

# ======================================================================================
# Constructor de jobs: etapas + enlaces -> pines (ids V0S<n>P<m>, Partner simetrico)
# ======================================================================================
JOBS = []          # (nombre, texto DSX, tipo EXT/TRF/LOD)
JOB_PARAMS = {}    # nombre de job -> lista de parametros declarados (para las actividades de la secuencia)
CAT = '"\\\\Jobs\\\\VOLUMEN_MENSUAL_VISA"'

def tipo_col(n):
    """SUPUESTO: Kora no da tipos de dato. Regla uniforme por prefijo/sufijo del nombre."""
    if n.endswith("_TOTAL") or n in ("NUM_VALOR_TRX", "NUM_CUPO_TOTAL", "NUM_SALDO_TOTAL", "NUM_SALDO_ACTUAL", "SLD_ACTUAL"):
        return col(n, 3, 20, 2)
    if n.endswith("_CONTEO"): return col(n, 3, 10)
    if n.startswith("NUM_"): return col(n, 3, 38)
    if n.startswith("DTM_"): return col(n, 11, 26)
    return col(n, 12, 100, 0, 1)

def cols(*grupos):
    """Une listas/nombres de columnas sin repetir (la primera aparicion manda)."""
    vistos, out = set(), []
    for g in grupos:
        for c in ([g] if isinstance(g, (str, dict)) else g):
            c = tipo_col(c) if isinstance(c, str) else c
            if c["name"] not in vistos:
                vistos.add(c["name"]); out.append(c)
    return out

def desc(cs, d):
    return [dict(c, desc=d.get(c["name"], c["desc"])) for c in cs]

def ORA(nombre, sql):
    return (nombre, "CCustomStage", "CustomStage", [("StageSubType", "OracleConnectorPX"),
            ("Schema", "#PSET_ADMODS.VAG_ORA_SCHEMA_ADMODS#"), ("SelectStatement", sql)])
def DS(nombre, archivo): return (nombre, "CCustomStage", "PxDataSet", [("File", archivo)])
def SFL(nombre, archivo, header="false"):
    # SUPUESTO: delimitador ';' (Kora lo indica solo para la carga final); intermedios sin encabezado (analisis_dsx GAP-021)
    return (nombre, "CCustomStage", "PxSequentialFile", [("File", archivo), ("Delimiter", ";"), ("FirstLineColumnNames", header)])
def TFM(nombre): return (nombre, "CTransformerStage", "CTransformerStage", [])
def STG(nombre, tipo, props=()): return (nombre, "CCustomStage", tipo, list(props))
def JOIN(nombre, tipo="leftouterjoin", clave="NUM_DIM_CUENTA_TC_SK"):
    return STG(nombre, "PxJoin", [("JoinType", tipo), ("KeyColumn", clave)])
def AGG(nombre, clave="NUM_DIM_CUENTA_TC_SK", tipo="Sum"):
    return STG(nombre, "PxAggregator", [("KeyColumn", clave), ("AggregationType", tipo)])

def construir(nombre, descr, etapas, enlaces, tipo):
    """etapas: [(nombre, oletype, stagetype, props)]; enlaces: [(nombre, origen, destino, cols[, cols_origen[, props_origen]])]"""
    ids = {e[0]: "V0S%d" % i for i, e in enumerate(etapas)}
    es_trf = {e[0]: e[1] == "CTransformerStage" for e in etapas}
    n = dict((i, 0) for i in ids.values()); pins = dict((i, []) for i in ids.values())
    for ln in enlaces:
        lname, so, de, cs = ln[:4]
        cso = ln[4] if len(ln) > 4 and ln[4] else cs
        pso = ln[5] if len(ln) > 5 else []
        a, b = ids[so], ids[de]
        n[a] += 1; n[b] += 1
        pa, pb = "%sP%d" % (a, n[a]), "%sP%d" % (b, n[b])
        pins[a].append(dict(id=pa, dir="out", oletype="CTrxOutput" if es_trf[so] else "CCustomOutput", name=lname,
                            partner="%s|%s" % (b, pb), cols=cso, props=pso))
        pins[b].append(dict(id=pb, dir="in", oletype="CTrxInput" if es_trf[de] else "CCustomInput", name=lname,
                            partner="%s|%s" % (a, pa), cols=cs))
    stages = [dict(id=ids[e[0]], oletype=e[1], name=e[0], stagetype=e[2], props=e[3], pins=pins[ids[e[0]]]) for e in etapas]
    # parametros: se declaran los #X# usados (PSET_X.Y -> PSET_X); defaults VACIOS
    texto = " ".join(str(v) for e in etapas for _, v in e[3]) + " " + \
            " ".join(str(v) for l in enlaces for _, v in (l[5] if len(l) > 5 else [])) + " " + \
            " ".join(c["desc"] for l in enlaces for c in (l[4] if len(l) > 4 and l[4] else l[3]))
    params = []
    for m in re.finditer(r"#([A-Z][A-Z0-9_]*)(?:\.[A-Z0-9_]+)?#", texto):
        if m.group(1) not in params: params.append(m.group(1))
    JOB_PARAMS[nombre] = params
    JOBS.append((nombre, job(nombre, descr, [(p, "") for p in params], stages), tipo))

SC = "#PSET_RUTAS.VAG_RUTA_SALIDA#"
# ---------------------------------------------------------------- columnas conocidas por Kora
C_EXT = [   # JOB_EXT_VOLUMEN_TRX_VOLM (nombres de Kora; tipos SUPUESTOS salvo los ya usados en el punto de partida)
    col("NUM_DIM_CUENTA_TC_SK", 3, 38), col("STR_TIPO_OPERACION", 12, 10), col("NUM_VALOR_TRX", 3, 18, 2),
    col("NUM_DIM_TTR_MODULO_LOGICO_NK", 3, 10), col("STR_NUM_REFERENCIA", 12, 30, 0, 1), col("STR_NUM_TARJETA", 12, 30, 0, 1),
    col("STR_CANAL_TRX", 12, 5, 0, 1), col("NUM_PLAN_TRX", 3, 10, 0, 1)]
CTA = ["NUM_DIM_CUENTA_TC_SK"]
C_PLA = cols("NUM_DIM_CUENTA_TC_SK", "STR_DIM_CUE_BIN_NK", "STR_DIM_CUE_PRODUCTO_NK", "STR_COD_BLOQUEO_1", "STR_COD_BLOQUEO_2",
             "NUM_CUPO_TOTAL", "STR_ESTADO_CTA", "DTM_FCHA_CAMBIO_ESTADO", "DTM_FCHA_COD_BLOQUEO_1", "DTM_FCHA_COD_BLOQUEO_2",
             "NUM_SALDO_TOTAL", "STR_CALIFIC_PRODUCTO", "STR_COD_BLOQUEO_TRJTA", "DTM_FCHA_ACTIVACION", "DTM_FCHA_BLOQUEO_TRJTA",
             "STR_IND_USO_TRJTA", "STR_ORIGEN_REALCE", "NUM_TECNOLOGIA_TARJETA", "STR_MOTIVO_BLOQUEO_PLASTICO", "DTM_FCHA_CORTE")
C_SLD_EXT = cols(CTA, "NUM_SALDO_ACTUAL")
C_SLD = cols(CTA, "SLD_ACTUAL", "INTERESCTE_CONTEO", "INTERESCTE_TOTAL", "INTERESMORA_CONTEO", "INTERESMORA_TOTAL",
             "CARTERATOTAL_CAPITAL_CONTEO", "CARTERATOTAL_CAPITAL_TOTAL", "INTERESCTE", "CARGOMANEJO")
C_AUT_EXT = cols(CTA, "STR_ACCION_AUTORIZADOR", "STR_TERMINAL_ADQUIRIENTE", "STR_CADENA", "NUM_COD_TIPO_TRX")
C_AUT = cols(CTA, "NUM_ATM_APROBADAS_CONTEO", "NUM_ATM_NEGADAS_CONTEO", "NUM_POS_APROBADAS_CONTEO", "NUM_POS_NEGADAS_CONTEO")
C_PLAS = cols("STR_NUM_PLASTICO", "STR_IND_NOVEDAD", "STR_DIM_CUE_PRODUCTO_NK", "NUM_DIM_CUENTA_TC_SK")   # nombre del plastico: SUPUESTO
C_MES = cols("STR_IND_MES", CTA)
C_PSUB = cols(CTA, "NUM_PLASTICO_CONTEO")
C_CAN = cols(CTA, "NUM_CONTEO_CANCELADAS")
C_EMI = cols(CTA, "NUM_CONTEO_EMITIDAS")
C_SALIDA7 = cols("STR_BIN", "STR_PASO", "STR_INDICADOR", "NUM_CONTEO", "NUM_TOTAL", "NUM_CONTEO_CHIP", "NUM_TOTAL_CHIP")  # 7 columnas de la carga (GAP-043); nombres SUPUESTOS

# ---------------------------------------------------------------- metricas de transacciones (Kora: JOB_TRF_VOLUMEN_TRX_VOLM)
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
    # SUPUESTO: nombres de las metricas de cartera reconstruidos (Kora da solo los tipos ACM/ADM/CMM/PVM/PCC/CIM)
    ("CART_AJUSTES_CR", "ACM"), ("CART_AJUSTES_DB", "ADM"), ("CART_CUOTA_MANEJO", "CMM"),
    ("CART_PAGOS", "PVM"), ("CART_PAGOS_CASTIGOS", "PCC"),
    ("INTERESCTE", "CIM_CTE"), ("INTERESMORA", "CIM_MORA"),
]
CANAL_E = "('10','11','12','13','60','61','62','63','64')"
CANAL_M = "('-','07','16','17','57','66','67','69')"
def cond(tipo):
    if tipo == "VIM_E": return "In.STR_TIPO_OPERACION = 'VIM' And In.STR_CANAL_TRX In " + CANAL_E
    if tipo == "VIM_M": return "In.STR_TIPO_OPERACION = 'VIM' And In.STR_CANAL_TRX In " + CANAL_M
    if tipo == "CIM_CTE": return "In.STR_TIPO_OPERACION = 'CIM' And In.NUM_PLAN_TRX <> 10500 And In.NUM_PLAN_TRX <> 10501"
    if tipo == "CIM_MORA": return "In.STR_TIPO_OPERACION = 'CIM' And (In.NUM_PLAN_TRX = 10500 Or In.NUM_PLAN_TRX = 10501)"
    return "In.STR_TIPO_OPERACION = '%s'" % tipo
C_METR = []; DERIV = {"NUM_DIM_CUENTA_TC_SK": "In.NUM_DIM_CUENTA_TC_SK"}
for _m, _t in METRICAS:
    C_METR += [_m + "_CONTEO", _m + "_TOTAL"]
    DERIV[_m + "_CONTEO"] = "If %s Then 1 Else 0" % cond(_t)
    # GAP-014 (solucion definida 14/12/2026): redondeo hacia arriba a peso entero. SUPUESTO: Ceil() por transaccion, antes de sumar;
    # reversos/signos sin definir (Ceil lleva -100,5 a -100, hacia +infinito); precision = peso entero.
    DERIV[_m + "_TOTAL"] = "If %s Then Ceil(In.NUM_VALOR_TRX) Else 0" % cond(_t)
C_TRX_AGG = cols(CTA, C_METR)
C_TRX_TFM = desc(C_TRX_AGG, DERIV)

# ======================================================================================
# EXTRACCION (14 jobs): Oracle Connector -> DataSet
# ======================================================================================
def ext(nombre, descr, sql, archivo, cs, etapa=None):
    s = etapa or "ORA_" + nombre[len("JOB_EXT_"):]
    construir(nombre, descr, [ORA(s, sql), DS("DS_" + nombre[len("JOB_EXT_"):], archivo)],
              [("LNK_ORA_TO_DS", s, "DS_" + nombre[len("JOB_EXT_"):], cs)], "EXT")

CORTE = "TO_DATE('#VAP_ETL_FECHA_ULT_CORTE#','yyyymmdd')"
SUP_VIG = ("/* SUPUESTO: las reglas de cuenta vigente (estado, calificacion, bloqueos, uso de tarjeta) y el codigo de cuenta que inicia en 4 "
           "no constan en Kora; completar desde el export original */")

ext("JOB_EXT_CUENTA_PLASTICO_VOLM", "Foto de cuentas VISA del ultimo corte (SQL de Kora).",
    "select NUM_DIM_CUENTA_TC_SK, STR_DIM_CUE_BIN_NK, STR_DIM_CUE_PRODUCTO_NK, STR_COD_BLOQUEO_1, STR_COD_BLOQUEO_2, NUM_CUPO_TOTAL, "
    "STR_ESTADO_CTA, DTM_FCHA_CAMBIO_ESTADO, DTM_FCHA_COD_BLOQUEO_1, DTM_FCHA_COD_BLOQUEO_2, NUM_SALDO_TOTAL, STR_CALIFIC_PRODUCTO, "
    "STR_COD_BLOQUEO_TRJTA, DTM_FCHA_ACTIVACION, DTM_FCHA_BLOQUEO_TRJTA, STR_IND_USO_TRJTA, STR_ORIGEN_REALCE, NUM_TECNOLOGIA_TARJETA, "
    "STR_MOTIVO_BLOQUEO_PLASTICO, DTM_FCHA_CORTE from FCT_CUENTA_PLASTICO where DTM_FCHA_CORTE = " + CORTE + " and STR_DIM_CUE_BIN_NK LIKE '4%'",
    "DS_EXT_CUENTA_PLASTICO_#VAP_EJECUCION#_VOLM.ds", C_PLA)
ext("JOB_EXT_FECHA_ULT_CORTE_ANT", "Fecha del corte anterior (SQL de Kora).",
    "SELECT TO_CHAR(MAX(A.DTM_FCHA_CORTE),'yyyymmdd') FECHA_CORTE_ANT FROM FCT_CUENTA_PLASTICO A "
    "WHERE A.DTM_FCHA_CORTE < TRUNC(TO_DATE(#VAP_ETL_FECHA_ULT_CORTE#,'yyyymmdd'),'MM')",
    "DS_EXT_FECHA_ULT_CORTE_ANT_VOLM.ds", cols("FECHA_CORTE_ANT"))
ext("JOB_EXT_FECHA_ULT_CORTE_VOLM", "Fecha del ultimo corte, excluye el dia 15 (SQL de Kora).",
    "SELECT TO_CHAR(MAX(DTM_FCHA_CORTE),'yyyymmdd') FECHA FROM FCT_CUENTA_PLASTICO WHERE EXTRACT(DAY FROM DTM_FCHA_CORTE) <> 15",
    "DS_EXT_FECHA_ULT_CORTE_VOLM.ds", cols("FECHA"))
ext("JOB_EXT_VOLUMEN_AUT_VOLM", "Autorizaciones del mes (SQL de Kora, tal cual; no filtra BIN VISA).",
    "select FCT_AUTORIZACION.NUM_DIM_CUENTA_TC_SK, FCT_AUTORIZACION.STR_ACCION_AUTORIZADOR, STR_TERMINAL_ADQUIRIENTE, VW_NULIDAD.STR_CADENA, NUM_COD_TIPO_TRX "
    "from FCT_AUTORIZACION, VW_NULIDAD, DIM_RTA_AUTORIZACION, DIM_TIEMPO where DIM_TIEMPO.NUM_DIM_TIE_MES_NK = TO_NUMBER(SUBSTR('#VAP_ETL_FECHA_ULT_CORTE#',1,6)) "
    "and FCT_AUTORIZACION.NUM_DIM_RTA_AUTORIZACION_SK = DIM_RTA_AUTORIZACION.NUM_DIM_RTA_AUTORIZACION_SK "
    "and FCT_AUTORIZACION.NUM_DIM_TIEMPO_ATRZCN_SK = DIM_TIEMPO.NUM_DIM_TIEMPO_SK",
    "DS_EXT_VOLUMEN_AUT_VOLM.ds", C_AUT_EXT)

def sql_plas(ind, corte, dim=False):
    cuerpo = "from FCT_CUENTA_PLASTICO" + (", ADMODS.DIM_PLASTICO_TC" if dim and ind == "C" else (", DIM_PLASTICO_TC" if dim else ""))
    return ("select STR_NUM_PLASTICO, '%s' AS STR_IND_NOVEDAD, STR_DIM_CUE_PRODUCTO_NK, NUM_DIM_CUENTA_TC_SK %s "
            "where DTM_FCHA_CORTE = TO_DATE('#%s#','yyyymmdd') %s" % (ind, cuerpo, corte, SUP_VIG))
ext("JOB_EXT_VOLUMEN_CNTPLA_CAN1_VOLM", "SUPUESTO (esqueleto): plasticos para cancelacion, ultimo corte; Kora no da el SQL completo.",
    sql_plas("C", "VAP_ETL_FECHA_ULT_CORTE"), "DS_EXT_VOLUMEN_CNTPLA_CAN1_VOLM.ds", C_PLAS)
ext("JOB_EXT_VOLUMEN_CNTPLA_CAN2_VOLM", "SUPUESTO (esqueleto): plasticos para cancelacion, corte original, con DIM_PLASTICO_TC (esquema fijo ADMODS como en el original; GAP-011 queda con funcional).",
    sql_plas("C", "VAP_ETL_FECHA_ULT_CORTE_ORG", True), "DS_EXT_VOLUMEN_CNTPLA_CAN2_VOLM.ds", C_PLAS)
ext("JOB_EXT_VOLUMEN_CNTPLA_EMI1_VOLM", "SUPUESTO (esqueleto): plasticos para emision, corte original, con DIM_PLASTICO_TC.",
    sql_plas("E", "VAP_ETL_FECHA_ULT_CORTE_ORG", True), "DS_EXT_VOL_CNTPLA_EMI1_VOLM.ds", C_PLAS)
ext("JOB_EXT_VOLUMEN_CNTPLA_EMI2_VOLM", "SUPUESTO (esqueleto): plasticos para emision, corte anterior.",
    sql_plas("E", "VAP_ETL_FECHA_ULT_CORTE_ANT"), "DS_EXT_VOL_CNTPLA_EMI2_VOLM.ds", C_PLAS)
ext("JOB_EXT_VOLUMEN_CNTPLA1_VOLM", "SUPUESTO (esqueleto): cuentas vigentes del mes, indicador M, con DIM_PLASTICO_TC (STR_DIM_CUE_COD_CUENTA_NK = STR_COD_CUENTA_POSTEO).",
    "select 'M' AS STR_IND_MES, FCT_CUENTA_PLASTICO.NUM_DIM_CUENTA_TC_SK from FCT_CUENTA_PLASTICO, DIM_PLASTICO_TC "
    "where FCT_CUENTA_PLASTICO.STR_DIM_CUE_COD_CUENTA_NK = DIM_PLASTICO_TC.STR_COD_CUENTA_POSTEO "
    "and FCT_CUENTA_PLASTICO.DTM_FCHA_CORTE = TO_DATE('#VAP_ETL_FECHA_ULT_CORTE_ORG#','yyyymmdd') " + SUP_VIG,
    "DS_EXT_VOLUMEN_CNTPLA1_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds", C_MES)
ext("JOB_EXT_VOLUMEN_CNTPLA2_SUB_VOLM", "SUPUESTO (esqueleto): cuentas vigentes del corte anterior, indicador A, sin DIM_PLASTICO_TC.",
    "select 'A' AS STR_IND_MES, NUM_DIM_CUENTA_TC_SK from FCT_CUENTA_PLASTICO "
    "where DTM_FCHA_CORTE = TO_DATE('#VAP_ETL_FECHA_ULT_CORTE_ANT#','yyyymmdd') " + SUP_VIG,
    "DS_EXT_VOLUMEN_CNTPLA2_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds", C_MES)
ext("JOB_EXT_VOLUMEN_SALDO_VOLM", "SUPUESTO (esqueleto): suma NUM_SALDO_ACTUAL por cuenta al ultimo corte, sin plan 12595 y sin saldos negativos.",
    "select NUM_DIM_CUENTA_TC_SK, SUM(NUM_SALDO_ACTUAL) NUM_SALDO_ACTUAL from FCT_COMPONENTE_SALDO "
    "where DTM_FCHA_CORTE = " + CORTE + " and NUM_PLAN <> 12595 and NUM_SALDO_ACTUAL >= 0 group by NUM_DIM_CUENTA_TC_SK "
    "/* SUPUESTO: nombres de columnas de FCT_COMPONENTE_SALDO (DTM_FCHA_CORTE, NUM_PLAN) no constan en Kora */",
    "DS_EXT_VOLUMEN_SALDO_#VAP_EJECUCION#_VOLM.ds", C_SLD_EXT)
# GAP-047: DISTINCT en el cruce con TBL_PARAMETROS_CODTRX_TASA
ext("JOB_EXT_VOLUMEN_TRX_VOLM",
    "SF-043 GAP-047: extrae transacciones monetarias del mes; el cruce con TBL_PARAMETROS_CODTRX_TASA usa DISTINCT para evitar duplicar transacciones.",
    "select FCT_TRX_MONETARIA.NUM_DIM_CUENTA_TC_SK, CODTRX_TASA.STR_TIPO_OPERACION, FCT_TRX_MONETARIA.NUM_VALOR_TRX, "
    "DIM_TIPO_TRANSACCION.NUM_DIM_TTR_MODULO_LOGICO_NK, FCT_TRX_MONETARIA.STR_NUM_REFERENCIA, FCT_TRX_MONETARIA.STR_NUM_TARJETA, "
    "FCT_TRX_MONETARIA.STR_CANAL_TRX, FCT_TRX_MONETARIA.NUM_PLAN_TRX "
    "from FCT_TRX_MONETARIA, DIM_TIPO_TRANSACCION, "
    "(select distinct STR_CODIGO_TRANSACCION, STR_TIPO_OPERACION from TBL_PARAMETROS_CODTRX_TASA "
    "where STR_ESTADO = 'A' and STR_RANGO_VALOR IN ('VMV')) CODTRX_TASA, DIM_TIEMPO "
    "where DIM_TIEMPO.NUM_DIM_TIE_MES_NK = TO_NUMBER(SUBSTR('#VAP_ETL_FECHA_ULT_CORTE#',1,6)) "
    "and FCT_TRX_MONETARIA.NUM_DIM_TIPO_TRANSACCION_SK = DIM_TIPO_TRANSACCION.NUM_DIM_TIPO_TRANSACCION_SK "
    "and DIM_TIPO_TRANSACCION.NUM_DIM_TTR_TIPO_TRANSACCIO_NK = TO_NUMBER(CODTRX_TASA.STR_CODIGO_TRANSACCION) "
    "and FCT_TRX_MONETARIA.NUM_DIM_TIEMPO_APLCCNTRX_SK = DIM_TIEMPO.NUM_DIM_TIEMPO_SK",
    "DS_EXT_VOLUMEN_TRX_VOLM.ds", C_EXT, "ORA_EXT_VOLUMEN_TRX")
ext("JOB_EXT_VOLUMEN_VISA_CIUDAD_VOLM", "Ciudad por cuenta (SQL de Kora); la ciudad sale en la columna BIN (PASO 06).",
    "select DIM_CUENTA_TC.STR_CIUDAD BIN, FCT_CUENTA_PLASTICO.NUM_DIM_CUENTA_TC_SK from FCT_CUENTA_PLASTICO, DIM_CUENTA_TC "
    "where FCT_CUENTA_PLASTICO.DTM_FCHA_CORTE = " + CORTE + " and FCT_CUENTA_PLASTICO.STR_DIM_CUE_BIN_NK LIKE '4%' "
    "and FCT_CUENTA_PLASTICO.NUM_DIM_CUENTA_TC_SK = DIM_CUENTA_TC.NUM_DIM_CUENTA_TC_SK (+)",
    "DS_EXT_VOLUMEN_CIUDAD_VOLM.ds", cols("BIN", CTA))
ext("JOB_EXT_VOLUMEN_VISA_GENERO_VOLM", "Genero por cuenta (SQL de Kora).",
    "select FCT_CUENTA_PLASTICO.NUM_DIM_CUENTA_TC_SK, DECODE(DIM_CUENTA_TC.NUM_GENERO,1,'MASCULINO',2,'FEMENINO','NO ESPECIFICADO') C1_BIN "
    "from FCT_CUENTA_PLASTICO, DIM_CUENTA_TC where FCT_CUENTA_PLASTICO.DTM_FCHA_CORTE = " + CORTE + " "
    "and FCT_CUENTA_PLASTICO.STR_DIM_CUE_BIN_NK LIKE '4%' and FCT_CUENTA_PLASTICO.NUM_DIM_CUENTA_TC_SK = DIM_CUENTA_TC.NUM_DIM_CUENTA_TC_SK (+)",
    "DS_EXT_VOLUMEN_GENERO_VOLM.ds", cols(CTA, "C1_BIN"))

# ======================================================================================
# TRANSFORMACION (15 jobs)
# ======================================================================================
# --- TRX (GAP-014)
construir("JOB_TRF_VOLUMEN_TRX_VOLM",
    "SF-043 GAP-014: clasifica transacciones en metricas CONTEO/TOTAL por cuenta; los TOTAL se redondean hacia arriba (Ceil) a peso entero (SUPUESTO: precision y reversos sin definir).",
    [DS("DS_EXT_VOLUMEN_TRX_VOLM", "DS_EXT_VOLUMEN_TRX_VOLM.ds"), TFM("TFM_CLASIFICA_TRX"),
     AGG("AGG_POR_CUENTA"), DS("DS_TRF_VOLUMEN_TRX_VOLM", "DS_TRF_VOLUMEN_TRX_VOLM.ds")],
    [("LNK_IN", "DS_EXT_VOLUMEN_TRX_VOLM", "TFM_CLASIFICA_TRX", C_EXT),
     ("LNK_TFM_TO_AGG", "TFM_CLASIFICA_TRX", "AGG_POR_CUENTA", C_TRX_AGG, C_TRX_TFM),
     ("LNK_AGG_TO_DS", "AGG_POR_CUENTA", "DS_TRF_VOLUMEN_TRX_VOLM", C_TRX_AGG)], "TRF")
construir("JOB_TRF_VOLUMEN_AUT_VOLM", "Autorizaciones por cuenta: reglas de Kora (accion A/D, terminal, tipo de transaccion 0).",
    [DS("DS_EXT_VOLUMEN_AUT_VOLM", "DS_EXT_VOLUMEN_AUT_VOLM.ds"), TFM("TFM_AUT"), AGG("AGG_AUT_POR_CUENTA", tipo="Count"),
     DS("DS_TRF_VOLUMEN_AUT_VOLM", "DS_TRF_VOLUMEN_AUT_VOLM.ds")],
    [("LNK_IN", "DS_EXT_VOLUMEN_AUT_VOLM", "TFM_AUT", C_AUT_EXT),
     ("LNK_TFM_TO_AGG", "TFM_AUT", "AGG_AUT_POR_CUENTA", C_AUT, desc(C_AUT, {
        "NUM_ATM_APROBADAS_CONTEO": "If In.STR_ACCION_AUTORIZADOR = 'A' And In.STR_TERMINAL_ADQUIRIENTE = '1' Then 1 Else 0",
        "NUM_ATM_NEGADAS_CONTEO": "If In.STR_ACCION_AUTORIZADOR = 'D' And In.STR_TERMINAL_ADQUIRIENTE = '1' Then 1 Else 0",
        "NUM_POS_APROBADAS_CONTEO": "If In.STR_ACCION_AUTORIZADOR = 'A' And In.STR_TERMINAL_ADQUIRIENTE = In.STR_CADENA And In.NUM_COD_TIPO_TRX = 0 Then 1 Else 0",
        "NUM_POS_NEGADAS_CONTEO": "If In.STR_ACCION_AUTORIZADOR = 'D' And In.STR_TERMINAL_ADQUIRIENTE = In.STR_CADENA And In.NUM_COD_TIPO_TRX = 0 Then 1 Else 0"})),
     ("LNK_AGG_TO_DS", "AGG_AUT_POR_CUENTA", "DS_TRF_VOLUMEN_AUT_VOLM", C_AUT)], "TRF")
construir("JOB_TRF_VOLUMEN_SALDO_VOLM", "Saldo por cuenta: conserva SLD_ACTUAL e inicializa en 0 las columnas que se completan despues (Kora).",
    [DS("DS_EXT_VOLUMEN_SALDO", "DS_EXT_VOLUMEN_SALDO_#VAP_EJECUCION#_VOLM.ds"), TFM("TFM_SALDO"),
     DS("DS_TRF_VOLUMEN_SALDO", "DS_TRF_VOLUMEN_SALDO_#VAP_EJECUCION#_VOLM.ds")],
    [("LNK_IN", "DS_EXT_VOLUMEN_SALDO", "TFM_SALDO", C_SLD_EXT),
     ("LNK_TFM_TO_DS", "TFM_SALDO", "DS_TRF_VOLUMEN_SALDO", C_SLD, desc(C_SLD, dict(
        [("SLD_ACTUAL", "In.NUM_SALDO_ACTUAL")] + [(c["name"], "0") for c in C_SLD[2:]])))], "TRF")
# --- plasticos
construir("JOB_TRF_VOLUMEN_CNTPLA_SUB_VOLM", "Plasticos vigentes por cuenta: Funnel de mes actual (M) y corte anterior (A), Filter por STR_IND_MES, Aggregator RecCount.",
    [DS("DS_EXT_VOLUMEN_CNTPLA1", "DS_EXT_VOLUMEN_CNTPLA1_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds"),
     DS("DS_EXT_VOLUMEN_CNTPLA2", "DS_EXT_VOLUMEN_CNTPLA2_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds"),
     STG("FUN_CNTPLA", "PxFunnel"), STG("FLT_IND_MES", "PxFilter"), AGG("AGG_PLASTICOS", tipo="Count"),
     DS("DS_TRF_VOLUMEN_CNTPLA_SUB", "DS_TRF_VOLUMEN_CNTPLA_SUB_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds")],
    [("LNK_CNTPLA1", "DS_EXT_VOLUMEN_CNTPLA1", "FUN_CNTPLA", C_MES), ("LNK_CNTPLA2", "DS_EXT_VOLUMEN_CNTPLA2", "FUN_CNTPLA", C_MES),
     ("LNK_FUN_TO_FLT", "FUN_CNTPLA", "FLT_IND_MES", C_MES),
     ("LNK_FLT_TO_AGG", "FLT_IND_MES", "AGG_PLASTICOS", C_MES, None, [("Where", "STR_IND_MES In ('M','A') /* SUPUESTO: condicion exacta del Filter no consta en Kora */")]),
     ("LNK_AGG_TO_DS", "AGG_PLASTICOS", "DS_TRF_VOLUMEN_CNTPLA_SUB", C_PSUB)], "TRF")
def plas_lkp(nombre, descr, a, b, intermedio, salida, cuenta_cols, cnt, extra_sort=False):
    et = [DS("DS_" + a[0], a[1]), DS("DS_" + b[0], b[1])]
    en = []
    if extra_sort: et.append(STG("SRT_CAN1", "PxSort", [("KeyColumn", "NUM_DIM_CUENTA_TC_SK")]))
    et += [STG("LKP_ENTRE_CORTES", "PxLookup"), AGG("AGG_RECCOUNT", tipo="Count"), DS("DS_" + salida[0], salida[1]), DS("DS_" + intermedio[0], intermedio[1])]
    if extra_sort:
        en += [("LNK_A", "DS_" + a[0], "SRT_CAN1", C_PLAS), ("LNK_A_ORD", "SRT_CAN1", "LKP_ENTRE_CORTES", C_PLAS)]
    else:
        en += [("LNK_A", "DS_" + a[0], "LKP_ENTRE_CORTES", C_PLAS)]
    en += [("LNK_REF", "DS_" + b[0], "LKP_ENTRE_CORTES", C_PLAS),
           ("LNK_LKP_TO_AGG", "LKP_ENTRE_CORTES", "AGG_RECCOUNT", C_PLAS),
           ("LNK_LKP_TO_INT", "LKP_ENTRE_CORTES", "DS_" + intermedio[0], C_PLAS),
           ("LNK_AGG_TO_DS", "AGG_RECCOUNT", "DS_" + salida[0], cuenta_cols)]
    construir(nombre, descr, et, en, "TRF")
plas_lkp("JOB_TRF_VOLUMEN_CNTPLA_CAN_VOLM", "Plasticos cancelados por cuenta: Sort, Lookup entre cortes, Aggregator RecCount (Kora). SUPUESTO: salida intermedia como segundo enlace del Lookup.",
         ("EXT_VOLUMEN_CNTPLA_CAN1_VOLM", "DS_EXT_VOLUMEN_CNTPLA_CAN1_VOLM.ds"), ("EXT_VOLUMEN_CNTPLA_CAN2_VOLM", "DS_EXT_VOLUMEN_CNTPLA_CAN2_VOLM.ds"),
         ("VOL_CNTPLA_CAN", "DS_VOL_CNTPLA_CAN.ds"), ("TRF_VOL_CNTPLA_CAN_VOLM", "DS_TRF_VOL_CNTPLA_CAN_VOLM.ds"), C_CAN, "NUM_CONTEO_CANCELADAS", True)
plas_lkp("JOB_TRF_VOLUMEN_CNTPLA_EMI_VOLM", "Plasticos emitidos por cuenta: Lookup entre cortes y Aggregator RecCount (Kora). SUPUESTO: salida intermedia como segundo enlace del Lookup.",
         ("EXT_VOL_CNTPLA_EMI1_VOLM", "DS_EXT_VOL_CNTPLA_EMI1_VOLM.ds"), ("EXT_VOL_CNTPLA_EMI2_VOLM", "DS_EXT_VOL_CNTPLA_EMI2_VOLM.ds"),
         ("VOL_CNTPLA_EMI_VOLM", "DS_VOL_CNTPLA_EMI_VOLM.ds"), ("TRF_VOL_CNTPLA_EMI_VOLM", "DS_TRF_VOL_CNTPLA_EMI_VOLM.ds"), C_EMI, "NUM_CONTEO_EMITIDAS")
# --- cruces por cuenta
J = {}
J[1] = cols(C_PLA, C_SLD); J[2] = cols(J[1], C_TRX_AGG); J[3] = cols(J[2], C_AUT); J[4] = cols(J[3], C_PSUB); J[5] = cols(J[4], C_EMI)
# GAP-017: filtro de fecha sobre la foto de cuentas (base izquierda de los cruces)
construir("JOB_TRF_VOLUMEN_VISA_VOLM_01",
    "SF-043 GAP-017: cinco left outer join por cuenta; la foto de cuentas pasa por un filtro de fecha de corte (FLT_FECHA_CORTE). Predicado exacto = SUPUESTO.",
    [DS("DS_EXT_CUENTA_PLASTICO", "DS_EXT_CUENTA_PLASTICO_#VAP_EJECUCION#_VOLM.ds"),
     STG("FLT_FECHA_CORTE", "PxFilter"),
     DS("DS_TRF_VOLUMEN_SALDO", "DS_TRF_VOLUMEN_SALDO_#VAP_EJECUCION#_VOLM.ds"), DS("DS_TRF_VOLUMEN_TRX_VOLM", "DS_TRF_VOLUMEN_TRX_VOLM.ds"),
     DS("DS_TRF_VOLUMEN_AUT_VOLM", "DS_TRF_VOLUMEN_AUT_VOLM.ds"),
     DS("DS_TRF_VOLUMEN_CNTPLA_SUB", "DS_TRF_VOLUMEN_CNTPLA_SUB_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds"),
     DS("DS_TRF_VOL_CNTPLA_EMI_VOLM", "DS_TRF_VOL_CNTPLA_EMI_VOLM.ds"),
     JOIN("JN_CPLA_VOLSALD"), JOIN("JN_VOLTRX_VOLSALD"), JOIN("JN_VOLAUT_VOLTRX"), JOIN("JN_VOLCNT_VOLAUT"), JOIN("JN_CNTPLA_PLAEMI"),
     DS("DS_TRF_VOLUMEN_VISA_01_VOLM", "DS_TRF_VOLUMEN_VISA_01_VOLM.ds")],
    [("LNK_CPLA_IN", "DS_EXT_CUENTA_PLASTICO", "FLT_FECHA_CORTE", C_PLA),
     ("LNK_CPLA_FLT", "FLT_FECHA_CORTE", "JN_CPLA_VOLSALD", C_PLA, None,
      [("Where", "DTM_FCHA_CORTE = StringToDate('#VAP_ETL_FECHA_ULT_CORTE#','%yyyy%mm%dd')")]),
     ("LNK_SALDO", "DS_TRF_VOLUMEN_SALDO", "JN_CPLA_VOLSALD", C_SLD), ("LNK_J1", "JN_CPLA_VOLSALD", "JN_VOLTRX_VOLSALD", J[1]),
     ("LNK_TRX", "DS_TRF_VOLUMEN_TRX_VOLM", "JN_VOLTRX_VOLSALD", C_TRX_AGG), ("LNK_J2", "JN_VOLTRX_VOLSALD", "JN_VOLAUT_VOLTRX", J[2]),
     ("LNK_AUT", "DS_TRF_VOLUMEN_AUT_VOLM", "JN_VOLAUT_VOLTRX", C_AUT), ("LNK_J3", "JN_VOLAUT_VOLTRX", "JN_VOLCNT_VOLAUT", J[3]),
     ("LNK_CNT", "DS_TRF_VOLUMEN_CNTPLA_SUB", "JN_VOLCNT_VOLAUT", C_PSUB), ("LNK_J4", "JN_VOLCNT_VOLAUT", "JN_CNTPLA_PLAEMI", J[4]),
     ("LNK_EMI", "DS_TRF_VOL_CNTPLA_EMI_VOLM", "JN_CNTPLA_PLAEMI", C_EMI), ("LNK_J5", "JN_CNTPLA_PLAEMI", "DS_TRF_VOLUMEN_VISA_01_VOLM", J[5])], "TRF")
# VISA_02: indicadores por BIN (SUBCONJUNTO de columnas: las que Kora nombra)
C_BIN = cols("STR_DIM_CUE_BIN_NK")
C_V2 = cols(C_BIN, C_METR, "SLD_ACTUAL", "NUM_PLASTICO_CONTEO", "NUM_CONTEO_EMITIDAS")
C_V2_TFM = desc(C_V2, dict([("STR_DIM_CUE_BIN_NK", "If #VAP_CONTADOR# = 1 Then BIN Else BIN : ' - ' : PRODUCTO")]))
construir("JOB_TRF_VOLUMEN_VISA_VOLM_02",
    "Indicadores y agregacion por BIN (Transformer, Aggregator por BIN, Transformer a texto). SUBCONJUNTO de columnas (las que Kora nombra); cartera solo con ECTASALDACT = 1.",
    [DS("DS_TRF_VOLUMEN_VISA_01_VOLM", "DS_TRF_VOLUMEN_VISA_01_VOLM.ds"), TFM("TFM_INDICADORES"), AGG("AGG_POR_BIN", "STR_DIM_CUE_BIN_NK"),
     TFM("TFM_FORMATO_TEXTO"), DS("DS_TRF_VOLUMEN_VISA_02_VOLM", "DS_TRF_VOLUMEN_VISA_02_VOLM.ds")],
    [("LNK_IN", "DS_TRF_VOLUMEN_VISA_01_VOLM", "TFM_INDICADORES", J[5]),
     ("LNK_TFM_TO_AGG", "TFM_INDICADORES", "AGG_POR_BIN", C_V2, C_V2_TFM),
     ("LNK_AGG_TO_TFM", "AGG_POR_BIN", "TFM_FORMATO_TEXTO", C_V2), ("LNK_TFM_TO_DS", "TFM_FORMATO_TEXTO", "DS_TRF_VOLUMEN_VISA_02_VOLM", C_V2)], "TRF")
construir("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01", "Cruce de plasticos y saldo por cuenta: 3 left outer join (Kora).",
    [DS("DS_EXT_CUENTA_PLASTICO", "DS_EXT_CUENTA_PLASTICO_#VAP_EJECUCION#_VOLM.ds"), DS("DS_TRF_VOLUMEN_SALDO", "DS_TRF_VOLUMEN_SALDO_#VAP_EJECUCION#_VOLM.ds"),
     DS("DS_TRF_VOL_CNTPLA_CAN_VOLM", "DS_TRF_VOL_CNTPLA_CAN_VOLM.ds"),
     DS("DS_TRF_VOLUMEN_CNTPLA_SUB", "DS_TRF_VOLUMEN_CNTPLA_SUB_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds"),
     JOIN("JN_CPLA_VOLSALD"), JOIN("JN_CNTPLA"), JOIN("JN_CNTPLA_CAN"), DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01.ds")],
    [("LNK_CPLA", "DS_EXT_CUENTA_PLASTICO", "JN_CPLA_VOLSALD", C_PLA), ("LNK_SALDO", "DS_TRF_VOLUMEN_SALDO", "JN_CPLA_VOLSALD", C_SLD),
     ("LNK_J1", "JN_CPLA_VOLSALD", "JN_CNTPLA", cols(C_PLA, C_SLD)), ("LNK_CNT", "DS_TRF_VOLUMEN_CNTPLA_SUB", "JN_CNTPLA", C_PSUB),
     ("LNK_J2", "JN_CNTPLA", "JN_CNTPLA_CAN", cols(C_PLA, C_SLD, C_PSUB)), ("LNK_CAN", "DS_TRF_VOL_CNTPLA_CAN_VOLM", "JN_CNTPLA_CAN", C_CAN),
     ("LNK_J3", "JN_CNTPLA_CAN", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01", cols(C_PLA, C_SLD, C_PSUB, C_CAN))], "TRF")
C_ANT2 = cols(C_BIN, "CARTERATOTAL_CAPITAL_TOTAL_ANT", "QRY_EMITIDAS_CONTEO_ANT", "QRY_CANCELADAS_CONTEO", col("IND_UPDATE", 12, 1, 0, 1))
construir("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02", "Indicadores del periodo anterior por BIN: saldo de cuentas no Z con saldo positivo, plasticos vigentes y cancelados, IND_UPDATE = 'I' (Kora).",
    [DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01.ds"), TFM("TFM_ANT"), AGG("AGG_ANT_POR_BIN", "STR_DIM_CUE_BIN_NK"),
     TFM("TFM_ANT_FINAL"), DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02.ds")],
    [("LNK_IN", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_01", "TFM_ANT", cols(C_PLA, C_SLD, C_PSUB, C_CAN)),
     ("LNK_TFM_TO_AGG", "TFM_ANT", "AGG_ANT_POR_BIN", C_ANT2), ("LNK_AGG_TO_TFM", "AGG_ANT_POR_BIN", "TFM_ANT_FINAL", C_ANT2),
     ("LNK_TFM_TO_DS", "TFM_ANT_FINAL", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02", C_ANT2, desc(C_ANT2, {"IND_UPDATE": "'I'"}))], "TRF")
# GAP-018: LEFT JOIN por BIN + salida de excepciones
C_A3 = cols(C_V2, C_ANT2)
construir("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03",
    "SF-043 GAP-018: LEFT OUTER JOIN por STR_DIM_CUE_BIN_NK (antes inner); los BIN sin cruce se conservan y se envian a la salida de excepciones EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt.",
    [DS("DS_TRF_VOLUMEN_VISA_02_VOLM", "DS_TRF_VOLUMEN_VISA_02_VOLM.ds"), DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02.ds"),
     JOIN("JN_BIN", "leftouterjoin", "STR_DIM_CUE_BIN_NK"), TFM("TFM_FORMATO_TEXTO"),
     DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03.ds"),
     SFL("SF_EXC_VOLUMEN_VISA_ANT4_VOLM_03", SC + "EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt", "true")],
    [("LNK_VISA_02", "DS_TRF_VOLUMEN_VISA_02_VOLM", "JN_BIN", C_V2), ("LNK_ANT4_02", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_02", "JN_BIN", C_ANT2),
     ("LNK_JN_TO_TFM", "JN_BIN", "TFM_FORMATO_TEXTO", C_A3),
     ("LNK_TFM_TO_DS", "TFM_FORMATO_TEXTO", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03", C_A3, None, [("Constraint", "(sin restriccion: todo BIN continua)")]),
     ("LNK_EXC_BIN_SIN_CRUCE", "TFM_FORMATO_TEXTO", "SF_EXC_VOLUMEN_VISA_ANT4_VOLM_03", C_A3, None,
      [("Constraint", "IsNull(In.IND_UPDATE) /* SUPUESTO: IND_UPDATE (rama ANT4_02) nulo = BIN sin cruce */")])], "TRF")
# --- pivote y archivos de salida
C_PIV = cols(C_BIN, "GRUPO", "NUM_CONTEO", "NUM_TOTAL", "NUM_CONTEO_CHIP", "NUM_TOTAL_CHIP")
construir("JOB_TRF_VOLUMEN_MENSUAL_VOLM_01", "Pivote de grupos de columnas a filas por BIN; PASO = GRUPO[1,2], INDICADOR = GRUPO[4,LONGITUD] (Kora).",
    [DS("DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03.ds"), STG("PVT_GRUPOS_VOLM", "PxPivot"), TFM("TRF_NOM_VOLM"),
     SFL("SF_TRF_VOLUMEN_VISA_VISTA_VOLM", SC + "SF_TRF_VOLUMEN_VISA_VISTA_VOLM.txt")],
    [("LNK_IN", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03", "PVT_GRUPOS_VOLM", C_A3), ("LNK_PVT_TO_TFM", "PVT_GRUPOS_VOLM", "TRF_NOM_VOLM", C_PIV),
     ("LNK_TFM_TO_SF", "TRF_NOM_VOLM", "SF_TRF_VOLUMEN_VISA_VISTA_VOLM", C_SALIDA7, desc(C_SALIDA7, {"STR_BIN": "In.STR_DIM_CUE_BIN_NK",
        "STR_PASO": "In.GRUPO[1,2]", "STR_INDICADOR": "In.GRUPO[4,Len(In.GRUPO)]"}))], "TRF")
def paso06(nombre, descr, ext_ds, salida, indicador):
    construir(nombre, descr,
        [DS("DS_" + ext_ds[0], ext_ds[1]), DS("DS_TRF_VOLUMEN_CNTPLA_SUB", "DS_TRF_VOLUMEN_CNTPLA_SUB_#VAP_ETL_VISA_MES##VAP_EJECUCION#_VOLM.ds"),
         JOIN("JN_CUENTA"), TFM("TFM_PREP"), AGG("AGG_POR_GRUPO", "BIN"), TFM("TFM_FINAL"), SFL("SF_" + salida, SC + salida + ".txt")],
        [("LNK_EXT", "DS_" + ext_ds[0], "JN_CUENTA", cols("BIN", CTA)), ("LNK_CNT", "DS_TRF_VOLUMEN_CNTPLA_SUB", "JN_CUENTA", C_PSUB),
         ("LNK_J", "JN_CUENTA", "TFM_PREP", cols("BIN", CTA, "NUM_PLASTICO_CONTEO")),
         ("LNK_TFM_TO_AGG", "TFM_PREP", "AGG_POR_GRUPO", cols("BIN", "NUM_PLASTICO_CONTEO")),
         ("LNK_AGG_TO_TFM", "AGG_POR_GRUPO", "TFM_FINAL", cols("BIN", "NUM_PLASTICO_CONTEO")),
         ("LNK_TFM_TO_SF", "TFM_FINAL", "SF_" + salida, C_SALIDA7, desc(C_SALIDA7, {"NUM_CONTEO": "Sum(In.NUM_PLASTICO_CONTEO)",
            "STR_PASO": "'06'", "STR_INDICADOR": "'%s'" % indicador}))], "TRF")
paso06("JOB_TRF_VOLUMEN_CIUDAD_VOLM", "Tarjetahabientes por ciudad (PASO 06). Fuera del alcance de HU-01. Genero/ciudad: SUPUESTO de columnas.",
       ("EXT_VOLUMEN_CIUDAD_VOLM", "DS_EXT_VOLUMEN_CIUDAD_VOLM.ds"), "SF_TRF_VOLUMEN_CIUDAD_VOLM", "TARJETAHABIENTES POR CIUDAD")
paso06("JOB_TRF_VOLUMEN_GENERO_VOLM", "Tarjetahabientes por sexo (PASO 06). Fuera del alcance de HU-01.",
       ("EXT_VOLUMEN_GENERO_VOLM", "DS_EXT_VOLUMEN_GENERO_VOLM.ds"), "SF_TRF_VOLUMEN_GENERO_VOLM", "TARJETAHABIENTES POR SEXO")
construir("JOB_TRF_NIVEL_ACTIVIDAD_VOLM", "Nivel de actividad POS/ATM por BIN (PASO 01). Derivaciones: texto de Kora, no se inventan condiciones adicionales.",
    [DS("DS_TRF_VOLUMEN_TRX_VOLM", "DS_TRF_VOLUMEN_TRX_VOLM.ds"), DS("DS_EXT_CUENTA_PLASTICO", "DS_EXT_CUENTA_PLASTICO_#VAP_EJECUCION#_VOLM.ds"),
     JOIN("JN_CUENTA"), TFM("TFM_ACTIVIDAD"), AGG("AGG_POR_BIN", "STR_DIM_CUE_BIN_NK"), TFM("TFM_FINAL"),
     SFL("SF_TRF_NIVEL_ACTIVIDAD_VOLM", SC + "SF_TRF_NIVEL_ACTIVIDAD_VOLM.txt")],
    [("LNK_TRX", "DS_TRF_VOLUMEN_TRX_VOLM", "JN_CUENTA", C_TRX_AGG), ("LNK_CPLA", "DS_EXT_CUENTA_PLASTICO", "JN_CUENTA", C_PLA),
     ("LNK_J", "JN_CUENTA", "TFM_ACTIVIDAD", cols(C_PLA, C_TRX_AGG)),
     ("LNK_TFM_TO_AGG", "TFM_ACTIVIDAD", "AGG_POR_BIN", cols(C_BIN, "ACTIV_POS_AUT_VTA_CONTEO", "ACTIV_ATM_AUT_AVAN_CONTEO"), desc(
         cols(C_BIN, "ACTIV_POS_AUT_VTA_CONTEO", "ACTIV_ATM_AUT_AVAN_CONTEO"), {
         "STR_DIM_CUE_BIN_NK": "If #VAP_CONTADOR# = 1 Then BIN Else BIN : ' - ' : PRODUCTO",
         "ACTIV_POS_AUT_VTA_CONTEO": "SUPUESTO: cuentas vigentes sin bloqueos con al menos una compra (texto de Kora)",
         "ACTIV_ATM_AUT_AVAN_CONTEO": "SUPUESTO: cuentas vigentes sin bloqueos con al menos un avance ATM (texto de Kora)"})),
     ("LNK_AGG_TO_TFM", "AGG_POR_BIN", "TFM_FINAL", cols(C_BIN, "ACTIV_POS_AUT_VTA_CONTEO", "ACTIV_ATM_AUT_AVAN_CONTEO")),
     ("LNK_TFM_TO_SF", "TFM_FINAL", "SF_TRF_NIVEL_ACTIVIDAD_VOLM", C_SALIDA7, desc(C_SALIDA7, {"STR_BIN": "In.STR_DIM_CUE_BIN_NK",
        "STR_PASO": "'01'", "STR_INDICADOR": "'NIVEL DE ACTIVIDAD (POS - ATM)'", "NUM_CONTEO": "In.ACTIV_POS_AUT_VTA_CONTEO",
        "NUM_TOTAL": "In.ACTIV_ATM_AUT_AVAN_CONTEO"}))], "TRF")

# ======================================================================================
# CARGA (1 job)
# ======================================================================================
construir("JOB_LOD_VOLUMEN_MENSUAL", "Carga: copia SF_VOLUMEN_MENSUAL_VOLM.txt a VOLUMEN_VISAX.TXT (7 columnas, delimitado por ';', con encabezado). Rejects sin cambio respecto del original; GAP-048 queda con funcional.",
    [SFL("SF_VOLUMEN_MENSUAL_VOLM", SC + "SF_VOLUMEN_MENSUAL_VOLM.txt"), SFL("SF_VOLUMEN_VISAX", "#VAP_RUTA_ETL##VAP_CTL_NOMBRE_DESTINO#", "true")],
    [("LNK_IN_TO_OUT", "SF_VOLUMEN_MENSUAL_VOLM", "SF_VOLUMEN_VISAX", C_SALIDA7)], "LOD")

# ======================================================================================
# SECUENCIAS (NO VERIFICADO: sin export de referencia de secuencias; tipos OLE y registros de disparador son supuestos)
# ======================================================================================
def secuencia(nombre, descr, params, actividades):
    """actividades: dict(name, kind, props=[(k,v)], next=[(destino, condicion)])"""
    n = len(actividades)
    out = 'BEGIN DSJOB\n   Identifier "%s"\n   DateModified "%s"\n   TimeModified "%s"\n' % (nombre, FECHA, HORA)
    root = [("Name", q(nombre)), ("Description", q(descr)), ("JobType", '"2"'), ("NextID", '"%d"' % (n + 1)),
            ("ValidationStatus", '"0"'), ("Category", CAT), ("OrchestrateCode", '""'),
            ("ParameterNames", q(",".join(params))), ("ParameterDefaults", q(",".join("" for _ in params))),
            ("NULLIndicatorPosition", '"0"'), ("RowIDGenerationMode", '"0"')]
    out += rec("ROOT", "CJobDefn", root) + rec("V0", "CContainerView", [("Name", q("V0")), ("NextID", '"%d"' % (n + 1))])
    ole = dict(job="CJSJobActivity", cmd="CJSExecCmdActivity", uv="CJSUserVarsActivity", sync="CJSSequencer",
               exh="CJSExceptionHandler", term="CJSTerminator")
    for i, a in enumerate(actividades):
        body = [("Name", q(a["name"])), ("ActivityKind", q(a["kind"]))] + [(k, q(v)) for k, v in a.get("props", [])]
        body.append(("Triggers", q("|".join("%s:%s" % (t, c) for t, c in a.get("next", [])))))
        out += rec("V0A%d" % i, ole[a["kind"]], body)
    return out + "END DSJOB\n"

UVA_DE = {"VAP_ETL_FECHA_ULT_CORTE": "UVA_FECHA_ULT_CORTE", "VAP_ETL_FECHA_ULT_CORTE_ORG": "UVA_FECHA_ULT_CORTE", "VAP_ETL_VISA_MES": "UVA_FECHA_ULT_CORTE",
          "VAP_ETL_FECHA_ULT_CORTE_ANT": "UVA_FECHA_ULT_CORTE_ANT", "VAP_EJECUCION": "UVA_VARIABLES_PROCESO", "VAP_CONTADOR": "UVA_VARIABLES_PROCESO"}
def valor_param(p):
    if p in UVA_DE: return "%s.%s" % (UVA_DE[p], p)
    return p      # PSET_* y VAP_RUTA_ETL / VAP_CTL_NOMBRE_DESTINO se pasan tal cual desde la secuencia
def JA(job_nombre, sig):
    ps = JOB_PARAMS.get(job_nombre, [])
    return dict(name=job_nombre, kind="job", props=[("JobName", job_nombre), ("ExecutionAction", "Run"),
                ("ParameterNames", ",".join(ps)), ("ParameterValues", ",".join(valor_param(p) for p in ps))], next=[(s, "OK") for s in sig])
def SY(nombre, sig): return dict(name=nombre, kind="sync", props=[("Mode", "ALL")], next=[(s, "Unconditional") for s in sig])
def CM(nombre, cmd, args, sig): return dict(name=nombre, kind="cmd", props=[("Command", cmd), ("Arguments", args)], next=[(s, "OK") for s in sig])
def UV(nombre, variables, sig): return dict(name=nombre, kind="uv", props=[("Variables", ";".join("%s=%s" % v for v in variables))], next=[(s, "Unconditional") for s in sig])

EXTS = ["JOB_EXT_VOLUMEN_TRX_VOLM", "JOB_EXT_VOLUMEN_AUT_VOLM", "JOB_EXT_VOLUMEN_SALDO_VOLM", "JOB_EXT_CUENTA_PLASTICO_VOLM",
        "JOB_EXT_VOLUMEN_CNTPLA1_VOLM", "JOB_EXT_VOLUMEN_CNTPLA2_SUB_VOLM", "JOB_EXT_VOLUMEN_CNTPLA_CAN1_VOLM",
        "JOB_EXT_VOLUMEN_CNTPLA_CAN2_VOLM", "JOB_EXT_VOLUMEN_CNTPLA_EMI1_VOLM", "JOB_EXT_VOLUMEN_CNTPLA_EMI2_VOLM"]
TRFS = ["JOB_TRF_VOLUMEN_TRX_VOLM", "JOB_TRF_VOLUMEN_AUT_VOLM", "JOB_TRF_VOLUMEN_SALDO_VOLM", "JOB_TRF_VOLUMEN_CNTPLA_SUB_VOLM",
        "JOB_TRF_VOLUMEN_CNTPLA_CAN_VOLM", "JOB_TRF_VOLUMEN_CNTPLA_EMI_VOLM"]
RUTA_TMP = SC + "TMP_FECHA_ULT_CORTE"   # SUPUESTO: ubicacion de los temporales
def cadena(lista, destino): return [(j, [destino]) for j in lista]
A = []
A.append(JA("JOB_EXT_FECHA_ULT_CORTE_VOLM", ["CMD_ORCHADMIN_DUMP_ULT_CORTE"]))
# SUPUESTO: sintaxis exacta de orchadmin dump y rutas; Kora solo dice orchadmin dump -> archivo temporal -> cat
A.append(CM("CMD_ORCHADMIN_DUMP_ULT_CORTE", "sh", "-c 'orchadmin dump %sDS_EXT_FECHA_ULT_CORTE_VOLM.ds > %s.txt'" % (SC, RUTA_TMP), ["CMD_CAT_ULT_CORTE"]))
A.append(CM("CMD_CAT_ULT_CORTE", "cat", RUTA_TMP + ".txt", ["UVA_FECHA_ULT_CORTE"]))
A.append(UV("UVA_FECHA_ULT_CORTE", [("VAP_ETL_FECHA_ULT_CORTE", "CMD_CAT_ULT_CORTE.$CommandOutput"), ("VAP_ETL_FECHA_ULT_CORTE_ORG", "CMD_CAT_ULT_CORTE.$CommandOutput"),
            ("VAP_ETL_VISA_MES", "Left(CMD_CAT_ULT_CORTE.$CommandOutput,6)")], ["JOB_EXT_FECHA_ULT_CORTE_ANT"]))
A.append(JA("JOB_EXT_FECHA_ULT_CORTE_ANT", ["CMD_ORCHADMIN_DUMP_ULT_CORTE_ANT"]))
A.append(CM("CMD_ORCHADMIN_DUMP_ULT_CORTE_ANT", "sh", "-c 'orchadmin dump %sDS_EXT_FECHA_ULT_CORTE_ANT_VOLM.ds > %s_ANT.txt'" % (SC, RUTA_TMP), ["CMD_CAT_ULT_CORTE_ANT"]))
A.append(CM("CMD_CAT_ULT_CORTE_ANT", "cat", RUTA_TMP + "_ANT.txt", ["UVA_FECHA_ULT_CORTE_ANT"]))
A.append(UV("UVA_FECHA_ULT_CORTE_ANT", [("VAP_ETL_FECHA_ULT_CORTE_ANT", "CMD_CAT_ULT_CORTE_ANT.$CommandOutput")], ["UVA_VARIABLES_PROCESO"]))
A.append(UV("UVA_VARIABLES_PROCESO", [("VAP_EJECUCION", "1"), ("VAP_CONTADOR", "1")], EXTS))     # GAP-023: VAP_CONTADOR fijo en 1; VAP_EJECUCION = 1 SUPUESTO
A += [JA(j, ["SEQ_INI_1"]) for j in EXTS]
A.append(SY("SEQ_INI_1", TRFS))
A += [JA(j, ["SEQ_INI_2"]) for j in TRFS]
A.append(SY("SEQ_INI_2", ["JOB_TRF_VOLUMEN_VISA_VOLM_01", "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01", "JOB_EXT_VOLUMEN_VISA_CIUDAD_VOLM", "JOB_EXT_VOLUMEN_VISA_GENERO_VOLM"]))
A += [JA("JOB_TRF_VOLUMEN_VISA_VOLM_01", ["JOB_TRF_VOLUMEN_VISA_VOLM_02"]), JA("JOB_TRF_VOLUMEN_VISA_VOLM_02", ["SEQ_FIN_2"]),
      JA("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01", ["JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02"]), JA("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02", ["SEQ_FIN_2"]),
      SY("SEQ_FIN_2", ["JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03"]),
      JA("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03", ["SEQ_INI_3"]),
      SY("SEQ_INI_3", ["JOB_TRF_VOLUMEN_MENSUAL_VOLM_01", "JOB_TRF_NIVEL_ACTIVIDAD_VOLM"]),
      JA("JOB_TRF_VOLUMEN_MENSUAL_VOLM_01", ["SEQ_FIN_3"]), JA("JOB_TRF_NIVEL_ACTIVIDAD_VOLM", ["SEQ_FIN_3"]),
      JA("JOB_EXT_VOLUMEN_VISA_CIUDAD_VOLM", ["JOB_TRF_VOLUMEN_CIUDAD_VOLM"]), JA("JOB_EXT_VOLUMEN_VISA_GENERO_VOLM", ["JOB_TRF_VOLUMEN_GENERO_VOLM"]),
      JA("JOB_TRF_VOLUMEN_CIUDAD_VOLM", ["SEQ_FIN_1"]), JA("JOB_TRF_VOLUMEN_GENERO_VOLM", ["SEQ_FIN_1"]),
      SY("SEQ_FIN_1", ["SEQ_FIN_3"]), SY("SEQ_FIN_3", ["CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL"])]
# comando de consolidacion: orden de archivos segun analisis_dsx GAP-021; Kora marca el comando exacto como NO confirmado
A.append(CM("CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL", "sh", "-c 'cd %s; cat SF_TRF_VOLUMEN_VISA_VISTA_VOLM.txt SF_TRF_NIVEL_ACTIVIDAD_VOLM.txt "
            "SF_TRF_VOLUMEN_CIUDAD_VOLM.txt SF_TRF_VOLUMEN_GENERO_VOLM.txt > SF_VOLUMEN_MENSUAL_VOLM.txt'" % SC, ["SEQ_LOD_VOLUMEN_MENSUAL"]))
A.append(dict(name="SEQ_LOD_VOLUMEN_MENSUAL", kind="job", props=[("JobName", "SEQ_LOD_VOLUMEN_MENSUAL"), ("ExecutionAction", "Run"),
            ("ParameterNames", "VAP_RUTA_ETL,VAP_CTL_NOMBRE_DESTINO,PSET_RUTAS"), ("ParameterValues", "VAP_RUTA_ETL,VAP_CTL_NOMBRE_DESTINO,PSET_RUTAS")],
            next=[("TEA_SEQ_PPAL_VOLUMEN_MENSUAL", "OK")]))
A.append(dict(name="TEA_SEQ_PPAL_VOLUMEN_MENSUAL", kind="term", props=[("Mode", "Stop")], next=[]))
# manejo de excepciones (SUPUESTO: captura y termina; Kora solo dice que existe EXH_CAPTURA_EXCEPCION)
A.append(dict(name="EXH_CAPTURA_EXCEPCION", kind="exh", props=[], next=[("TEA_EXC_SEQ_PPAL_VOLUMEN_MENSUAL", "Unconditional")]))
A.append(dict(name="TEA_EXC_SEQ_PPAL_VOLUMEN_MENSUAL", kind="term", props=[("Mode", "Abort")], next=[]))
SEQ_PPAL = secuencia("SEQ_PPAL_VOLUMEN_MENSUAL",
    "Secuencia principal: 30 actividades de job (una por job; el original tenia 39 por invocaciones repetidas, SUPUESTO no reproducido), 5 comandos, 6 sincronizadores, 3 variables de usuario, manejador de excepciones y terminadores.",
    ["PSET_ADMODS", "PSET_RUTAS", "VAP_RUTA_ETL", "VAP_CTL_NOMBRE_DESTINO"], A)
LOD = [UV("UVA_RUTAS_LOD", [("VAP_RUTA_ETL", "VAP_RUTA_ETL"), ("VAP_CTL_NOMBRE_DESTINO", "VAP_CTL_NOMBRE_DESTINO")], ["JOB_LOD_VOLUMEN_MENSUAL"]),
       JA("JOB_LOD_VOLUMEN_MENSUAL", ["TEA_JOB_LOD_VOLUMEN_MENSUAL"]),
       dict(name="TEA_JOB_LOD_VOLUMEN_MENSUAL", kind="term", props=[("Mode", "Stop")], next=[])]
SEQ_LOD = secuencia("SEQ_LOD_VOLUMEN_MENSUAL", "Secuencia de carga: ejecuta JOB_LOD_VOLUMEN_MENSUAL con ruta y nombre de destino parametrizados.",
                    ["VAP_RUTA_ETL", "VAP_CTL_NOMBRE_DESTINO", "PSET_RUTAS"], LOD)

# ======================================================================================
# Parameter Sets (DSX aparte). NO VERIFICADO: formato de registro sin export de referencia. Valores por defecto VACIOS.
# SUPUESTO: Kora solo nombra VAG_ORA_SCHEMA_ADMODS y VAG_RUTA_SALIDA; no hay mas parametros documentados.
# ======================================================================================
PSETS = [("PSET_ADMODS", "Conexion al almacen operacional ADMODS (Oracle)", ["VAG_ORA_SCHEMA_ADMODS"]),
         ("PSET_RUTAS", "Rutas de archivos del proceso Volumen Mensual VISA", ["VAG_RUTA_SALIDA"])]
def psets_dsx():
    out = HEADER.replace("ToolInstanceID", "ToolInstanceID")
    for n, dsc, ps in PSETS:
        out += 'BEGIN DSPARAMETERSET\n   Identifier "%s"\n   DateModified "%s"\n   TimeModified "%s"\n' % (n, FECHA, HORA)
        out += '   Name "%s"\n   Description "%s"\n   ShortDescription "%s"\n   ParameterNames "%s"\n   ParameterTypes "%s"\n   ParameterDefaults "%s"\n' % (
            n, dsc, dsc, ",".join(ps), ",".join("0" for _ in ps), ",".join("" for _ in ps))
        out += "END DSPARAMETERSET\n"
    return out

HEADER = """BEGIN HEADER
   CharacterSet "CP1252"
   ExportingTool "IBM InfoSphere DataStage Export"
   ToolVersion "8"
   ServerName "%s"
   ToolInstanceID "%s"
   MDISVersion "1.0"
   Date "%s"
   Time "%s"
   ServerVersion "11.7.1.0"
END HEADER
""" % (SERVER, PROJECT, FECHA, HORA)

def generar():
    orden = sorted(JOBS, key=lambda j: ({"EXT": 0, "TRF": 1, "LOD": 2}[j[2]], j[0]))
    return HEADER + "".join(j[1] for j in orden) + SEQ_LOD + SEQ_PPAL, psets_dsx()

if __name__ == "__main__":
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    ruta_jobs = sys.argv[1] if len(sys.argv) > 1 else os.path.join(base, "VOLUMEN_MENSUAL_VISA_SF043.dsx")
    ruta_ps = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(ruta_jobs)), "VOLUMEN_VISA_PSETS.dsx")
    t_jobs, t_ps = generar()
    for ruta, t in ((ruta_jobs, t_jobs), (ruta_ps, t_ps)):
        with open(ruta, "w", encoding="cp1252", newline="\n") as f:
            f.write(t)
    print("jobs:", len(JOBS), "+ 2 secuencias ->", ruta_jobs, "| psets ->", ruta_ps)
