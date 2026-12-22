"""Pruebas unitarias de glue_mra_tbl_moneda. Datos sinteticos, sin AWS ni Oracle.

Ejecutar desde esta carpeta: python -m unittest -v test_glue_mra_tbl_moneda
Usa SQLite en memoria para ejecutar el SQL real; solo se reemplaza SYSDATE.
"""
import logging
import sqlite3
import unittest
from unittest import mock

import glue_mra_tbl_moneda as job

DDL = """
ATTACH ':memory:' AS MRA; ATTACH ':memory:' AS STG;
CREATE TABLE STG.STG_MRA_SAM_MONEDA (STR_COD_MONEDA, STR_DESC_MONEDA);
CREATE TABLE STG.STG_TBL_MONEDA (STR_COD_MONEDA, STR_DESC_MONEDA);
CREATE TABLE MRA.TBL_MONEDA (STR_COD_MONEDA PRIMARY KEY NOT NULL, STR_DESC_MONEDA NOT NULL);
CREATE TABLE MRA.TBL_INCONSISTENCIAS (STR_DESCRIPCION, STR_LLAVE_ORIGEN, STR_DATAMART_DESTINO,
  STR_PROCESO, STR_ETAPA, STR_TIPO, DTM_FECHA);
CREATE TABLE MRA.TBL_CARGAS (STR_DATAMART_DESTINO, STR_USUARIO, STR_PROCESO, STR_ESTADO, STR_TABLA,
  DTM_FECHA_INICIO, DTM_FECHA_FIN, NUM_NRO_REGISTROS, NUM_VALOR_MEDIDA);
CREATE TABLE MONEDAS_SAM (CODIGO, DESCRIPCION);
INSERT INTO MRA.TBL_MONEDA VALUES ('OLD', 'ANTERIOR');
INSERT INTO STG.STG_TBL_MONEDA VALUES ('OLD', 'ANTERIOR');
"""

ARGS = ["--secreto_mra", "mra", "--secreto_stg", "stg", "--secreto_sam", "sam",
        "--esquema_mra", "MRA", "--esquema_stg", "STG",
        "--consulta_sam", "SELECT CODIGO, DESCRIPCION FROM MONEDAS_SAM"]


class ConexionCompartida:
    """Las tres conexiones usan la misma base; close() no la cierra."""

    def __init__(self, db):
        self.db = db
        self.cierres = 0

    def cursor(self):
        return self.db.cursor()

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def close(self):
        self.cierres += 1


class Validacion(unittest.TestCase):
    """HU_MON_02"""

    def test_quita_espacios_y_pasa_descripcion_a_mayusculas(self):
        self.assertEqual(job.validar([(" USD ", " D\u00f3lar ")]), ([("USD", "D\u00d3LAR")], []))

    def test_no_cambia_mayusculas_del_codigo(self):
        validas, rechazos = job.validar([("usd", "a"), ("USD", "b")])
        self.assertEqual(validas, [("usd", "A"), ("USD", "B")])
        self.assertEqual(rechazos, [])

    def test_rechaza_todas_las_copias_y_deja_un_solo_rechazo(self):
        validas, rechazos = job.validar([("EUR", "Euro"), ("EUR ", "Euro"), ("COP", "Peso")])
        self.assertEqual(validas, [("COP", "PESO")])
        self.assertEqual(rechazos, [(job.RECHAZO_DUPLICADO, "STR_COD_MONEDA: EUR")])

    def test_rechaza_vacios_nulos_y_solo_espacios(self):
        validas, rechazos = job.validar([("AAA", None), ("BBB", "   "), ("CCC", ""), (None, "x")])
        self.assertEqual(validas, [])
        self.assertEqual(rechazos, [
            (job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: AAA"),
            (job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: BBB"),
            (job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: CCC"),
            (job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: ")])

    def test_codigos_nulos_no_son_duplicados_y_se_agrupan(self):
        _, rechazos = job.validar([(None, "x"), (" ", "y")])
        self.assertEqual(rechazos, [(job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: ")])

    def test_un_registro_puede_tener_dos_motivos(self):
        validas, rechazos = job.validar([("EUR", "Euro"), ("EUR", None)])
        self.assertEqual(validas, [])
        self.assertEqual(set(rechazos), {(job.RECHAZO_DUPLICADO, "STR_COD_MONEDA: EUR"),
                                         (job.RECHAZO_OBLIGATORIO, "STR_COD_MONEDA: EUR")})


class Parametros(unittest.TestCase):
    def test_ignora_argumentos_propios_de_glue(self):
        cfg = job.leer_parametros(ARGS + ["--job-language", "python", "--TempDir", "s3://x"])
        self.assertEqual(cfg.esquema_mra, "MRA")
        self.assertFalse(cfg.omitir_extraccion)

    def test_rechaza_esquema_con_sql(self):
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            job.leer_parametros(ARGS + ["--esquema_mra", "MRA.X; DROP TABLE Y"])


class Proceso(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(DDL)
        self.con = ConexionCompartida(self.db)
        self.reloj = iter("T%02d" % i for i in range(1, 50))
        parche = mock.patch.object(job, "ahora", lambda con: next(self.reloj))
        parche.start()
        self.addCleanup(parche.stop)

    def correr(self, monedas, *extra):
        self.db.executemany("INSERT INTO MONEDAS_SAM VALUES (?, ?)", monedas)
        self.db.commit()
        return job.ejecutar(job.leer_parametros(ARGS + list(extra)), lambda secreto: self.con)

    def filas(self, sql):
        return self.db.execute(sql).fetchall()

    def cargas(self):
        return self.filas("SELECT STR_PROCESO, STR_ESTADO, STR_TABLA, NUM_NRO_REGISTROS FROM MRA.TBL_CARGAS")

    def fallar_al_insertar(self, esquema, tabla):
        self.db.execute("CREATE TRIGGER %s.falla BEFORE INSERT ON %s WHEN NEW.STR_DESC%s IS NOT NULL "
                        "BEGIN SELECT RAISE(ABORT, 'falla simulada'); END"
                        % (esquema, tabla, "RIPCION" if tabla == "TBL_INCONSISTENCIAS" else "_MONEDA"))

    def test_corrida_correcta(self):
        """HU_MON_01, 03, 05, 06 y 07"""
        self.assertEqual(self.correr([("USD", "Dolar"), ("COP", "Peso")]), (2, 0))
        esperado = [("COP", "PESO"), ("USD", "DOLAR")]
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_MONEDA ORDER BY 1"), esperado)
        self.assertEqual(self.filas("SELECT * FROM STG.STG_TBL_MONEDA ORDER BY 1"), esperado)
        self.assertEqual(self.cargas(), [("EXTRACCION TBL_MONEDA", "EXITO", "STG_MRA_SAM_MONEDA", 2),
                                         ("CARGA TBL_MONEDA", "EXITO", "TBL_MONEDA", 2)])
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_INCONSISTENCIAS"), [])
        self.assertEqual(self.con.cierres, 3)

    def test_registro_de_cargas_completo(self):
        """HU_MON_06"""
        self.correr([("USD", "Dolar")], "--usuario", "OPERADOR")
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_CARGAS")[1],
                         ("MRA", "OPERADOR", "CARGA TBL_MONEDA", "EXITO", "TBL_MONEDA", "T03", "T04", 1, 0))

    def test_rechazos_no_detienen_y_se_conservan_los_anteriores(self):
        """HU_MON_02 y HU_MON_04"""
        self.db.execute("INSERT INTO MRA.TBL_INCONSISTENCIAS VALUES ('PREVIO','','','','','','')")
        self.assertEqual(self.correr([("USD", "Dolar"), ("EUR", "a"), ("EUR", "b"), ("COP", None)]), (1, 2))
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM MRA.TBL_MONEDA"), [("USD",)])
        filas = self.filas("SELECT * FROM MRA.TBL_INCONSISTENCIAS")
        self.assertEqual(len(filas), 3)
        self.assertEqual(filas[1][:6], (job.RECHAZO_DUPLICADO, "STR_COD_MONEDA: EUR", "MRA",
                                       "CARGA DE TBL_MONEDA", "CARGA", "RECHAZO"))

    def test_sam_sin_datos_no_borra_nada(self):
        """Supuesto S2"""
        with self.assertRaises(job.ErrorProceso):
            self.correr([])
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_MONEDA"), [("OLD", "ANTERIOR")])
        self.assertEqual(self.cargas(), [("EXTRACCION TBL_MONEDA", "FALLO", "STG_MRA_SAM_MONEDA", 0)])

    def test_todo_rechazado_no_borra_el_catalogo(self):
        """Supuesto S2"""
        with self.assertRaises(job.ErrorProceso):
            self.correr([("EUR", "a"), ("EUR", "b")])
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_MONEDA"), [("OLD", "ANTERIOR")])
        self.assertEqual([c[1] for c in self.cargas()], ["EXITO", "FALLO"])

    def test_extraccion_sin_definir_falla_cerrado(self):
        """HU_MON_01 y supuesto S1"""
        with self.assertRaises(job.ErrorProceso):
            self.correr([("USD", "Dolar")], "--consulta_sam", "")
        self.assertEqual(self.cargas(), [("EXTRACCION TBL_MONEDA", "FALLO", "STG_MRA_SAM_MONEDA", 0)])

    def test_error_en_insercion_conserva_el_catalogo_anterior(self):
        """HU_MON_03"""
        self.fallar_al_insertar("MRA", "TBL_MONEDA")
        with self.assertRaises(sqlite3.Error):
            self.correr([("USD", "Dolar")])
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_MONEDA"), [("OLD", "ANTERIOR")])
        self.assertEqual(self.filas("SELECT * FROM STG.STG_TBL_MONEDA"), [("OLD", "ANTERIOR")])
        self.assertEqual([c[1] for c in self.cargas()], ["EXITO", "FALLO"])

    def test_error_en_rechazos_detiene_antes_de_la_copia(self):
        """HU_MON_07"""
        self.fallar_al_insertar("MRA", "TBL_INCONSISTENCIAS")
        with self.assertRaises(sqlite3.Error):
            self.correr([("USD", "Dolar"), ("COP", None)])
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM MRA.TBL_MONEDA"), [("USD",)])
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM STG.STG_TBL_MONEDA"), [("OLD",)])

    def test_error_en_copia_conserva_staging_y_la_carga_nueva(self):
        """HU_MON_05"""
        self.fallar_al_insertar("STG", "STG_TBL_MONEDA")
        with self.assertRaises(sqlite3.Error):
            self.correr([("USD", "Dolar")])
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM MRA.TBL_MONEDA"), [("USD",)])
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM STG.STG_TBL_MONEDA"), [("OLD",)])

    def test_error_al_registrar_el_fallo_no_oculta_el_original(self):
        """HU_MON_07"""
        self.db.execute("DROP TABLE MRA.TBL_CARGAS")
        with self.assertRaises(job.ErrorProceso):
            self.correr([])

    def test_omitir_extraccion_usa_staging_actual(self):
        """Supuesto S1"""
        self.db.execute("INSERT INTO STG.STG_MRA_SAM_MONEDA VALUES ('JPY', 'Yen')")
        self.assertEqual(self.correr([("USD", "Dolar")], "--omitir_extraccion", "true"), (1, 0))
        self.assertEqual(self.filas("SELECT STR_COD_MONEDA FROM MRA.TBL_MONEDA"), [("JPY",)])
        self.assertEqual([c[0] for c in self.cargas()], ["CARGA TBL_MONEDA"])

    def test_se_puede_reejecutar_despues_de_una_falla(self):
        """HU_MON_07"""
        with self.assertRaises(job.ErrorProceso):
            self.correr([])
        self.assertEqual(self.correr([("USD", "Dolar")]), (1, 0))
        self.assertEqual(self.correr([]), (1, 0))
        self.assertEqual(self.filas("SELECT * FROM MRA.TBL_MONEDA"), [("USD", "DOLAR")])


if __name__ == "__main__":
    unittest.main()
