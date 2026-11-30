# Modelos de datos del proyecto

Esta carpeta explica cómo están organizados los datos, desde los CSV del portal hasta la tabla que usa el
modelo de clasificación. Los diagramas están en Mermaid (GitHub y la vista previa de VS Code los dibujan) y
también como imagen en `img/` para pegarlos en el reporte.

Orden de lectura sugerido:

| # | Archivo | Qué explica |
| --- | --- | --- |
| 1 | [modelo_relacional.md](modelo_relacional.md) | Los esquemas `raw`, `stg`, `geo` y `dw` de PostgreSQL y el camino de un registro |
| 2 | [modelo_estrella.md](modelo_estrella.md) | La tabla de hechos `dw.hechos_evento`, sus 7 dimensiones, el grano y por qué estrella |
| 3 | [modelo_multidimensional.md](modelo_multidimensional.md) | Jerarquías, medidas, la lattice de cuboides, qué se materializa y los 8 cubos de negocio |

Imágenes (las genera `python src/diagramas_modelos.py`):

| Imagen | Contenido |
| --- | --- |
| `img/modelos_propuestos.png` | Todos los modelos del proyecto (OLAP, caracterización, predicción y ruteo) con su estado |
| `img/flujo_datos.png` | Fuentes, raw, stg y geo, dw y archivos de Python |
| `img/modelo_estrella.png` | Hechos y dimensiones con sus columnas |
| `img/lattice.png` | Lattice base de 16 cuboides con los elegidos por el greedy HRU |

Aquí solo van los modelos **de datos**. Los modelos de machine learning entrenados y sus métricas van en
`data/processed/` (por ejemplo `metricas_modelos.csv`), para no mezclar los dos significados de "modelo".

Relación con las prácticas:

| Práctica | Qué se aplicó al proyecto | Dónde |
| --- | --- | --- |
| P02 Ingesta, limpieza y calidad | Etapas raw y stg, banderas en lugar de borrar, reglas entre atributos, atípicos | `sql/01` a `sql/05`, `sql/07_calidad.sql` |
| P03 Modelo multidimensional y ETL | Esquema estrella con llaves sustitutas, miembros "sin dato", validación de conteos | `sql/08_modelo_estrella.sql`, `modelo_estrella.md` |
| P04 Lattice y OLAP | Generación recursiva de cuboides, costo, qué materializar, exploración por cubos | `src/lattice_olap.py`, `sql/09_cubos_olap.sql`, `notebooks/03_cubos_olap.ipynb` |
