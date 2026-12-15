#!/usr/bin/env python3
"""Genera los grupos de parametros (Parameter Sets) del ETL Anexo 2 (SF-059 / SF-044).

ADVERTENCIA: el formato de los registros de grupo de parametros se escribio SIN un export de
referencia de DataStage; NO esta verificado. Si DataStage lo rechaza al importar, crear los cuatro
grupos a mano en Designer con la tabla de docs/SF-059_pruebas_unitarias.md (seccion 5): nombres,
variables y tipos son los que usa el DSX principal. Los valores por defecto quedan VACIOS: no constan
en Kora y no se inventan.

Uso: python3 tools/generar_parameter_sets.py datastage/ANEXO_2/ANEXO_2_PSETS.dsx
"""
import sys

HEADER = """BEGIN HEADER
   CharacterSet "CP1252"
   ExportingTool "IBM InfoSphere DataStage Export"
   ToolVersion "8"
   ServerName "LDBOG284V"
   ToolInstanceID "PRY_PLANOS_SALIDA"
   MDISVersion "1.0"
   Date "2026-12-15"
   Time "12:00:00"
   ServerVersion "11.7.1.0"
END HEADER
"""

# nombre del grupo -> [(variable, tipo, descripcion)]. tipo: String / Encrypted
PSETS = {
    "PSET_ADMODS": [
        ("$VAG_ORA_URI_ADMODS", "String", "Servicio Oracle de ADMODS"),
        ("$VAG_ORA_USU_ADMODS", "String", "Usuario de ADMODS"),
        ("$VAG_ORA_PASS_ADMODS", "Encrypted", "Contrasena de ADMODS"),
    ],
    "PSET_ADMMDM": [
        ("$VAG_ORA_USU_ADMODMDM", "String", "Usuario de ADMMDM (nombre de variable segun el documento fuente; en duda en Kora)"),
        ("$VAG_ORA_PASS_ADMODMDM", "Encrypted", "Contrasena de ADMMDM (en duda en Kora)"),
    ],
    "PSET_ADMSARC": [
        ("$VAG_ODBC_URI_ADMSARC", "String", "Origen/DSN usado hoy por la conexion MDM (en duda en Kora)"),
    ],
    "PSET_RUTAS": [
        ("$VAG_RUTA_DATASET", "String", "Ruta base de los datasets (con separador final)"),
    ],
}


def q(v):
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def generar():
    out = HEADER
    for nombre, params in PSETS.items():
        out += "BEGIN DSPARAMETERSET\n"
        out += "   Identifier %s\n" % q(nombre)
        out += '   DateModified "2026-12-15"\n   TimeModified "12:00:00"\n'
        out += "   BEGIN DSRECORD\n"
        out += '      Identifier "ROOT"\n      OLEType "CParameterSet"\n'
        out += "      Name %s\n" % q(nombre)
        out += "      Description %s\n" % q("SF-044 Anexo 2: grupo de parametros (valores por defecto vacios; PROVISIONAL)")
        out += "      ParameterNames %s\n" % q(",".join(p[0] for p in params))
        out += "      ParameterPrompts %s\n" % q(",".join(p[2] for p in params))
        out += "      ParameterDefaults %s\n" % q(",".join("" for _ in params))
        out += "      ParameterTypes %s\n" % q(",".join("1" if p[1] == "Encrypted" else "0" for p in params))
        out += "   END DSRECORD\n"
        out += "END DSPARAMETERSET\n"
    return out


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "datastage/ANEXO_2/ANEXO_2_PSETS.dsx"
    with open(destino, "w", encoding="cp1252", newline="") as f:
        f.write(generar())
    print("escrito", destino)
