#!/usr/bin/env python3
"""Pruebas automaticas SF-043 (Volumen Mensual VISA) sobre el TEXTO de los DSX generados.
Ejecutar: python3 -m unittest discover -s tests
NO son pruebas en DataStage ni Oracle: la logica se emula en Python/SQLite sobre las expresiones tomadas del propio DSX."""
import math
import os
import re
import sqlite3
import sys
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VISA = os.path.join(RAIZ, "datastage", "VOLUMEN_VISA")
sys.path.insert(0, os.path.join(VISA, "herramientas"))
import generar_dsx          # noqa: E402
import validar_dsx as V     # noqa: E402

def leer(n): return open(os.path.join(VISA, n), encoding="cp1252").read()
JOBS_TXT = leer("VOLUMEN_MENSUAL_VISA_SF043.dsx")
PSETS_TXT = leer("VOLUMEN_VISA_PSETS.dsx")

def job_txt(txt, n): return re.search(r'BEGIN DSJOB\n\s+Identifier "%s".*?\nEND DSJOB' % n, txt, re.S).group(0)

def fallan(txt, psets=PSETS_TXT):
    """ids de los chequeos que fallan"""
    return set(i for i, _, ok, _ in V.validar(txt, psets) if not ok)

def cambiar(txt, job, viejo, nuevo, veces=1):
    """copia dañada: reemplaza `viejo` por `nuevo` solo dentro de `job`"""
    bloque = job_txt(txt, job)
    assert viejo in bloque, "la mutacion no aplica: %r" % viejo
    return txt.replace(bloque, bloque.replace(viejo, nuevo, veces))


class T01_Estructura(unittest.TestCase):
    def test_validador_pasa_todos_los_chequeos(self):
        malos = [(i, d) for i, _, ok, d in V.validar(JOBS_TXT, PSETS_TXT) if not ok]
        self.assertEqual(malos, [])

    def test_32_objetos_30_jobs_y_2_secuencias(self):
        j = V.parsear(JOBS_TXT)
        self.assertEqual(len(j), 32)
        self.assertEqual(len([x for x in j.values() if x["tipo"] == "3"]), 30)
        self.assertEqual(sorted(n for n, x in j.items() if x["tipo"] == "2"), ["SEQ_LOD_VOLUMEN_MENSUAL", "SEQ_PPAL_VOLUMEN_MENSUAL"])
        self.assertEqual((len(V.EXT), len(V.TRF), len(V.LOD)), (14, 15, 1))
        self.assertEqual(set(j), set(V.EXT + V.TRF + V.LOD + V.SEQS))

    def test_nombres_originales_de_etapas_y_archivos_de_kora(self):
        for esperado in ["JOB_EXT_VOLUMEN_TRX_VOLM", "TFM_CLASIFICA_TRX", "DS_TRF_VOLUMEN_VISA_01_VOLM.ds", "DS_TRF_VOLUMEN_VISA_ANT4_VOLM_03.ds",
                         "JN_CPLA_VOLSALD", "JN_VOLTRX_VOLSALD", "JN_VOLAUT_VOLTRX", "JN_VOLCNT_VOLAUT", "JN_CNTPLA_PLAEMI", "JN_CNTPLA", "JN_CNTPLA_CAN",
                         "PVT_GRUPOS_VOLM", "TRF_NOM_VOLM", "SF_TRF_VOLUMEN_VISA_VISTA_VOLM.txt", "SF_VOLUMEN_MENSUAL_VOLM.txt",
                         "EXH_CAPTURA_EXCEPCION", "TEA_JOB_LOD_VOLUMEN_MENSUAL", "SEQ_INI_1", "SEQ_INI_3", "SEQ_FIN_1"]:
            self.assertIn(esperado, JOBS_TXT, esperado)

    def test_secuencias_y_ordenes_de_ejecucion(self):
        j = V.parsear(JOBS_TXT)
        act = V._actividades(j["SEQ_PPAL_VOLUMEN_MENSUAL"])
        self.assertEqual(len([a for a in act.values() if a["p"]["ActivityKind"] == "job"]), 30)
        # la consolidacion corre despues de los sincronizadores finales y antes de la carga
        self.assertIn("CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL", act["SEQ_FIN_3"]["p"]["Triggers"])
        self.assertIn("SEQ_LOD_VOLUMEN_MENSUAL", act["CMD_CONSOLIDA_SF_VOLUMEN_MENSUAL"]["p"]["Triggers"])

    def test_parameter_sets_en_dsx_aparte_con_defaults_vacios(self):
        self.assertNotIn("BEGIN DSJOB", PSETS_TXT)
        self.assertNotIn("BEGIN DSPARAMETERSET", JOBS_TXT)
        self.assertEqual(PSETS_TXT.count("BEGIN DSPARAMETERSET"), 2)
        self.assertIn('ParameterDefaults ""', PSETS_TXT)

    def test_el_dsx_committeado_es_el_que_genera_el_generador(self):
        jobs, psets = generar_dsx.generar()
        self.assertEqual(jobs, JOBS_TXT)
        self.assertEqual(psets, PSETS_TXT)


class T02_Negativas(unittest.TestCase):
    """Copias dañadas a proposito: el validador DEBE rechazarlas (falla el chequeo indicado)."""
    def test_base_sin_daño_pasa(self):
        self.assertEqual(fallan(JOBS_TXT), set())

    def test_falta_un_job(self):
        b = job_txt(JOBS_TXT, "JOB_TRF_VOLUMEN_AUT_VOLM")
        self.assertIn("T20", fallan(JOBS_TXT.replace(b + "\n", "")))

    def test_falta_una_secuencia(self):
        b = job_txt(JOBS_TXT, "SEQ_LOD_VOLUMEN_MENSUAL")
        self.assertIn("T20", fallan(JOBS_TXT.replace(b + "\n", "")))

    def test_partner_roto(self):
        self.assertIn("T10", fallan(cambiar(JOBS_TXT, "JOB_LOD_VOLUMEN_MENSUAL", 'Partner "V0S1|V0S1P1"', 'Partner "V0S1|V0S1P9"')))

    def test_bloque_sin_cerrar(self):
        txt = JOBS_TXT.replace("   END DSRECORD\n", "", 1)
        self.assertIn("T04", fallan(txt))

    def test_columna_distinta_entre_extremos(self):
        b = job_txt(JOBS_TXT, "JOB_EXT_FECHA_ULT_CORTE_VOLM")
        self.assertIn("T12", fallan(JOBS_TXT.replace(b, b.replace('Name "FECHA"', 'Name "FECHA_X"', 1))))

    def test_parametro_sin_declarar(self):
        txt = cambiar(JOBS_TXT, "JOB_EXT_VOLUMEN_AUT_VOLM", 'ParameterNames "PSET_ADMODS,VAP_ETL_FECHA_ULT_CORTE"', 'ParameterNames "PSET_ADMODS"')
        self.assertIn("T14", fallan(txt))

    def test_pset_sin_declarar_en_el_job(self):
        txt = cambiar(JOBS_TXT, "JOB_EXT_VOLUMEN_AUT_VOLM", 'ParameterNames "PSET_ADMODS,', 'ParameterNames "')
        self.assertIn("T14b", fallan(txt))

    def test_sin_distinct_047(self):
        txt = cambiar(JOBS_TXT, "JOB_EXT_VOLUMEN_TRX_VOLM", "select distinct STR_CODIGO", "select STR_CODIGO")
        self.assertIn("T30", fallan(txt))

    def test_sin_filtro_de_fecha_017(self):
        txt = cambiar(JOBS_TXT, "JOB_TRF_VOLUMEN_VISA_VOLM_01", 'Where "DTM_FCHA_CORTE = ', 'Wher_ "DTM_FCHA_CORTE = ')
        self.assertIn("T31", fallan(txt))

    def test_inner_join_en_ant4_03_018(self):
        txt = cambiar(JOBS_TXT, "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03", 'JoinType "leftouterjoin"', 'JoinType "innerjoin"')
        self.assertIn("T32", fallan(txt))

    def test_sin_salida_de_excepciones_018(self):
        txt = cambiar(JOBS_TXT, "JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03", "LNK_EXC_BIN_SIN_CRUCE", "LNK_OTRO", 2)
        self.assertIn("T33", fallan(txt))

    def test_total_sin_redondeo_014(self):
        txt = cambiar(JOBS_TXT, "JOB_TRF_VOLUMEN_TRX_VOLM", "Then Ceil(In.NUM_VALOR_TRX) Else 0", "Then In.NUM_VALOR_TRX Else 0")
        self.assertIn("T34", fallan(txt))

    def test_secuencia_apunta_a_job_inexistente(self):
        txt = cambiar(JOBS_TXT, "SEQ_LOD_VOLUMEN_MENSUAL", 'JobName "JOB_LOD_VOLUMEN_MENSUAL"', 'JobName "JOB_NO_EXISTE"')
        self.assertIn("T24", fallan(txt))

    def test_secuencia_con_disparador_roto(self):
        txt = cambiar(JOBS_TXT, "SEQ_LOD_VOLUMEN_MENSUAL", 'Triggers "JOB_LOD_VOLUMEN_MENSUAL:Unconditional"', 'Triggers "NADA:Unconditional"')
        self.assertIn("T24", fallan(txt))

    def test_secuencia_sin_sincronizador(self):
        txt = cambiar(JOBS_TXT, "SEQ_PPAL_VOLUMEN_MENSUAL", 'ActivityKind "sync"', 'ActivityKind "uv"')
        self.assertIn("T25", fallan(txt))

    def test_secuencia_sin_comando_de_consolidacion(self):
        txt = cambiar(JOBS_TXT, "SEQ_PPAL_VOLUMEN_MENSUAL", "SF_TRF_VOLUMEN_GENERO_VOLM.txt >", "X.txt >")
        self.assertIn("T26", fallan(txt))

    def test_pset_faltante(self):
        malo = PSETS_TXT[:PSETS_TXT.index("BEGIN DSPARAMETERSET\n   Identifier \"PSET_RUTAS\"")]
        self.assertIn("T40", fallan(JOBS_TXT, malo))

    def test_pset_con_default_no_vacio(self):
        malo = PSETS_TXT.replace('ParameterDefaults ""', 'ParameterDefaults "x"', 1)
        self.assertIn("T40", fallan(JOBS_TXT, malo))

    def test_pset_sin_parametro_usado_por_los_jobs(self):
        malo = PSETS_TXT.replace("VAG_RUTA_SALIDA", "VAG_OTRA")
        self.assertTrue({"T40", "T41"} & fallan(JOBS_TXT, malo))


class T03_GAP047_Distinct(unittest.TestCase):
    SQL = re.search(r'SelectStatement "([^"]+)"', job_txt(JOBS_TXT, "JOB_EXT_VOLUMEN_TRX_VOLM")).group(1).replace("#VAP_ETL_FECHA_ULT_CORTE#", "20260930")

    @staticmethod
    def base(param_rows):
        c = sqlite3.connect(":memory:"); c.create_function("TO_NUMBER", 1, lambda x: int(x))
        c.executescript("""create table FCT_TRX_MONETARIA(NUM_DIM_CUENTA_TC_SK,NUM_VALOR_TRX,STR_NUM_REFERENCIA,STR_NUM_TARJETA,STR_CANAL_TRX,NUM_PLAN_TRX,NUM_DIM_TIPO_TRANSACCION_SK,NUM_DIM_TIEMPO_APLCCNTRX_SK);
        create table DIM_TIPO_TRANSACCION(NUM_DIM_TIPO_TRANSACCION_SK,NUM_DIM_TTR_TIPO_TRANSACCIO_NK,NUM_DIM_TTR_MODULO_LOGICO_NK);
        create table DIM_TIEMPO(NUM_DIM_TIEMPO_SK,NUM_DIM_TIE_MES_NK);
        create table TBL_PARAMETROS_CODTRX_TASA(STR_CODIGO_TRANSACCION,STR_ESTADO,STR_RANGO_VALOR,STR_TIPO_OPERACION);""")
        c.execute("insert into DIM_TIEMPO values (1,202609),(2,202608)")
        c.execute("insert into DIM_TIPO_TRANSACCION values (10,2025,1),(11,8211,1)")
        c.execute("insert into FCT_TRX_MONETARIA values (1,100.5,'R1','4111','10',0,10,1),(2,200,'R2','4112','07',0,11,1),(3,999,'R3','4113','07',0,10,2)")
        c.executemany("insert into TBL_PARAMETROS_CODTRX_TASA values (?,?,?,?)", param_rows)
        return c

    def test_parametros_repetidos_no_duplican_transacciones(self):
        c = self.base([("2025", "A", "VMV", "VIM"), ("2025", "A", "VMV", "VIM"), ("2025", "A", "VMV", "VIM"), ("8211", "A", "VMV", "CPE"), ("2333", "I", "VMV", "VIM")])
        filas = c.execute(self.SQL).fetchall()
        self.assertEqual(len(filas), 2)                       # una por transaccion del mes (cuentas 1 y 2)
        self.assertEqual(sorted(f[0] for f in filas), [1, 2])  # la de agosto y el codigo inactivo quedan fuera

    def test_control_negativo_sin_distinct_si_duplica(self):
        c = self.base([("2025", "A", "VMV", "VIM"), ("2025", "A", "VMV", "VIM"), ("8211", "A", "VMV", "CPE")])
        sin = self.SQL.replace("select distinct STR_CODIGO_TRANSACCION", "select STR_CODIGO_TRANSACCION")
        self.assertEqual(len(c.execute(sin).fetchall()), 3)   # sin DISTINCT la transaccion 1 sale dos veces
        self.assertEqual(len(c.execute(self.SQL).fetchall()), 2)

    def test_suma_del_valor_no_se_infla(self):
        c = self.base([("2025", "A", "VMV", "VIM")] * 4 + [("8211", "A", "VMV", "CPE")])
        self.assertAlmostEqual(sum(f[2] for f in c.execute(self.SQL).fetchall()), 300.5)

    def test_limite_conocido_dos_tipos_de_operacion_para_el_mismo_codigo(self):
        # LIMITE: Kora solo pide DISTINCT; un codigo activo con DOS tipos de operacion distintos sigue duplicando (queda para funcional)
        c = self.base([("2025", "A", "VMV", "VIM"), ("2025", "A", "VMV", "CVM")])
        self.assertEqual(len(c.execute(self.SQL).fetchall()), 2)


class T04_GAP017_FiltroDeFecha(unittest.TestCase):
    V1 = job_txt(JOBS_TXT, "JOB_TRF_VOLUMEN_VISA_VOLM_01")
    WHERE = re.search(r'Where "(DTM_FCHA_CORTE = StringToDate\(\'#VAP_ETL_FECHA_ULT_CORTE#\',\'%yyyy%mm%dd\'\))"', V1).group(1)

    def aplicar(self, filas, corte):
        """Emula el Filter: DTM_FCHA_CORTE = corte"""
        m = re.fullmatch(r"DTM_FCHA_CORTE = StringToDate\('#VAP_ETL_FECHA_ULT_CORTE#','%yyyy%mm%dd'\)", self.WHERE)
        self.assertIsNotNone(m, "predicado inesperado")
        return [f for f in filas if f["DTM_FCHA_CORTE"] == corte]

    def test_el_filtro_excluye_cuentas_fuera_del_corte(self):
        foto = [dict(NUM_DIM_CUENTA_TC_SK=1, DTM_FCHA_CORTE="20260930"), dict(NUM_DIM_CUENTA_TC_SK=2, DTM_FCHA_CORTE="20260930"),
                dict(NUM_DIM_CUENTA_TC_SK=3, DTM_FCHA_CORTE="20260831"), dict(NUM_DIM_CUENTA_TC_SK=4, DTM_FCHA_CORTE="20261015")]
        self.assertEqual([f["NUM_DIM_CUENTA_TC_SK"] for f in self.aplicar(foto, "20260930")], [1, 2])

    def test_el_filtro_esta_entre_la_foto_de_cuentas_y_el_primer_join(self):
        j = V.parsear(JOBS_TXT)["JOB_TRF_VOLUMEN_VISA_VOLM_01"]
        pines = V._pines(j); st = V._etapas(j)
        nombre = lambda sid: st[sid]["p"]["Name"]
        # enlaces: LNK_CPLA_IN (DS foto -> FLT) y LNK_CPLA_FLT (FLT -> JN_CPLA_VOLSALD)
        def extremos(link):
            out = [p for p in pines.values() if p["p"]["Name"] == link]
            origen = [nombre(p["p"]["Identifier"].split("P")[0]) for p in out if p["ole"] == "CCustomOutput"][0]
            dest = [nombre(p["p"]["Identifier"].split("P")[0]) for p in out if p["ole"] == "CCustomInput"][0]
            return origen, dest
        self.assertEqual(extremos("LNK_CPLA_IN"), ("DS_EXT_CUENTA_PLASTICO", "FLT_FECHA_CORTE"))
        self.assertEqual(extremos("LNK_CPLA_FLT"), ("FLT_FECHA_CORTE", "JN_CPLA_VOLSALD"))

    def test_los_cinco_joins_siguen_siendo_left_outer_por_cuenta(self):
        j = V.parsear(JOBS_TXT)["JOB_TRF_VOLUMEN_VISA_VOLM_01"]
        joins = [s["p"] for s in V._etapas(j).values() if s["p"]["StageType"] == "PxJoin"]
        self.assertEqual(len(joins), 5)
        self.assertTrue(all(x["JoinType"] == "leftouterjoin" and x["KeyColumn"] == "NUM_DIM_CUENTA_TC_SK" for x in joins))

    def test_supuesto_documentado_en_el_generador(self):
        self.assertIn("Predicado exacto = SUPUESTO", self.V1)


class T05_GAP018_LeftJoinYExcepciones(unittest.TestCase):
    A3 = V.parsear(JOBS_TXT)["JOB_TRF_VOLUMEN_VISA_ANT4_VOLM_03"]

    def test_estructura_left_join_por_bin_y_enlace_de_excepciones(self):
        joins = [s["p"] for s in V._etapas(self.A3).values() if s["p"]["StageType"] == "PxJoin"]
        self.assertEqual([(x["JoinType"], x["KeyColumn"]) for x in joins], [("leftouterjoin", "STR_DIM_CUE_BIN_NK")])
        exc = [p["p"] for p in V._pines(self.A3).values() if p["p"]["Name"] == "LNK_EXC_BIN_SIN_CRUCE" and "Constraint" in p["p"]]
        self.assertEqual(len(exc), 1)
        self.assertIn("IsNull(In.IND_UPDATE)", exc[0]["Constraint"])
        archivos = [s["p"]["File"] for s in V._etapas(self.A3).values() if s["p"]["StageType"] == "PxSequentialFile"]
        self.assertEqual(archivos, ["#PSET_RUTAS.VAG_RUTA_SALIDA#EXC_VOLUMEN_VISA_ANT4_VOLM_03.txt"])

    def test_la_salida_principal_conserva_todos_los_bin(self):
        main = [p["p"] for p in V._pines(self.A3).values() if p["p"]["Name"] == "LNK_TFM_TO_DS" and p["ole"] == "CTrxOutput"][0]
        self.assertIn("sin restriccion", main["Constraint"])

    def emular(self, tipo):
        c = sqlite3.connect(":memory:")
        c.executescript("create table F(BIN, TOTAL); create table P(BIN, IND_UPDATE);")
        c.execute("insert into F values ('400001',100),('400002',200),('400608',50)")     # facturacion (VISA_02)
        c.execute("insert into P values ('400001','I'),('400002','I')")                   # plasticos (ANT4_02): falta 400608
        return c.execute("select F.BIN, F.TOTAL, P.IND_UPDATE from F %s join P on F.BIN = P.BIN" % tipo).fetchall()

    def test_bin_sin_cruce_llega_a_excepciones_y_los_totales_cuadran(self):
        filas = self.emular("left outer")
        exc = [f for f in filas if f[2] is None]                      # misma regla que la restriccion IsNull(In.IND_UPDATE)
        self.assertEqual([f[0] for f in exc], ["400608"])
        self.assertEqual(sum(f[1] for f in filas), 350)               # salida principal conserva todo: 100+200+50
        self.assertEqual(sum(f[1] for f in filas), sum(f[1] for f in exc) + sum(f[1] for f in filas if f[2] is not None))

    def test_control_negativo_inner_join_pierde_el_bin_en_silencio(self):
        filas = self.emular("inner")
        self.assertEqual(sum(f[1] for f in filas), 300)
        self.assertNotIn("400608", [f[0] for f in filas])

    def test_limite_bin_solo_en_plasticos_no_se_conserva_con_left_join(self):
        # LIMITE documentado: el LEFT JOIN pedido en Kora conserva los BIN de facturacion sin plasticos; un BIN presente solo en la rama de plasticos no sale
        c = sqlite3.connect(":memory:")
        c.executescript("create table F(BIN, TOTAL); create table P(BIN, IND_UPDATE);")
        c.execute("insert into F values ('400001',100)"); c.execute("insert into P values ('400001','I'),('499999','I')")
        self.assertEqual([r[0] for r in c.execute("select F.BIN from F left join P on F.BIN = P.BIN")], ["400001"])


class T06_GAP014_RedondeoHaciaArriba(unittest.TestCase):
    TRX = job_txt(JOBS_TXT, "JOB_TRF_VOLUMEN_TRX_VOLM")
    DER = dict(re.findall(r'Name "([A-Z_]+_(?:CONTEO|TOTAL))"\n\s+Description "(If [^"]*)"', TRX))

    @staticmethod
    def ev(expr, row):
        cond, resto = expr[3:].split(" Then ", 1)
        a, b = resto.split(" Else ", 1)
        py = lambda s: (s.replace(" And ", " and ").replace(" Or ", " or ").replace(" <> ", " != ").replace("Ceil(", "math.ceil(").replace("In.", "r_"))
        pc = re.sub(r" In \(", " in (", re.sub(r"(?<![<>!=])=(?!=)", "==", py(cond)))
        env = {"math": math}; env.update(dict(("r_" + k, v) for k, v in row.items()))
        return eval(py(a), env) if eval(pc, env) else eval(py(b), env)

    @staticmethod
    def fila(tipo, valor, canal="-", plan=0): return dict(STR_TIPO_OPERACION=tipo, NUM_VALOR_TRX=valor, STR_CANAL_TRX=canal, NUM_PLAN_TRX=plan)

    def test_52_derivaciones_26_totales_y_26_conteos(self):
        self.assertEqual(len(self.DER), 52)
        self.assertEqual(len([k for k in self.DER if k.endswith("_TOTAL")]), 26)

    def test_casos_con_decimales_se_redondean_hacia_arriba_a_peso_entero(self):
        casos = [(100.01, 101), (100.00, 100), (0.01, 1), (99.99, 100), (0.50, 1), (1234567.10, 1234568), (88794176.01, 88794177)]
        for valor, esperado in casos:
            self.assertEqual(self.ev(self.DER["FACT_COMP_MANUAL_TOTAL"], self.fila("CVM", valor)), esperado, valor)

    def test_todos_los_totales_aplican_ceil_a_su_tipo(self):
        t = {"FACT_COMP_ELECTR": "CVE", "INTX_COMP_PROPIO_MANUAL": "CPM", "FACT_AVAN_ATMNOPROPIO": "AVM", "INTX_AVAN_INTNAL_MANUAL": "ACI",
             "CART_PAGOS": "PVM", "CART_AJUSTES_DB": "ADM"}
        for m, tipo in t.items():
            self.assertEqual(self.ev(self.DER[m + "_TOTAL"], self.fila(tipo, 10.2)), 11, m)
            self.assertEqual(self.ev(self.DER[m + "_CONTEO"], self.fila(tipo, 10.2)), 1, m)

    def test_impuestos_y_intereses_tambien_redondean(self):
        self.assertEqual(self.ev(self.DER["FACT_IMPU_ELECTR_TOTAL"], self.fila("VIM", 5.2, "10")), 6)
        self.assertEqual(self.ev(self.DER["FACT_IMPU_MANUAL_TOTAL"], self.fila("VIM", 5.2, "07")), 6)
        self.assertEqual(self.ev(self.DER["INTERESMORA_TOTAL"], self.fila("CIM", 3.3, plan=10500)), 4)
        self.assertEqual(self.ev(self.DER["INTERESCTE_TOTAL"], self.fila("CIM", 3.3, plan=999)), 4)

    def test_el_conteo_no_cambia_y_otro_tipo_suma_cero(self):
        self.assertEqual(self.ev(self.DER["FACT_COMP_MANUAL_CONTEO"], self.fila("CVM", 100.01)), 1)
        self.assertEqual(self.ev(self.DER["FACT_COMP_MANUAL_TOTAL"], self.fila("CVE", 100.01)), 0)
        self.assertTrue(all(self.ev(v, self.fila("ZZZ", 50.5)) == 0 for v in self.DER.values()))

    def test_supuesto_negativos_ceil_hacia_mas_infinito(self):
        # SUPUESTO declarado: reversos/signos sin definir; Ceil lleva -100,5 a -100 (hacia +infinito), no alejandose de cero
        self.assertEqual(self.ev(self.DER["FACT_COMP_MANUAL_TOTAL"], self.fila("CVM", -100.5)), -100)
        self.assertEqual(self.ev(self.DER["FACT_COMP_MANUAL_TOTAL"], self.fila("CVM", -0.2)), 0)

    def test_supuesto_el_redondeo_es_por_transaccion_antes_de_sumar(self):
        # dos transacciones de 10,2 -> 11 + 11 = 22 (no ceil(20,4) = 21); la diferencia se documenta
        self.assertEqual(sum(self.ev(self.DER["FACT_COMP_MANUAL_TOTAL"], self.fila("CVM", 10.2)) for _ in range(2)), 22)

    def test_los_totales_siguen_el_mapa_de_impuestos_vim_con_canal_fuera_de_lista_descartado(self):
        self.assertEqual(self.ev(self.DER["FACT_IMPU_MANUAL_TOTAL"], self.fila("VIM", 5.2, "7")), 0)   # riesgo ya conocido, sin cambio


class T07_ConciliacionSeptiembre2026_EquipoConDatosReales(unittest.TestCase):
    @unittest.skip("PRUEBA DEL EQUIPO con datos reales de septiembre de 2026 (Compras $88.794.177, Impuestos $983.278.420): requiere ODS/DataStage, no se ejecuta aqui")
    def test_conciliacion_septiembre_2026_contra_la_hu(self):
        pass


if __name__ == "__main__":
    unittest.main()
