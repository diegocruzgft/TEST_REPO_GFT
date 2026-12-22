"""Carga del catalogo de monedas (TBL_MONEDA) en AWS Glue Python Shell 3.9.

Origen funcional: paquete ODI PAQ_MRA_TBL_MONEDA. Historias HU_MON_01 a HU_MON_07.
Los supuestos (S1 a S10) estan en el README.
"""
import argparse
import json
import logging
import re
import sys
from collections import Counter

LOG = logging.getLogger("tbl_moneda")

DATAMART = "MRA"
RECHAZO_DUPLICADO = "RECHAZO DE LLAVE PRIMARIA POR DUPLICIDAD"
RECHAZO_OBLIGATORIO = "RECHAZO DE CAMPO OBLIGATORIO"
EXITO = "EXITO"
FALLO = "FALLO"


class ErrorProceso(Exception):
    """Condicion de negocio que detiene el proceso."""


# ---------------------------------------------------------------- parametros

def _esquema(valor):
    # El nombre se concatena al SQL, asi que solo se acepta un identificador.
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_$#]{0,127}", valor):
        raise argparse.ArgumentTypeError("esquema no valido: %r" % valor)
    return valor


def leer_parametros(argv):
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--secreto_mra", required=True)
    p.add_argument("--secreto_stg", required=True)
    p.add_argument("--esquema_mra", required=True, type=_esquema)
    p.add_argument("--esquema_stg", required=True, type=_esquema)
    p.add_argument("--secreto_sam", default="")
    p.add_argument("--consulta_sam", default="")
    p.add_argument("--omitir_extraccion", choices=("true", "false"), default="false")
    p.add_argument("--usuario", default="GLUE")
    # Glue agrega argumentos propios; se ignoran.
    cfg, _ = p.parse_known_args(argv)
    cfg.omitir_extraccion = cfg.omitir_extraccion == "true"
    return cfg


# ---------------------------------------------------------------- HU_MON_02

def limpiar(codigo, descripcion):
    """Equivale a TRIM(codigo) y TRIM(UPPER(descripcion)); en Oracle '' es NULL."""
    codigo = (codigo or "").strip(" ") or None
    descripcion = (descripcion or "").upper().strip(" ") or None
    return codigo, descripcion


def validar(filas):
    """Devuelve (validas, rechazos). Rechaza todas las copias de un codigo repetido."""
    limpias = [limpiar(c, d) for c, d in filas]
    veces = Counter(c for c, _ in limpias if c is not None)
    validas, rechazos = [], []
    for codigo, descripcion in limpias:
        motivos = []
        if codigo is not None and veces[codigo] > 1:
            motivos.append(RECHAZO_DUPLICADO)
        if codigo is None or descripcion is None:
            motivos.append(RECHAZO_OBLIGATORIO)
        if motivos:
            llave = "STR_COD_MONEDA: " + (codigo or "")
            rechazos.extend((motivo, llave) for motivo in motivos)
        else:
            validas.append((codigo, descripcion))
    return validas, list(dict.fromkeys(rechazos))  # sin repetidos, en orden


# ---------------------------------------------------------------- acceso a datos

def consultar(con, sql):
    cur = con.cursor()
    try:
        cur.execute(sql)
        return [tuple(f) for f in cur.fetchall()]
    finally:
        cur.close()


def ahora(con):
    return consultar(con, "SELECT SYSDATE FROM DUAL")[0][0]


def reemplazar(con, tabla, filas):
    """Borra e inserta en una sola transaccion: si algo falla, quedan los datos anteriores."""
    cur = con.cursor()
    try:
        cur.execute("DELETE FROM " + tabla)
        if filas:
            cur.executemany(
                "INSERT INTO " + tabla + " (STR_COD_MONEDA, STR_DESC_MONEDA) VALUES (:cod, :des)",
                [{"cod": c, "des": d} for c, d in filas],
            )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()


def guardar_rechazos(con, cfg, rechazos):
    if not rechazos:
        return
    fecha = ahora(con)
    cur = con.cursor()
    try:
        cur.executemany(
            "INSERT INTO " + cfg.esquema_mra + ".TBL_INCONSISTENCIAS "
            "(STR_DESCRIPCION, STR_LLAVE_ORIGEN, STR_DATAMART_DESTINO, STR_PROCESO, "
            "STR_ETAPA, STR_TIPO, DTM_FECHA) "
            "VALUES (:motivo, :llave, :datamart, :proceso, :etapa, :tipo, :fecha)",
            [{"motivo": m, "llave": k, "datamart": DATAMART, "proceso": "CARGA DE TBL_MONEDA",
              "etapa": "CARGA", "tipo": "RECHAZO", "fecha": fecha} for m, k in rechazos],
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()


def registrar(con, cfg, proceso, tabla, estado, inicio, registros):
    fin = ahora(con)
    cur = con.cursor()
    try:
        cur.execute(
            "INSERT INTO " + cfg.esquema_mra + ".TBL_CARGAS "
            "(STR_DATAMART_DESTINO, STR_USUARIO, STR_PROCESO, STR_ESTADO, STR_TABLA, "
            "DTM_FECHA_INICIO, DTM_FECHA_FIN, NUM_NRO_REGISTROS, NUM_VALOR_MEDIDA) "
            "VALUES (:datamart, :usuario, :proceso, :estado, :tabla, :inicio, :fin, :registros, 0)",
            {"datamart": DATAMART, "usuario": cfg.usuario, "proceso": proceso, "estado": estado,
             "tabla": tabla, "inicio": inicio, "fin": fin, "registros": registros},
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()


# ---------------------------------------------------------------- pasos

def extraer(cfg, conectar, con_stg):
    """HU_MON_01: SAM -> STG_MRA_SAM_MONEDA. Devuelve la cantidad de registros."""
    if not cfg.secreto_sam or not cfg.consulta_sam:
        raise ErrorProceso("Falta secreto_sam o consulta_sam: la extraccion de SAM no esta definida")
    con_sam = conectar(cfg.secreto_sam)
    try:
        filas = consultar(con_sam, cfg.consulta_sam)
    finally:
        con_sam.close()
    if not filas:
        raise ErrorProceso("SAM no devolvio monedas")
    if len(filas[0]) != 2:
        raise ErrorProceso("consulta_sam debe devolver dos columnas: codigo y descripcion")
    reemplazar(con_stg, cfg.esquema_stg + ".STG_MRA_SAM_MONEDA", filas)
    return len(filas)


def cargar(cfg, con_mra, con_stg):
    """HU_MON_02 y HU_MON_03. Devuelve (cantidad de validas, rechazos)."""
    filas = consultar(con_stg, "SELECT STR_COD_MONEDA, STR_DESC_MONEDA FROM "
                      + cfg.esquema_stg + ".STG_MRA_SAM_MONEDA")
    validas, rechazos = validar(filas)
    if not validas:
        raise ErrorProceso("No hay monedas validas (%d leidas); TBL_MONEDA no se modifica" % len(filas))
    reemplazar(con_mra, cfg.esquema_mra + ".TBL_MONEDA", validas)
    return len(validas), rechazos


def copiar(cfg, con_mra, con_stg):
    """HU_MON_05: TBL_MONEDA -> STG_TBL_MONEDA."""
    filas = consultar(con_mra, "SELECT STR_COD_MONEDA, STR_DESC_MONEDA FROM "
                      + cfg.esquema_mra + ".TBL_MONEDA")
    reemplazar(con_stg, cfg.esquema_stg + ".STG_TBL_MONEDA", filas)


def registrar_fallo(con, cfg, proceso, tabla, inicio):
    # Un error al registrar no debe ocultar el error original.
    try:
        registrar(con, cfg, proceso, tabla, FALLO, inicio, 0)
    except Exception:
        LOG.exception("No se pudo registrar el FALLO de %s en TBL_CARGAS", proceso)


def ejecutar(cfg, conectar):
    """HU_MON_06 y HU_MON_07: ejecuta en orden y se detiene en el primer error."""
    con_mra = conectar(cfg.secreto_mra)
    try:
        con_stg = conectar(cfg.secreto_stg)
        try:
            if cfg.omitir_extraccion:
                LOG.warning("Extraccion omitida: se usa el contenido actual de STG_MRA_SAM_MONEDA")
            else:
                paso = ("EXTRACCION TBL_MONEDA", "STG_MRA_SAM_MONEDA")
                inicio = ahora(con_mra)
                try:
                    cantidad = extraer(cfg, conectar, con_stg)
                except Exception:
                    registrar_fallo(con_mra, cfg, *paso, inicio)
                    raise
                registrar(con_mra, cfg, *paso, EXITO, inicio, cantidad)
                LOG.info("Extraccion: %d registros", cantidad)

            paso = ("CARGA TBL_MONEDA", "TBL_MONEDA")
            inicio = ahora(con_mra)
            try:
                cantidad, rechazos = cargar(cfg, con_mra, con_stg)
            except Exception:
                registrar_fallo(con_mra, cfg, *paso, inicio)
                raise
            registrar(con_mra, cfg, *paso, EXITO, inicio, cantidad)
            LOG.info("Carga: %d validas, %d rechazos", cantidad, len(rechazos))

            guardar_rechazos(con_mra, cfg, rechazos)
            copiar(cfg, con_mra, con_stg)
            return cantidad, len(rechazos)
        finally:
            con_stg.close()
    finally:
        con_mra.close()


# ---------------------------------------------------------------- AWS

def conectar_oracle(nombre_secreto):
    """El secreto es un JSON con username, password, host, port y service_name."""
    import boto3
    import oracledb

    texto = boto3.client("secretsmanager").get_secret_value(SecretId=nombre_secreto)["SecretString"]
    s = json.loads(texto)
    return oracledb.connect(user=s["username"], password=s["password"], host=s["host"],
                            port=int(s["port"]), service_name=s["service_name"])


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ejecutar(leer_parametros(sys.argv[1:]), conectar_oracle)


if __name__ == "__main__":
    main()
