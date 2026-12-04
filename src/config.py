"""Constantes y rutas compartidas por todos los scripts del proyecto."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_RAW = RAIZ / "data" / "raw"
DIR_CAPAS_RAW = DIR_RAW / "capas"
DIR_PROCESSED = RAIZ / "data" / "processed"
DIR_CAPAS = DIR_PROCESSED / "capas"
DIR_OLAP = DIR_PROCESSED / "olap"
DIR_SQL = RAIZ / "sql"

# Archivos intermedios (contratos de la seccion 6.4 del documento de contexto)
ARCH_CELDAS = DIR_PROCESSED / "celdas_h3.parquet"
ARCH_CELDAS_RES9 = DIR_PROCESSED / "celdas_h3_res9.parquet"
ARCH_GRAFO = DIR_PROCESSED / "grafo.graphml"
ARCH_VIALIDAD_CELDA = DIR_PROCESSED / "vialidad_celda.parquet"
ARCH_HECHOS = DIR_PROCESSED / "hechos_evento.parquet"
ARCH_MODELADO = DIR_PROCESSED / "modelado.parquet"
ARCH_METRICAS = DIR_PROCESSED / "metricas_modelos.csv"
ARCH_SUBREGISTRO = DIR_PROCESSED / "subregistro_celda.parquet"
ARCH_SESGO_COEF = DIR_PROCESSED / "sesgo_coeficientes.csv"
ARCH_KNOX = DIR_PROCESSED / "knox.csv"
ARCH_CORRELACIONES = DIR_PROCESSED / "correlaciones.csv"
ARCH_TIPOLOGIAS = DIR_PROCESSED / "tipologias_celda.parquet"

# Sistemas de referencia (convenciones del README)
CRS_GEO = "EPSG:4326"
CRS_METROS = "EPSG:6372"

# Malla H3 (seccion 5.1)
RES_H3 = 8
RES_H3_COMPARACION = 9

# Periodo principal
ANIO = 2023
FECHA_INICIO = "2023-01-01"
FECHA_FIN = "2023-12-31"

# Particion temporal (seccion 5.4): entrenamiento ene a jul, prueba ago a dic
FIN_ENTRENAMIENTO = "2023-07-31"

# Variable objetivo (seccion 5.2): falla secundaria en los dias t+1 a t+HORIZONTE
HORIZONTE_DIAS = 3
FAMILIAS_OBJETIVO = ["bache", "coladera", "desazolve", "fuga", "socavon"]
FAMILIA_PRIMARIA = "encharcamiento"
# Niveles de ubicacion que cuentan para la variable objetivo (1 coordenada, 2 codigo postal)
NIVELES_UBICACION_OBJETIVO = [1, 2]

# Temporada de lluvias (seccion 5.3)
MESES_LLUVIA = [6, 7, 8, 9]

# Vias primarias de OpenStreetMap (para % de vias primarias por celda)
VIAS_PRIMARIAS = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link"}
