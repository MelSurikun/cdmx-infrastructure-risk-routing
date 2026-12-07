# Fuentes de datos

Los archivos originales se guardan en `data/raw/` y no se suben a git. Para reproducir el proyecto hay que
descargarlos del [Portal de Datos Abiertos de la CDMX](https://datos.cdmx.gob.mx/) con el mismo nombre y comprobar
su huella SHA-256 (en PowerShell: `Get-FileHash data/raw/<archivo> -Algorithm SHA256`).

| Archivo | Conjunto | Publica | Página del conjunto en el portal | Fecha de descarga | Filas | Columnas | SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ReportesAgua20222024.csv` | Reportes de agua (2022 a 2024) | SACMEX | https://datos.cdmx.gob.mx/dataset/reportes-de-agua | 2026-09-16 | 313,756 | 12 | `b4598427aa4669259678428946a84d94341d2372d312f9c5fcc79ea35be6d809` |
| `locatel0311-2023.csv` | Solicitudes *0311 Locatel (2023) | ADIP | https://datos.cdmx.gob.mx/dataset/0311 | 2026-09-16 | 569,362 | 16 | `487bd22dc9b49f89316f79cb752a239c2838a82714f6214fd32b23271e2396a9` |

Ambos archivos vienen en UTF-8 sin BOM, separados por comas, con encabezado y con los faltantes escritos como `NA`.

## Capas geográficas y de contexto

Se descargan solas con `python src/descargar_capas.py`, que las guarda en `data/raw/capas/<nombre>/` y escribe
`data/raw/capas/manifiesto_capas.csv` con la URL exacta de cada recurso, la fecha, el tamaño y la huella SHA-256.
Todas vienen del Portal de Datos Abiertos de la CDMX.

| Archivo | Contenido | Página del conjunto | Fecha de descarga | SHA-256 |
| --- | --- | --- | --- | --- |
| `alcaldias/alcaldias.geojson` | Límite de las 16 alcaldías (polígono de la CDMX) | https://datos.cdmx.gob.mx/dataset/alcaldias | 2026-11-29 | `c02e3bb3e42281cf874b8e26b68514a7f34189b6209af51e79f7d1a87b0f1285` |
| `colonias/colonias.geojson` | Colonias (IECM), 1,814 polígonos | https://datos.cdmx.gob.mx/dataset/coloniascdmx | 2026-11-29 | `d3a9f2da4bfbce13e019de61e4af2a2733c020a7ac90c02e68dfac653e620dc3` |
| `codigos_postales/codigos_postales.geojson` | Polígonos de código postal, 1,215 | https://datos.cdmx.gob.mx/dataset/codigos-postales | 2026-11-29 | `712adf15951bba395b0fc23e562ade32bf430ebf663e58891e105f90312476a9` |
| `atlas_inundaciones/atlas_inundaciones.zip` | Atlas de Riesgo, peligro por inundación por AGEB (SPCGIR 2019, periodo de retorno de 5 años) | https://datos.cdmx.gob.mx/dataset/atlas-de-riesgo-inundaciones | 2026-11-29 | `c36577bf7cea77ae6f06b631b60636c4de93ce36f7fd7321704e06ed313513db` |
| `censo_ageb_demografia/censo_ageb_demografia.geojson` | Censo 2020, población por AGEB urbana | https://datos.cdmx.gob.mx/dataset/caracteristicas-demograficas-de-la-poblacion-ageb-censo-2020 | 2026-11-29 | `1c1c5a733d6c6d6ff29a3c699ba59d61d9e2dee933799c4adf3606a518045319` |
| `censo_ageb_internet/censo_ageb_internet.geojson` | Censo 2020, % de viviendas con internet por AGEB | https://datos.cdmx.gob.mx/dataset/viviendas-con-acceso-a-internet-censo-2020 | 2026-11-29 | `1f89ffc14465ec2ac077a65a5c96a6c71d6b1da832d2cbf457519480d2e74e71` |
| `ids_ageb/ids_ageb.csv` | Índice de Desarrollo Social 2020 (EVALÚA) por AGEB, en Latin-1 | https://datos.cdmx.gob.mx/dataset/indice-de-desarrollo-social-de-la-ciudad-de-mexico-2020 | 2026-11-29 | `33ebcae535fa9cf704e568d32183b4ab5884a5f2d5e32944cecf880bba9c12f9` |
| `ids_ageb/ids_ageb_diccionario.xlsx` | Diccionario del IDS por AGEB | (mismo conjunto) | 2026-11-29 | `377c0dd8c2652396cae618a4b583884f4688c58e8ec0be114a1136e8fc1f966e` |

Red vial: OpenStreetMap, descargada con osmnx (`python src/grafo_vial.py`, red `drive` dentro del polígono de la
CDMX) el 2026-11-29. OpenStreetMap cambia todos los días, así que una descarga posterior puede dar cifras un poco
distintas; el archivo usado es `data/processed/grafo.graphml` (125,039 nodos y 294,396 aristas en la componente
fuertemente conexa). Licencia ODbL, con atribución a los colaboradores de OpenStreetMap.

## Clima diario de 2023 (para la app)

Se descarga solo con `python src/clima_2023.py`, que guarda el JSON crudo y arma `data/processed/clima_2023.csv`
(un renglón por día, con la clase lluvia / normal / soleado y el escenario de ruteo sugerido).

| Archivo | Contenido | Fuente | Fecha de descarga | SHA-256 |
| --- | --- | --- | --- | --- |
| `clima/open_meteo_2023.json` | Lluvia diaria, horas de lluvia, nubosidad media, horas de sol y temperatura máxima y mínima del 1 de enero al 31 de diciembre de 2023 en 4 puntos (La Villa, Zócalo, Coyoacán/Tlalpan e Iztapalapa), hora de la CDMX | [API histórica de Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) (reanálisis ERA5 / ERA5-Land de Copernicus, CC BY 4.0) | 2026-12-06 | `ce3f39c6595da96ca8fa0b1f83a8d9e538225db3ffcf3b940e5c7d76addcdc07` |

El reanálisis tiene celdas de unos 10 km y suaviza las tormentas locales: el 21 de agosto de 2023, con 124
encharcamientos reportados, marca a lo más 4 mm. Por eso un día cuenta como de lluvia si llovió 2 mm o más en
alguno de los 4 puntos **o** si hubo encharcamientos reportados.

## Servicios que la app usa en línea (no se descargan)

La app Tomber no guarda estos archivos: el navegador los pide al abrirla, así que necesita internet.

| Servicio | Para qué | Licencia |
| --- | --- | --- |
| [OpenFreeMap](https://openfreemap.org), estilos `positron` (día) y `fiord` (noche) | Mapa base de la vista de manejo en tercera persona | Datos © colaboradores de OpenStreetMap (ODbL), mosaicos de OpenMapTiles |
| [MapLibre GL JS](https://maplibre.org) 4.7.1, desde unpkg | Dibuja la vista de manejo (mapa inclinado y hexágonos extruidos) | BSD-3 |
| Mosaicos de [OpenStreetMap](https://www.openstreetmap.org/copyright) | Mapas chicos de Folium (mini mapa, calendario, tipologías, distribución del tráfico) | ODbL |
| Google Fonts: Anton, IBM Plex Sans e IBM Plex Mono | Tipografía | SIL Open Font License |

## Archivos que no se usan

Otros archivos que hay en `data/raw/` pero que no se usan: `ReportesAgua20182021.csv` (su esquema de columnas
es distinto al de 2022 a 2024) y `locatel0311-2019.csv` a `locatel0311-2022.csv` y `locatel0311-2024.csv`
(el periodo principal es 2023; ver la P1, sección de selección de datos).
