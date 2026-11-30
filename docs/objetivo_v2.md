# Objetivo v2 y definición del problema de minería de datos

Versión del 30 de noviembre de 2026. Sustituye al objetivo de la Práctica 01, que era descriptivo. Sigue la
recomendación del profesor del 27 de octubre: no salirse del objetivo principal y apoyar el ruteo en un modelo
de clasificación de riesgo.

## Objetivo general

Construir un modelo de minería de datos que clasifique el riesgo de falla de infraestructura en cada zona de la
Ciudad de México en cuatro niveles (bajo, medio, alto y crítico) y usar esos niveles como pesos en un ruteo
adaptativo que cambie según el escenario (día seco, día de lluvia, encharcamientos recientes).

## Objetivos específicos

1. **Integrar y caracterizar.** Unir los reportes de SACMEX y las solicitudes del *0311 de 2023 en una sola tabla
   de eventos georreferenciada, con banderas de calidad y nivel de precisión de la ubicación, y describir las
   fallas con un modelo multidimensional (cubos OLAP), tipologías de zona (clustering) y reglas de asociación.
2. **Predecir.** Entrenar y comparar modelos de clasificación que estimen la probabilidad de falla en cada zona en
   las próximas 72 horas, contra una línea base, y convertir esa probabilidad en cuatro niveles de riesgo.
3. **Decidir.** Implementar un ruteo sobre el grafo vial de la CDMX cuyo costo por calle dependa del nivel de
   riesgo del escenario, y medir cuánto riesgo evita y cuánta distancia extra cuesta.

En los tres se controla el sesgo de reporte ciudadano, para que los niveles no reflejen solo qué zonas reportan
más (variables de contexto social y evaluación por alcaldía).

## Problema de minería de datos

| Elemento | Definición |
| --- | --- |
| Tarea | Clasificación binaria supervisada con datos espacio temporales |
| Unidad de análisis | Celda hexagonal H3 de resolución 8 (0.85 km² a esta latitud) por día; 1,809 celdas × 362 días = 654,858 filas. Se eligió contra la resolución 9 porque esta deja el 2.1% de celdas-día con falla y es más fina que la ubicación por código postal (ver `notebooks/02_malla_h3.ipynb`) |
| Variable objetivo | y = 1 si en la celda ocurre al menos una falla (bache, coladera, desazolve, fuga o socavón) en los días t+1 a t+3; y = 0 si no. Tasa de positivos: 23.7% |
| Variables | Solo información disponible hasta el día t: encharcamientos recientes en la celda y sus vecinas, historial de fallas por familia, tiempo, lluvia aproximada, contexto físico (Atlas, vialidad) y social (población, IDS, % sin internet). Diccionario en `docs/diccionario_variables.md` |
| Partición | Temporal, nunca aleatoria: entrenamiento de enero a julio (validación TimeSeriesSplit por días) y prueba de agosto a diciembre de 2023 |
| Modelos | Línea base (tasa histórica de la celda), regresión logística, árbol de decisión, Random Forest y LightGBM |

## Niveles de riesgo

| Nivel | Corte sobre la probabilidad predicha |
| --- | --- |
| Crítico | 5% de celdas-día con mayor probabilidad |
| Alto | Siguiente 10% |
| Medio | Siguiente 25% |
| Bajo | 60% restante |

Los cortes se fijan en validación. Condición de validez: la tasa real de fallas debe subir de forma monótona de
bajo a crítico.

## Métricas y criterio de éxito

- **PR-AUC** como métrica principal (no accuracy: las clases están desbalanceadas).
- **Recall en alto y crítico**: qué porcentaje de las fallas reales cae en esos niveles.
- **PAI**: porcentaje de fallas capturadas entre porcentaje de área marcada.
- **Brier score** y curva de calibración.
- **Desempeño por alcaldía**, para revisar el sesgo de reporte.
- **Éxito**: el mejor modelo supera a la línea base en PR-AUC en el periodo de prueba. Referencia actual: línea
  base 0.698.

## Alcance

| Incluye | No incluye |
| --- | --- |
| Las 16 alcaldías, año 2023 | Ruteo en tiempo real (los datos se publican con meses de rezago) |
| Encharcamiento como evento primario | Pronóstico de lluvia |
| Baches, desazolve, coladeras, fugas y socavones como fallas secundarias | Afirmaciones causales |
| Ruteo por escenario (histórico y simulado) | Olas de calor, manifestaciones y deslaves |
| Modelos interpretables comparados contra una línea base | Redes neuronales como modelo principal |
