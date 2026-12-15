#!/usr/bin/env python3
"""Pruebas unitarias del DSX del ETL Anexo 2 (DataStage 11.7).

Son pruebas ESTRUCTURALES sobre el archivo: no importan ni ejecutan el DSX en DataStage (esas pruebas
estan en docs/SF-059_pruebas_unitarias.md, secciones 3 y 6). Usan tools/validar_dsx.py como proceso aparte.

Uso, desde la raiz del repositorio:  python3 -m unittest discover -s tests -v
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSX = os.path.join(RAIZ, "datastage", "ANEXO_2", "ANEXO_2_SF059.dsx")
PSETS = os.path.join(RAIZ, "datastage", "ANEXO_2", "ANEXO_2_PSETS.dsx")
VALIDADOR = os.path.join(RAIZ, "tools", "validar_dsx.py")
JOBS = ["JOB_EXT_ODS_ANX2", "JOB_EXT_MDM_ANX2", "JOB_TRF_OBLIGACIONES_ANX2", "SEQ_ANEXO_2"]


def leer(ruta):
    with open(ruta, encoding="cp1252") as f:
        return f.read()


def validar(texto):
    """Valida un texto DSX con el validador; devuelve (codigo, {chequeo: ok})."""
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "prueba.dsx")
        with open(ruta, "w", encoding="cp1252", newline="") as f:
            f.write(texto)
        p = subprocess.run([sys.executable, "-W", "ignore", VALIDADOR, ruta], capture_output=True,
                           text=True, cwd=RAIZ)
    res = {}
    for linea in p.stdout.splitlines():
        m = re.match(r"(OK|FALLA)\s+(T\d+)\b", linea)
        if m:
            res[m.group(2)] = m.group(1) == "OK"
    return p.returncode, res


class DsxValidoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texto = leer(DSX)
        cls.codigo, cls.res = validar(cls.texto)

    def test_validador_sin_fallos(self):
        self.assertEqual(self.codigo, 0)

    def test_estan_los_36_chequeos_y_todos_ok(self):
        self.assertEqual(sorted(self.res), ["T%02d" % i for i in range(1, 37)])
        self.assertEqual([k for k, ok in self.res.items() if not ok], [])

    def test_cuatro_jobs(self):
        ids = re.findall(r'^BEGIN DSJOB\n\s+Identifier "([^"]+)"', self.texto, re.M)
        self.assertEqual(sorted(ids), sorted(JOBS))

    def test_columnas_ods_mdm_y_cruce(self):
        # 52 + 23 columnas definidas en Kora; salida del cruce = 75
        self.assertTrue(self.res["T15"] and self.res["T16"] and self.res["T31"])

    def test_cruce_por_nro_producto_num_producto(self):
        self.assertIn("NRO_PRODUCTO", self.texto)
        self.assertIn("NUM_PRODUCTO", self.texto)
        self.assertTrue(self.res["T32"])

    def test_rutas_de_datasets_parametrizadas(self):
        self.assertTrue(self.res["T28"])
        self.assertGreaterEqual(self.texto.count("#PSET_RUTAS.$VAG_RUTA_DATASET#"), 5)

    def test_secuenciador_cruce_solo_tras_ambas_extracciones(self):
        self.assertTrue(self.res["T34"] and self.res["T35"] and self.res["T36"])


class GruposDeParametrosTest(unittest.TestCase):
    """Todo #PSET_X.$VAR# que usa el DSX esta declarado en el archivo de grupos de parametros."""

    def test_variables_usadas_estan_declaradas(self):
        usadas = set(re.findall(r"#(PSET_[A-Z]+)\.(\$[A-Z_]+)#", leer(DSX)))
        self.assertTrue(usadas)
        txt = leer(PSETS)
        for pset, var in usadas:
            bloque = re.search(r'BEGIN DSPARAMETERSET\n\s+Identifier "%s"\n(.*?)END DSPARAMETERSET' % pset, txt, re.S)
            self.assertIsNotNone(bloque, "falta el grupo " + pset)
            self.assertIn(var, bloque.group(1), "falta %s en %s" % (var, pset))

    def test_defaults_vacios(self):
        for d in re.findall(r'ParameterDefaults "([^"]*)"', leer(PSETS)):
            self.assertEqual(d.replace(",", ""), "")

    def test_parametros_y_tipos_del_mismo_tamano(self):
        txt = leer(PSETS)
        nombres = re.findall(r'ParameterNames "([^"]*)"', txt)
        tipos = re.findall(r'ParameterTypes "([^"]*)"', txt)
        self.assertEqual(len(nombres), 4)
        for n, t in zip(nombres, tipos):
            self.assertEqual(len(n.split(",")), len(t.split(",")))


class DsxNegativoTest(unittest.TestCase):
    """Copias dañadas: el validador debe rechazarlas (salen con codigo distinto de 0; si el validador reporta chequeos, falla el esperado)."""

    def assertFalla(self, texto, *esperados):
        codigo, res = validar(texto)
        self.assertNotEqual(codigo, 0)  # el validador rechaza la copia (falla un chequeo o aborta)
        for e in esperados:
            self.assertFalse(res.get(e, True), "se esperaba que fallara " + e)

    def test_n1_cabecera_sin_cierre(self):
        self.assertFalla(leer(DSX).replace("END HEADER", "", 1), "T01")

    def test_n2_partner_a_etapa_inexistente(self):
        txt = leer(DSX)
        m = re.search(r'(Partner ")(V0S\d+)(\|V0S\d+P1")', txt)
        self.assertIsNotNone(m)
        self.assertFalla(txt[:m.start(2)] + "V0S99" + txt[m.end(2):], "T10")

    def test_n3_sin_filtro_de_participante_activo_en_mdm(self):
        txt = leer(DSX)
        self.assertIn("1000017", txt)
        self.assertFalla(txt.replace("1000017", "1000018"), "T22")

    def test_n4_cierre_de_subregistro_borrado(self):
        txt = leer(DSX)
        self.assertFalla(txt.replace("END DSSUBRECORD", "", 1), "T04")

    def test_n5_job_duplicado(self):
        txt = leer(DSX)
        self.assertFalla(txt.replace('Identifier "JOB_EXT_MDM_ANX2"', 'Identifier "JOB_EXT_ODS_ANX2"', 1))

    def test_n6_fecha_fija_en_vez_del_parametro(self):
        txt = leer(DSX)
        self.assertIn("#VAP_FECHA_OPERACION#", txt)
        self.assertFalla(txt.replace("#VAP_FECHA_OPERACION#", "20260423"), "T20")


if __name__ == "__main__":
    unittest.main(verbosity=2)
