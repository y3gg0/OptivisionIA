# Features

Los siete archivos `.feature` de esta carpeta fueron **reconstruidos** a partir de la
tabla de trazabilidad US01–US37 de `instrucciones_construccion.md`, porque el ZIP
`OptiVision-IA-Pruebas-Aceptacion.zip` no estaba disponible en el entorno de
construcción.

No deben presentarse como los originales del informe. Para la entrega académica:

1. Sustituir cada archivo por el `.feature` original del ZIP sin modificarlo.
2. Revisar que los escenarios reconstruidos cubran los criterios reales.
3. Actualizar `docs/matriz_cobertura.csv` con la referencia exacta de cada criterio.

No se implementaron step definitions de Behave. Los escenarios son **especificación
legible**, no pruebas automatizadas ejecutadas. La ejecución real de negocio y API
está en `tests/` con pytest (`42 passed`).
