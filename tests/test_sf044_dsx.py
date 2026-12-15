#!/usr/bin/env python3
"""Pruebas unitarias del DSX de SF-044 (ETL Reporte de Sostenibilidad, DataStage 11.7).

Son pruebas ESTRUCTURALES: comprueban la forma del archivo con tools/validar_dsx.py.
No importan ni ejecutan el DSX en DataStage; esas pruebas estan en docs/SF-044_pruebas_unitarias.md.

Uso (desde la raiz del repositorio):
    python3 -m unittest discover -s tests -v
Variable opcional: SF044_DSX = ruta de otro .dsx por probar.
"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tools"))
import validar_dsx  # noqa: E402

DSX = os.environ.get("SF044_DSX") or os.path.join(RAIZ, "datastage", "SOSTENIBILIDAD", "SOSTENIBILIDAD_SF044.dsx")
JOBS = ["JOB_EXT_BANKTRADE_SOST", "JOB_EXT_SARC_SOST", "JOB_EXT_FLEXCUBE_SOST",
        "JOB_TRF_OBLIGACIONES_SOST", "SEQ_REPORTE_SOSTENIBILIDAD"]


def leer():
    with open(DSX, encoding="cp1252") as f:
        return f.read()


def validar(texto):
    """Escribe el texto en un archivo temporal, corre el validador y devuelve (codigo, {id_chequeo: ok})."""
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "prueba.dsx")
        with open(ruta, "w", encoding="cp1252", newline="") as f:
            f.write(texto)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = validar_dsx.main(ruta)
    chequeos = {}
    for linea in salida.getvalue().splitlines():
        m = re.match(r"(OK|FALLA)\s+(T\d+)\b", linea)
        if m:
            chequeos[m.group(2)] = m.group(1) == "OK"
    return codigo, chequeos


class DsxValidoTest(unittest.TestCase):
    """El DSX entregado pasa los 18 chequeos estructurales (T01 a T18)."""

    @classmethod
    def setUpClass(cls):
        cls.codigo, cls.chequeos = validar(leer())

    def test_validador_sale_sin_fallos(self):
        self.assertEqual(self.codigo, 0)

    def test_estan_los_18_chequeos(self):
        self.assertEqual(sorted(self.chequeos), ["T%02d" % i for i in range(1, 19)])

    def test_todos_los_chequeos_ok(self):
        fallos = [k for k, ok in self.chequeos.items() if not ok]
        self.assertEqual(fallos, [])

    def test_los_cinco_trabajos_estan_en_el_archivo(self):
        ids = re.findall(r'^BEGIN DSJOB\n\s+Identifier "([^"]+)"', leer(), re.M)
        self.assertEqual(sorted(ids), sorted(JOBS))

    def test_cabecera_datastage_11_7(self):
        txt = leer()
        self.assertIn('ToolVersion "8"', txt)
        self.assertRegex(txt, r'ServerVersion "11\.7\.\d+\.\d+"')

    def test_consultas_siguen_pendientes_de_kora(self):
        # Nada inventado: mientras Kora no defina las consultas, quedan marcadas.
        self.assertGreaterEqual(leer().count("PENDIENTE_KORA"), 3)


class DsxNegativoTest(unittest.TestCase):
    """Un archivo dañado hace fallar el chequeo esperado (el validador detecta los defectos)."""

    def assertFalla(self, texto, *esperados):
        codigo, chequeos = validar(texto)
        self.assertEqual(codigo, 1)
        for e in esperados:
            self.assertFalse(chequeos.get(e, True), "se esperaba que fallara " + e)

    def test_n1_cabecera_sin_cierre(self):
        self.assertFalla(leer().replace("END HEADER", "", 1), "T01")

    def test_n2_partner_a_etapa_inexistente(self):
        txt = leer()
        m = re.search(r'(Partner ")V0S1(\|V0S1P1")', txt)
        self.assertIsNotNone(m)
        self.assertFalla(txt[:m.start()] + m.group(1) + "V0S99" + m.group(2) + txt[m.end():], "T09")

    def test_n3_usuario_sarc_distinto_al_de_kora(self):
        txt = leer()
        self.assertIn("$VAG_ODBC_USU_ADMSARC", txt)
        self.assertFalla(txt.replace("$VAG_ODBC_USU_ADMSARC", "$VAG_ODBC_USU_OTRO", 1), "T15")

    def test_n4_identificador_de_job_duplicado(self):
        txt = leer()
        self.assertFalla(txt.replace('Identifier "JOB_EXT_SARC_SOST"', 'Identifier "JOB_EXT_BANKTRADE_SOST"', 1), "T04")

    def test_n5_pset_de_rutas_sin_declarar(self):
        txt = leer()
        trf = txt.index('Identifier "JOB_TRF_OBLIGACIONES_SOST"')
        sig = txt.index("END DSJOB", trf)
        bloque = txt[trf:sig]
        self.assertIn("PSET_RUTAS", bloque)
        bloque_mal = re.sub(r'(ParameterNames ")[^"]*(")', r'\1\2', bloque, count=1)
        self.assertFalla(txt[:trf] + bloque_mal + txt[sig:], "T12")


if __name__ == "__main__":
    unittest.main(verbosity=2)
