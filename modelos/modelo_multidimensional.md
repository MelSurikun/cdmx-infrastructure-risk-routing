# Modelo multidimensional: jerarquías, lattice y cubos

Scripts: `src/lattice_olap.py` (lattice, costo y selección) y `sql/09_cubos_olap.sql` (cubos de negocio).
Resultados y lectura: `notebooks/03_cubos_olap.ipynb` y `docs/analisis_cubos.md`.

## Dimensiones y jerarquías del cubo

```mermaid
flowchart BT
    subgraph Espacio
        E1[celda H3] --> E2[alcaldía] --> E3[ciudad]
        E4[colonia] --> E2
    end
    subgraph Tiempo
        T1[día] --> T2[semana] --> T3[mes] --> T4[trimestre] --> T5[año]
        T3 --> T6[temporada]
        H1[hora] --> H2[franja]
    end
    subgraph Familia
        F1[tipo original] --> F2[familia] --> F3[rol]
    end
    subgraph Canal
        C1[canal] --> C2[tipo de canal] --> C3[fuente]
    end
```

Medidas: número de eventos (suma), celdas distintas (conteo distinto), días de atención (mediana y percentil 90),
% concluidas, eventos por km de vía y por km² (medidas derivadas, se dividen después de agregar).

## Lattice de cuboides

Para la lattice se usan cuatro dimensiones con dos niveles cada una (más "todo"):

| Dimensión | Nivel fino | Nivel agregado |
| --- | --- | --- |
| Familia (F) | familia | rol |
| Espacio (E) | celda H3 | alcaldía |
| Tiempo (T) | mes | temporada |
| Canal (C) | tipo de canal | fuente |

`generar_cuboides()` recorre las dimensiones de forma recursiva y, en cada una, elige un nivel o "todo". Con un
solo nivel por dimensión salen 2⁴ = **16 cuboides** (lattice base); con los dos niveles salen 3⁴ = **81**.
Cuboides con jerarquías por número de dimensiones: 1 de nivel 0, 8 de nivel 1, 24 de nivel 2, 32 de nivel 3 y
16 de nivel 4.

![Lattice](img/lattice.png)

Filas de cada cuboide de la lattice base (todos suman los mismos 223,353 eventos, lo comprueba el script):

| Dimensiones | Cuboide | Filas |
| --- | --- | --- |
| 0 | total | 1 |
| 1 | tipo_canal / familia / mes / celda | 6 / 8 / 12 / 1,119 |
| 2 | F×C / T×C / F×T / E×C / F×E / E×T | 34 / 68 / 92 / 4,222 / 6,486 / 11,442 |
| 3 | F×T×C / F×E×C / E×T×C / F×E×T | 358 / 14,064 / 32,462 / 41,057 |
| 4 | F×E×T×C | 64,744 |

## Qué conviene materializar (greedy HRU)

Responder un cuboide cuesta las filas del cuboide materializado más pequeño que lo contiene. El algoritmo greedy
de Harinarayan, Rajaraman y Ullman (1996) materializa, en cada paso, el cuboide que más baja el costo total de
responder los 16:

| Paso | Materializa | Beneficio (filas ahorradas) | Costo total |
| --- | --- | --- | --- |
| 0 | familia × celda × mes × canal (siempre) | | 1,035,904 |
| 1 | familia × mes × canal | 515,088 | 520,816 |
| 2 | familia × celda × canal | 202,720 | 318,096 |
| 3 | celda × mes × canal | 64,564 | 253,532 |
| 4 | familia × celda × mes | 23,687 | 229,845 |

Con 4 cuboides además del superior, el costo baja 78%. El primero (358 filas) ya responde todos los resúmenes
sin espacio, que son los que más se consultan en un tablero.

## Cubos de negocio

Además de la lattice genérica, `sql/09_cubos_olap.sql` materializa 8 cubos que responden preguntas concretas.
Usan `GROUPING SETS`, `ROLLUP` y `CUBE` para traer varios niveles de agregación en una sola consulta.

| Cubo | Pregunta | Dimensiones | Operación OLAP |
| --- | --- | --- | --- |
| C1 | ¿Qué alcaldías concentran más fallas por km de vía y cómo cambia en lluvias? | alcaldía × temporada × mes × familia | roll up mes → temporada → total |
| C2 | ¿Qué fallas aparecen juntas en la misma celda y semana? | celda × semana × familia | slice por nivel de ubicación 1 y 2 |
| C3 | ¿Tras un día con muchos encharcamientos suben las fallas en los 3 días siguientes? | día (con desfase) × familia | cube sobre tipo de día y familia |
| C4 | ¿Qué canal reporta qué, dónde y con qué calidad de ubicación? | fuente × tipo de canal × canal × alcaldía × familia | drill down fuente → tipo → canal |
| C5 | ¿Qué celdas tienen fallas crónicas y cuáles esporádicas? | celda × mes | agregación por celda |
| C6 | ¿A qué hora y día se reporta cada familia? | hora × día de la semana × familia | pivot hora × día |
| C7 | ¿Coinciden las fallas con el peligro del Atlas de Inundaciones? | nivel de peligro × familia | dice por nivel |
| C8 | ¿Cuánto tarda en concluirse una solicitud *0311? | alcaldía × familia | cube |

## Del cubo al modelo

La tabla `modelado.parquet` es un cuboide de esta misma lattice (celda × día × familia) calculado con ventanas
de tiempo: cada variable del modelo es una agregación OLAP sobre `hechos_evento` hasta el día t, y la variable
objetivo es la misma agregación en los días t+1 a t+3. Los cubos responden qué pasó; el modelo de clasificación
estima qué va a pasar en las próximas 72 horas.
