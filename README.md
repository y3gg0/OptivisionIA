# OptiVision IA · demo web local

Demo funcional B2B2C para ópticas: análisis facial orientativo, colorimetría,
recomendación de monturas con stock real, **probador virtual en vivo con
seguimiento del rostro** y panel comercial con rotación y capital inmovilizado.

Todo corre en localhost, sin nube, sin pagos y sin base de datos externa.
La foto y los landmarks **nunca** salen del navegador ni se guardan en disco.

---

## 1. Requisitos verificados

| Componente | Versión usada |
|---|---|
| macOS (arm64) | 26.x |
| Python | 3.9.6 |
| Node.js / npm | 24.20.0 / 11.19.0 |
| Flask | 3.0.3 |
| MediaPipe Tasks Vision | 0.10.14 |
| Navegador de prueba | Chrome reciente (localhost) |

Windows: usa `py -3 -m venv .venv`, `.venv\Scripts\activate` y el resto es igual.

## 2. Instalación

```bash
cd "optiIA (DEMO)"          # esta carpeta
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm install                  # @mediapipe/tasks-vision para servir el modelo local
python scripts/seed_demo.py  # crea data/seed.json y data/estado.json (no sobrescribe)
python scripts/setup_assets.py  # copia WASM + descarga modelo + genera PNG sintéticos
python app.py
```

Abre **http://127.0.0.1:5000**.

`setup_assets.py` descarga una vez `face_landmarker.task` (3.7 MB) desde
`storage.googleapis.com`. Después de instalarlo **la demo funciona sin conexión**.

> Si `data/estado.json` ya existe, `seed_demo.py` no lo toca. Para regenerar:
> `python scripts/seed_demo.py --forzar` (borra los cambios locales).

## 3. Cuentas demo

| Rol | Correo | Contraseña |
|---|---|---|
| GNO | `gno@demo.local` | `Demo1234` |
| Trabajador GNO | `trabajador.gno@demo.local` | `Trabajo1234` |
| EcoLen | `ecolen@demo.local` | `Demo1234` |
| Trabajador EcoLen | `trabajador.ecolen@demo.local` | `Trabajo1234` |
| Admin | `admin@demo.local` | `Admin1234` |

El panel de óptica exige **doble credencial**: la cuenta de la óptica titular y la
de un trabajador activo de esa misma óptica (`POST /api/login-optica`). Solo con
ambas válidas se abre la sesión del panel.

Las contraseñas se guardan como PBKDF2-SHA256 con sal aleatoria. El buzón de
confirmación/recuperación es **simulado** y se escribe en `data/buzon.json`.

## 4. Rutas

| Ruta | Contenido |
|---|---|
| `/` | Portada y accesos |
| `/cliente/OPT01` | Consentimiento → captura → resultado → monturas → prueba |
| `/optica` | Acceso del personal de óptica |
| `/optica/panel` | Resumen, catálogo, ventas, QR |
| `/admin` | Ópticas, suspensión y monitoreo |
| `/seleccion/<token>` | Selección compartida sin foto ni datos personales |

## 5. Qué hace de verdad

- **Consentimiento** registrado con ID y fecha antes de tocar la cámara.
- **Cámara** con `getUserMedia`, malla de 468 landmarks dibujada en Canvas,
  HUD con resolución real, ppp de pantalla aproximados y FPS de inferencia.
- **Foto** JPG/PNG hasta 10 MB, orientación EXIF corregida y validaciones de
  rostro único, área mínima, iluminación y nitidez.
- **Seis formas de rostro** con reglas ordenadas y documentadas en
  `static/js/vision/geometria-rostro.js`; la confianza es estabilidad de márgenes, no probabilidad.
- **Colorimetría** por mediana RGB de cinco parches, con aviso y ajuste manual.
- **Recomendación** solo de monturas activas y con stock de esa óptica, con
  motivo, porcentaje heurístico y etiqueta de impulso.
- **Probador en vivo** accesible en un clic desde la captura (“Probar montura en
  vivo”, equivalente al `SPACE` del prototipo), portado de `legacy/optimision_ia.py`: recorta el margen
  transparente del PNG (`_recortar_transparencia`), ancla el ancho a
  1.14 × distancia entre esquinas externas de los ojos, centra el puente en la
  línea de los iris con −5 % de esa distancia, gira con la inclinación de los
  ojos, suaviza posición/escala/ángulo y aplica el espejo una sola vez.
- **Comparación** de 2–3 monturas sobre la misma foto (la cuarta se bloquea).
- **Enlace de selección** con vencimiento de 7 días y sin datos personales.
- **Panel de óptica**: alta/edición, importación CSV/XLSX con reporte por fila,
  venta atómica con descuento de stock, ranking, baja rotación, capital
  inmovilizado por costo de compra, sugerencias y PDF/CSV/QR.
- **Admin**: suspensión sin perder catálogo y monitoreo con alerta sobre 15 %.

## 6. API

`GET /api/catalogo/<optica>` · `POST /api/consentimiento` · `POST /api/analisis` ·
`POST /api/recomendar` · `POST /api/eventos` · `POST /api/selecciones` ·
`GET /api/selecciones/<token>` · `POST /api/registro|login|logout|confirmacion|recuperacion` ·
`GET|POST /api/optica/monturas` · `PATCH /api/optica/monturas/<id>` ·
`POST /api/optica/importar|ventas` · `GET /api/optica/dashboard|qr|enlace|reporte.pdf|reporte.csv` ·
`GET /api/admin/opticas` · `PATCH /api/admin/opticas/<id>` · `GET /api/admin/monitoreo`.

Códigos: 400 datos inválidos · 401 sin sesión · 403 sin permiso u óptica suspendida ·
404 no encontrado · 409 conflicto lógico. El rol y la óptica **siempre** se derivan
de la sesión, nunca del cuerpo enviado por el cliente.

## 7. Estructura

```
app.py                       API JSON + páginas Flask
core/
  almacenamiento.py          JSON atómico, bloqueo, transacciones y respaldo .bak
  validaciones.py            validación de campos de la API
  recomendador.py            motor de puntuación de monturas
  inventario.py              stock, ventas, rotación, capital e importación CSV
  cuentas.py                 PBKDF2, sesiones, roles y doble credencial
  reportes.py                PDF (reportlab) y CSV
data/seed.json               semilla inmutable
data/estado.json             estado editable (se crea con seed_demo.py)
templates/
  base.html                  layout común
  portada.html               portada pública
  cliente-flujo.html         flujo de 5 pasos del cliente
  panel-optica.html          panel de la óptica
  panel-admin.html           panel de administración
  seleccion-token.html       enlace de selección por token
  optica-no-disponible.html  óptica suspendida
static/css/                  base-global, pagina-cliente, panel-gestion
static/js/
  nucleo/utilidades-api.js   fetch JSON, avisos y formato
  vision/camara.js           getUserMedia y calidad de foto
  vision/modelo-rostro.js    MediaPipe Face Landmarker local
  vision/geometria-rostro.js proporciones y seis formas de rostro
  vision/colorimetria-piel.js muestreo RGB de piel
  vision/probador-virtual.js montura 2D sobre el vídeo
  paginas/flujo-cliente.js   consentimiento → captura → análisis → prueba
  paginas/panel-optica.js    catálogo, inventario, reportes y QR
  paginas/panel-admin.js     monitoreo de ópticas
static/models/               face_landmarker.task (descargado)
static/vendor/mediapipe vision_bundle.mjs + wasm (copiados de node_modules)
static/monturas/        PNG frontales con alfa (sintéticos de demo)
features/               7 .feature reconstruidos (ver features/README.md)
tests/                  pytest: recomendador, inventario, API
docs/                   matriz_cobertura.csv, registro_ejecucion.csv, limitaciones.md
scripts/                seed_demo.py, setup_assets.py
legacy/optimision_ia.py prototipo original recibido (referencia, no se ejecuta)
```

## 8. Pruebas ejecutadas

```bash
source .venv/bin/activate
python -m pytest tests -q
```

Resultado observado: **42 passed** (motor, inventario, API con estado aislado en
directorio temporal). Cubre elegibilidad, impulso como desempate, venta atómica e
idempotente, umbral estricto de rotación, capital por costo, importación parcial,
selección sin datos personales y vencida, acceso cruzado, suspensión de óptica y
monitoreo 15 % / 16 %.

No se ejecutaron pruebas de navegador automatizadas ni step definitions de Behave:
ver `docs/limitaciones.md` y `docs/registro_ejecucion.csv`.

## 9. Recursos de IA

- `@mediapipe/tasks-vision` 0.10.14, licencia **Apache-2.0**.
- `face_landmarker.task` (float16, v1) desde
  `https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task`.
- WASM y bundle se sirven desde `static/vendor/mediapipe`; no hay CDN en ejecución.

## 10. Limitaciones

Resumen honesto: sin graduación, sin estimación de cabello, sin oclusión 3D, sin
HTTPS, sin despliegue remoto, y la exactitud de clasificación no está medida
(no hay dataset etiquetado). El detalle completo está en `docs/limitaciones.md`
y la trazabilidad US01–US37 en `docs/matriz_cobertura.csv`.
