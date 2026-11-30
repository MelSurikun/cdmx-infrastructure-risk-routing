# Modelo estrella

![Modelo estrella](img/modelo_estrella.png)

Script: `sql/08_modelo_estrella.sql` (esquema `dw`).

## Grano

**Un renglón por evento**: un reporte de SACMEX o una solicitud del *0311. Es el grano más fino que existe en
las fuentes, así que cualquier agregación (por celda, día, alcaldía, familia o canal) se obtiene sumando, sin
perder información. La tabla celda × día que usa el modelo es una agregación de este grano.

## Diagrama

```mermaid
erDiagram
    DIM_TIEMPO ||--o{ HECHOS_EVENTO : id_tiempo
    DIM_HORA ||--o{ HECHOS_EVENTO : id_hora
    DIM_CELDA ||--o{ HECHOS_EVENTO : id_celda
    DIM_COLONIA ||--o{ HECHOS_EVENTO : id_colonia
    DIM_FAMILIA ||--o{ HECHOS_EVENTO : id_familia
    DIM_CANAL ||--o{ HECHOS_EVENTO : id_canal
    DIM_UBICACION ||--o{ HECHOS_EVENTO : nivel_ubicacion

    HECHOS_EVENTO {
        bigint id_evento PK
        int id_tiempo FK
        int id_hora FK
        int id_celda FK
        int id_colonia FK
        int id_familia FK
        int id_canal FK
        smallint nivel_ubicacion FK
        text fuente "degenerada"
        text id_origen "degenerada, linaje"
        int n_eventos "medida aditiva"
        int dias_atencion "medida, solo 0311"
        bool concluido "medida"
    }
    DIM_TIEMPO {
        int id_tiempo PK "AAAAMMDD"
        date fecha
        int semana_iso
        int mes
        int trimestre
        text temporada "lluvias o secas"
        bool fin_de_semana
        bool hueco_abril_sacmex
    }
    DIM_HORA {
        int id_hora PK
        text franja "madrugada, manana, tarde, noche"
    }
    DIM_CELDA {
        int id_celda PK
        text celda_h3 "res 8"
        text alcaldia
        float pob
        float km_via
        float pct_sin_internet
        float ids
        int nivel_peligro_inundacion
        bool celda_urbana
    }
    DIM_COLONIA {
        int id_colonia PK
        text colonia
        text alcaldia
    }
    DIM_FAMILIA {
        int id_familia PK
        text familia
        text rol "primario, secundario"
        text sistema "agua_y_drenaje, pavimento"
        bool en_variable_objetivo
    }
    DIM_CANAL {
        int id_canal PK
        text canal
        text tipo_canal "digital, telefonico, ..."
        text fuente
    }
    DIM_UBICACION {
        smallint nivel_ubicacion PK
        text descripcion
        bool usada_en_modelo
    }
```

## Dimensiones

| Dimensión | Miembros | Jerarquía | Para qué sirve |
| --- | --- | --- | --- |
| `dim_tiempo` | 365 | día, semana, mes, trimestre, año; y temporada | Estacionalidad, hueco de abril, partición temporal |
| `dim_hora` | 24 | hora, franja | Turnos y evidencia de sesgo de reporte |
| `dim_celda` | 1,809 + "sin dato" | celda H3, alcaldía, ciudad | Unidad de análisis del modelo; trae el contexto (Censo, IDS, Atlas, vialidad) |
| `dim_colonia` | 1,814 + "sin dato" | colonia, alcaldía, ciudad | Lectura para personas (las colonias son nombres conocidos) |
| `dim_familia` | 8 | tipo original, familia, rol | Separa el evento primario de las fallas secundarias |
| `dim_canal` | 26 + "sin dato" | canal, tipo de canal, fuente | Sesgo de reporte y calidad de ubicación |
| `dim_ubicacion` | 4 | nivel | Dimensión de calidad: permite filtrar por precisión |

## Decisiones de diseño

- **Estrella y no copo de nieve.** Las dimensiones son chicas (la más grande tiene 1,815 filas), así que repetir
  la alcaldía en `dim_celda` y en `dim_colonia` no cuesta nada y evita uniones extra en cada consulta OLAP.
- **Dos jerarquías geográficas.** La celda H3 y la colonia no se anidan (una celda cruza varias colonias), así que
  son dimensiones separadas que coinciden en el nivel alcaldía.
- **Miembro "sin dato" (id = -1).** Los eventos sin celda (niveles 3 y 4) o sin canal no se pierden: apuntan a
  ese miembro y siguen contando en los totales.
- **Dimensiones degeneradas.** `fuente` e `id_origen` quedan en la tabla de hechos para poder regresar al
  registro original (linaje), sin crear tablas de una sola columna.
- **Medidas.** `n_eventos` es aditiva en todas las dimensiones; `dias_atencion` solo existe para el *0311 y se
  agrega con mediana o percentiles, no con suma.

## Validación

El script termina comparando conteos: `stg.hechos_evento`, `dw.hechos_evento` y la vista `dw.v_hechos` tienen
los mismos 223,353 renglones (`coincide`). La vista `dw.v_hechos` es la versión desnormalizada que usan los cubos
y el tablero.
