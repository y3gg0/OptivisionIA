# language: es
# Reconstruido desde US26, US27, US28, US29.

Característica: Cuentas y administración
  Como administrador
  Quiero supervisar ópticas y fallos
  Para mantener la demo operativa

  Escenario: US26 registro de óptica
    Cuando registro nombre comercial, RUC, correo y contraseña
    Entonces la cuenta se crea con contraseña hasheada
    Y el correo duplicado se rechaza
    Y la confirmación llega al buzón simulado local, marcado como simulado

  Escenario: US27 inicio de sesión
    Cuando ingreso credenciales correctas
    Entonces entro al panel de mi óptica
    Cuando ingreso credenciales incorrectas
    Entonces veo un error genérico que no revela si el correo existe
    Y puedo solicitar un enlace de recuperación simulado

  Escenario: US28 suspensión de óptica
    Cuando el administrador suspende una óptica
    Entonces el cliente recibe acceso bloqueado
    Y su catálogo se conserva
    Cuando la reactiva
    Entonces el catálogo vuelve intacto

  Escenario: US29 monitoreo de fallos
    Dado 100 análisis con 15 fallos
    Entonces no se activa la alerta
    Dado 100 análisis con 16 fallos
    Entonces se activa la alerta del 15 %
    Y se muestra el motivo más frecuente
    Y no se guarda ninguna imagen
