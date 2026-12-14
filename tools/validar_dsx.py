#!/usr/bin/env python3
"""Validacion ESTRUCTURAL del DSX Anexo 2 (SF-059). NO lo importa ni lo ejecuta en DataStage.
Uso: python3 tools/validar_dsx.py datastage/ANEXO_2/ANEXO_2_SF059.dsx   (sale con 1 si algun chequeo falla)"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def cols_de(r): return re.findall(r'BEGIN DSSUBRECORD\n\s+Name "([^"]+)"', r)
def prop(r, k):
    m = re.search(r'^      ' + k + r' "(.*)"$', r, re.M); return m.group(1) if m else None

def parsear(txt):
    jobs = {}
    for j in re.findall(r"BEGIN DSJOB\n(.*?)\nEND DSJOB", txt, re.S):
        jn = re.search(r'Identifier "([^"]+)"', j).group(1)
        recs = re.findall(r"BEGIN DSRECORD\n(.*?)\n   END DSRECORD", j, re.S)
        info = {}
        for r in recs:
            info.setdefault(re.search(r'Identifier "([^"]+)"', r).group(1), []).append(r)
        jobs[jn] = (j, info)
    return jobs

def main(path):
    txt = open(path, encoding="cp1252").read()
    res = []
    def chk(n, ok, d=""): res.append((n, bool(ok), d))

    chk("T01 cabecera BEGIN/END HEADER", "BEGIN HEADER" in txt and "END HEADER" in txt)
    chk("T02 ToolVersion 8", 'ToolVersion "8"' in txt)
    chk("T03 ServerVersion 11.7.x", re.search(r'ServerVersion "11\.7\.\d+\.\d+"', txt))

    stack, ok, det = [], True, ""
    for i, l in enumerate(txt.split("\n"), 1):
        s = l.strip()
        m = re.match(r"BEGIN (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m: stack.append((m.group(1), i)); continue
        m = re.match(r"END (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m:
            if not stack or stack[-1][0] != m.group(1): ok, det = False, f"cierre inesperado {m.group(1)} linea {i}"; break
            stack.pop()
    if stack and ok: ok, det = False, f"bloque sin cerrar {stack[-1]}"
    chk("T04 BEGIN/END balanceados y anidados", ok, det)

    jobs = parsear(txt)
    esperados = ["JOB_EXT_ODS_ANX2", "JOB_EXT_MDM_ANX2", "JOB_TRF_OBLIGACIONES_ANX2", "SEQ_ANEXO_2"]
    ids_job = re.findall(r'BEGIN DSJOB\n\s+Identifier "([^"]+)"', txt)
    chk("T05 4 jobs esperados (3 jobs + secuenciador)", ids_job == esperados, ",".join(ids_job))
    chk("T06 identificadores de job unicos", len(ids_job) == len(set(ids_job)))

    ok = {f"T{n:02d}": True for n in range(7, 15)}; dets = {k: "" for k in ok}
    for jn, (j, info) in jobs.items():
        dup = [k for k, v in info.items() if len(v) > 1]
        if dup: ok["T07"] = False; dets["T07"] += f"{jn}:{dup} "
        if "ROOT" not in info or "V0" not in info: ok["T08"] = False; dets["T08"] += f"{jn} "; continue
        if prop(info["ROOT"][0], "Name") != jn: ok["T08"] = False; dets["T08"] += f"{jn} nombre!=id "
        stages = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+", k)}
        pins = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+P\d+", k)}
        for sid, r in stages.items():
            for campo in ("InputPins", "OutputPins"):
                for p in [x for x in (prop(r, campo) or "").split("|") if x]:
                    if p not in pins or not p.startswith(sid + "P"): ok["T09"] = False; dets["T09"] += f"{jn}:{sid}->{p} "
            if not any(p.startswith(sid + "P") for p in pins): ok["T11"] = False; dets["T11"] += f"{jn}:{sid} "
        for pid, r in pins.items():
            st, pp = prop(r, "Partner").split("|")
            if st not in stages or pp not in pins: ok["T10"] = False; dets["T10"] += f"{jn}:{pid} "; continue
            if prop(pins[pp], "Partner") != f"{pid[:pid.index('P')]}|{pid}": ok["T10"] = False; dets["T10"] += f"{jn}:{pid} asimetrico "
            if prop(r, "Name") != prop(pins[pp], "Name"): ok["T13"] = False; dets["T13"] += f"{jn}:{pid} "
            if cols_de(r) != cols_de(pins[pp]): ok["T12"] = False; dets["T12"] += f"{jn}:{pid}<>{pp} "
            c = cols_de(r)
            if len(c) != len(set(c)): ok["T12"] = False; dets["T12"] += f"{jn}:{pid} columna repetida "
        pn = prop(info["ROOT"][0], "ParameterNames").split(",")
        pd = prop(info["ROOT"][0], "ParameterDefaults").split(",")
        pt = prop(info["ROOT"][0], "ParameterTypes").split(",")
        if not (len(pn) == len(pd) == len(pt)): ok["T14"] = False; dets["T14"] += f"{jn} param/default/tipo "
        for u in set(re.findall(r"#([A-Z_]+)(?:\.\$[A-Z_]+)?#", j)):
            if u not in pn: ok["T14"] = False; dets["T14"] += f"{jn}:#{u}# sin declarar "
    nom = {"T07": "identificadores de registro unicos por job", "T08": "ROOT y V0 presentes; Name de ROOT = Identifier",
           "T09": "InputPins/OutputPins de cada etapa existen", "T10": "Partner de cada pin existe y es simetrico (cada enlace tiene ambas etapas)",
           "T11": "toda etapa tiene al menos un pin", "T12": "columnas sin repetir y mismas columnas en ambos extremos del enlace",
           "T13": "mismo nombre de enlace en ambos extremos", "T14": "parametros/defaults/tipos consistentes y todo #PARAM# declarado en el job"}
    for k in sorted(ok): chk(f"{k} {nom[k]}", ok[k], dets[k].strip())

    def stg(jn, sid): return jobs[jn][1][sid][0]
    def pn_(jn, pid): return jobs[jn][1][pid][0]
    import generar_dsx as g
    sql_o = prop(stg("JOB_EXT_ODS_ANX2", "V0S0"), "SelectStatement")
    sql_m = prop(stg("JOB_EXT_MDM_ANX2", "V0S0"), "SelectStatement")
    co, cm = cols_de(pn_("JOB_EXT_ODS_ANX2", "V0S0P1")), cols_de(pn_("JOB_EXT_MDM_ANX2", "V0S0P1"))
    chk("T15 ODS: 52 columnas en el enlace", len(co) == 52, str(len(co)))
    chk("T16 MDM: 23 columnas en el enlace", len(cm) == 23, str(len(cm)))
    chk("T17 ODS: columnas del enlace = SELECT del query (orden y alias)", g.columnas_de_sql(sql_o) == co)
    chk("T18 MDM: columnas del enlace = SELECT del query (orden y alias)", g.columnas_de_sql(sql_m) == cm)
    allsub = re.findall(r'BEGIN DSSUBRECORD\n(.*?)END DSSUBRECORD', txt, re.S)
    chk("T19 todas las columnas son varchar(80)", all('SqlType "12"' in s and 'Precision "80"' in s for s in allsub), f"{len(allsub)} columnas")
    chk("T20 ODS: fecha parametrizada (#VAP_FECHA_OPERACION#, 2 usos), sin fecha fija",
        sql_o.count("TO_DATE('#VAP_FECHA_OPERACION#','YYYYMMDD')") == 2 and "TO_DATE('20260423'" not in sql_o)
    chk("T21 MDM: sin filtro de prueba por identificacion", "REF_NUM IN" not in sql_m and "1102853948" not in sql_m)
    chk("T22 MDM: roles 1000001/1000003/1000017 y filtros de activos presentes",
        "IN ('1000001','1000003','1000017')" in sql_m and all(x in sql_m for x in ["CT.INACTIVATED_DT IS NULL", "CR.END_DT IS NULL", "C.END_DT IS NULL", "I.END_DT IS NULL"]))
    chk("T23 ambos SQL sin ';' final ni ORDER BY", not sql_o.rstrip().endswith(";") and not sql_m.rstrip().endswith(";") and "ORDER BY" not in sql_o + sql_m)
    chk("T24 ODS: filtros de Kora presentes",
        all(x in sql_o for x in ["'TXN_AMOUNT'", "'TLR'", "179_CODIGOS_PRODUCTOS_TRX_EFECTIVO", "179_CODIGOS_PRODUCTOS_EXCLUIDOS",
                                  "'J061','J070','J073'", "'21051501'", "'B236','B307','W309'", "NOT IN ('01401814018')"]))
    orig = g.aplanar_sql(g.leer("query_ods_kora.sql"))
    recon = sql_o.replace("TO_DATE('#VAP_FECHA_OPERACION#','YYYYMMDD')", "TO_DATE('20260423','YYYYMMDD')")
    recon = re.sub(r"=''([A-Z_]+)''\]", r'="\1"]', recon)
    chk("T25 ODS: SQL del DSX = query fuente salvo fecha parametrizada y comillas del XPath", recon == orig)
    chk("T26 ODS: regla de NRO_PRODUCTO y LPAD de Kora conservadas (correccion pendiente en Kora)",
        "-16),'-') AS NRO_PRODUCTO" in sql_o and "LPAD(SUBSTR(TMP_TBL_XML.STR_ENTIDAD_ADQUIRIENTE, -2),'0',3)" in sql_o)
    chk("T27 nomenclatura de etapas y enlaces",
        prop(stg("JOB_EXT_ODS_ANX2", "V0S0"), "Name") == "ORA_EXT_ODS_ANX2" and prop(stg("JOB_EXT_MDM_ANX2", "V0S0"), "Name") == "ORA_EXT_MDM_ANX2"
        and prop(pn_("JOB_EXT_ODS_ANX2", "V0S0P1"), "Name") == "LNK_ORA_DS_ODS_ANX2" and prop(pn_("JOB_EXT_MDM_ANX2", "V0S0P1"), "Name") == "LNK_ORA_DS_MDM_ANX2"
        and prop(stg("JOB_EXT_ODS_ANX2", "V0S1"), "Name") == "DS_EXT_ODS_ANX2" and prop(stg("JOB_EXT_MDM_ANX2", "V0S1"), "Name") == "DS_EXT_MDM_ANX2"
        and prop(pn_("JOB_TRF_OBLIGACIONES_ANX2", "V0S2P3"), "Name") == "LNK_FN_DS_OBLIGACIONES_ANX2"
        and prop(stg("JOB_TRF_OBLIGACIONES_ANX2", "V0S3"), "Name") == "DS_OBLIGACIONES_ANX2")
    rutas = [prop(s[0], "File") for jn, (j, info) in jobs.items() for k, s in info.items() if re.fullmatch(r"V0S\d+", k) and prop(s[0], "File")]
    chk("T28 datasets en #PSET_RUTAS.$VAG_RUTA_DATASET# + nombre (5 etapas dataset)", len(rutas) == 5 and all(r.startswith("#PSET_RUTAS.$VAG_RUTA_DATASET#DS_") for r in rutas), str(len(rutas)))
    chk("T29 conexion ODS segun Kora (URI/USU/PASS de PSET_ADMODS)",
        [prop(stg("JOB_EXT_ODS_ANX2", "V0S0"), k) for k in ("Server", "UserName", "Password")] ==
        ["#PSET_ADMODS.$VAG_ORA_URI_ADMODS#", "#PSET_ADMODS.$VAG_ORA_USU_ADMODS#", "#PSET_ADMODS.$VAG_ORA_PASS_ADMODS#"])
    chk("T30 conexion MDM literal del documento fuente (variables en duda segun Kora)",
        [prop(stg("JOB_EXT_MDM_ANX2", "V0S0"), k) for k in ("Server", "UserName", "Password")] ==
        ["#PSET_ADMSARC.$VAG_ODBC_URI_ADMSARC#", "#PSET_ADMMDM.$VAG_ORA_USU_ADMODMDM#", "#PSET_ADMMDM.$VAG_ORA_PASS_ADMODMDM#"])
    jt = "JOB_TRF_OBLIGACIONES_ANX2"
    ct = cols_de(pn_(jt, "V0S2P3"))
    chk("T31 TRF: salida 75 columnas (52+23) sin repetidos", len(ct) == 75 and len(set(ct)) == 75, str(len(ct)))
    j_ = stg(jt, "V0S2")
    chk("T32 TRF: llave NRO_PRODUCTO = NUM_PRODUCTO, hash y orden en ambas entradas",
        prop(j_, "KeyLeft") == "NRO_PRODUCTO" and prop(j_, "KeyRight") == "NUM_PRODUCTO"
        and prop(pn_(jt, "V0S2P1"), "PartitionType") == "Hash" and prop(pn_(jt, "V0S2P2"), "PartitionType") == "Hash"
        and prop(pn_(jt, "V0S2P1"), "SortKey") == "NRO_PRODUCTO" and prop(pn_(jt, "V0S2P2"), "SortKey") == "NUM_PRODUCTO")
    chk("T33 TRF: entradas = columnas de DS_EXT_ODS/MDM y salida = 52+23 en ese orden",
        cols_de(pn_(jt, "V0S0P1")) == co and cols_de(pn_(jt, "V0S1P1")) == cm and ct == co + cm)
    sj = "SEQ_ANEXO_2"
    acts = {prop(s[0], "JobName"): k for k, s in jobs[sj][1].items() if re.fullmatch(r"V0S\d+", k) and prop(s[0], "JobName")}
    chk("T34 SEQ: ejecuta los tres jobs de Kora", set(acts) == set(esperados[:3]), ",".join(acts))
    chk("T35 SEQ: extracciones sin entrada; cruce solo tras Sequencer All con ambos OK",
        prop(stg(sj, "V0S0"), "InputPins") == "" and prop(stg(sj, "V0S1"), "InputPins") == ""
        and prop(stg(sj, "V0S3"), "Mode") == "All" and prop(stg(sj, "V0S3"), "InputPins") == "V0S3P1|V0S3P2"
        and prop(stg(sj, "V0S2"), "InputPins") == "V0S2P1"
        and "RUNOK" in prop(pn_(sj, "V0S0P1"), "Expression") and "RUNOK" in prop(pn_(sj, "V0S1P1"), "Expression"))
    chk("T36 SEQ: parametros pasados a cada job existen en el job llamado y en el secuenciador",
        all(all(pair.split("=")[0] in prop(jobs[n][1]["ROOT"][0], "ParameterNames").split(",") and pair.split("=")[1] in prop(jobs[sj][1]["ROOT"][0], "ParameterNames").split(",")
                for pair in prop(jobs[sj][1][acts[n]][0], "ParameterValues").split(","))
            for n in esperados[:3]))

    fallos = 0
    for n, o, d in res:
        print(("OK    " if o else "FALLA ") + n + (f"  [{d}]" if d else "")); fallos += (not o)
    print(f"\nResumen: {len(res)-fallos}/{len(res)} chequeos OK. Validacion estructural; NO importado ni ejecutado en DataStage.")
    return 1 if fallos else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
