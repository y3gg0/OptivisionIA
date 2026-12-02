# language: es
# Reconstruido desde US01, US02, US03, US04, US05 y US30. No es el original del ZIP.

Característica: Análisis facial orientativo con consentimiento previo
  Como cliente de una óptica
  Quiero analizar mi rostro en el navegador
  Para recibir recomendaciones orientativas sin enviar mi imagen a un servidor

  Antecedentes:
    Dado que abro el flujo de cliente de una óptica activa

  Escenario: US30 la cámara permanece bloqueada sin consentimiento
    Cuando intento capturar o analizar sin marcar la casilla de consentimiento
    Entonces la cámara no se inicializa
    Y el análisis no se ejecuta
    Y el servidor no registra ninguna imagen

  Escenario: US30 el consentimiento se registra con fecha y sin imagen
    Cuando acepto el aviso de finalidad, duración y resultado orientativo
    Entonces el consentimiento queda registrado con identificador aleatorio y fecha
    Y el registro no contiene imagen ni dato biométrico

  Escenario: US01 captura con cámara frontal
    Cuando enciendo la cámara y permito el acceso
    Entonces veo la imagen en vivo con la malla de 468 puntos
    Y el HUD muestra resolución real, ppp aproximados y FPS de inferencia
    Y puedo capturar, repetir o analizar la foto

  Escenario: US01 límite de archivo
    Cuando subo un JPG de 10 MB que decodifica correctamente
    Entonces la imagen se acepta
    Cuando subo un archivo de más de 10 MB o un PNG inválido
    Entonces la aplicación lo rechaza con un mensaje legible

  Escenario: US02 validaciones de la foto
    Cuando la foto no contiene rostro
    Entonces se rechaza con el motivo "sin rostro"
    Cuando la foto contiene más de un rostro
    Entonces se rechaza con el motivo "varios rostros"
    Cuando la iluminación sobre el rostro es insuficiente
    Entonces se rechaza indicando mejorar la luz
    Y un análisis válido avanza automáticamente al resultado

  Escenario: US03 clasificación en seis formas
    Cuando el análisis es válido
    Entonces veo la forma estimada entre ovalado, redondo, cuadrado, corazón, oblongo y diamante
    Y veo las proporciones ancho/alto, frente/ancho y mandíbula/ancho
    Y la confianza se muestra como estabilidad heurística, nunca como probabilidad

  Escenario: US04 colorimetría orientativa
    Cuando el análisis es válido
    Entonces veo tono, subtono y una paleta de colores sugerida
    Y aparece el aviso de que es una aproximación RGB ajustable manualmente

  Escenario: US05 acceso a recomendaciones
    Cuando confirmo el resultado
    Entonces puedo continuar a las monturas compatibles
    Y puedo volver a repetir la captura
