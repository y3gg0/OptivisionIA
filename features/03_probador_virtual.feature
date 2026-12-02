# language: es
# Reconstruido desde US10, US11, US12 y US13.

Característica: Prueba virtual con seguimiento del rostro
  Como cliente
  Quiero ver la montura sobre mi cara en tiempo real
  Para decidir con una referencia visual

  Escenario: US12 seguimiento en tiempo real
    Cuando activo el probador
    Entonces la montura se ancla a mis ojos y se mantiene al mover e inclinar la cabeza
    Y al acercarme o alejarme la escala se ajusta
    Y el espejo se aplica una sola vez a vídeo y montura
    Y al perder el rostro la montura desaparece en lugar de quedar flotando

  Escenario: US12 controles y exportación
    Cuando cambio de montura
    Entonces la cámara no se reinicia
    Cuando ajusto posición o escala y reinicio
    Entonces la montura vuelve al anclaje inicial
    Cuando pulso descargar
    Entonces obtengo un PNG con la composición actual, sin paneles técnicos

  Escenario: US13 comparación sobre la misma foto
    Cuando selecciono dos o tres favoritos
    Entonces veo las composiciones sobre la misma foto y geometría
    Y puedo intentar seleccionar una cuarta
    Pero la cuarta se bloquea con un mensaje

  Escenario: US10 favoritos de sesión
    Cuando guardo una montura como favorito
    Entonces aparece en mi lista de favoritos
    Cuando la quito
    Entonces desaparece de la lista
    Y al recargar la página los favoritos se pierden (memoria de sesión)

  Escenario: US11 detalle completo
    Cuando abro el detalle de una montura
    Entonces veo marca, modelo, material, medidas y precio
    Y si el stock es bajo veo las unidades restantes
