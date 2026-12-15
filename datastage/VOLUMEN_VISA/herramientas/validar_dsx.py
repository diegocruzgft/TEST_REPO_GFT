#!/usr/bin/env python3
"""Validacion ESTRUCTURAL de los DSX de SF-043 (NO los importa ni ejecuta en DataStage).
Uso: python3 validar_dsx.py jobs.dsx [psets.dsx]  -> imprime cada chequeo; sale con 1 si alguno falla.
Como modulo: validar(texto_jobs, texto_psets=None) -> lista de (id, nombre, ok, detalle); parsear(texto) -> dict de jobs."""
import re
import sys

EXT = ["JOB_EXT_CUENTA_PLASTICO_VOLM", "JOB_EXT_FECHA_ULT_CORTE_ANT", "JOB_EXT_FECHA_ULT_CORTE_VOLM", "JOB_EXT_VOLUMEN_AUT_VOLM",
       "JOB_EXT_VOLUMEN_CNTPLA_CAN1_VOLM", "JOB_EXT_VOLUMEN_CNTPLA_CAN2_VOLM", "JOB_EXT_VOLUMEN_CNTPLA_EMI1_VOLM",
       "JOB_EXT_VOLUMEN_CNTPLA_EMI2_VOLM", "JOB_EXT_VOLUMEN_CNTPLA1_VOLM", "JOB_EXT_VOLUMEN_CNTPLA2_SUB_VOLM",
       "JOB_EXT_VOLUMEN_SALDO_VOLM", "JOB_EXT_VOLUMEN_TRX_VOLM", "JOB_EXT_VOLUMEN_VISA_CIUDAD_VOLM", "JOB_EXT_VOLUMEN_VISA_GENERO_VOLM"]
TRF = ["JOB_TRF_NIVEL_ACTIVIDAD_VOLM", "JOB_TRF_VOLUMEN_AUT_VOLM", "JOB_TRF_VOLUMEN_CIUDAD_VOLM", "JOB_TRF_VOLUMEN_CNTPLA_CAN_VOLM",
       "JOB_TRF_VOLUMEN_CNTPLA_EMI_VOLM", "JOB_TRF_VOLUMEN_CNTPLA_SUB_VOLM", "JOB_TRF_VOLUMEN_GENERO_VOLM",
       "JOB_TRF_VOLUMEN_MENSUAL_VOLM_01", "JOB_TRF_VOLUMEN_SALDO_VOLM", "JOB_TRF_VOLUMEN_TRX_VOLM", "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01",
       "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02", "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03", "JOB_TRF_VOLUMEN_VISA_VOLM_01", "JOB_TRF_VOLUMEN_VISA_VOLM_02"]
LOD = ["JOB_LOD_VOLUMEN_MENSUAL"]
SEQS = ["SEQ_LOD_VOLUMEN_MENSUAL", "SEQ_PPAL_VOLUMEN_MENSUAL"]
# Inventario de Kora (documento_fuente_export_datastage): (etapas conector/dataset, transformadores)
KORA_ETAPAS = {"JOB_TRF_NIVEL_ACTIVIDAD_VOLM": (5, 2), "JOB_TRF_VOLUMEN_AUT_VOLM": (3, 1), "JOB_TRF_VOLUMEN_CIUDAD_VOLM": (5, 2),
               "JOB_TRF_VOLUMEN_CNTPLA_CAN_VOLM": (7, 0), "JOB_TRF_VOLUMEN_CNTPLA_EMI_VOLM": (6, 0), "JOB_TRF_VOLUMEN_CNTPLA_SUB_VOLM": (6, 0),
               "JOB_TRF_VOLUMEN_GENERO_VOLM": (5, 2), "JOB_TRF_VOLUMEN_MENSUAL_VOLM_01": (3, 1), "JOB_TRF_VOLUMEN_SALDO_VOLM": (2, 1),
               "JOB_TRF_VOLUMEN_TRX_VOLM": (3, 1), "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_01": (8, 0), "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_02": (3, 2),
               "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03": (4, 1), "JOB_TRF_VOLUMEN_VISA_VOLM_01": (12, 0), "JOB_TRF_VOLUMEN_VISA_VOLM_02": (3, 2)}
KORA_ETAPAS.update(dict((j, (2, 0)) for j in EXT + LOD))
# Correcciones SF-043 que agregan UNA etapa al job (filtro GAP-017; archivo de excepciones GAP-018)
EXTRA_ETAPA = {"JOB_TRF_VOLUMEN_VISA_VOLM_01": 1, "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03": 1}
PSETS_ESPERADOS = {"PSET_ADMODS": ["VAG_ORA_SCHEMA_ADMODS"], "PSET_RUTAS": ["VAG_RUTA_SALIDA"]}


def _props(bloque):
    """Propiedades de nivel superior de un DSRECORD (ignora las de DSSUBRECORD)."""
    out, prof = {}, 0
    for l in bloque.split("\n"):
        s = l.strip()
        if s.startswith("BEGIN DSSUBRECORD"): prof += 1; continue
        if s.startswith("END DSSUBRECORD"): prof -= 1; continue
        if prof == 0:
            m = re.match(r'(\w+) "(.*)"$', s)
            if m: out[m.group(1)] = m.group(2)
    return out


def parsear(txt):
    """-> {job: {'tipo': '3'|'2', 'recs': {id: {'ole','p'(props),'cols'}}, 'texto': str}}"""
    jobs = {}
    for j in re.findall(r"BEGIN DSJOB\n(.*?)\nEND DSJOB", txt, re.S):
        jn = re.search(r'Identifier "([^"]+)"', j).group(1)
        recs = {}
        for r in re.findall(r"BEGIN DSRECORD\n(.*?)\n   END DSRECORD", j, re.S):
            p = _props(r)
            recs.setdefault(p.get("Identifier", "?"), []).append(dict(
                ole=p.get("OLEType"), p=p, cols=re.findall(r'BEGIN DSSUBRECORD\n\s+Name "([^"]+)"', r)))
        root = recs.get("ROOT", [dict(p={})])[0]["p"]
        jobs[jn] = dict(tipo=root.get("JobType"), recs=recs, texto=j)
    return jobs


def _etapas(job):
    return dict((k, v[0]) for k, v in job["recs"].items() if re.fullmatch(r"V0S\d+", k))

def _pines(job):
    return dict((k, v[0]) for k, v in job["recs"].items() if re.fullmatch(r"V0S\d+P\d+", k))

def _actividades(job):
    return dict((v[0]["p"].get("Name"), v[0]) for k, v in job["recs"].items() if re.fullmatch(r"V0A\d+", k))


def validar(txt, txt_psets=None):
    res = []
    def chk(i, nombre, ok, det=""): res.append((i, nombre, bool(ok), det))
    lines = txt.split("\n")
    chk("T01", "cabecera BEGIN/END HEADER", "BEGIN HEADER" in txt and "END HEADER" in txt)
    chk("T02", "ToolVersion 8", 'ToolVersion "8"' in txt)
    chk("T03", "ServerVersion 11.7.x", re.search(r'ServerVersion "11\.7\.\d+\.\d+"', txt) is not None)
    stack, ok, det = [], True, ""
    for n, l in enumerate(lines, 1):
        s = l.strip()
        m = re.match(r"BEGIN (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m: stack.append((m.group(1), n)); continue
        m = re.match(r"END (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m:
            if not stack or stack[-1][0] != m.group(1): ok, det = False, "cierre inesperado %s linea %d" % (m.group(1), n); break
            stack.pop()
    if stack and ok: ok, det = False, "bloque sin cerrar %s" % (stack[-1],)
    chk("T04", "BEGIN/END balanceados y anidados", ok, det)
    jobs = parsear(txt)
    ids = re.findall(r'BEGIN DSJOB\n\s+Identifier "([^"]+)"', txt)
    chk("T05", "al menos un DSJOB", len(ids) >= 1, "%d objetos" % len(ids))
    chk("T06", "identificadores de job unicos", len(ids) == len(set(ids)))

    f = dict((k, [True, ""]) for k in ["T07", "T08", "T09", "T10", "T11", "T12", "T13", "T14", "T14b"])
    def bad(k, m): f[k][0] = False; f[k][1] += m + " "
    for jn, j in jobs.items():
        recs = j["recs"]
        for k, v in recs.items():
            if len(v) > 1: bad("T07", "%s:%s" % (jn, k))
        if "ROOT" not in recs or "V0" not in recs or recs["ROOT"][0]["p"].get("Name") != jn: bad("T08", jn)
        if "ROOT" not in recs: continue
        st, pins = _etapas(j), _pines(j)
        for sid, r in st.items():
            for campo in ("InputPins", "OutputPins"):
                for p in [x for x in r["p"].get(campo, "").split("|") if x]:
                    if p not in pins or not p.startswith(sid): bad("T09", "%s:%s->%s" % (jn, sid, p))
            if not any(p.startswith(sid + "P") for p in pins): bad("T11", "%s:%s sin pines" % (jn, sid))
        for pid, r in pins.items():
            par = r["p"].get("Partner", "")
            if "|" not in par: bad("T10", "%s:%s sin Partner" % (jn, pid)); continue
            s2, p2 = par.split("|")
            if s2 not in st or p2 not in pins: bad("T10", "%s:%s->%s" % (jn, pid, par)); continue
            if pins[p2]["p"].get("Partner") != "%s|%s" % (pid[:pid.index("P")], pid): bad("T10", "%s:%s asimetrico" % (jn, pid))
            if r["cols"] != pins[p2]["cols"]: bad("T12", "%s:%s<>%s columnas distintas entre extremos" % (jn, pid, p2))
            if r["p"].get("Name") != pins[p2]["p"].get("Name"): bad("T13", "%s:%s" % (jn, pid))
            if len(r["cols"]) != len(set(r["cols"])): bad("T12", "%s:%s columna repetida" % (jn, pid))
            if not r["cols"]: bad("T12", "%s:%s sin columnas" % (jn, pid))
        root = recs["ROOT"][0]["p"]
        pn = root.get("ParameterNames", "").split(","); pd = root.get("ParameterDefaults", "").split(",")
        if len(pn) != len(pd): bad("T14", "%s param/default" % jn)
        for u in set(re.findall(r"#([A-Z_]+)#", j["texto"])):
            if u not in pn and not u.startswith("PSET_") and not u.startswith("VAG_"): bad("T14", "%s:#%s# sin declarar" % (jn, u))
        for u in set(re.findall(r"#(PSET_[A-Z_]+)\.[A-Z_]+#", j["texto"])):
            if u not in pn: bad("T14b", "%s:%s sin declarar" % (jn, u))
    nombres = {"T07": "identificadores de registro unicos dentro de cada job", "T08": "ROOT y V0 presentes, Name de ROOT = Identifier",
               "T09": "InputPins/OutputPins de cada etapa existen", "T10": "Partner de cada pin existe y es simetrico",
               "T11": "toda etapa de job tiene al menos un pin", "T12": "columnas sin repetir, no vacias, iguales en ambos extremos del enlace",
               "T13": "mismo nombre de enlace en ambos extremos", "T14": "parametros/defaults consistentes y variables #X# declaradas",
               "T14b": "Parameter Sets usados (#PSET_X.Y#) declarados en el job"}
    for k in sorted(f): chk(k, nombres[k], f[k][0], f[k][1].strip())

    # ---- presencia de los 32 objetos
    esp = EXT + TRF + LOD + SEQS
    falt = [n for n in esp if n not in jobs]
    sobr = [n for n in jobs if n not in esp]
    chk("T20", "presentes los 32 objetos: 14 EXT + 15 TRF + 1 LOD (30 paralelos) + 2 secuencias", not falt and not sobr,
        "faltan %s; sobran %s" % (falt, sobr) if (falt or sobr) else "")
    tipos = [n for n in esp if n in jobs and jobs[n]["tipo"] != ("2" if n in SEQS else "3")]
    chk("T21", "JobType 3 en los jobs paralelos y 2 en las secuencias", not tipos, str(tipos))
    # composicion de etapas
    malo = []
    for n, (c, t) in KORA_ETAPAS.items():
        if n not in jobs: continue
        st = _etapas(jobs[n]).values()
        tt = len([s for s in st if s["ole"] == "CTransformerStage"]); cc = len(list(st)) - tt
        if (cc, tt) != (c + EXTRA_ETAPA.get(n, 0), t): malo.append("%s=%s esperado %s" % (n, (cc, tt), (c + EXTRA_ETAPA.get(n, 0), t)))
    chk("T22", "etapas por job = inventario de Kora (+1 etapa en VOLM_01 y ANT4_03 por GAP-017/018)", not malo, "; ".join(malo))
    mal = [n for n in EXT if n in jobs and not (
        [s["p"].get("StageSubType") for s in _etapas(jobs[n]).values()].count("OracleConnectorPX") == 1
        and [s["p"].get("StageType") for s in _etapas(jobs[n]).values()].count("PxDataSet") == 1)]
    chk("T23", "cada job EXT = 1 conector Oracle + 1 DataSet", not mal, str(mal))

    # ---- secuencias
    sd = []
    for sn in SEQS:
        if sn not in jobs: continue
        act = _actividades(jobs[sn]); kinds = [a["p"].get("ActivityKind") for a in act.values()]
        for a in act.values():
            for t in [x for x in a["p"].get("Triggers", "").split("|") if x]:
                if t.split(":")[0] not in act: sd.append("%s:%s->%s" % (sn, a["p"]["Name"], t.split(":")[0]))
        for a in act.values():
            if a["p"].get("ActivityKind") == "job" and a["p"].get("JobName") not in jobs: sd.append("%s:JobName %s no existe" % (sn, a["p"].get("JobName")))
        # alcanzabilidad desde la primera actividad y aciclicidad
        ini = list(act.values())[0]["p"]["Name"]
        vis, ciclo = set(), False
        grafo = dict((n, [x.split(":")[0] for x in a["p"].get("Triggers", "").split("|") if x]) for n, a in act.items())
        def dfs(n, ruta):
            if n in ruta: return True
            if n in vis: return False
            vis.add(n)
            return any(dfs(m, ruta + (n,)) for m in grafo.get(n, []) if m in grafo)
        # raices: la primera actividad y los manejadores de excepciones (EXH)
        for raiz in [ini] + [n for n, a in act.items() if a["p"].get("ActivityKind") == "exh"]:
            ciclo = dfs(raiz, ()) or ciclo
        if ciclo: sd.append("%s: ciclo" % sn)
        sin = [n for n in act if n not in vis]
        if sin: sd.append("%s: no alcanzables %s" % (sn, sin))
    chk("T24", "secuencias: disparadores y JobName existen, sin ciclos, todo alcanzable", not sd and all(s in jobs for s in SEQS), "; ".join(sd))
    if "SEQ_PPAL_VOLUMEN_MENSUAL" in jobs:
        act = _actividades(jobs["SEQ_PPAL_VOLUMEN_MENSUAL"]); k = [a["p"].get("ActivityKind") for a in act.values()]
        nj = [a["p"].get("JobName") for a in act.values() if a["p"].get("ActivityKind") == "job"]
        pend = [n for n in EXT + TRF + LOD + SEQS[:1] if n not in nj and n != "JOB_LOD_VOLUMEN_MENSUAL"]
        chk("T25", "SEQ_PPAL: 30 job (29 jobs + SEQ_LOD, uno cada uno), 5 comandos, 6 sincronizadores, 3 var. de usuario, 1 manejador, terminadores",
            len(nj) == 30 and not pend and k.count("cmd") == 5 and k.count("sync") == 6 and k.count("uv") == 3 and k.count("exh") == 1 and k.count("term") >= 1,
            "job=%d cmd=%d sync=%d uv=%d exh=%d term=%d faltan=%s" % (len(nj), k.count("cmd"), k.count("sync"), k.count("uv"), k.count("exh"), k.count("term"), pend))
        chk("T26", "SEQ_PPAL tiene EXH_CAPTURA_EXCEPCION y el comando de consolidacion de los 4 archivos SF_TRF_*",
            "EXH_CAPTURA_EXCEPCION" in act and "CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL" in act and all(
                x in act["CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL"]["p"].get("Arguments", "") for x in [
                    "SF_TRF_VOLUMEN_VISA_VISTA_VOLM.txt", "SF_TRF_NIVEL_ACTIVIDAD_VOLM.txt", "SF_TRF_VOLUMEN_CIUDAD_VOLM.txt",
                    "SF_TRF_VOLUMEN_GENERO_VOLM.txt", "SF_VOLUMEN_MENSUAL_VOLM.txt"]) if "CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL" in act else False)
    else:
        chk("T25", "SEQ_PPAL presente", False); chk("T26", "SEQ_PPAL presente", False)
    if "SEQ_LOD_VOLUMEN_MENSUAL" in jobs:
        k = [a["p"].get("ActivityKind") for a in _actividades(jobs["SEQ_LOD_VOLUMEN_MENSUAL"]).values()]
        chk("T27", "SEQ_LOD: 1 variable de usuario, 1 job (JOB_LOD_VOLUMEN_MENSUAL), 1 terminador", k.count("uv") == 1 and k.count("job") == 1 and k.count("term") == 1)
    else:
        chk("T27", "SEQ_LOD presente", False)

    # ---- reglas de las correcciones
    t = lambda n: jobs[n]["texto"] if n in jobs else ""
    trx, tf = t("JOB_EXT_VOLUMEN_TRX_VOLM"), t("JOB_TRF_VOLUMEN_TRX_VOLM")
    chk("T30", "GAP-047: SQL de EXT_TRX usa select distinct sobre TBL_PARAMETROS_CODTRX_TASA (estado A, rango VMV)",
        "select distinct STR_CODIGO_TRANSACCION, STR_TIPO_OPERACION from TBL_PARAMETROS_CODTRX_TASA" in trx
        and "STR_ESTADO = 'A'" in trx and "STR_RANGO_VALOR IN ('VMV')" in trx)
    v1 = jobs.get("JOB_TRF_VOLUMEN_VISA_VOLM_01")
    flt = [r["p"] for r in (_pines(v1).values() if v1 else []) if "Where" in r["p"] and "DTM_FCHA_CORTE" in r["p"]["Where"]]
    chk("T31", "GAP-017: filtro de fecha de corte sobre la foto de cuentas en VISA_VOLM_01 (stage FLT_FECHA_CORTE)",
        bool(flt) and v1 is not None and "FLT_FECHA_CORTE" in [s["p"].get("Name") for s in _etapas(v1).values()])
    a3 = jobs.get("JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03")
    jn = [s["p"] for s in (_etapas(a3).values() if a3 else []) if s["p"].get("StageType") == "PxJoin"]
    chk("T32", "GAP-018: ANT4_VOLM_03 cruza por STR_DIM_CUE_BIN_NK con leftouterjoin (no innerjoin)",
        len(jn) == 1 and jn[0].get("JoinType") == "leftouterjoin" and jn[0].get("KeyColumn") == "STR_DIM_CUE_BIN_NK")
    exc = [r["p"] for r in (_pines(a3).values() if a3 else []) if r["p"].get("Name") == "LNK_EXC_BIN_SIN_CRUCE" and "Constraint" in r["p"]]
    sfx = [s["p"] for s in (_etapas(a3).values() if a3 else []) if s["p"].get("StageType") == "PxSequentialFile" and "EXC_VOLUMEN_VISA_ANT4_VOLM_03" in s["p"].get("File", "")]
    chk("T33", "GAP-018: salida de excepciones (enlace LNK_EXC_BIN_SIN_CRUCE con restriccion hacia archivo EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt)", bool(exc) and bool(sfx))
    tot = re.findall(r'Description "(If [^"]*Then [^"]*Else 0)"', tf)
    tots = [x for x in tot if "NUM_VALOR_TRX" in x]
    chk("T34", "GAP-014: las 26 columnas _TOTAL del transformer usan Ceil(); 26 _CONTEO sin Ceil",
        len(tots) == 26 and all("Ceil(In.NUM_VALOR_TRX)" in x for x in tots) and len([x for x in tot if "Then 1 Else 0" in x]) == 26,
        "%d totales, %d conteos" % (len(tots), len([x for x in tot if "Then 1 Else 0" in x])))
    chk("T35", "canales VIM electronico y manual segun Kora",
        "('10','11','12','13','60','61','62','63','64')" in tf and "('-','07','16','17','57','66','67','69')" in tf)
    chk("T36", "15 tipos de operacion de Compras/Avances presentes en el transformer",
        all(x in tf for x in ["'CVE'", "'CVM'", "'CPE'", "'CPM'", "'CNI'", "'CEN'", "'CIE'", "'CEI'", "'AVP'", "'AVM'", "'AVQ'", "'AEN'", "'AIN'", "'AEI'", "'ACI'"]))
    chk("T37", "DataSet de salida de TRX nombrado como en Kora", "DS_EXT_VOLUMEN_TRX_VOLM.ds" in trx and "DS_TRF_VOLUMEN_TRX_VOLM.ds" in tf)
    lod = t("JOB_LOD_VOLUMEN_MENSUAL")
    chk("T38", "JOB_LOD: entrada SF_VOLUMEN_MENSUAL_VOLM.txt y salida #VAP_RUTA_ETL##VAP_CTL_NOMBRE_DESTINO#",
        "SF_VOLUMEN_MENSUAL_VOLM.txt" in lod and "#VAP_RUTA_ETL##VAP_CTL_NOMBRE_DESTINO#" in lod)

    # ---- Parameter Sets (archivo aparte)
    if txt_psets is not None:
        ps = re.findall(r"BEGIN DSPARAMETERSET\n(.*?)\nEND DSPARAMETERSET", txt_psets, re.S)
        info = {}
        for b in ps:
            p = _props(b); info[p.get("Name")] = p
        pst = []
        for n, esperados in PSETS_ESPERADOS.items():
            if n not in info: pst.append("falta %s" % n); continue
            names = info[n].get("ParameterNames", "").split(","); dfl = info[n].get("ParameterDefaults", "").split(",")
            tip = info[n].get("ParameterTypes", "").split(",")
            if names != esperados: pst.append("%s parametros %s" % (n, names))
            if len(dfl) != len(names) or any(x != "" for x in dfl): pst.append("%s defaults no vacios" % n)
            if len(tip) != len(names): pst.append("%s tipos" % n)
        chk("T40", "Parameter Sets PSET_ADMODS y PSET_RUTAS en DSX aparte, con defaults vacios", not pst and "BEGIN HEADER" in txt_psets and "DSJOB" not in txt_psets, "; ".join(pst))
        usados = set(re.findall(r"#(PSET_[A-Z_]+)\.([A-Z_]+)#", txt))
        falt = [u for u in usados if u[0] not in info or u[1] not in info[u[0]].get("ParameterNames", "").split(",")]
        chk("T41", "todo #PSET_X.Y# usado en los jobs existe en el DSX de Parameter Sets", not falt, str(falt))
    return res


def main(argv):
    txt = open(argv[1], encoding="cp1252").read()
    ps = open(argv[2], encoding="cp1252").read() if len(argv) > 2 else None
    r = validar(txt, ps)
    for i, n, ok, d in r: print(("OK    " if ok else "FALLA ") + i + " " + n + ("  [%s]" % d if d and not ok else ""))
    fallos = len([x for x in r if not x[2]])
    print("\nResumen: %d/%d chequeos OK. Validacion estructural; NO importado ni ejecutado en DataStage." % (len(r) - fallos, len(r)))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
