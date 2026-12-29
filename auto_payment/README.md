# Systore · Cobro automático de facturas para Odoo 18

Adaptación de gateway_payments 19.0.1.1.1 (OpenAI, LGPL-3). Módulo independiente
para instalaciones con Ventas y Contabilidad. No migra datos del módulo original.

## Configuración y uso

1. Instale auto_payment en una base de pruebas y seleccione la compañía Systore.
2. Como administrador contable abra Contabilidad → Configuración → Ajustes.
   En Facturas de clientes busque «Cobros automáticos Systore» y pulse
   «Configurar cobros automáticos». Desde la versión 18.0.1.1.2 este acceso
   sustituye el menú independiente y conserva las reglas existentes.
3. Cree una regla con nombre, diario de cobros (vea las opciones abajo)
   y cuenta de fondos de banco, efectivo o activo circulante. Use una cuenta compatible
   con la moneda y las restricciones del diario. La cuenta de ingresos de la venta no cambia.
4. Deje el cliente vacío y seleccione la regla en la cotización o factura en borrador.
   La venta transmite la selección a las facturas nuevas. Puede cambiarla antes de publicar.
   Para cobrar siempre a una dirección de facturación exacta, asígnela a la regla.
   La selección explícita prevalece. Dejar la selección vacía permite que se aplique
   la regla del cliente al publicar. Marque «Omitir cobro automático» para excluir la factura.
5. Publique y revise el pago desde la factura. Para una venta de $1,160 MXN sin saldo
   aplicado previamente, el pago carga $1,160 a fondos y abona $1,160 a clientes.
   El saldo queda en cero. No se calculan comisiones ni se generan descuentos.

## Tipos de diario desde 18.0.1.1.1

- Banco, efectivo y tarjeta requieren un método de cobro manual y crean un pago estándar.
- Varios (operaciones varias), Ventas y Compras generan un asiento contable directo
  conciliado con la factura. No requieren un método de cobro manual.
  Puede abrirlo desde «Asiento de cobro». Consume numeración del diario elegido.
  Se recomienda un diario separado si se desea conservar la numeración de facturas.
  No aparece en la lista de pagos ni dispara procesos que dependan de account.payment.
  El usuario debe poder publicar asientos en ese diario. Compras solo designa el diario
  del asiento de cobro y no activa pagos de facturas de proveedor.

## Alcance y precauciones

- La regla confirma fondos ya recibidos. No consulta al banco ni procesa cargos reales.
  Evite asignarla a clientes genéricos, ventas a crédito o contactos compartidos entre canales.
  Si Producteca u otro flujo registra el mismo pago, use una sola automatización.
  No se detectan cobros externos sin vincular.
- Un cobro por factura y por su saldo, con fecha contable de publicación. Cada factura
  parcial o anticipo elegible se cobra por separado. No hay división entre pasarelas.
  No procesa notas de crédito, facturas de proveedor ni facturas históricas ya publicadas.
- El estado Pagada refleja la liquidación del cliente. La conciliación bancaria de la
  cuenta de tránsito sigue pendiente hasta su liquidación real.
- El usuario que publica necesita permisos para registrar y conciliar pagos. Un error
  revierte la operación. Si ya existe un pago automático, incluso cancelado, no se
  repite. Revise y corrija esos casos manualmente en Contabilidad.
- Para probar, en una base desechable con el módulo en addons_path ejecute
  `odoo-bin -d systore_test -i auto_payment --test-enable --test-tags /auto_payment --stop-after-init`.
