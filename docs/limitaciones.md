# Limitaciones de la demo

## Qué no está implementado

- **US09 · graduación aproximada**: no hay campo de graduación ni prioridad por
  medidas de la receta. El motor solo usa forma, color y tamaño.
- **Cabello en colorimetría**: solo se muestrean cinco parches de piel. No se
  estima color de cabello ni se distingue del fondo.
- **Oclusión 3D**: el probador es composición 2D anclada a ojos. Con rotaciones
  laterales fuertes la montura no se recorta contra la cara; se pide mirar de frente.
- **Publicación de la app**: solo localhost. No hay HTTPS, dominio ni despliegue.
- **Correo real**: el buzón es simulado en `data/buzon.json`.
- **Notificación de caídas y disponibilidad mensual (US34)**: no aplicables.
- **Step definitions de Behave**: los `.feature` son especificación, no pruebas
  automatizadas. La verificación real está en `tests/` con pytest.

## Verificado en navegador (29-11-2026)

Comprobado en Chrome con la app corriendo en `127.0.0.1:5000`:

- `/cliente/OPT01` carga sin errores de consola; el modelo local se inicializa
  con delegado **GPU** desde `/static/models` y `/static/vendor/mediapipe`.
- El consentimiento envía `POST /api/consentimiento → 201` y avanza al paso 2.
- La subida de un PNG sin rostro se rechaza con el mensaje correcto, la lista de
  validaciones marca “rostro” en error y el paso no avanza. Esto confirma que el
  modelo funciona en modo IMAGE además de VIDEO.
- **Probador portado de `legacy/optimision_ia.py`** y verificado con landmarks
  sintéticos sobre un lienzo: ancho dibujado 58 px frente a 58.4 esperados
  (1.14 × distancia entre esquinas externas de los ojos), centro en X exacto,
  puente sobre la línea de los iris con −5 % de la distancia ocular, y borde
  superior más alto en el lado del ojo que sube (inclinación coherente).
  El espejo se aplica una sola vez y el canvas ya no se voltea por CSS.
- `/optica`: login, 6 tarjetas de métricas, capital inmovilizado S/ 520.00,
  gráfico de actividad 1052×440, 6 filas de catálogo y QR servido como PNG.
- `/admin`: login, 2 ópticas, monitoreo con 2 filas y 4 tarjetas sin alerta.

Correcciones derivadas de esa revisión: `[hidden]{display:none!important}` para
que modales y barra de estado no queden visibles, y el HUD conserva el mensaje
de “foto cargada” tras capturar.

## Qué no se pudo verificar

- **Cámara y probador en vivo**: requieren permiso de cámara y un rostro real.
  El código usa el modelo local y dibuja la malla, pero la alineación final de
  cada PNG se ajusta con `Probador.escala/offset` y no se validó visualmente.
- **Exactitud de clasificación (US37)**: no existe un dataset facial etiquetado
  autorizado. Los umbrales de `vision/geometria-rostro.js` son heurísticos y pueden fallar
  en rostros ambiguos; la confianza mostrada es estabilidad de márgenes, no
  probabilidad.
- **Colorimetría (US04)**: el muestreo RGB depende de la luz. Los umbrales
  (R−B ≥ 26 cálido, R−B ≤ 6 frío) son de demo, no de colorimetría profesional.
- **Rendimiento (US31)**: no se midió latencia en 4G (no hay red) ni FPS en el
  dispositivo objetivo. La inferencia se limita a ~15 FPS sobre el vídeo.
- **Safari/iOS (US35)**: probado sólo por revisión de código; `createImageBitmap`
  con `imageOrientation` puede requerir ajustes en Safari antiguo.
- **QR desde teléfono (US19)**: localhost no es alcanzable desde otro equipo.
- **Auditoría de seguridad (US32/US33)**: los permisos se validan en la API y se
  probaron accesos cruzados, pero eso no equivale a una auditoría.

## Decisiones registradas

1. **Flask + JSON** en lugar de base de datos, según la especificación, con
   escritura temporal + `os.replace` y respaldo `.bak`.
2. **Precios en céntimos enteros** para evitar errores de coma flotante.
3. **Un único `estado.json`** para que venta y descuento de stock se confirmen
   juntos dentro de `almacenamiento.transaccion`.
4. **Sin persistencia de imágenes**: la foto vive en Canvas/`ImageBitmap` y se
   descarta al cerrar la pestaña. `localStorage` no se usa.
5. **Impulso como desempate de 2 puntos** visible en la documentación del panel:
   no altera el porcentaje mostrado, solo el orden entre elegibles.
6. **Capital inmovilizado incluye stock inactivo** con baja rotación, porque
   sigue siendo inventario comprado. Se muestra en el desglose.
7. **Forma de montura vs. forma de rostro**: `montura.forma` es la forma física
   (rectangular, gato, ovalado…) y `formas_comp` lista las formas de rostro
   compatibles entre las seis del informe.
8. **PNG sintéticos**: al no recibir catálogo real, los 12 PNG se generan con
   Pillow en `scripts/setup_assets.py` y están identificados como sintéticos.
9. **`legacy/optimision_ia.py` no se recibió**: la carpeta existe con una nota;
   las fórmulas se portaron desde la especificación condensada.
