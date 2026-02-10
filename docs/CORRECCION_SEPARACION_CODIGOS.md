## CORRECCIÓN APLICADA: Separación de Códigos de Mueble

### Problema Identificado
Los códigos de mueble (números de 4 dígitos como 1601, 1600, etc.) se concatenaban con el último precio de las filas de tabla anteriores, generando valores erróneos como "3651601" en lugar de "365" y "1601" por separado.

### Causa Raíz
En el archivo `idml_extractor.py`, función `get_story_content()`, los párrafos extraídos del IDML se unían directamente sin ningún separador entre ellos:

```python
# ANTES (INCORRECTO):
text_parts.append(para_text)
# ...
return ''.join(text_parts), style_info, paragraphs
```

Esto causaba que cuando un código de mueble (párrafo con estilo `Txt_8_Izq_numerico_gris`) seguía inmediatamente a una fila de tabla, ambos textos se concatenaban sin separación.

### Solución Implementada
Se modificó la función `get_story_content()` en `idml_extractor.py` para agregar un salto de línea (`\n`) después de cada párrafo:

```python
# DESPUÉS (CORRECTO):
text_parts.append(para_text + '\n')
# ...
return ''.join(text_parts), style_info, paragraphs
```

También se ajustó `extract_page_content()` para combinar textos de diferentes historias sin duplicar saltos de línea:

```python
# ANTES:
combined_text = '\n'.join(all_text)

# DESPUÉS:
combined_text = ''.join(all_text)  # Cada texto ya tiene sus '\n'
```

### Archivo Modificado
- `idml_extractor.py` (líneas 320-343 y 437-456)

### Resultados
#### Antes de la corrección:
```
BE 128 78\tI / D\t128\t163\t175\t188\t216\t245\t259\t278\t324\t3651601
Bajo de servicio en esquina Pr 65
```

El código "1601" se pegó al precio "365", generando "3651601".

#### Después de la corrección:
```
BE 128 78\tI / D\t128\t163\t175\t188\t216\t245\t259\t278\t324\t365
1601
Bajo de servicio en esquina Pr 65
```

Cada elemento está en su propia línea, correctamente separado.

### Verificación
Se ejecutó la Fase 1 completa regenerando 990 páginas de JSON. Se verificó mediante búsqueda que:

✓ No existen concatenaciones del tipo `\d{3}1601`, `\d{3}1600`, etc.
✓ Los códigos de mueble (estilo `Txt_8_Izq_numerico_gris`) están en líneas separadas
✓ Las tablas se parsean correctamente sin mezclar códigos con precios

### Impacto en Fase 2
Con esta corrección, el procesamiento de Fase 2 ahora podrá:
- Identificar correctamente los códigos de mueble sin confundirlos con precios
- Extraer información estructurada sin ambigüedades
- Validar coherentemente los datos del catálogo

### Prevención de Regresión
Para evitar que este error se repita:

1. **En `get_story_content()`**: Siempre agregar `\n` después de cada párrafo
2. **En parsers de texto**: Asumir que cada párrafo está en su propia línea
3. **En validaciones**: Buscar patrones de concatenación (números largos sospechosos)

### Fecha de Corrección
8 de febrero de 2026

### Archivos Afectados
- `idml_extractor.py` (modificado)
- `salida_idml_json/page_*.json` (regenerados - 990 archivos)
