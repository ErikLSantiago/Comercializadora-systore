# Changelog

## 18.0.1.12.4

- Acepta los UPC/EAN principales y adicionales de todos los productos que comparten la misma familia.
- Amplía la búsqueda de productos para mostrar toda la familia cuando coincide cualquier UPC/EAN.
- Retira el campo visual **UPC familiar**; la familia utiliza todos los códigos administrados por `product_multiple_barcodes`.

## 18.0.1.12.3

- Clasifica productos como Línea/Nuevo, Reacondicionado, Abierto o Activado.
- Permite asociar los productos derivados con un producto padre Línea/Nuevo.
- Acepta el UPC/EAN principal y los UPC/EAN adicionales del padre durante recepción, recolección y empaque.
- Conserva el producto esperado en el movimiento para mantener separados inventario, costos y trazabilidad.
- Rechaza códigos exclusivos de productos hermanos y configuraciones de familia inválidas.

## 18.0.1.12.2

- Corrige Packing/Empaque para que el check **El producto no cuenta con UPC/EAN** también omita la validación obligatoria de NS/IMEI.
- Bloquea el campo NS/IMEI cuando la línea está marcada como producto sin UPC/EAN.
- Habilita eliminación de líneas en los wizards para procesar parciales.
- Ajusta cantidades procesadas antes de validar para que las líneas eliminadas no se procesen y Odoo mantenga su flujo nativo de backorder.

## 18.0.1.12.1

- Corrige apertura del wizard completo de Empaque con UPC/EAN + NS/IMEI + guía.

## 18.0.1.12.0

- Agrega checkbox por línea **El producto no cuenta con UPC/EAN**.
- Permite omitir validación UPC/EAN sólo en líneas seleccionadas.
- Registra en chatter usuario y productos omitidos.
