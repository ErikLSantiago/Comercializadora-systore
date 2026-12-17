# Historial de cambios

## 18.0.1.9.23

- Salidas brutas excluye los movimientos ligados a órdenes de venta que tengan al menos una factura de cliente contabilizada.
- Para la exclusión se considera factura de cliente únicamente un `out_invoice` en estado `posted`; los borradores y facturas canceladas no ocultan la salida.
- Las órdenes sin factura contabilizada y las salidas manuales sin orden de venta continúan visibles para identificar inventario fuera del costo de venta analizado.
- La exclusión se aplica antes de agrupar cantidades y valores, evitando que el total general duplique costos ya reconocidos en Analítica de ventas.

## 18.0.1.9.22

- Productos recibidos incorpora la columna **Salidas brutas** para las piezas enviadas desde inventario interno hacia ubicaciones de cliente.
- Las salidas se atribuyen a la OC y proveedor originales mediante el lote, respetando fecha y filtros del tablero.
- La columna muestra cantidad y valor en Costo USD, Costo MXN o Costo neto, y se incorpora al total general.
- Salidas brutas es informativa: no modifica Recibidas netas, pendientes ni cálculos de costo de venta.
- Los movimientos sin lote trazable a una OC se excluyen para evitar cantidades o valuaciones duplicadas.

## 18.0.1.9.21

- Productos recibidos incorpora la columna **Reingresos** para el inventario retornado desde ubicaciones de cliente hacia ubicaciones internas.
- Cada reingreso se atribuye a la OC y al proveedor originales mediante el lote, respetando la fecha efectiva del movimiento y los filtros del tablero.
- La columna muestra piezas y su valor en Costo USD, Costo MXN o Costo neto, y se incorpora al total general.
- Los movimientos sin lote trazable a una OC se excluyen para evitar duplicar cantidades o asignar costos sin respaldo.

## 18.0.1.9.20

- La tabla Productos recibidos incorpora la columna **Recibidas otros meses**.
- La nueva columna suma directamente las entradas terminadas cuya fecha efectiva de recepción es posterior al rango consultado para las OC de la cohorte seleccionada.
- Recibidas otros meses conserva la valuación seleccionada en Costo USD, Costo MXN o Costo neto y se incorpora al total general.
- Las piezas se mantienen separadas de Recibidas brutas del periodo y no se limitan al pendiente original, por lo que también reflejan sobre-recepciones posteriores.

## 18.0.1.9.19

- Los pagos manuales pueden registrarse sin una orden de compra como saldos a favor del beneficiario.
- Un saldo a favor conserva compañía, moneda, fecha, importe y referencia, y puede asignarse posteriormente a una orden del mismo proveedor y compañía.
- Los saldos a favor sin OC se descuentan de la deuda histórica del proveedor según su moneda y fecha de pago; por ejemplo, USD 100 de deuda menos USD 30 a favor muestran USD 70 netos.
- El reporte completo incorpora cada saldo a favor como una línea independiente para conciliar el neteo del tablero.
- La lista de pagos identifica los saldos a favor y agrega filtros para separar movimientos sin aplicar y pagos ya aplicados a una OC.

## 18.0.1.9.18

- Los pagos manuales aceptan importes negativos en MXN y USD para registrar devoluciones, reversiones o cargos adicionales conservando el histórico.
- Los importes negativos disminuyen el pagado acumulado y aumentan el saldo pendiente; los movimientos con importe cero continúan bloqueados.
- La deuda de proveedores extranjeros sin recepción utiliza Entrega esperada (`date_planned`) para determinar el mes de reconocimiento.
- Cuando ya existe una recepción, su fecha efectiva mantiene prioridad sobre Entrega esperada.
- Los pagos anteriores a la Entrega esperada se conservan como anticipos, incluidos sus movimientos negativos.

## 18.0.1.9.17

- El reporte completo de deuda conserva una columna independiente Referencia de proveedor tomada de `purchase.order.partner_ref`.
- Número de orden de compra y Referencia de proveedor se muestran por separado, sin concatenar sus valores.

## 18.0.1.9.16

- El reporte completo de deuda muestra una columna Número de orden de compra tomada directamente de `purchase.order.name`.
- La nueva columna evita el nombre mostrado del Many2one, por lo que no concatena la referencia del proveedor.
- Se realizó una revisión estática integral para la publicación productiva del módulo en Odoo 18.

## 18.0.1.9.15

- El reporte completo de deuda incorpora todas las OC con actividad en el mes, incluidas las que quedaron totalmente pagadas.
- Cada pago de mercancía aparece en una línea independiente con su fecha, referencia, moneda e importe distribuido por producto.
- Las líneas de OC muestran el monto bruto y las líneas de Pago o Anticipo lo disminuyen, de forma que el total del reporte conserva el saldo neto al corte.
- El reporte de productos recibidos agrega la Fecha de recepción calculada para cada línea de producto con base en su primer movimiento efectivo de entrada.

## 18.0.1.9.14

- Los anticipos se reconocen por su fecha de pago aunque la orden de compra se haya creado o aprobado en un mes posterior.
- Antes de la recepción, el corte histórico incorpora únicamente el monto anticipado y no el valor total de la orden.
- El reporte completo muestra el anticipo íntegro como saldo a favor, incluso cuando excede otras deudas reconocidas del proveedor al corte.
- Los saldos netos a favor permanecen visibles en el tablero y permiten abrir su detalle de anticipos.
- Al llegar la mercancía, el anticipo se integra al pago de la OC y deja de presentarse por separado para evitar duplicidades.

## 18.0.1.9.13

- Productos recibidos conserva Pendientes al cierre y agrega Recibidas pendientes para las piezas que llegaron después de la fecha consultada.
- Se agregó Faltantes mes para identificar la parte del pendiente histórico que continúa sin recepción.
- La relación queda conciliada por línea: Pendientes al cierre = Recibidas pendientes + Faltantes mes.
- Las dos nuevas columnas incluyen su valuación en Costo USD, Costo MXN o Costo neto y se incorporan al total general.

## 18.0.1.9.12

- Los pagos registrados antes de la recepción efectiva se reconocen como anticipos históricos del proveedor y reducen su deuda al corte consultado.
- El anticipo deja de aplicarse por separado cuando la recepción ya pertenece al periodo, evitando descontarlo dos veces.
- El reporte completo identifica los registros de Anticipo y conserva la OC, productos, cantidades e importes que lo originan.
- Productos recibidos limita recepciones y devoluciones a la fecha final seleccionada, aunque la OC se haya completado en un mes posterior.
- Las piezas faltantes se reconstruyen con los movimientos existentes al cierre consultado y no con la cantidad final actual de la OC.

## 18.0.1.9.11

- La deuda usa la fecha efectiva de llegada de la OC cuando ya existe una recepción; mientras no exista, conserva la fecha de aprobación u orden.
- El tablero y el reporte detallado aplican la misma fecha de deuda al corte del mes operativo.
- El reporte de deuda muestra una línea independiente por producto y orden de compra.
- Se añadieron orden de compra, producto, referencia interna, piezas ordenadas, recibidas y faltantes al corte consultado.
- Los importes de deuda, pagos y saldo se distribuyen proporcionalmente entre las líneas de producto para evitar duplicar los totales de la OC.

## 18.0.1.9.10

- **Sin definir** vuelve a ser una condición válida al confirmar o aprobar una orden de compra.
- La orden puede clasificarse posteriormente como **Contado** o **Crédito** desde Pagos y abastecimiento.
- Se retiró el bloqueo de confirmación incorporado en la versión 18.0.1.9.9 y la validación anterior asociada al botón Confirmar.

## 18.0.1.9.9

- Una orden ya no puede pasar a Compra o Hecho mientras **Condición de compra** permanezca en **Sin definir**.
- La validación se aplica al confirmar, aprobar, importar o cambiar el estado mediante automatizaciones y otros módulos.
- Las compras a crédito conservan como obligatorios la moneda, el inicio y el vencimiento del crédito antes de quedar confirmadas.

## 18.0.1.9.8

- Se agregó un reporte histórico de deuda agrupado por proveedor y ligado al mes operativo consultado.
- El reporte internacional muestra monto de deuda, pagado y saldo por pagar tanto en USD como en MXN, además del tipo de cambio efectivo.
- El reporte nacional muestra monto de deuda, pagado y saldo por pagar en MXN.
- Cada fila conserva las órdenes de compra que integran el saldo y permite consultar un proveedor desde la gráfica o todos desde **Ver reporte completo**.

## 18.0.1.9.7

- Corregido el contexto de los métodos usados por los botones de deuda para evitar el error de JavaScript `Cannot read properties of undefined (reading 'state')`.
- Los controles **Desplegar resto de proveedores**, **Mostrar menos** y **Ver reporte completo** conservan ahora correctamente el estado del componente Owl.

## 18.0.1.9.6

- Los paneles de deuda muestran inicialmente los 10 proveedores con mayor saldo y permiten desplegar el resto.
- Se agregó un acceso al reporte completo de órdenes que integran la deuda nacional o internacional.
- La deuda se reconstruye al cierre del Mes operativo seleccionado: sólo incluye órdenes confirmadas y abonos con fecha hasta ese día.
- Los pagos posteriores al mes consultado ya no reducen retroactivamente la deuda histórica.

## 18.0.1.9.5

- Se agregó separación visual entre los filtros y Crédito con proveedores.
- Deuda a proveedores extranjeros y Deuda a proveedores nacionales vuelven a compartir una misma fila, conservando ese orden de izquierda a derecha.

## 18.0.1.9.4

- El tablero inicia, después de los filtros, con Crédito con proveedores.
- A continuación se muestran en secuencia vertical Deuda a proveedores extranjeros y Deuda a proveedores nacionales.
- Las demás gráficas y tablas conservan su funcionamiento y continúan después de los bloques financieros.

## 18.0.1.9.3

- Se retiró el subtítulo operativo del encabezado para simplificar la presentación del tablero.
- Crédito con proveedores se movió inmediatamente debajo de Productos recibidos.
- Demanda y Productos recibidos incorporan interruptores independientes para mostrar u ocultar sus tablas.

## 18.0.1.9.2

- La gráfica Órdenes en espera por canal ahora distribuye y muestra piezas solicitadas; conserva el número de órdenes como dato secundario.
- La deuda y el estado efectivo de pago consideran únicamente la mercancía facturada por el proveedor de la orden.
- Los pagos y saldos de Logística e Importación se conservan históricamente, pero ya no forman parte del tablero ni impiden que una orden quede Pagada.
- Los importes MXN y USD de seguimiento se renombraron para aclarar que corresponden al proveedor de mercancía.

## 18.0.1.9.1

- La configuración del proveedor conserva únicamente la autorización, moneda y límite de crédito.
- El inicio y el vencimiento del crédito se capturan directamente en cada orden de compra; los días naturales se calculan como referencia.
- Se retiraron los umbrales, avisos anticipados y mensajes automáticos de utilización de crédito.
- Tener una línea autorizada ya no clasifica automáticamente cada compra como crédito: la orden exige elegir Contado o Crédito.
- El panel Crédito con proveedores muestra una barra por proveedor que compara el límite total contra el saldo ocupado.

## 18.0.1.9.0

- Se agregó la configuración de línea de crédito en proveedores, con moneda, límite, días naturales, evento de inicio y umbrales de alerta.
- Cada orden puede clasificarse como Contado o Crédito y conserva una fotografía editable de las condiciones negociadas.
- El plazo puede iniciar por confirmación, despacho del proveedor, primera recepción, recepción completa, fecha límite del proveedor o fecha manual.
- Se calculan fecha inicial, vencimiento, monto sujeto a crédito, abonos, saldo, días restantes y estado operativo.
- Las compras internacionales consumen únicamente el saldo de mercancía USD; logística e importación quedan excluidas de la línea.
- Los abonos parciales liberan crédito y una orden Pagada deja de consumir la línea.
- Se agregó el panel Crédito con proveedores, con límite, utilizado, disponible, utilización, próximos vencimientos y vencidos.
- Al confirmar una orden se registra una advertencia en el chatter cuando alcanza el umbral o excede la línea, sin bloquear la operación.

## 18.0.1.8.9

- Se corrigió la incompatibilidad SCSS que hacía que Odoo reutilizara una hoja de estilos anterior.
- El filtro Producto adopta el selector multiselección con búsqueda y etiquetas de Analítica de ventas.
- La gráfica Órdenes en espera por canal vuelve a mostrar su dona y mantiene los accesos a las órdenes relacionadas.
- Se retiró la gráfica Órdenes por canal y su consulta de inventario ya innecesaria.

## 18.0.1.8.8

- Se agregó la gráfica Órdenes en espera por canal, con órdenes únicas y piezas solicitadas de Demanda para Mayoreo y Minorista.
- Demanda incorpora la columna En existencia con la suma de Piezas listas.
- Se agregó el filtro múltiple Producto con búsqueda por SKU o nombre.
- El filtro Producto se aplica a demanda, órdenes por canal, recepciones, piezas y rankings relacionados con productos.
- El selector Demanda hasta funciona como corte acumulado: incluye la demanda vigente de los meses anteriores y del mes elegido, excluyendo los posteriores.
- El corte mensual toma la fotografía más reciente disponible hasta el mes consultado y el reporte completo abre únicamente esas líneas, sin duplicar fotografías mensuales.
- Mes actual, Mes anterior y Mes operativo sincronizan automáticamente el corte de Demanda.

## 18.0.1.8.7

- Se sustituyó el icono de la aplicación por la versión final proporcionada.
- El título interno del tablero cambió de Analítica de ventas a Analítica de compras.
- Se reactivó la reconstrucción mensual de Trazabilidad por lote desde el botón Actualizar demanda.
- La notificación de actualización informa las líneas reconstruidas de demanda, recepción y trazabilidad.
- Se retiraron métodos JavaScript, datos de respuesta, estilos KPI y el SVG anterior que ya no tenían consumidores activos.
- El paquete de producción excluye archivos compilados y temporales.

## 18.0.1.8.6

- Se agregó espacio vertical entre el bloque de filtros y las gráficas Demanda de piezas y Órdenes por canal.
- Se sustituyó el icono de la aplicación por la nueva versión proporcionada sin contorno exterior.

## 18.0.1.8.5

- El módulo y su aplicación se renombraron a Analítica de compras.
- Se sustituyó el icono de la aplicación por la imagen de Analítica de compras proporcionada.
- El encabezado dejó de usar fondo degradado y ahora presenta un fondo blanco.
- El título interno del encabezado cambió a Analítica de ventas con texto negro.
- Monto comprado por proveedor ahora muestra el subtítulo Valor de compras a proveedores.
- Se retiraron del tablero las tarjetas Piezas solicitadas, En compra y Por comprar; sus cálculos internos se conservan para la gráfica de demanda.

## 18.0.1.8.4

- Pagos y abastecimiento muestra únicamente obligaciones y abonos de Mercancía; Logística e Importación quedan ocultos sin eliminar registros históricos.
- Estado efectivo de pago es un desplegable con Automático, Pendiente, Parcial y Pagada; volver de Pagada a Pendiente restaura el saldo calculado.
- La lista de Abonos permite eliminar registros y recalcula automáticamente pagos, saldo y estado.
- Monto comprado por proveedor permite alternar entre Costo USD, Costo MXN y Costo neto.
- Monto comprado por proveedor inicia en Costo USD.
- Productos recibidos inicia en Costo USD.

## 18.0.1.8.3

- El título principal del tablero usa gris claro para mejorar la jerarquía visual.
- Se agregó el botón Mes anterior, que selecciona el mes calendario previo al actual y ajusta también el rango de recepciones.
- Demanda muestra únicamente los diez productos con más piezas solicitadas; los indicadores generales conservan el universo completo.
- La deuda de proveedores extranjeros abre por defecto en Dólares USD.
- Productos más comprados y Proveedores con más compras incorporan el acceso Ver reporte completo con agrupación correspondiente.
- Piezas recibidas y pendientes se movió inmediatamente antes de Productos recibidos.
- Se agregó la gráfica Monto comprado por proveedor, valuada con el costo neto MXN solicitado de la cohorte de primera recepción.

## 18.0.1.8.2

- Configuración ahora aparece como una pestaña superior accionable para administradores y conserva los accesos a Usuarios y Almacenes.
- Productos recibidos asigna cada orden exclusivamente al rango que contiene su primera recepción válida Proveedor → Interna.
- Las recepciones posteriores actualizan cantidades, devoluciones y costos históricos de la cohorte original, pero no vuelven a incluir la OC en meses posteriores.
- P01814 permanece en junio de 2026 por su primera recepción del 22/06/2026; la recepción del 07/08/2026 actualiza junio sin incorporarla a agosto.

## 18.0.1.8.1

- Las recepciones válidas exigen un movimiento terminado de Proveedor a Interna; los destinos de tránsito ya no califican.
- Se eliminó el uso de `qty_received` como sustituto cuando no existe evidencia de movimiento válida.
- Las órdenes confirmadas sin ninguna recepción real dejan de incorporarse a Recepciones de compra.
- Una orden queda incluida desde su primera recepción válida y sus piezas solicitadas suman todas las líneas de producto de esa orden.
- Las devoluciones válidas exigen el recorrido inverso: Interna a Proveedor.
- Se corrigió la ubicación usada para resolver el canal de una devolución.
- Caso de control P01937: 50 solicitadas, 80 brutas, 30 devueltas, 50 netas y 0 pendientes.

## 18.0.1.8.0

- Se agregó el menú **Configuración** para administradores del sistema.
- Configuración contiene **Usuarios con acceso**, desde donde se administra el nuevo grupo propio del módulo.
- El grupo del tablero hereda el permiso Usuario de Compras requerido para consultar órdenes, recepciones y proveedores.
- Durante la actualización, los usuarios que ya tenían acceso a Compras se incorporan inicialmente al nuevo grupo para evitar bloquear la operación; después pueden retirarse manualmente.
- Configuración incorpora **Almacenes y canales** con las opciones Mayoreo, Minorista y Sin gestión para compras.
- Los almacenes Sin gestión para compras se excluyen de Demanda, compras confirmadas, recepciones, deuda, rankings, trazabilidad y filtros del tablero.
- Al cambiar un almacén entre Mayoreo y Minorista, el canal de sus fotografías históricas se sincroniza inmediatamente sin esperar otra actualización mensual.
- Los almacenes `MXMAY` y `SDMAY` existentes conservan automáticamente la clasificación Mayoreo al actualizar.
- El resumen superior se simplificó a Piezas solicitadas, En compra y Por comprar; se retiraron las demás tarjetas.
- El acceso al servicio del tablero también se valida en servidor, no únicamente mediante la visibilidad del menú.

## 18.0.1.7.1

- Demanda elimina de su tabla las columnas Listas y Faltante original.
- El panel Demanda se movió antes de Productos recibidos.
- El gráfico Órdenes listas y parciales se sustituyó por **Demanda de piezas**.
- La barra muestra Piezas cubiertas y Por comprar; Piezas cubiertas se calcula como Solicitadas menos Por comprar.
- El indicador Piezas listas se reemplazó por Piezas cubiertas para mantener la misma definición del gráfico.
- Se agregó el filtro **Periodo de demanda**, con la opción Todos y los meses que contienen fotografías de demanda.
- Todos acumula las fotografías mensuales vigentes y consolida sus cantidades por SKU.
- Las operaciones que ya pasaron a Listo, Terminado o Cancelado se excluyen del histórico pendiente, aunque conserven una fotografía mensual anterior.
- Si existieran fotografías duplicadas de una misma operación y producto, el tablero utiliza únicamente la más reciente.
- La cobertura de compras confirmadas se distribuye primero a la demanda más antigua, evitando aplicar la misma compra completa en cada mes.
- La actualización continúa ejecutándose por un solo mes para conservar el rendimiento del tablero.
- Si una operación cambia de mes programado, su fotografía anterior se retira al actualizar el nuevo mes para evitar duplicarla.

## 18.0.1.7.0

- La deuda extranjera incorpora un selector visual para consultar saldos y abonos en MXN o USD.
- Los conceptos originalmente expresados en MXN, como importación, se convierten a USD con el tipo de cambio efectivo de la orden y, si aún no existe, con `x_exchange_rate`.
- Demanda se consolida por producto/SKU y conserva almacenes, canales, piezas solicitadas y piezas listas.
- Se muestran por separado el faltante original, las piezas cubiertas por compras confirmadas y las piezas que realmente falta comprar.
- La cobertura toma únicamente cantidades confirmadas pendientes de recepción del mismo producto y respeta los filtros de almacén y canal.
- Cuando la compra se recibe, deja de contarse como mercancía en camino; el inventario recibido pasa a intervenir mediante la disponibilidad del traslado, evitando una doble resta.
- Al seleccionar un SKU se abre el análisis de demanda filtrado por ese producto y mes.

## 18.0.1.6.5

- Se agregó al encabezado el filtro **Tipo de proveedor**: Todos, Nacional e Internacional.
- El filtro se aplica a recepciones, Productos recibidos, rankings de compras, proveedores disponibles y deuda histórica.
- Las métricas de ventas y demanda permanecen independientes del tipo de proveedor.
- Productos recibidos incorpora una fila de **Total general**.
- El total general suma piezas y valores de Solicitadas, Recibidas brutas, Devueltas, Recibidas netas y Pendientes.
- La fila total responde al rango, proveedor, tipo de proveedor, almacén, canal y modo de valuación seleccionados.

## 18.0.1.6.4

- Productos recibidos incorpora un selector de valuación: Costo USD, Costo MXN y Costo neto.
- Cada estado muestra simultáneamente las piezas y su valor: Solicitadas, Recibidas brutas, Devueltas, Recibidas netas y Pendientes.
- Costo USD utiliza la mercancía `x_gross_usd` de compras internacionales.
- Costo MXN convierte esa mercancía con el `x_exchange_rate` de cada orden.
- Costo neto utiliza el costo global MXN tanto para compras internacionales como nacionales.
- En proveedores nacionales, los modos Costo USD y Costo MXN muestran un guion y conservan visibles las piezas.

## 18.0.1.6.3

- El resumen de Productos recibidos incorpora Costo proveedor USD, Costo proveedor MXN y Costo neto MXN.
- El costo proveedor USD utiliza exclusivamente `x_gross_usd`, sin logística ni importación.
- El costo proveedor MXN convierte la mercancía USD con `x_exchange_rate` de cada orden.
- El costo neto MXN utiliza el costo global unitario recosteado, que incorpora mercancía, logística e importación.
- Los costos se aplican a las piezas recibidas netas del rango, descontando devoluciones.
- Para proveedores nacionales se ocultan los costos de mercancía USD/MXN y sólo se muestra el costo neto MXN.

## 18.0.1.6.2

- Se retiró el Top 10 y el desglose visible por producto de **Productos recibidos**.
- El resumen ahora contiene una sola línea con las sumatorias de cada proveedor.
- Se conservan Solicitadas, Recibidas brutas, Devueltas, Recibidas netas y Pendientes.
- Al seleccionar una línea se abre **Recepciones de compra** filtrado por ese proveedor.
- Los proveedores se ordenan de mayor a menor por piezas recibidas brutas, sin limitar el resultado a diez proveedores.

## 18.0.1.6.1

- **Productos recibidos** ahora se organiza por proveedor y después por producto.
- Se agregaron las columnas Solicitadas, Recibidas brutas, Devueltas, Recibidas netas y Pendientes.
- Cada proveedor muestra una fila de totales para las cinco cantidades.
- Recibidas, devueltas y netas respetan el rango Desde/Hasta seleccionado.
- Solicitadas y pendientes utilizan las líneas de compra relacionadas y su recepción neta histórica.
- Los productos continúan abriendo los movimientos de inventario que forman el resultado.

## 18.0.1.6.0

- Se agregó al tablero el Top 10 de **Productos recibidos** basado directamente en movimientos terminados desde proveedor.
- El tablero incorpora fechas Desde/Hasta para consultar recepciones; al cambiar el mes, el rango se ajusta al mes completo.
- Cada producto recibido permite abrir los movimientos de inventario que forman su cantidad.
- Recepciones de compra ahora separa piezas recibidas brutas, devueltas y recibidas netas.
- Los movimientos terminados hacia una ubicación de proveedor se identifican como **Devolución a proveedor**.
- Se muestran la fecha y las transferencias relacionadas con cada devolución.
- Las piezas pendientes y la valuación recibida se calculan sobre la recepción neta.
- Se corrigió la pérdida de contexto al abrir órdenes desde los paneles de deuda (`undefined.action`).

## 18.0.1.5.2

- Se corrigió la prioridad del estado manual que mantenía una orden en Pendiente aunque tuviera abonos.
- El selector manual ahora contiene únicamente **Automático según abonos** y **Pagada**.
- En modo Automático, cualquier abono menor al total clasifica la orden como Parcial.
- La migración convierte los antiguos valores manuales Pendiente y Parcial a Automático.
- Los renglones de deuda muestran tanto el saldo como el importe ya abonado en USD y MXN.

## 18.0.1.5.1

- La deuda se presenta en dos sectores: proveedores nacionales y proveedores extranjeros.
- El origen nacional o extranjero se determina con la clasificación de la orden de compra.
- Se agregó el desplegable **Estado de pago** con Automático, Pendiente, Parcial y Pagada.
- Al marcar una orden como Pagada, sus saldos pendientes efectivos pasan a cero y desaparece de la deuda del tablero.
- La deuda utiliza el histórico completo de órdenes confirmadas o terminadas, independientemente del mes seleccionado.
- El mes continúa aplicándose a demanda, recepciones, piezas y rankings operativos.

## 18.0.1.5.0

- Los abonos internacionales registran monto USD, fecha y tipo de cambio individual.
- El equivalente MXN de cada abono se calcula automáticamente como USD por tipo de cambio.
- El tipo de cambio efectivo se calcula de forma ponderada: total MXN pagado entre total USD pagado.
- La deuda internacional se separa en mercancía USD, logística USD e importación MXN.
- Cada concepto se atribuye a su beneficiario: proveedor de mercancía, proveedor logístico o proveedor de importación.
- El tablero muestra simultáneamente el saldo pendiente en USD y su equivalente en MXN.
- Las compras nacionales toman como obligación el total de la orden con impuestos (`amount_total`).

## 18.0.1.4.6

- Se retiró la lista One2many de abonos incrustada en la orden de compra.
- Se agregó el botón **Abrir abonos**, que abre una acción independiente filtrada por la orden actual.
- La acción entrega directamente los IDs de las vistas list/form correctas y un contexto limpio.
- La orden de compra ya no intenta analizar la vista de productos del recosteo como una vista de pagos.

## 18.0.1.4.5

- Se identificó que `list_view_ref` del desglose de recosteo estaba llegando al campo de abonos.
- Los abonos ahora usan vistas list/form propias mediante referencias explícitas.
- La acción de Pagos manuales también queda vinculada explícitamente a su vista correcta.
- Se retiraron los campos temporales de producto, cantidad y precio del modelo de pagos.
- Se retiró la limpieza de vistas; ya no es necesaria al quedar aislada la resolución de vistas.

## 18.0.1.4.4

- La limpieza de vistas residuales ahora se ejecuta tanto al instalar como al actualizar el módulo.
- Se añadió `price_unit` como compatibilidad temporal para desbloquear bases que todavía conservan la vista antigua.
- Producto, cantidad y precio se retiran de la vista residual durante la carga de datos del módulo.
- Estos campos de compatibilidad no intervienen en el cálculo del importe pagado ni de la deuda.

## 18.0.1.4.3

- Se agregó una migración para detectar y reparar vistas residuales de pagos.
- La migración retira de esas vistas todos los campos que no existen en `systore.purchase.payment`, en lugar de agregar campos incompatibles uno por uno.
- La limpieza se limita a vistas del modelo de pagos y a secciones de `systore_payment_line_ids` dentro de órdenes de compra.
- Si una vista inválida no puede repararse, se desactiva para permitir que Odoo utilice la vista vigente del módulo.

## 18.0.1.4.2

- Se restauró `product_qty` como campo opcional de compatibilidad en los pagos manuales.
- Se corrigió el segundo error Owl provocado por una vista residual que esperaba producto y cantidad.
- La cantidad informativa no interviene en el cálculo del importe pagado ni del saldo pendiente.

## 18.0.1.4.1

- Se restauró `product_id` como campo opcional de compatibilidad en los pagos manuales.
- Se corrigió el error Owl al abrir órdenes de compra cuando existe una vista heredada de pagos que todavía referencia ese campo.
- La deuda y el estado de pago continúan calculándose sobre el total de la orden, sin modificar los pagos existentes.

## 18.0.1.4.0

- La gráfica Listas/Parciales ahora utiliza una sola barra horizontal apilada.
- Las gráficas de estados y canales muestran tanto órdenes como piezas relacionadas.
- Los resultados de las gráficas permiten abrir las órdenes o líneas de compra correspondientes.
- Se agregó un filtro de proveedor para la información de compras.
- Se agregó un gráfico-listado de saldos pendientes por proveedor.
- Se agregó un ranking de los diez productos más comprados.
- Se agregó un ranking de los diez proveedores con mayor volumen confirmado.
- Ambos rankings muestran piezas recibidas frente a piezas solicitadas.

## 18.0.1.3.0

- Se agregó una gráfica de barras con el total de órdenes de venta Listas y Parciales.
- Se agregó una gráfica de pastel con la distribución de órdenes entre Mayoreo y Minorista.
- Se agregó una gráfica de pastel con las piezas de compra Recibidas y Pendientes.
- Los conteos de órdenes evitan duplicados cuando una venta tiene más de una operación.
- Si una orden tiene operaciones listas y parciales, se clasifica como Parcial.
- Las gráficas respetan el mes y el almacén seleccionados; las piezas también respetan el filtro de canal.
- Se incluyeron estados visuales sin datos y diseño adaptable para pantallas medianas.

## 18.0.1.2.0

- Canal automático Mayoreo para almacenes/ubicaciones con prefijo `MXMAY` o `SDMAY`.
- Los demás almacenes se clasifican automáticamente como Minorista.
- Se eliminó la clasificación operativa Marketplace/Otro del tablero.
- El tablero principal se simplificó al reporte **Demanda**.
- Demanda se obtiene directamente de operaciones con estado **Parcial**.
- Solo se consideran operaciones cuya ubicación origen se llama **Existencias**.
- El mes se aplica sobre la fecha programada de la operación.
- Se muestran únicamente los productos con piezas faltantes dentro de esas operaciones.
- Los snapshots de versiones anteriores se limpian durante la actualización; no se modifican compras, ventas, inventario ni pagos.

## 18.0.1.1.0

- La actualización exige un único mes y usa el mes actual de forma predeterminada.
- Se eliminaron las actualizaciones globales desde el tablero.
- Compras y recepciones se consultan únicamente para las OC o movimientos afectados por el mes.
- Una recepción posterior actualiza la OC conservando su primera fecha de recepción.
- Demanda y compras por recibir se calculan para documentos originados en el mes seleccionado.
- La trazabilidad por lote se reconstruye únicamente para las salidas del mes.
- Las fotografías mensuales previamente generadas se conservan.

## 18.0.1.0.0

- Primera versión del tablero de compras, abastecimiento, demanda, trazabilidad y pagos manuales.
