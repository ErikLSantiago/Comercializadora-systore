# Analítica de ventas — Odoo 18

Módulo analítico para consolidar Facturación, Ventas, Inventario por lote y Compras.

## Alcance productivo

- La factura es la autoridad para las piezas conciliadas.
- Distribuye las piezas facturadas entre movimientos/lotes de forma cronológica sin reutilizar cantidades asignadas a facturas anteriores.
- Relaciona lote + SKU con la orden de compra para obtener costo unitario y costo total.
- Calcula venta, costo, utilidad y margen.
- Clasifica canales de venta mediante configuración de cuentas contables.
- Marketplace/otros: una contrapartida `106.xx` de Tránsito genera una línea positiva de venta bruta y una línea negativa de devolución en tránsito.
- Mayoreo: los documentos `RINV` contabilizados en `402.01.10` se incorporan como devolución del canal Mayoreo. Los demás `RINV` se reservan para el futuro análisis de devoluciones efectivas.
- Identifica Open Box mediante la familia UPC del producto.
- Tablero con KPIs, pasteles, composición de venta, cuadre y evolución.
- Segmentadores por periodo, estado, canal, cuenta, cliente, contacto, producto, proveedor y vendedor.

## 18.0.1.5.10

Actualizar primero systore_po_lot_cost_report 18.0.1.0.53. Para ventas y devoluciones se consulta la misma línea de compra por lote y compañía que en inventario. Solo Open Box usa el SKU padre y el 85 % de su precio. Si falta un padre válido o su línea, se indica la incidencia y se conserva el mecanismo de costo manual sin descontarlo otra vez.

Los registros históricos conservan sus importes y clasificación. Para aplicar la nueva regla a un periodo existente, revisar las familias pendientes y usar la reconstrucción del periodo en pruebas. Comparar el costo unitario en moneda de la OC. La conversión de ventas conserva su fecha histórica.

## Seguridad

- `Acceso a Analítica de ventas`: permite ver el módulo.
- `Administrador Analítica de ventas`: administración completa del módulo.
- Los usuarios limitados pueden restringirse por Canal, Cuenta contable y Vendedor.
- Las restricciones se aplican tanto al tablero como al Reporte consolidado mediante reglas de registros.
- `Ver reporte completo` elimina las restricciones para el usuario configurado.

## Configuración

**Analítica de ventas → Configuración** permite administrar:

1. Canales de venta y sus cuentas contables.
2. Permisos de usuarios internos.

## Actualización de datos

Después de cambios en reglas de negocio, lotes o campos de producto, ejecutar **Actualizar reporte** para el periodo correspondiente.

## Versión

18.0.1.5.9

## Costo manual de respaldo

Cuando una operación tiene Producto y Lote pero no existe una línea de Orden de compra que permita obtener el costo, un usuario del grupo **Administrador Analítica de ventas** puede editar **Costo unitario** desde el detalle del reporte. El valor se guarda como excepción por Compañía + Producto + Lote y se vuelve a aplicar automáticamente después de ejecutar **Actualizar reporte**. Un costo automático proveniente de OC no puede ser sobrescrito manualmente.

## Filtros y mantenimiento masivo

- El Reporte consolidado incluye filtro de **Mes** sobre `Fecha factura`.
- Desde **Acciones → Reconstruir líneas filtradas**, un Administrador de Analítica puede reconstruir únicamente las líneas fuente representadas por el filtro actual; si Odoo no entrega el dominio activo, la acción usa las líneas seleccionadas.
- La reconstrucción selectiva rehace la línea de factura completa (todos sus lotes y, cuando aplica, su contrapartida de Tránsito) para evitar duplicados o conciliaciones parciales inconsistentes.

## Importación masiva de costos manuales

El Reporte consolidado habilita la importación nativa de Odoo únicamente para Administradores de Analítica. Para actualizar costos en lote:

1. Filtrar las líneas **Sin costo**.
2. Exportarlas activando **Deseo actualizar datos (exportación compatible con importación)**, para conservar el ID externo generado por Odoo.
3. Incluir y completar únicamente **Costo unitario**.
4. Importar el archivo de vuelta desde el mismo Reporte consolidado.

La importación está protegida: no permite crear líneas analíticas nuevas ni modificar otros campos del reporte. El costo importado usa la misma excepción persistente por Compañía + Producto + Lote que la captura manual.

## Rentabilidad neta del tablero

La versión 18.0.1.5.3 ordena los gastos de cobranza por concepto y calcula el costo neto con costo de mercancía, comisiones, impuestos, envío, otras comisiones y comisiones killers. La utilidad y el margen netos usan el mismo costo. La composición de venta bruta separa esos conceptos y presenta en verde el margen restante después de gastos; killers y cupones permanecen como referencias y no se suman nuevamente al costo.

La versión 18.0.1.5.4 presenta la composición con tarjetas de Venta bruta, Costo mercancía, Gastos de cobranza y Utilidad; una barra apilada con la Utilidad en verde; y una leyenda responsiva con importe y porcentaje por concepto.

La versión 18.0.1.5.5 separa la rentabilidad bruta de la neta: Costo bruto incluye únicamente el costo de venta, mientras Utilidad bruta y Margen bruto se calculan antes de gastos de cobranza. El detalle de Gastos y ajustes se presenta debajo de la gráfica de composición.

La versión 18.0.1.5.6 suma Killer como ingreso adicional en Venta bruta y Venta neta, renombra el resumen de la composición a Comisiones y gastos totales y presenta el segmento Costo en gris.

La versión 18.0.1.5.7 agrega la franja Venta antes de comisiones con venta después de devoluciones, costo neto de mercancía, utilidad y margen previos a comisiones y gastos. Las gráficas de pastel permiten desplegar dentro de cada gráfica los conceptos agrupados en Otros y abrir el reporte filtrado de cada elemento.

La versión 18.0.1.5.8 unifica la presentación de las tarjetas de resumen: Venta bruta, Venta antes de comisiones y Venta neta utilizan la misma cuadrícula, dimensiones, espaciado y estilo visual, sin alterar sus cálculos.

La versión 18.0.1.5.9 diferencia la fecha de despacho de la fecha de creación del pedido de venta. El tablero permite combinar ambos rangos y el reporte consolidado incorpora la fecha de creación como columna, filtro y agrupación mensual.

## Cobranza en Analítica de ventas

La versión 18.0.1.5.1 utiliza `collection_control` 18.0.1.0.42. Actualiza Analítica de ventas con esa versión de Cobranza instalada. La actualización recalcula la cobranza de las líneas analíticas existentes y conserva los costos por lote.

- Marketplace toma la revisión activa de cada línea de venta. Los expedientes históricos inicializados se usan cuando la orden aún carece de revisiones por línea.
- Mayoreo toma el Gasto general de la orden. Los cobros, pagos y notas de crédito se consultan en su flujo de origen.
- El reparto usa las piezas facturadas por línea de venta. Los importes que pertenecen a toda la orden se ponderan por el subtotal de cada producto. La fecha de factura determina el tipo de cambio.
- El costo comercial incluye comisiones, impuestos o retenciones, envío y gasto general de Mayoreo. La venta permanece anclada a los importes de factura. Cupones y killers se muestran como referencia para evitar repetir ajustes incluidos en la factura.
- El tablero y el reporte consolidado muestran los importes según los filtros y permisos de Analítica. El reporte consolidado incluye la columna Origen de cobranza para revisar el vínculo.
