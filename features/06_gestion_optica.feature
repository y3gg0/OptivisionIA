# language: es
# Reconstruido desde US21, US22, US23, US24 y US25.

Característica: Panel comercial de la óptica
  Como personal de óptica
  Quiero ver ventas y rotación
  Para reducir capital inmovilizado

  Escenario: US21 registrar venta
    Cuando confirmo una venta con stock disponible
    Entonces se guarda con fecha y hora
    Y el stock baja en una unidad
    Y queda vinculada a la recomendación si se indicó

  Escenario: US22 ranking por periodo
    Cuando elijo un periodo
    Entonces veo ranking de recomendaciones, pruebas y ventas
    Y el gráfico y la tabla usan datos reales del estado
    Y si no hay eventos veo un estado vacío

  Escenario: US23 baja rotación
    Dado el umbral configurado en 90 días
    Cuando una montura lleva 105 días sin venta y tiene stock
    Entonces se marca como baja rotación
    Cuando lleva exactamente 90 días
    Entonces no se marca
    Cuando registro una venta
    Entonces la marca desaparece y el stock baja

  Escenario: US24 capital inmovilizado
    Cuando calculo el capital
    Entonces uso costo de compra por stock de baja rotación
    Y veo el desglose por montura
    Y si falta el costo aparece un aviso en lugar de asumir cero o precio de venta

  Escenario: US25 sugerencias de reposición
    Cuando reviso las sugerencias
    Entonces veo formas, estilos y colores a reponer con su regla
    Y veo qué evitar reponer
    Y puedo descargar un PDF válido
