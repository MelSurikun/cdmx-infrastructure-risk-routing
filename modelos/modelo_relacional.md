# Modelo relacional: esquemas y flujo de datos

![Flujo de datos](img/flujo_datos.png)

La base `cdmx_riesgo` (PostgreSQL 17) tiene cuatro esquemas. Cada uno es una etapa; ninguna etapa modifica a la
anterior, así que siempre se puede volver al dato original.

| Esquema | Rol | Tablas | Lo crea |
| --- | --- | --- | --- |
| `raw` | Copia fiel de los CSV, sin limpiar | `reportes_agua`, `solicitudes_0311` | `sql/01`, `sql/02` |
| `stg` | Datos limpios de 2023 con banderas de calidad y la tabla integrada | `reportes_agua`, `v_reportes_agua`, `solicitudes_0311`, `mapa_familia`, `hechos_evento`, `v_anomalias` | `sql/04`, `sql/06` + `src/hechos_evento.py`, `sql/07` |
| `geo` | Capas geográficas y de contexto (geometría como texto WKT) | `alcaldias`, `colonias`, `codigos_postales`, `ageb`, `celdas_h3` | `src/capas.py`, `src/malla_h3.py` |
| `dw` | Modelo estrella y cubos | `hechos_evento`, `dim_*` (7), `v_hechos`, `mv_c1` a `mv_c8` | `sql/08`, `sql/09` |

La base no tiene PostGIS instalado, así que los cruces espaciales (punto en polígono, celda H3) se hacen en
Python con geopandas y h3, y el resultado se guarda como columnas normales (`cve_mun`, `ageb`, `cp`, `celda_h3`).
Si después se instala PostGIS, la columna `geom_wkt` de las tablas `geo.*` se convierte con
`ST_GeomFromText(geom_wkt, 4326)`.

## Camino de un registro

```mermaid
flowchart LR
    A[CSV del portal<br/>ReportesAgua20222024.csv<br/>locatel0311-2023.csv] -->|sql/02 COPY| B[raw.*<br/>texto tal cual]
    B -->|sql/04 tipos, 2023,<br/>familia, banderas| C[stg.reportes_agua<br/>stg.solicitudes_0311]
    C -->|src/hechos_evento.py<br/>une fuentes, nivel de ubicación,<br/>alcaldía, colonia, AGEB, CP, celda| D[stg.hechos_evento<br/>223,353 eventos]
    G[Capas del portal<br/>alcaldías, colonias, CP,<br/>Censo, IDS, Atlas] -->|src/capas.py| H[geo.*]
    H --> D
    H -->|src/malla_h3.py| I[geo.celdas_h3<br/>1,809 celdas]
    D -->|sql/08 ETL| E[dw.hechos_evento + dim_*]
    I --> E
    E -->|sql/09| F[dw.mv_c1 a mv_c8<br/>cubos de negocio]
    D -->|src/modelado.py| M[modelado.parquet<br/>celda x día]
    I --> M
```

## Tabla integrada `stg.hechos_evento`

Es el contrato de la sección 6.4 del documento de contexto: una fila por evento, sin importar la fuente.

```mermaid
erDiagram
    STG_REPORTES_AGUA ||--o| STG_HECHOS_EVENTO : "fuente = sacmex"
    STG_SOLICITUDES_0311 ||--o| STG_HECHOS_EVENTO : "fuente = 0311, 4 temas"
    GEO_CELDAS_H3 ||--o{ STG_HECHOS_EVENTO : celda_h3
    GEO_CODIGOS_POSTALES ||--o{ STG_HECHOS_EVENTO : cp
    GEO_AGEB ||--o{ STG_HECHOS_EVENTO : ageb
    GEO_COLONIAS ||--o{ STG_HECHOS_EVENTO : cve_colonia
    GEO_ALCALDIAS ||--o{ STG_HECHOS_EVENTO : cve_mun
    STG_HECHOS_EVENTO {
        bigint id_evento PK
        text fuente
        text id_origen
        text familia
        timestamp fecha_hora
        text canal
        smallint nivel_ubicacion
        double lat_ubic
        double lon_ubic
        text cve_mun
        text colonia
        text ageb
        text cp
        text celda_h3
        bool hueco_abril
        bool coord_en_cdmx
    }
```

Qué entra: todos los reportes SACMEX de 2023 sin filas repetidas (130,839, todas las familias) y las
solicitudes *0311 de los cuatro temas del proyecto (92,514). En total 223,353 = 130,839 + 92,514, igual que en la P1.

Nivel de ubicación:

| Nivel | Significado | SACMEX | *0311 |
| --- | --- | --- | --- |
| 1 | Coordenada dentro del polígono de la CDMX | 99.65% | 39.83% |
| 2 | Solo código postal válido: se usa el punto representativo del CP | 0% | 56.21% |
| 3 | Solo alcaldía declarada (sin celda) | 0% | 0.02% |
| 4 | Sin ubicación | 0.35% | 3.94% |

El nivel 2 es necesario porque los canales telefónico e institucional del *0311 nunca traen coordenada (cubo C4).
El código postal mediano mide 0.44 km², menos que una celda H3 de resolución 8 (0.85 km² a esta latitud).
