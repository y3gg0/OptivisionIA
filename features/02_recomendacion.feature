# language: es
# Reconstruido desde US06, US07, US08 y US09.

Característica: Recomendación de monturas por compatibilidad
  Como cliente
  Quiero ver solo monturas disponibles de esa óptica
  Para elegir con información comprensible

  Escenario: US06 solo activas con stock de la óptica
    Cuando consulto recomendaciones de la óptica OPT01
    Entonces no aparecen monturas de otra óptica
    Y no aparecen monturas inactivas
    Y no aparecen monturas con stock cero
    Y si ninguna cumple el umbral veo un mensaje sin compatibles

  Escenario: US07 motivo, porcentaje y etiqueta de impulso
    Cuando recibo una recomendación
    Entonces veo el motivo de forma, color y tamaño
    Y veo el porcentaje heurístico del puntaje
    Y si la montura está impulsada aparece su etiqueta

  Escenario: US08 filtros sin repetir el análisis
    Cuando aplico estilo, material, color y precio máximo
    Entonces la lista se filtra sobre los elegibles ya calculados
    Y el análisis facial no se repite
    Cuando limpio los filtros
    Entonces recupero la lista completa

  Escenario: US09 graduación solo en sesión
    Cuando indico mi graduación aproximada
    Entonces solo se usa en esta sesión y no se persiste
    Y las recomendaciones priorizan medidas
    Y aparece el aviso de validación profesional en la óptica
    # Este escenario NO está implementado en la demo: ver docs/limitaciones.md
