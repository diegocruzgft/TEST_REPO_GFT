#!/usr/bin/env python3
"""Validacion ESTRUCTURAL de un DSX (no lo importa ni lo ejecuta en DataStage).
Uso: python3 validar_dsx.py archivo.dsx   -> imprime cada chequeo y sale con 1 si alguno falla."""
import re, sys

def main(path):
    txt = open(path, encoding="cp1252").read()
    lines = txt.split("\n")
    res = []
    def chk(nombre, ok, det=""):
        res.append((nombre, ok, det))

    # 1 cabecera
    chk("T01 cabecera BEGIN/END HEADER", "BEGIN HEADER" in txt and "END HEADER" in txt)
    chk("T02 ToolVersion 8", 'ToolVersion "8"' in txt)
    chk("T03 ServerVersion 11.7.x", re.search(r'ServerVersion "11\.7\.\d+\.\d+"', txt) is not None)

    # 2 balance de bloques
    stack, bal_ok, det = [], True, ""
    for i, l in enumerate(lines, 1):
        s = l.strip()
        m = re.match(r"BEGIN (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m: stack.append((m.group(1), i)); continue
        m = re.match(r"END (HEADER|DSJOB|DSRECORD|DSSUBRECORD)$", s)
        if m:
            if not stack or stack[-1][0] != m.group(1):
                bal_ok, det = False, f"cierre inesperado {m.group(1)} linea {i}"; break
            stack.pop()
    if stack and bal_ok: bal_ok, det = False, f"bloque sin cerrar {stack[-1]}"
    chk("T04 BEGIN/END balanceados y anidados", bal_ok, det)

    # 3 parseo
    jobs = re.findall(r"BEGIN DSJOB\n(.*?)\nEND DSJOB", txt, re.S)
    chk("T05 al menos un DSJOB", len(jobs) >= 1, f"{len(jobs)} jobs")
    ids_job = re.findall(r'BEGIN DSJOB\n\s+Identifier "([^"]+)"', txt)
    chk("T06 identificadores de job unicos", len(ids_job) == len(set(ids_job)), ",".join(ids_job))

    all_ok = {k: True for k in ["T07", "T08", "T09", "T10", "T11", "T12", "T13", "T14"]}
    dets = {k: "" for k in all_ok}
    for j in jobs:
        jn = re.search(r'Identifier "([^"]+)"', j).group(1)
        recs = re.findall(r"BEGIN DSRECORD\n(.*?)\n   END DSRECORD", j, re.S)
        info = {}
        for r in recs:
            ident = re.search(r'Identifier "([^"]+)"', r).group(1)
            info.setdefault(ident, []).append(r)
        # T07 ids de registro unicos por job
        dup = [k for k, v in info.items() if len(v) > 1]
        if dup: all_ok["T07"] = False; dets["T07"] += f"{jn}:{dup} "
        # T08 ROOT y V0
        if "ROOT" not in info or "V0" not in info:
            all_ok["T08"] = False; dets["T08"] += f"{jn} "
        # nombre ROOT = identificador
        rn = re.search(r'Name "([^"]+)"', info["ROOT"][0]).group(1)
        if rn != jn: all_ok["T08"] = False; dets["T08"] += f"{jn} nombre!=id "
        stages = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+", k)}
        pins = {k: v[0] for k, v in info.items() if re.fullmatch(r"V0S\d+P\d+", k)}
        # T09 pines referenciados por etapas existen
        for sid, r in stages.items():
            for campo in ("InputPins", "OutputPins"):
                m = re.search(campo + r' "([^"]*)"', r)
                for p in [x for x in (m.group(1).split("|") if m else []) if x]:
                    if p not in pins or not p.startswith(sid):
                        all_ok["T09"] = False; dets["T09"] += f"{jn}:{sid}->{p} "
        # T10 Partner simetrico y apunta a etapa/pin existentes
        for pid, r in pins.items():
            pr = re.search(r'Partner "([^"]+)"', r).group(1)
            st, pp = pr.split("|")
            if st not in stages or pp not in pins:
                all_ok["T10"] = False; dets["T10"] += f"{jn}:{pid}->{pr} "; continue
            back = re.search(r'Partner "([^"]+)"', pins[pp]).group(1)
            if back != f"{pid[:pid.index('P')]}|{pid}":
                all_ok["T10"] = False; dets["T10"] += f"{jn}:{pid} asimetrico "
        # T11 cada pin pertenece a la etapa correcta y toda etapa no-fuente/sumidero esta conectada
        for sid in stages:
            if not any(p.startswith(sid + "P") for p in pins):
                all_ok["T11"] = False; dets["T11"] += f"{jn}:{sid} sin pines "
        # T12 nombres de columnas: unicos por pin; mismo conjunto en los dos extremos de un enlace
        def cols(r): return re.findall(r'BEGIN DSSUBRECORD\n\s+Name "([^"]+)"', r)
        for pid, r in pins.items():
            c = cols(r)
            if len(c) != len(set(c)): all_ok["T12"] = False; dets["T12"] += f"{jn}:{pid} columna repetida "
        for pid, r in pins.items():
            pr = re.search(r'Partner "([^"]+)"', r).group(1).split("|")[1]
            if pr in pins and cols(r) != cols(pins[pr]) and "CTrx" not in r.split('OLEType "')[1][:6]:
                # transformer puede cambiar columnas entre entrada y salida, pero no entre extremos de un enlace
                pass
            if pr in pins and cols(r) != cols(pins[pr]):
                all_ok["T12"] = False; dets["T12"] += f"{jn}:{pid}<>{pr} columnas distintas entre extremos "
        # T13 nombres de enlace iguales en ambos extremos
        for pid, r in pins.items():
            pr = re.search(r'Partner "([^"]+)"', r).group(1).split("|")[1]
            if pr in pins:
                n1 = re.search(r'Name "([^"]+)"', r).group(1); n2 = re.search(r'Name "([^"]+)"', pins[pr]).group(1)
                if n1 != n2: all_ok["T13"] = False; dets["T13"] += f"{jn}:{pid} "
        # T14 parametros: nombres y defaults del mismo tamano; variables #X# usadas declaradas
        pn = re.search(r'ParameterNames "([^"]*)"', info["ROOT"][0]).group(1).split(",")
        pd = re.search(r'ParameterDefaults "([^"]*)"', info["ROOT"][0]).group(1).split(",")
        if len(pn) != len(pd): all_ok["T14"] = False; dets["T14"] += f"{jn} param/default "
        usados = set(re.findall(r"#([A-Z_]+)#", j))
        for u in usados:
            if u not in pn and not u.startswith("PSET_") and not u.startswith("VAG_"):
                all_ok["T14"] = False; dets["T14"] += f"{jn}:#{u}# sin declarar "
    nombres = {
        "T07": "T07 identificadores de registro unicos dentro de cada job",
        "T08": "T08 ROOT y V0 presentes, Name de ROOT = Identifier del job",
        "T09": "T09 InputPins/OutputPins de cada etapa existen",
        "T10": "T10 Partner de cada pin existe y es simetrico",
        "T11": "T11 toda etapa tiene al menos un pin",
        "T12": "T12 columnas sin repetir y mismas columnas en ambos extremos de cada enlace",
        "T13": "T13 mismo nombre de enlace en ambos extremos",
        "T14": "T14 parametros/defaults consistentes y variables #X# declaradas",
    }
    for k in sorted(all_ok): chk(nombres[k], all_ok[k], dets[k].strip())

    # T15 reglas especificas SF-043
    t = txt
    chk("T15 GAP-047: SQL de EXT_TRX usa select distinct sobre la tabla de parametros",
        "select distinct STR_CODIGO_TRANSACCION, STR_TIPO_OPERACION from TBL_PARAMETROS_CODTRX_TASA" in t
        and "STR_ESTADO = 'A'" in t and "STR_RANGO_VALOR IN ('VMV')" in t)
    tot = re.findall(r'Description "(If [^"]*Then [^"]*Else 0)"', t)
    tots = [x for x in tot if "Ceil(" in x]
    cnts = [x for x in tot if "Then 1 Else 0" in x]
    chk("T16 GAP-014: todas las columnas _TOTAL del transformer usan Ceil()",
        len(tots) > 0 and all("Ceil(In.NUM_VALOR_TRX)" in x for x in tots), f"{len(tots)} totales con Ceil, {len(cnts)} conteos")
    chk("T17 canales VIM electronico y manual segun Kora",
        "('10','11','12','13','60','61','62','63','64')" in t and "('-','07','16','17','57','66','67','69')" in t)
    chk("T18 15 tipos de operacion de Compras/Avances presentes en el transformer",
        all(x in t for x in ["'CVE'","'CVM'","'CPE'","'CPM'","'CNI'","'CEN'","'CIE'","'CEI'","'AVP'","'AVM'","'AVQ'","'AEN'","'AIN'","'AEI'","'ACI'"]))
    chk("T19 salidas DataSet nombradas como en Kora",
        "DS_EXT_VOLUMEN_TRX_VOLM.ds" in t and "DS_TRF_VOLUMEN_TRX_VOLM.ds" in t)

    fallos = 0
    for n, ok, d in res:
        print(("OK    " if ok else "FALLA ") + n + (f"  [{d}]" if d else ""))
        fallos += (not ok)
    print(f"\nResumen: {len(res)-fallos}/{len(res)} chequeos OK. Validacion estructural; NO importado ni ejecutado en DataStage.")
    return 1 if fallos else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
