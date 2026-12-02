# language: es
# Reconstruido desde US14 y US19.

Característica: Compartir una selección sin datos personales
  Como cliente
  Quiero enviar mi selección a la óptica
  Sin compartir mi foto

  Escenario: US14 enlace sin foto y con vencimiento
    Cuando genero un enlace con dos o tres monturas
    Entonces el enlace muestra solo modelos, medidas y precios
    Y no incluye foto, sesión ni dato personal
    Y vence a los siete días
    Cuando intento abrirlo después del vencimiento
    Entonces veo que la selección no está disponible

  Escenario: US19 QR del catálogo
    Cuando la óptica descarga su QR
    Entonces el QR apunta al catálogo de esa óptica
    Y el catálogo aparece actualizado
    Y se advierte que localhost solo funciona en ese equipo
