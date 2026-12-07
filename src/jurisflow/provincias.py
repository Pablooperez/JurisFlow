"""Catálogo de las 52 provincias (50 + Ceuta y Melilla) con código INE, comunidad y código del CGPJ.

El código de comunidad del CGPJ es el del buscador de «Informes por territorios»
(comprobado el 7-dic-2026). El código de provincia del CGPJ coincide con el INE en la
Comunitat Valenciana (03, 12, 46); el extractor guarda además el código y el nombre que
devuelve el buscador y los cruza con este catálogo por código o, si no, por nombre.
"""
from __future__ import annotations

import unicodedata

import pandas as pd

# codigo_ine, nombre, comunidad, codigo_comunidad_cgpj
_DATA = [
    ("01", "Araba/Álava", "País Vasco", "17"), ("02", "Albacete", "Castilla-La Mancha", "07"),
    ("03", "Alicante", "Comunitat Valenciana", "19"), ("04", "Almería", "Andalucía", "01"),
    ("05", "Ávila", "Castilla y León", "08"), ("06", "Badajoz", "Extremadura", "11"),
    ("07", "Illes Balears", "Illes Balears", "04"), ("08", "Barcelona", "Cataluña", "09"),
    ("09", "Burgos", "Castilla y León", "08"), ("10", "Cáceres", "Extremadura", "11"),
    ("11", "Cádiz", "Andalucía", "01"), ("12", "Castellón", "Comunitat Valenciana", "19"),
    ("13", "Ciudad Real", "Castilla-La Mancha", "07"), ("14", "Córdoba", "Andalucía", "01"),
    ("15", "A Coruña", "Galicia", "12"), ("16", "Cuenca", "Castilla-La Mancha", "07"),
    ("17", "Girona", "Cataluña", "09"), ("18", "Granada", "Andalucía", "01"),
    ("19", "Guadalajara", "Castilla-La Mancha", "07"), ("20", "Gipuzkoa", "País Vasco", "17"),
    ("21", "Huelva", "Andalucía", "01"), ("22", "Huesca", "Aragón", "03"),
    ("23", "Jaén", "Andalucía", "01"), ("24", "León", "Castilla y León", "08"),
    ("25", "Lleida", "Cataluña", "09"), ("26", "La Rioja", "La Rioja", "18"),
    ("27", "Lugo", "Galicia", "12"), ("28", "Madrid", "Comunidad de Madrid", "13"),
    ("29", "Málaga", "Andalucía", "01"), ("30", "Murcia", "Región de Murcia", "15"),
    ("31", "Navarra", "Comunidad Foral de Navarra", "16"), ("32", "Ourense", "Galicia", "12"),
    ("33", "Asturias", "Principado de Asturias", "02"), ("34", "Palencia", "Castilla y León", "08"),
    ("35", "Las Palmas", "Canarias", "05"), ("36", "Pontevedra", "Galicia", "12"),
    ("37", "Salamanca", "Castilla y León", "08"), ("38", "Santa Cruz de Tenerife", "Canarias", "05"),
    ("39", "Cantabria", "Cantabria", "06"), ("40", "Segovia", "Castilla y León", "08"),
    ("41", "Sevilla", "Andalucía", "01"), ("42", "Soria", "Castilla y León", "08"),
    ("43", "Tarragona", "Cataluña", "09"), ("44", "Teruel", "Aragón", "03"),
    ("45", "Toledo", "Castilla-La Mancha", "07"), ("46", "Valencia", "Comunitat Valenciana", "19"),
    ("47", "Valladolid", "Castilla y León", "08"), ("48", "Bizkaia", "País Vasco", "17"),
    ("49", "Zamora", "Castilla y León", "08"), ("50", "Zaragoza", "Aragón", "03"),
    ("51", "Ceuta", "Ceuta", "10"), ("52", "Melilla", "Melilla", "14"),
]
CATALOGO = pd.DataFrame(_DATA, columns=["provincia", "nombre", "comunidad", "comunidad_cgpj"])
PROVINCIAS = dict(zip(CATALOGO["provincia"], CATALOGO["nombre"]))
COMUNIDAD = dict(zip(CATALOGO["provincia"], CATALOGO["comunidad"]))

# Variantes de nombre que usan el CGPJ y el INE (normalizadas sin tildes y en mayúsculas)
_ALIAS = {
    "ALAVA": "01", "ARABA": "01", "ARABA/ALAVA": "01", "ALICANTE/ALACANT": "03", "ALICANTE-ALACANT": "03", "ALACANT": "03",
    "BALEARS": "07", "BALEARES": "07", "ILLES BALEARS": "07", "CASTELLON/CASTELLO": "12", "CASTELLO": "12",
    "CORUNA": "15", "A CORUNA": "15", "LA CORUNA": "15", "CORUNA, A": "15", "GUIPUZCOA": "20", "LERIDA": "25", "GERONA": "17",
    "RIOJA": "26", "RIOJA, LA": "26", "ORENSE": "32", "OVIEDO": "33", "PALMAS": "35", "PALMAS, LAS": "35",
    "S.C. TENERIFE": "38", "SANTA CRUZ TENERIFE": "38", "VALENCIA/VALENCIA": "46", "VIZCAYA": "48", "BISCAY": "48",
    "NAVARRA/NAFARROA": "31", "MURCIA, REGION DE": "30", "MADRID, COMUNIDAD DE": "28", "ASTURIAS, PRINCIPADO DE": "33",
}


def normalizar(nombre: str) -> str:
    s = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode().upper().strip()
    return " ".join(s.replace("–", "-").split())


_POR_NOMBRE = {normalizar(n): c for c, n in PROVINCIAS.items()} | {normalizar(k): v for k, v in _ALIAS.items()}


def codigo_por_nombre(nombre: str) -> str | None:
    n = normalizar(nombre)
    if n in _POR_NOMBRE:
        return _POR_NOMBRE[n]
    if "," in n:  # «Balears, Illes» → «Illes Balears»
        a, b = [x.strip() for x in n.split(",", 1)]
        if f"{b} {a}" in _POR_NOMBRE:
            return _POR_NOMBRE[f"{b} {a}"]
    for sep in ("/", "-", "("):  # «Valencia/València», «Alicante-Alacant»
        parte = n.split(sep)[0].strip()
        if parte in _POR_NOMBRE:
            return _POR_NOMBRE[parte]
    return None


def resolver(codigo_cgpj: str | None, nombre: str | None) -> str | None:
    """Código INE a partir de lo que devuelve el CGPJ: primero por nombre, luego por código si cuadra."""
    por_nombre = codigo_por_nombre(nombre) if nombre else None
    if por_nombre:
        return por_nombre
    if codigo_cgpj and str(codigo_cgpj).zfill(2) in PROVINCIAS:
        return str(codigo_cgpj).zfill(2)
    return None
