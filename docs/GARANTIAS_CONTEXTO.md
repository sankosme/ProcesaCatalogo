# Garantías de seguimiento del contexto

Este documento explica las medidas implementadas para garantizar que el código siempre respete las reglas del archivo `infoCatalogo/contexto_catalogo_IDML.txt`.

## ❌ Problema identificado (9 Feb 2026)

La implementación inicial de `extractor_fase2_idml_v2.py` **NO respetaba** las reglas **R-IDML-05** y **R-IDML-GRP-01** del contexto:

- **R-IDML-05** especifica: _"una serie de columnas de grupos de precio **(por ejemplo 1..9)**"_
- **R-IDML-GRP-01** especifica: _"grupos consecutivos empezando en 1" con cantidad variable **1..n**_

El código asumía **siempre 9 grupos** o **12 columnas fijas**, ignorando la variabilidad explícita del contexto.

## ✅ Solución implementada

### 1. Documentación en el contexto (R-FIX-03)

Se añadió **R-FIX-03** en `contexto_catalogo_IDML.txt` que documenta:
- El problema detectado
- La causa raíz
- La solución implementada
- Las reglas aplicadas correctamente
- Los archivos modificados
- La validación realizada

**Ubicación**: [contexto_catalogo_IDML.txt](../infoCatalogo/contexto_catalogo_IDML.txt) líneas finales.

### 2. Referencias explícitas en el código

Todos los métodos críticos incluyen **comentarios que referencian explícitamente las reglas** del contexto:

```python
# R-FIX-03: Detección dinámica de columna "Código" faltante
# R-IDML-05 y R-IDML-GRP-01: Grupos de precio VARIABLES (1..n)
```

**Ubicación**: [src/core/extractor_fase2_idml_v2.py](../src/core/extractor_fase2_idml_v2.py) método `_reconstruir_tabla_para_modulo()`.

### 3. Tests de validación automática

Creado **test_grupos_variables.py** que valida explícitamente el cumplimiento de las reglas:

- Prueba con **3, 5, 7 y 9 grupos** de precio
- Documenta en su cabecera qué reglas valida
- **Falla con exit code 1** si la implementación NO respeta la variabilidad

**Ubicación**: [test_grupos_variables.py](../test_grupos_variables.py)

**Ejecución**:
```bash
python test_grupos_variables.py
```

Salida esperada:
```
✅ TODOS LOS TESTS PASARON
   Reglas R-IDML-05, R-IDML-GRP-01 y R-FIX-03 validadas correctamente
```

## 🛡️ Garantías proporcionadas

| Garantía | Implementación | Verificación |
|----------|----------------|--------------|
| **Trazabilidad** | Cada error crítico se documenta en el contexto con regla R-FIX-XX | Manual (revisión de contexto) |
| **Referencias en código** | Comentarios explícitos referencian reglas del contexto | Manual (revisión de código) |
| **Validación automática** | Tests validan cumplimiento de reglas del contexto | Automática (pytest/python) |
| **Detección de regresión** | Tests fallan si se rompe una regla del contexto | Automática (CI/CD) |

## 📝 Proceso de desarrollo

Cuando se modifique código que afecte la extracción IDML:

1. **Consultar** `contexto_catalogo_IDML.txt` para identificar reglas aplicables
2. **Referenciar** explícitamente las reglas en comentarios del código
3. **Validar** manualmente que la solución respeta todas las reglas
4. **Ejecutar** `test_grupos_variables.py` antes de commit
5. **Documentar** cualquier nueva regla descubierta en el contexto

## 🔍 Auditoría

Para verificar que el código respeta el contexto:

```bash
# 1. Ejecutar test de grupos variables
python test_grupos_variables.py

# 2. Verificar módulo 2203 (caso real con 9 grupos)
python test_modulo_2203.py | grep "Precios grupos"

# Salida esperada: [1, 2, 3, 4, 5, 6, 7, 8, 9]
```

## 📚 Referencias

- **Contexto completo**: [infoCatalogo/contexto_catalogo_IDML.txt](../infoCatalogo/contexto_catalogo_IDML.txt)
- **Código extractor**: [src/core/extractor_fase2_idml_v2.py](../src/core/extractor_fase2_idml_v2.py)
- **Test validación**: [test_grupos_variables.py](../test_grupos_variables.py)
- **Test caso real**: [test_modulo_2203.py](../test_modulo_2203.py)
