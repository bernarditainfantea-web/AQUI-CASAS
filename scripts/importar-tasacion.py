"""Convierte la planilla de tasación de zona (export de HousePricing procesado)
en data/referencia-zona.json, que es lo que lee el sitio.

Uso:
    python3 scripts/importar-tasacion.py ruta/a/Tasacion_zona_propiedades.xlsx

Requiere openpyxl (pip install openpyxl). El cruce casa OFINET <-> ROL vive en
data/rol-por-propiedad.json: agrega ahí cada casa publicada con su ROL.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
CRUCE = ROOT / "data" / "rol-por-propiedad.json"
SALIDA = ROOT / "data" / "referencia-zona.json"


def num(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_rango(etiqueta):
    """'< 1.000 UF' -> (None, 1000); '1.000 a 1.499 UF' -> (1000, 1500); '7.000 o más UF' -> (7000, None)."""
    numeros = [int(n.replace(".", "")) for n in re.findall(r"\d[\d.]*", etiqueta)]
    if etiqueta.strip().startswith("<"):
        return None, numeros[0]
    if "más" in etiqueta:
        return numeros[0], None
    return numeros[0], numeros[1] + 1


def main(ruta_xlsx):
    wb = openpyxl.load_workbook(ruta_xlsx, data_only=True)
    zona = wb["Tasación zona"]
    rangos = wb["Cantidad por rango"]

    encabezado = [c.value for c in zona[1]]
    filas = {}
    for fila in zona.iter_rows(min_row=2, values_only=True):
        if not fila or not fila[2]:
            continue
        r = dict(zip(encabezado, fila))
        filas[str(r["ROL"]).strip()] = r

    enc_rangos = [c.value for c in rangos[1]]
    columnas_rango = [(i, parse_rango(e)) for i, e in enumerate(enc_rangos) if e and "UF" in str(e)]
    tramos = {}
    for fila in rangos.iter_rows(min_row=2, values_only=True):
        if not fila or not fila[2]:
            continue
        tramos[str(fila[2]).strip()] = [
            {"desde": d, "hasta": h, "ventas": int(fila[i] or 0)} for i, (d, h) in columnas_rango
        ]

    cruce = json.loads(CRUCE.read_text(encoding="utf-8"))["propiedades"]
    salida = {}
    for nro, info in cruce.items():
        rol = info["rol"]
        r = filas.get(rol)
        if not r:
            print(f"AVISO: el ROL {rol} (casa {nro}) no está en la planilla", file=sys.stderr)
            continue
        salida[nro] = {
            "rol": rol,
            "comuna": r["Comuna"],
            "tipo": r["Tipo"],
            "radioKm": num(r["Radio (km)"]),
            "ventas": int(r["N° ventas"] or 0),
            "minUf": num(r["Mínimo UF"]),
            "promedioUf": num(r["Promedio UF"]),
            "medianaUf": num(r["Mediana UF"]),
            "maxUf": num(r["Máximo UF"]),
            "ufM2Mediana": num(r["UF/m² mediana"]),
            "m2MedianoZona": num(r["m² mediano zona"]),
            "confianza": r["Confianza"],
            "confirmado": bool(info.get("confirmado")),
            "tramos": tramos.get(rol, []),
        }

    datos = {
        "fuente": "Compraventas inscritas en el Conservador de Bienes Raíces (vía HousePricing)",
        "periodo": "2025–2026",
        "actualizado": date.today().isoformat(),
        "propiedades": salida,
    }
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(salida)} propiedades escritas en {SALIDA.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
