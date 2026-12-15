#!/usr/bin/env python3
"""Pruebas de logica sobre el texto REAL del DSX (emulacion en Python/SQLite; no es DataStage ni Oracle).
Uso: python3 pruebas_logica.py archivo.dsx"""
import re, sys, math, sqlite3

full = open(sys.argv[1], encoding="cp1252").read()
def job_txt(n): return re.search(r'BEGIN DSJOB\n\s+Identifier "%s".*?\nEND DSJOB' % n, full, re.S).group(0)
txt = job_txt("JOB_TRF_VOLUMEN_TRX_VOLM")
res = []
def t(n, ok, d=""): res.append((n, ok, d)); print(("OK    " if ok else "FALLA ") + n + (f" [{d}]" if d else ""))

der = dict(re.findall(r'Name "([A-Z_]+_(?:CONTEO|TOTAL))"\n\s+Description "(If [^"]*)"', txt))
def ev(expr, row):
    cond, rest = expr[3:].split(" Then ", 1)
    a, b = rest.split(" Else ", 1)
    py = lambda s: (s.replace(" And ", " and ").replace(" Or ", " or ").replace(" <> ", " != ")
                    .replace("Ceil(", "math.ceil(").replace("In.", "r_"))
    pc = re.sub(r"(?<![<>!=])=(?!=)", "==", py(cond))
    pc = re.sub(r" In \(", " in (", pc)
    env = {"math": math}; env.update({"r_" + k: v for k, v in row.items()})
    return eval(py(a), env) if eval(pc, env) else eval(py(b), env)

def fila(tipo, valor, canal="-", plan=0): return dict(STR_TIPO_OPERACION=tipo, NUM_VALOR_TRX=valor, STR_CANAL_TRX=canal, NUM_PLAN_TRX=plan)

t("P01 derivaciones leidas del DSX (26 metricas x 2)", len(der) == 52, str(len(der)))
t("P02 CVM suma en FACT_COMP_MANUAL y no en FACT_COMP_ELECTR", ev(der["FACT_COMP_MANUAL_CONTEO"], fila("CVM", 100)) == 1 and ev(der["FACT_COMP_ELECTR_CONTEO"], fila("CVM", 100)) == 0)
t("P03 GAP-014 redondeo hacia arriba 100.01 -> 101", ev(der["FACT_COMP_MANUAL_TOTAL"], fila("CVM", 100.01)) == 101)
t("P04 GAP-014 valor entero no cambia 100.00 -> 100", ev(der["FACT_COMP_MANUAL_TOTAL"], fila("CVM", 100.0)) == 100)
t("P05 GAP-014 negativo -100.5 -> -100 (Ceil hacia +infinito; tratamiento de reversos NO definido por funcional)", ev(der["FACT_COMP_MANUAL_TOTAL"], fila("CVM", -100.5)) == -100)
t("P06 VIM canal 10 -> IMPU_ELECTR, no manual", ev(der["FACT_IMPU_ELECTR_CONTEO"], fila("VIM", 5, "10")) == 1 and ev(der["FACT_IMPU_MANUAL_CONTEO"], fila("VIM", 5, "10")) == 0)
t("P07 VIM canal 07 -> IMPU_MANUAL", ev(der["FACT_IMPU_MANUAL_CONTEO"], fila("VIM", 5, "07")) == 1)
t("P08 VIM canal 7 o vacio se descarta (riesgo conocido, sin cambio)", ev(der["FACT_IMPU_MANUAL_CONTEO"], fila("VIM", 5, "7")) == 0 and ev(der["FACT_IMPU_ELECTR_CONTEO"], fila("VIM", 5, "")) == 0)
t("P09 AVP alimenta FACT_AVAN_ATMPROPIO e INTX_AVAN_PROPIO_ELECTR (hecho GAP-015)", ev(der["FACT_AVAN_ATMPROPIO_CONTEO"], fila("AVP", 1)) == 1 and ev(der["INTX_AVAN_PROPIO_ELECTR_CONTEO"], fila("AVP", 1)) == 1)
t("P10 CIM plan 10500 -> INTERESMORA; otro plan -> INTERESCTE; 10501 no es corriente", ev(der["INTERESMORA_CONTEO"], fila("CIM", 1, plan=10500)) == 1 and ev(der["INTERESCTE_CONTEO"], fila("CIM", 1, plan=999)) == 1 and ev(der["INTERESCTE_CONTEO"], fila("CIM", 1, plan=10501)) == 0)
t("P11 tipo no listado no alimenta ninguna metrica", all(ev(der[k], fila("ZZZ", 50)) == 0 for k in der))

sql = re.search(r'SelectStatement "([^"]+)"', job_txt("JOB_EXT_VOLUMEN_TRX_VOLM")).group(1).replace("#VAP_ETL_FECHA_ULT_CORTE#", "20260930")
def montar(param_rows):
    c = sqlite3.connect(":memory:"); c.create_function("TO_NUMBER", 1, lambda x: int(x))
    c.executescript("""create table FCT_TRX_MONETARIA(NUM_DIM_CUENTA_TC_SK,NUM_VALOR_TRX,STR_NUM_REFERENCIA,STR_NUM_TARJETA,STR_CANAL_TRX,NUM_PLAN_TRX,NUM_DIM_TIPO_TRANSACCION_SK,NUM_DIM_TIEMPO_APLCCNTRX_SK);
    create table DIM_TIPO_TRANSACCION(NUM_DIM_TIPO_TRANSACCION_SK,NUM_DIM_TTR_TIPO_TRANSACCIO_NK,NUM_DIM_TTR_MODULO_LOGICO_NK);
    create table DIM_TIEMPO(NUM_DIM_TIEMPO_SK,NUM_DIM_TIE_MES_NK);
    create table TBL_PARAMETROS_CODTRX_TASA(STR_CODIGO_TRANSACCION,STR_ESTADO,STR_RANGO_VALOR,STR_TIPO_OPERACION);""")
    c.execute("insert into DIM_TIEMPO values (1,202609),(2,202608)")
    c.execute("insert into DIM_TIPO_TRANSACCION values (10,2025,1),(11,8211,1)")
    c.execute("insert into FCT_TRX_MONETARIA values (1,100.5,'R1','4111111111111111','10',0,10,1)")
    c.execute("insert into FCT_TRX_MONETARIA values (2,200,'R2','4111111111111112','07',0,11,1)")
    c.execute("insert into FCT_TRX_MONETARIA values (3,999,'R3','4111','07',0,10,2)")
    c.executemany("insert into TBL_PARAMETROS_CODTRX_TASA values (?,?,?,?)", param_rows)
    return c
dup = [("2025","A","VMV","VIM"), ("2025","A","VMV","VIM"), ("8211","A","VMV","CPE"), ("2333","I","VMV","VIM")]
c = montar(dup)
n = c.execute(sql).fetchall()
t("P12 GAP-047 parametro duplicado (2025 x2): el SQL del DSX devuelve 2 filas, una por transaccion del mes", len(n) == 2, str(len(n)))
t("P13 inactivos (estado I) y otros meses quedan fuera (cuenta 3 de agosto no aparece)", sorted(r[0] for r in n) == [1, 2])
sin = sql.replace("select distinct STR_CODIGO_TRANSACCION", "select STR_CODIGO_TRANSACCION")
t("P14 control negativo: sin DISTINCT la misma tabla duplica (3 filas); la prueba detecta el defecto", len(c.execute(sin).fetchall()) == 3)
r15 = montar([("2025","A","VMV","VIM"), ("2025","A","VMV","CVM")]).execute(sql).fetchall()
t("P15 LIMITE documentado: un codigo activo con dos tipos de operacion distintos sigue duplicando con DISTINCT (Kora solo especifica DISTINCT)", len(r15) == 2, str(len(r15)))
f = sum(1 for _, ok, _ in res if not ok)
print(f"\nResumen: {len(res)-f}/{len(res)} pruebas OK (emulacion; NO es DataStage ni Oracle).")
sys.exit(1 if f else 0)
