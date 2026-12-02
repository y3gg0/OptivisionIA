# language: es
# Reconstruido desde US15, US16, US17, US18 y US20.

Característica: Gestión del catálogo de la óptica
  Como personal de óptica
  Quiero administrar mis monturas
  Para vender solo lo que existe en stock

  Escenario: US15 alta de montura
    Cuando completo marca, modelo, forma, medidas, precio y stock
    Entonces la montura se crea activa
    Y aparece en el catálogo de mi óptica
    Y sus campos inválidos se rechazan con mensaje por campo

  Escenario: US16 importación parcial
    Cuando importo un CSV con filas válidas e inválidas
    Entonces las válidas se incorporan
    Y veo el número de fila de cada error
    Y veo el total importado

  Escenario: US17 desactivar y reactivar
    Cuando desactivo una montura
    Entonces deja de mostrarse al cliente
    Cuando la reactivo
    Entonces vuelve a estar disponible sin perder su historial

  Escenario: US18 stock
    Cuando actualizo el stock de 3 a 2 por una venta
    Entonces la unidad se descuenta una sola vez
    Cuando intento vender sin stock o guardar stock negativo
    Entonces la operación se rechaza

  Escenario: US20 impulso
    Cuando marco una montura como impulsada
    Entonces solo desempata entre monturas ya elegibles
    Y el porcentaje mostrado no cambia
    Cuando quito el impulso
    Entonces deja de priorizarse
