#!/usr/bin/env python3
"""Validacion ESTRUCTURAL del DSX de SF-044 (NO lo importa ni lo ejecuta en DataStage).
Uso: python3 tools/validar_dsx.py archivo.dsx   -> imprime cada chequeo; sale con 1 si alguno falla."""
import re, sys

FUENTES = ["BANKTRADE", "SARC", "FLEXCUBE"]
PSET = {"BANKTRADE": "PSET_ADMTRADE", "SARC": "PSET_ADMSARC", "FLEXCUBE": "PSET_ADMFCPGG"}

def g(r, k):
    m = re.search(r'^\s+' + k + r' "([^"]*)"', r, re.M)
    return m.group(1) if m else None

def main(path):
    txt = open(path, encoding="cp1252").read()
    res = []
    def chk(n, ok, d=""): res.append((n, bool(ok), d))

    chk("T01 cabecera BEGIN/END HEADER", "BEGIN HEADER" in txt and "END HEADER" in txt)
    chk("T02 ToolVersion 8 y ServerVersion 11.7.x", 'ToolVersion "8"' in txt and re.search(r'ServerVersion "11\.7\.\d+\.\d+"', txt))
    stack, ok, det = [], True, ""
    for i, l in enumerate(txt.split("\n"), 1):
        s = l.strip()
        m = re.match(r"BEGIN (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m: stack.append(m.group(1)); continue
        m = re.match(r"END (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m:
            if not stack or stack[-1] != m.group(1): ok, det = False, f"cierre inesperado linea {i}"; break
            stack.pop()
    if stack and ok: ok, det = False, "bloque sin cerrar"
    chk("T03 BEGIN/END balanceados y anidados", ok, det)

    jobs = re.findall(r"BEGIN DSJOB\n(.*?)\nEND DSJOB", txt, re.S)
    ids = [re.search(r'Identifier "([^"]+)"', j).group(1) for j in jobs]
    esperados = [f"JOB_EXT_{f}_SOST" for f in FUENTES] + ["JOB_TRF_OBLIGACIONES_SOST", "SEQ_REPORTE_SOSTENIBILIDAD"]
    chk("T04 identificadores de job unicos", len(ids) == len(set(ids)), ",".join(ids))
    chk("T05 existen los 5 jobs esperados (3 extracciones, consolidacion, secuenciador)", sorted(ids) == sorted(esperados), ",".join(ids))

    keys = ["T06", "T07", "T08", "T09", "T10", "T11", "T12", "T13", "T14", "T15", "T16", "T17", "T18"]
    okk = {k: True for k in keys}; dd = {k: "" for k in keys}
    def bad(k, m): okk[k] = False; dd[k] += m + " "
    for j in jobs:
        jn = re.search(r'Identifier "([^"]+)"', j).group(1)
        recs = re.findall(r"BEGIN DSRECORD\n(.*?)\n   END DSRECORD", j, re.S)
        info = {}
        for r in recs: info.setdefault(g(r, "Identifier"), []).append(r)
        for k, v in info.items():
            if len(v) > 1: bad("T06", f"{jn}:{k} repetido")
        if "ROOT" not in info or "V0" not in info or g(info["ROOT"][0], "Name") != jn: bad("T07", jn)
        root = info["ROOT"][0]
        stages = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+", k)}
        pins = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+P\d+", k)}
        names = [g(s, "Name") for s in stages.values()]
        if len(names) != len(set(names)): bad("T06", f"{jn} nombres de etapa repetidos")
        for sid, r in stages.items():
            for campo in ("InputPins", "OutputPins"):
                for p in [x for x in (g(r, campo) or "").split("|") if x]:
                    if p not in pins or not p.startswith(sid + "P"): bad("T08", f"{jn}:{sid}->{p}")
            if not any(p.startswith(sid + "P") for p in pins): bad("T08", f"{jn}:{sid} sin pines")
        for pid, r in pins.items():
            pr = g(r, "Partner")
            st, pp = pr.split("|")
            if st not in stages or pp not in pins: bad("T09", f"{jn}:{pid}->{pr}"); continue
            if g(pins[pp], "Partner") != f"{pid[:pid.index('P')]}|{pid}": bad("T09", f"{jn}:{pid} asimetrico")
            if g(r, "Name") != g(pins[pp], "Name") and not jn.startswith("SEQ_"): bad("T10", f"{jn}:{pid} nombre de enlace distinto")
            # cada enlace tiene un extremo in y otro out
            sa, sb = pid[:pid.index("P")], st
            ina = pid in (g(stages[sa], "InputPins") or "").split("|")
            outb = pp in (g(stages[sb], "OutputPins") or "").split("|")
            if ina == (pp in (g(stages[sb], "InputPins") or "").split("|")): bad("T10", f"{jn}:{pid} direcciones incompatibles")
        # parametros
        pn = (g(root, "ParameterNames") or "").split(","); pd = (g(root, "ParameterDefaults") or "").split(",")
        pt = (g(root, "ParameterTypes") or "").split(",")
        if not (len(pn) == len(pd) == len(pt)): bad("T11", f"{jn} param/default/tipo")
        # toda referencia #PSET_X.VAR# o #PSET_X# usa un PSET declarado
        for m in re.findall(r"#(PSET_[A-Z]+)[.#]", j):
            if m not in pn: bad("T12", f"{jn}:{m} sin declarar")
        # RF-06: si hay columnas, varchar(80) (SqlType 12, precision 80)
        for sub in re.findall(r"BEGIN DSSUBRECORD\n(.*?)\n      END DSSUBRECORD", j, re.S):
            if g(sub, "SqlType") != "12" or g(sub, "Precision") != "80": bad("T13", f"{jn}:{g(sub,'Name')} no es varchar(80)")
        # reglas por tipo de job
        m = re.fullmatch(r"JOB_EXT_(\w+)_SOST", jn)
        if m:
            f = m.group(1)
            ora = [r for r in stages.values() if g(r, "Name") == f"ORA_EXT_{f}_SOST"]
            ds = [r for r in stages.values() if g(r, "Name") == f"DS_EXT_{f}_SOST"]
            lnk = [r for r in pins.values() if g(r, "Name") == f"LNK_ORA_DS_{f}_SOST"]
            if not (len(ora) == 1 and len(ds) == 1 and len(lnk) == 2): bad("T14", f"{jn} etapas/enlace Kora")
            else:
                pset = PSET[f]; pref = "ODBC" if f == "SARC" else "ORA"; sfx = pset.replace("PSET_", "")
                if g(ora[0], "Server") != f"#{pset}.$VAG_{pref}_URI_{sfx}#" or g(ora[0], "Username") != f"#{pset}.$VAG_{pref}_USU_{sfx}#" \
                   or g(ora[0], "Password") != f"#{pset}.$VAG_{pref}_PASS_{sfx}#": bad("T15", f"{jn} conexion distinta a Kora")
                if g(ds[0], "File") != f"#PSET_RUTAS.VAG_RUTA_DATASET#DS_EXT_{f}_SOST": bad("T16", f"{jn} ruta dataset")
                if not (g(ora[0], "SelectStatement") or "").startswith("PENDIENTE_KORA"): bad("T17", f"{jn} consulta no marcada pendiente")
            if sorted(pn) != sorted([PSET[f], "PSET_RUTAS"]): bad("T11", f"{jn} PSET de fuente + PSET_RUTAS")
        if jn == "JOB_TRF_OBLIGACIONES_SOST":
            fn = [r for r in stages.values() if g(r, "Name") == "FN_OBLIGACIONES_SOST"]
            ins = [p for p in (g(fn[0], "InputPins") or "").split("|") if p] if fn else []
            fuentes_in = sorted(re.sub(r"^DS_EXT_|_SOST$", "", g(s, "Name")) for s in stages.values() if (g(s, "Name") or "").startswith("DS_EXT_"))
            if not (fn and len(ins) == 3 and fuentes_in == sorted(FUENTES)): bad("T14", "union con 3 entradas DS_EXT_*")
            if not any(g(r, "Name") == "DS_OBLIGACIONES_SOST" for r in stages.values()) or \
               not any(g(r, "Name") == "LNK_FN_DS_OBLIGACIONES_SOST" for r in pins.values()): bad("T14", "salida final")
            if re.search(r'^\s+FunnelType "', j, re.M): bad("T17", "FunnelType fijado sin especificacion en Kora")
        if jn == "SEQ_REPORTE_SOSTENIBILIDAD":
            acts = {g(s, "Name"): s for s in stages.values() if g(s, "StageType") == "JobActivity"}
            if sorted(a[4:] for a in acts) != sorted(esperados[:4]): bad("T18", "actividades no cubren los 4 jobs")
            for a in acts.values():
                if g(a, "JobName") not in ids: bad("T18", f"{g(a,'JobName')} no existe en el DSX")
            # la consolidacion depende solo del sequencer y este de las 3 extracciones
            seq = [s for s in stages.values() if g(s, "StageType") == "Sequencer"]
            if len(seq) != 1: bad("T18", "falta Sequencer")
            else:
                sid = g(seq[0], "Identifier")
                srcs = [g(pins[p], "Partner").split("|")[0] for p in g(seq[0], "InputPins").split("|")]
                nombres = sorted(g(stages[x], "Name") if x in stages else "?" for x in srcs)
                if nombres != sorted(f"ACT_JOB_EXT_{f}_SOST" for f in FUENTES): bad("T18", "sequencer no espera las 3 extracciones")
                trf = acts["ACT_JOB_TRF_OBLIGACIONES_SOST"]
                tin = [g(pins[p], "Partner").split("|")[0] for p in g(trf, "InputPins").split("|") if p in pins]
                if tin != [sid]: bad("T18", "consolidacion no depende solo del sequencer")
            if "Terminator" not in [g(s, "StageType") for s in stages.values()] or "ExceptionHandler" not in [g(s, "StageType") for s in stages.values()]:
                bad("T18", "falta manejo de errores")
            if sorted(pn) != sorted(["PSET_ADMTRADE", "PSET_ADMSARC", "PSET_ADMFCPGG", "PSET_RUTAS"]): bad("T11", "PSET del secuenciador")
    nom = {
        "T06": "T06 identificadores de registro y nombres de etapa unicos por job",
        "T07": "T07 ROOT y V0 presentes; Name de ROOT = Identifier del job",
        "T08": "T08 InputPins/OutputPins existen y toda etapa tiene pin",
        "T09": "T09 cada enlace tiene las dos etapas y el Partner es simetrico",
        "T10": "T10 mismo nombre de enlace en ambos extremos y direcciones coherentes",
        "T11": "T11 parametros/defaults/tipos consistentes; PSET de fuente + PSET_RUTAS segun RF-05",
        "T12": "T12 todo #PSET_X...# usado esta declarado como parametro",
        "T13": "T13 RF-06: columnas definidas (si las hay) son varchar(80)",
        "T14": "T14 nombres y estructura segun estandar de Kora (etapa, enlace, dataset, union)",
        "T15": "T15 servidor/usuario/contrasena de cada etapa = texto de Kora",
        "T16": "T16 dataset en #PSET_RUTAS.VAG_RUTA_DATASET# + nombre",
        "T17": "T17 nada inventado: consulta marcada PENDIENTE_KORA y sin modo de union fijado",
        "T18": "T18 secuenciador: 4 actividades, consolidacion tras las 3 extracciones, manejo de errores",
    }
    for k in keys: chk(nom[k], okk[k], dd[k].strip())
    fallos = 0
    for n, o, d in res:
        print(("OK    " if o else "FALLA ") + n + (f"  [{d}]" if d else "")); fallos += (not o)
    print(f"\nResumen: {len(res)-fallos}/{len(res)} chequeos OK. Validacion estructural; NO importado ni ejecutado en DataStage.")
    return 1 if fallos else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
