# Dónde estamos (actualizado el 6 de diciembre de 2026)

El proyecto debe quedar **terminado el domingo 6 de diciembre** y se entrega como la **Práctica 6** (reporte,
acta constitutiva, datos + código, presentación y video). La base de datos, el OLAP y la tabla de modelado están
completos, y también los modelos no lineales, la prueba de Knox, el ruteo y los diagramas de arquitectura (rama
`santiago-p6`), los niveles de riesgo por temporada y la calibración. También están la app
(Streamlit, rediseñada como Tomber), el clustering de tipologías de zona, las correlaciones, SHAP, la evaluación final
del modelo (con los criterios CE1 a CE7 del acta de la P01), Apriori, las excepciones en cubos y el libro de Tableau.
Ya no falta minería ni exploración: faltan los entregables.

## 1. Estado de las tareas

El tablero completo, con las tareas 1 a 39 y la fecha en que se realizó cada una, está en
[docs/plan_proyecto.md](docs/plan_proyecto.md).

- **Hechas:** 1 a 6, 8, 9 (EDA y libro de Tableau), 10 (Knox), 11 (binomial negativa), 12, 13, 16, 17 (árbol, Random Forest y LightGBM),
  18 (calibración y desbalance), 19 (niveles de riesgo por temporada), 14 (clustering), 15 (Apriori), 20 (SHAP),
  21 y 22 (ruteo y su evaluación), 23 (evaluación final), 24 (app), 32 (correlaciones), 33 (excepciones en cubos) y
  las agregadas 29 (calidad, P02), 30 (modelo estrella, P03), 31 (lattice y cubos, P04), 34 (métricas completas),
  35 (pipeline y Spark) y 36 (diagramas de arquitectura).
- **Nota sobre la app (t24):** rediseñada el 2026-12-06 como **Tomber** (cinco páginas, vista de manejo, calendario y
  análisis); pasa su verificación.
- **Pendientes de minería:** ninguna.
- **Criterios del acta de la P01:** se cumplen CE1 a CE6; **CE7 (interpretabilidad) queda parcial hasta que el
  profesor lo valide** (notebook 09, parte 3).
- **Pendientes de producto y cierre:** del S6, la 25 (reporte), 27 (presentación), 38 (acta) y 39 (video), y
  la 37 (evidencias) ya tiene todas sus capturas. La 26 arma la carpeta de entrega `Proyecto_Equipo3` con
  `python src/empaquetar_entrega.py`; si cambia algún documento, hay que volver a correrlo antes de entregar.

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

Hoy están completas las cinco etapas. En la 3 están Knox, la binomial negativa, K-means, Apriori y las
excepciones en cubos. La app ya muestra los niveles, el ruteo y las tipologías.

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

1. **Entregables de la Práctica 6** que faltan: reporte (t25), acta constitutiva (t38), presentación (t27) y video
   (t39). Van en sus subcarpetas de `temp/entrega/Proyecto_Equipo3/`; el entregable 3 y las evidencias ya están.
2. **Validación del profesor** para cerrar el CE7 del acta.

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
| Mejor modelo: LightGBM (prueba) | PR-AUC 0.745, recall en alto y crítico 49%, PAI 4.16 |
| Niveles de riesgo por temporada (t19) | tasa real de bajo a crítico 2%, 39%, 67% y 85%; alto + crítico entre 15% y 18% cada mes |
| Tipologías de zona (t14, K-Means k = 3) | crónica de fugas 439 celdas, crónica inundable 424, esporádica 190 y sin fallas 756; tasa real en la prueba 43%, 52%, 4% y 0% (descriptivo: los tipos usan todo 2023) |
| Evaluación final (t23) | LightGBM − línea base: +0.047 de PR-AUC (IC95 por días +0.040 a +0.053), mejor todos los meses; PR-AUC por alcaldía de 0.87 (Cuauhtémoc) a 0.23 (Milpa Alta) |
| SHAP (t20) | historia de la celda 45% de la importancia, contexto de la zona 41%, vecinas 8%, encharcamientos recientes 0.2% |
| Criterios del acta P01 (t23) | CE1 a CE6 se cumplen: 96.1% del *0311 con unidad espacial; 49.4% de las fallas en el 10% con mayor índice (línea base 44.9%); Spearman con el IDS de +0.58 a +0.39 al corregir; CE7 parcial |
| Apriori (t15, cubo C2) | 80 reglas; descontando la actividad de la celda, el lift baja a cerca de 1.2; encharcamiento → desazolve se sostiene (lift controlado 1.6, confianza 48%) |
| Excepciones (t33, cubo C1) | 7 de 1,152 celdas (residuo ajustado ≥ 3): hueco de abril desigual entre alcaldías y campañas de reporte en Coyoacán |
| Calibración (t18) | Brier 0.099; class_weight y submuestreo no mejoran la PR-AUC y suben el Brier a 0.132 |
| Knox (≤ 500 m, ≤ 72 h después) | O/E 1.15 (IC 1.10 a 1.22); encharcamiento → desazolve en 24 h, lift 2.0 |
| Ruteo (CE5, λ = 1, con los niveles de t19) | 0.23 fallas menos por ruta que rutas placebo con el mismo desvío (IC 0.10 a 0.38), con 0.6% de desvío mediano; con λ = 2, 0.38 menos con 2.1% |

Hallazgos que vale la pena contar:

- Si hubo un encharcamiento en la celda o en sus vecinas en los últimos 3 días, la probabilidad de falla en las
  siguientes 72 h sube de 25% a 58% en lluvias (de 22% a 50% en secas). La prueba de Knox lo confirma con
  permutaciones: el exceso está a menos de 500 m, sobre todo en las 24 h siguientes, y es más fuerte después del
  encharcamiento que antes. La falla que más lo sigue es la solicitud de desazolve, no el bache.
- El 42% de las celdas concentra el 97.5% de las fallas: la falla es crónica de ciertos lugares.
- Hay tres tipos de zona con fallas: crónica de fugas (dos de cada tres fallas son fugas), crónica inundable (drenaje
  y baches, el mayor peligro del Atlas) y esporádica (orilla urbana, donde además se reporta menos).
- Iztapalapa casi no aparece en riesgo alto aunque es la alcaldía con más encharcamientos: es sesgo de reporte. La
  evaluación final lo mide: solo 11% de sus fallas quedan en alto o crítico, y entre alcaldías el recall sigue a la
  tasa de reporte (Spearman 0.87).
- El modelo casi no usa los encharcamientos recientes (0.2% de la importancia en SHAP): ocurren donde ya hay fallas
  crónicas y el modelo le atribuye el riesgo a esa historia. Por eso el ruteo suma aparte el efecto inmediato del
  encharcamiento con el radio y la ventana de Knox.
- En fin de semana se reporta menos de la mitad que en un día hábil: otra señal de sesgo de reporte.
- Apriori confirma a Knox con otra técnica: en casi la mitad de las celdas-semana con encharcamiento alguien pide
  desazolve. Las demás reglas (baches, coladeras, fugas) solo reflejan que las zonas activas reportan de todo.
- El hueco de captura de abril no fue parejo: las fugas cayeron a 12% de lo normal en Iztapalapa y solo a 51% en
  Gustavo A. Madero. Las excepciones del cubo C1 lo encontraron sin que nadie se lo indicara.

**Dónde se concentran las fallas.** Fallas secundarias de 2023 por celda H3, en total y por km de vía.

![Mapa de fallas por celda](docs/figuras/eda_3_mapa_celdas.png)

**Qué pasa después de un encharcamiento.** Fallas en los 3 días siguientes según cuántos encharcamientos hubo
ese día (1 = días sin encharcamientos).

![Desfase encharcamiento y fallas](docs/figuras/cubo_c3_desfase.png)

**Por qué se necesita el nivel 2 de ubicación.** Solo el canal digital del *0311 trae coordenada.

![Calidad de ubicación por canal](docs/figuras/cubo_c4_canal.png)

**Niveles de riesgo en la prueba.** Con los cortes por temporada (t19), la tasa real de fallas sube de bajo a
crítico en las dos temporadas.

![Niveles de riesgo en la prueba](docs/figuras/niveles_1_tasa_real.png)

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
tabla de modelado con su prueba de fuga de información. LightGBM supera a la línea base (PR-AUC 0.745 contra
0.698), la prueba de Knox confirma el patrón encharcamiento → falla y, con los niveles de riesgo por temporada, el
ruteo evita fallas con menos de 1% de desvío mediano. La app ya lo muestra, y el clustering separa tres tipos de zona: crónica de fugas, crónica inundable y esporádica."

## 5. Cómo reproducir todo en otra computadora

```
python src/descargar_capas.py       # capas del portal (una vez)
$env:PGPASSWORD = '<contraseña>'     # en PowerShell
python src/actualizar_cubos.py      # capas, hechos, malla, estrella, cubos, modelado y prueba de fuga
```

Antes hay que tener los CSV de SACMEX y *0311 en `data/raw/` y haber corrido `sql/01` a `sql/05` (ver README). La
primera vez también se descarga el grafo vial y tarda unos minutos. Después se corren `src/knox.py`,
`src/modelos.py`, `src/ruteo.py` y `src/evaluar_ruteo.py` (paso 5 del README) y los notebooks en orden.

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
| Métricas de los modelos | `data/processed/metricas_modelos.csv`, `data/processed/metricas_umbral.csv` |
| Arquitectura, infraestructura y diagramas | `docs/arquitectura.md`, `docs/diagramas/`, `docs/infraestructura/` |
| Evidencias de ejecución por sección de la P6 | `docs/evidencias/` |
| La app demo (Tomber) | `streamlit run app/app.py` (prueba: `python src/verificar_app.py`; respaldo: `app/app_clasica.py`) |
| Tipologías de zona (clustering) | `notebooks/07_clustering.ipynb` y `src/clustering.py` |
| Correlaciones, SHAP y evaluación final | `notebooks/09_interpretacion_y_evaluacion.ipynb` (`src/correlaciones.py`, `src/shap_modelo.py`, `src/evaluacion_final.py`) |
| Sesgo de reporte, Apriori y excepciones en cubos | `notebooks/04_caracterizacion.ipynb` (`src/sesgo_reporte.py`, `src/apriori_c2.py`, `src/excepciones_c1.py`) |
| Qué evidencia va en cada sección de la P6 | `docs/evidencias/README.md` |
| Carpeta de entrega y ZIP del entregable 3 | `python src/empaquetar_entrega.py` → `temp/entrega/Proyecto_Equipo3/` (el ZIP queda en `Entregable3_Datos_y_Codigo/`) |
