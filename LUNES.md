# Dónde estamos (corte del 30 de noviembre de 2026)

Entrega interna: **9 de diciembre**. Según el calendario estamos en el **S5** (26 nov a 2 dic), pero el trabajo
real va en el **S4**: estamos **un sprint atrasados**. La base de datos y la tabla de modelado están completas;
falta el modelado fuerte, los niveles de riesgo, el ruteo y la app.

## 1. Estado por sprint

| Sprint | Tarea | Responsable | Estado |
| --- | --- | --- | --- |
| S1 | t1 Objetivo v2 | Juan | Hecho (`docs/objetivo_v2.md`); falta que los 3 lo aprueben |
| S1 | t2 Repositorio y entorno | Melanie | Hecho |
| S1 | t3 Staging y limpieza | Melanie | Hecho (`sql/01` a `sql/05`, conteos de la P1 coinciden) |
| S1 | t4 Capas geográficas | Melanie | Hecho (`src/descargar_capas.py`, `src/capas.py`) |
| S1 | t5 Malla H3 | Santiago | Hecho (`src/malla_h3.py`, `notebooks/02_malla_h3.ipynb`) |
| S1 | t6 Grafo vial | Santiago | Hecho (`src/grafo_vial.py`); falta usarlo en el ruteo |
| S2 | t8 Tabla `hechos_evento` | Melanie | Hecho (`sql/06`, `src/hechos_evento.py`) |
| S2 | t9 EDA | Melanie | Hecho en notebook (`01_eda.ipynb`); **falta armar el libro de Tableau** con los CSV de `data/processed/tableau/` |
| S2 | t10 Prueba de Knox | Santiago | **Falta** |
| S2 | t11 Modelo de sesgo (binomial negativa) | Juan | **Falta** |
| S3 | t12 Tabla de modelado | Santiago | Hecho (`src/modelado.py`, prueba de fuga en `src/validar_fuga.py`) |
| S3 | t13 Ingeniería de variables | Juan y Santiago | Hecho, salvo `factor_subregistro` (depende de t11) |
| S3 | t14 Clustering de tipologías | Melanie | **Falta** |
| S3 | t15 Reglas de asociación | Juan | **Falta** (el cubo C2 ya es la tabla de transacciones) |
| S4 | t16 Línea base y regresión logística | Santiago | Hecho (`notebooks/05_baseline.ipynb`) |
| S4 | t17 Random Forest y LightGBM | Santiago | **Falta, es lo más urgente** |
| S4 | t18 Desbalance y calibración | Juan | **Falta** |
| S4 | t19 Niveles de riesgo | Juan | **Falta** (las funciones ya están en `src/metricas.py`) |
| S4 | t20 SHAP | Melanie | **Falta** |
| S5 | t21 y t22 Ruteo adaptativo y su evaluación | Santiago | **Falta** (el grafo ya está listo) |
| S5 | t23 Evaluación final | Juan | **Falta** |
| S5 | t24 App Streamlit | Melanie | **Falta** |
| S6 | t25 a t28 Reporte, ZIP, presentación | Todos | **Falta** |

Además de lo que marcaba el plan, ya están hechos los temas de las prácticas aplicados al proyecto:
calidad de datos (P02, `sql/07_calidad.sql`), modelo estrella (P03, `sql/08_modelo_estrella.sql`) y lattice y
cubos OLAP (P04, `sql/09_cubos_olap.sql`, `src/lattice_olap.py`).

## Mapa de los modelos propuestos

![Modelos propuestos del proyecto](modelos/img/modelos_propuestos.png)

El proyecto encadena cinco etapas. Cada una usa la salida de la anterior:

1. **Datos.** La limpieza y la integración dejan una sola tabla de eventos georreferenciada y la malla de celdas.
2. **OLAP.** Responde **qué pasó**. El modelo estrella organiza los eventos y los cubos los resumen por zona,
   tiempo, familia y canal.
3. **Caracterización.** Explica **por qué** y **cómo** se presentan las fallas. Knox mide si los encharcamientos
   anteceden a las fallas, la binomial negativa mide el sesgo de reporte, K-means agrupa las zonas por su perfil
   y Apriori encuentra las fallas que aparecen juntas.
4. **Predicción.** Estima **qué va a pasar en las próximas 72 horas** en cada celda y lo convierte en cuatro
   niveles de riesgo.
5. **Decisión.** El ruteo usa esos niveles como costo de cada calle y la app lo muestra.

Hoy están completas las etapas 1 y 2 y la base de la 4. Faltan la 3 completa, los modelos no lineales y los
niveles de la 4, y toda la 5.

## La parte OLAP en un párrafo

La parte OLAP convierte los 223,353 eventos en información que se puede consultar desde varias perspectivas. El
modelo estrella (`sql/08_modelo_estrella.sql`) pone en el centro la tabla de hechos `dw.hechos_evento`, con un
renglón por evento y las medidas número de eventos, días de atención y concluido. Alrededor tiene siete
dimensiones con jerarquías: tiempo (día a año y temporada), hora (hora y franja), celda H3 (celda, alcaldía y
ciudad), colonia, familia de falla (familia y rol), canal (canal, tipo y fuente) y calidad de ubicación. Sobre
ese modelo, `src/lattice_olap.py` genera de forma recursiva la lattice de cuboides, como en la Práctica 04: 16
cuboides al combinar familia, espacio, tiempo y canal, y 81 si se cuentan sus jerarquías. El script mide cuántas
filas tiene cada cuboide y aplica el algoritmo greedy de Harinarayan, Rajaraman y Ullman para decidir cuáles
conviene materializar: con cuatro cuboides además del superior, el costo de responder toda la lattice baja 78%.
Encima de la lattice, `sql/09_cubos_olap.sql` materializa ocho cubos de negocio con `GROUPING SETS`, `ROLLUP` y
`CUBE`. Cada cubo responde una pregunta concreta (por ejemplo, qué alcaldías tienen más fallas por km de vía, o
si las fallas suben en los tres días siguientes a un encharcamiento) y abre una pregunta de minería: clustering,
reglas de asociación, Knox o sesgo de reporte. Los cubos se refrescan con `python src/actualizar_cubos.py` y se
exportan a CSV para Tableau. La tabla de modelado celda × día es, a su vez, un cuboide de esta misma lattice,
calculado con ventanas de tiempo. Así, el OLAP responde qué pasó y el modelo de clasificación estima qué va a
pasar.

**Flujo de datos.** Cada esquema de la base es una etapa; ninguna modifica a la anterior.

![Flujo de datos](modelos/img/flujo_datos.png)

**Lattice de cuboides.** F familia, E espacio (celda), T tiempo (mes), C canal. En naranja, los cuboides que el
greedy HRU elige materializar.

![Lattice de cuboides](modelos/img/lattice.png)

**Efecto de materializar.** Costo de responder los 16 cuboides según cuántos se materializan.

![Selección greedy HRU](docs/figuras/cubos_hru.png)

## 2. Qué sigue, en orden de prioridad

1. **t17 LightGBM y Random Forest.** La regresión logística **no supera** a la línea base (PR-AUC 0.695 contra
   0.698), así que el proyecto necesita un modelo no lineal que sí la supere. Usar la misma partición y
   `M.evaluar` de `src/metricas.py`; agregar las filas a `data/processed/metricas_modelos.csv`. Idea: agregar como
   variable la tasa histórica de la celda calculada solo con fechas anteriores a t, y entrenar sin el hueco de abril.
2. **t19 Niveles de riesgo por escenario.** Los cortes fijados en julio se desplazan en agosto a diciembre (solo
   0.9% de celdas-día queda en crítico en lugar de 5%). Fijar cortes por escenario (seco y lluvia) o calibrar
   antes (t18). Esto es justo lo que necesita el ruteo.
3. **t21 y t22 Ruteo.** `ruta(origen, destino, fecha, escenario, λ)` sobre `data/processed/grafo.graphml`; cada
   arista ya trae su `celda_h3`. Costo = longitud × (1 + λ · riesgo de la celda).
4. **t24 App Streamlit.** Mapa de niveles por fecha, selector de escenario y ruta segura contra ruta corta.
5. **t10 Knox, t11 sesgo, t14 clustering, t15 Apriori, t20 SHAP.** Si falta tiempo, se recorta primero lo que dice
   la sección 8.1 del documento de contexto: reglas de asociación y calibración.
6. **Reporte final** (cada quien su sección), ZIP reproducible y presentación con demo.

## 3. Cifras clave (para el reporte y para la exposición)

| Concepto | Valor |
| --- | --- |
| Eventos integrados en 2023 | 223,353 (130,839 SACMEX + 92,514 *0311 de 4 temas) |
| Eventos con celda H3 | 98.2% |
| *0311 ubicadas solo por código postal | 56.2% (los canales telefónico e institucional nunca traen coordenada) |
| Malla | 1,809 celdas H3 de resolución 8 (0.85 km² cada una a esta latitud) |
| Grafo vial | 125,039 nodos, 294,396 aristas, 99.59% en la componente fuertemente conexa |
| Tabla de modelado | 654,858 filas celda × día, 39 variables, 23.7% de positivos |
| Línea base (prueba, ago a dic) | PR-AUC 0.698, recall en alto y crítico 46%, PAI 3.87 |
| Regresión logística | PR-AUC 0.695 (0.707 entrenada sin el hueco de abril) |

Hallazgos que vale la pena contar:

- Si hubo un encharcamiento en la celda o en sus vecinas en los últimos 3 días, la probabilidad de falla en las
  siguientes 72 h sube de 25% a 58% en lluvias (de 22% a 50% en secas). Es asociación, no causa: la prueba de
  Knox es la que tiene que confirmarlo.
- El 42% de las celdas concentra el 97.5% de las fallas: la falla es crónica de ciertos lugares.
- Iztapalapa casi no aparece en riesgo alto aunque es la alcaldía con más encharcamientos: es sesgo de reporte.
- En fin de semana se reporta menos de la mitad que en un día hábil: otra señal de sesgo de reporte.

**Dónde se concentran las fallas.** Fallas secundarias de 2023 por celda H3, en total y por km de vía.

![Mapa de fallas por celda](docs/figuras/eda_3_mapa_celdas.png)

**Qué pasa después de un encharcamiento.** Fallas en los 3 días siguientes según cuántos encharcamientos hubo
ese día (1 = días sin encharcamientos).

![Desfase encharcamiento y fallas](docs/figuras/cubo_c3_desfase.png)

**Por qué se necesita el nivel 2 de ubicación.** Solo el canal digital del *0311 trae coordenada.

![Calidad de ubicación por canal](docs/figuras/cubo_c4_canal.png)

**Niveles de riesgo en la prueba.** La tasa real de fallas sube de bajo a crítico en los dos modelos.

![Niveles de riesgo en la prueba](docs/figuras/baseline_niveles.png)

## 4. Si el profesor pregunta por el modelo estrella o la tabla de hechos

![Modelo estrella](modelos/img/modelo_estrella.png)

Detalle completo en `modelos/modelo_estrella.md`.

**Tabla de hechos.** Es `dw.hechos_evento`. Cada renglón es un evento: un reporte de SACMEX o una solicitud del
*0311. Ese es el **grano**, el más fino que tienen las fuentes, así que cualquier resumen (por celda, día,
alcaldía o familia) sale sumando sin perder información. Son 223,353 eventos.

**Medidas.** `n_eventos` (aditiva en todas las dimensiones), `dias_atencion` (solo *0311; se resume con mediana,
no con suma) y `concluido` (para el porcentaje de solicitudes atendidas).

**Siete dimensiones.**

| Dimensión | Jerarquía |
| --- | --- |
| Tiempo | día, semana, mes, trimestre, año; y temporada (lluvias o secas) |
| Hora | hora, franja del día |
| Celda H3 | celda, alcaldía, ciudad (con el contexto del Censo, IDS, Atlas y vialidad) |
| Colonia | colonia, alcaldía, ciudad |
| Familia de falla | tipo original, familia, rol (encharcamiento primario; las demás secundarias) |
| Canal | canal, tipo de canal, fuente |
| Calidad de ubicación | coordenada, código postal, solo alcaldía, sin ubicación |

**¿Por qué estrella y no copo de nieve?** Las dimensiones son chicas (la más grande tiene unos 1,800
renglones). Repetir la alcaldía en cada dimensión no cuesta nada y evita uniones en cada consulta.

**Detalles que lucen:**

- La celda y la colonia son dos jerarquías geográficas separadas porque no se anidan (una celda cruza varias
  colonias); coinciden en el nivel alcaldía.
- Miembro "sin dato" (id = -1): los eventos sin ubicación no se pierden y siguen contando en los totales.
- `fuente` e `id_origen` son dimensiones degeneradas: permiten regresar al registro original.
- Validación: staging, hechos y la vista desnormalizada tienen los mismos 223,353 renglones.
- Sobre la estrella está la lattice de la P04: 16 cuboides en la base y 81 con jerarquías. El greedy HRU elige
  qué materializar; con 4 cuboides extra el costo de consulta baja 78%.
- La tabla de modelado celda × día es un cuboide de esa misma lattice. Los cubos dicen qué pasó; el modelo estima
  qué va a pasar en las siguientes 72 horas.

**Si pregunta qué preguntas de negocio responde:** son los 8 cubos de `docs/analisis_cubos.md` (alcaldías con más
fallas por km, fallas que aparecen juntas, efecto de un encharcamiento en los días siguientes, calidad por canal,
celdas crónicas, horarios, relación con el Atlas y tiempo de atención).

**Respuesta corta sobre el avance:** "La base de datos está completa: integración, modelo estrella, cubos y la
tabla de modelado con su prueba de fuga de información. Ya tenemos la línea base evaluada. Esta semana entrenamos
los modelos no lineales, fijamos los niveles de riesgo y empezamos el ruteo, porque el grafo vial ya está listo."

## 5. Cómo reproducir todo en otra computadora

```
python src/descargar_capas.py       # capas del portal (una vez)
$env:PGPASSWORD = '<contraseña>'     # en PowerShell
python src/actualizar_cubos.py      # capas, hechos, malla, estrella, cubos, modelado y prueba de fuga
```

Antes hay que tener los CSV de SACMEX y *0311 en `data/raw/` y haber corrido `sql/01` a `sql/05` (ver README). La
primera vez también se descarga el grafo vial y tarda unos minutos. Después se corren los notebooks en orden.

## 6. Dónde está cada cosa

| Para ver | Abrir |
| --- | --- |
| Objetivo v2 y definición del problema | `docs/objetivo_v2.md` |
| Cómo están organizados los datos | `modelos/README.md` |
| Preguntas de negocio y cubos | `docs/analisis_cubos.md`, `notebooks/03_cubos_olap.ipynb` |
| Variables del modelo | `docs/diccionario_variables.md` |
| Fuentes y huellas SHA-256 | `docs/fuentes_datos.md` |
| Qué hizo quién y cuándo | `docs/bitacora.md` |
| Figuras para el reporte | `docs/figuras/`, `modelos/img/` |
| Métricas de los modelos | `data/processed/metricas_modelos.csv` |
