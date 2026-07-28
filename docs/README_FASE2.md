# Fase 2: Extracción Semántica de Módulos

## Descripción

Fase 2 procesa los JSON "raw" generados por Fase 1 (página por página con texto, posiciones y gráficos) y realiza la interpretación semántica para extraer la estructura completa de los módulos del catálogo.

**Entrada**: lotes de Fase 1 en `output/fase1/<idml_stem>/page_*.json`  
**Salida**: `output/fase2/<idml_stem>/catalogo_fase2.json` + `catalogo_contexto_fase2.json` + informe QA

Estado operativo y seguimiento incremental:
- `docs/ESTADO_PROCESAMIENTO_IDML.md`

## Restricciones

- **Solo consume JSON de Fase 1**: No reabre PDF ni IDML.
- **No accede a archivos EPS**: Los vínculos (URIs) en los JSON se tratan como evidencia, aunque los archivos estén en NAS/red inaccesibles.
- **Sin visión por computadora**: No interpreta el contenido gráfico de los EPS.
- **Determinista y trazable**: Cada decisión está respaldada por reglas documentadas en `contexto_catalogo_IDML.txt`.

## ¿Qué extrae Fase 2?

Para cada módulo del catálogo:

- **ID de módulo** (4 dígitos >1000, ej: 1169)
- **Sección** (ej: "Portafregaderos H84")
- **Plataformas** (extraídas desde basename del EPS vinculado)
- **Configuraciones** (para módulos con variantes de 1-Puerta / 2-Puertas, etc.)
- **Descripción** (líneas de texto descriptivas)
- **Frente** (código de frente, ej: "Frente FG..84F")
- **Variantes** (referencias comerciales con dimensiones y precios por grupo 1..9)
- **Mano aplicable** (I/D si columna M está presente)
- **Vínculo EPS** (URI del gráfico asociado)
- **Trazabilidad** (páginas origen, archivo IDML)

## Estructura de salida

### Archivo: `catalogo_fase2.json`

```json
{
  "metadata": {
    "generated_at": "2026-02-12T...",
    "source_files": ["page_1.json", "page_2.json", ...],
    "total_modules": 150,
    "total_configurations": 165,
    "total_variantes": 800,
    "phase2_version": "1.0.0"
  },
  "sections": [
    {
      "titulo": "Portafregaderos H84",
      "plataformas": ["A", "B", "D", "E", "F"],
      "pages": [20, 21, 22, ...]
    }
  ],
  "modules": [
    {
      "id_modulo": 1169,
      "titulo_seccion": "Portafregaderos H84",
      "plataformas": null,
      "configuraciones": [
        {
          "config_index": 0,
          "descripcion": [
            "Bajo portafregadero Pr 60",
            "1 Gaveta H84 y Pr 50 con cubo de 26 L"
          ],
          "frente": "Frente FG..84F",
          "mano_aplicable": false,
          "variantes": [
            {
              "referencia": "BF 45 84 G26",
              "mano": null,
              "ancho_cm": 45,
              "precios": {
                "1": 200, "2": 206, "3": 218, "4": 244,
                "5": 257, "6": 269, "7": 283, "8": 319, "9": 343
              }
            }
          ],
          "eps_vinculo": "file://SANTOSNAS/.../1169_00_00_001.eps"
        }
      ],
      "source": {
        "pages": ["21"],
        "global_page_numbers": [2],
        "source_idml": "1.2 Módulos H84 2024-12-13 ES.idml"
      }
    }
  ]
}
```

### Archivo: `fase2_qa_report.json`

Informe de calidad con métricas y advertencias:

```json
{
  "generated_at": "2026-02-12T...",
  "summary": {
    "total_modules": 150,
    "modules_sin_plataforma": 145,
    "modules_sin_eps": 8,
    "precios_nulos": 12,
    "modules_duplicados": 6,
    "variantes_incompletas": 0
  },
  "details": {
    "modules_sin_plataforma": [1169, 1116, ...],
    "modules_sin_eps": [{"id_modulo": 1187, "config_index": 0}],
    "precios_nulos": [
      {"id_modulo": 1612, "referencia": "BR 95 84 BPE", "grupo": "9"}
    ],
    "modules_duplicados": [
      {"id_modulo": 1325, "num_configuraciones": 2}
    ]
  },
  "warnings": {
    "INFO": [...],
    "WARNING": [...],
    "ERROR": [...]
  },
  "status": "OK"
}
```

## Uso

### Instalación de dependencias

```bash
# No se requieren librerías externas adicionales (solo stdlib)
# Para tests:
pip install pytest
```

### Ejecutar Fase 2

```bash
python procesaCatalogo_Fase2.py
```

Con argumentos personalizados:

```bash
python procesaCatalogo_Fase2.py \
  --input-dir output/json_fase1 \
  --output-dir output/json_fase2 \
  --report-dir output/reports
```

### Ejecutar tests

```bash
pytest tests/test_fase2.py -v
```

## Reglas aplicadas

Toda la lógica de extracción sigue las reglas documentadas en [`infoCatalogo/contexto_catalogo_IDML.txt`](../infoCatalogo/contexto_catalogo_IDML.txt):

| Regla | Descripción | Implementación |
|-------|-------------|----------------|
| **R-IDML-01** | `id_modulo` = 4 dígitos >1000, style `Txt_8_Izq_numerico_gris` | `segment_module_blocks()` |
| **R-IDML-03** | `id_modulo` cierra el bloque de especificación | `segment_module_blocks()` |
| **R-IDML-05** | Header con columnas Descripción/Código/M/Ancho/1..9 | `parse_header_row()` |
| **R-IDML-06** | Títulos de sección (Enc_14) son contexto, no módulos | `extract_section_context()` |
| **R-IDML-07** | Agrupar por banda vertical (Y overlap ±20pt) | `segment_module_blocks()` ordenamiento por `y_pos` |
| **R-IDML-08** | Parse por tabs reales (`\t`) | `parse_data_row()` |
| **R-IDML-DIM-01** | Variantes de columna dimensión: Ancho/Ancho hasta/Alto hasta | `parse_header_row()` |
| **R-IDML-LINK-01** | Plataformas desde EPS basename (prefijo alfabético) | `extract_platforms_from_eps()` |
| **R-CFG-02** | Múltiples mismos `id_modulo` = múltiples configuraciones | `process_module_blocks()` agrupa por ID |
| **R-MANO-01/02** | `mano_aplicable` solo si columna M tiene I/D | `determine_mano_aplicable()` |
| **R-FIX-03** | Grupos de precios variables (no hardcoded a 9) | `parse_header_row()` detecta columnas numéricas |
| **R-SCOPE-01/02/03** | Solo procesa páginas spec e index | `classify_page()` |
| **R-FAIL-01** | Nunca inventar datos; marcar ausencias con `null` | Toda la pipeline usa `None`/`null` para datos faltantes |
| **R-TRACE-01** | Preservar `source_idml`, `page_number`, `spread_index` | Campo `source` en cada módulo |

## Garantías

1. **Determinista**: Misma entrada → misma salida, siempre.
2. **Trazable**: Cada módulo registra páginas y archivo IDML de origen.
3. **Sin heurísticas mágicas**: Toda decisión referenciada a una regla explícita.
4. **Precios `"-"` → `null`**: Ausencias explícitas (nivel INFO en QA).
5. **Plataformas per módulo**: Extraídas desde EPS individual, no heredadas de sección.
6. **IDs duplicados**: Agrupados en un solo módulo con múltiples configuraciones.

## Casos edge detectados y manejados

- **Módulos sin EPS**: WARNING en QA, `eps_vinculo: null`.
- **Módulos sin plataforma**: INFO en QA (esperado), `plataformas: null`.
- **Precios `"-"`**: INFO en QA, convertidos a `null`.
- **IDs duplicados** (ej. 1325 con 1-Puerta y 2-Puertas): Un módulo con 2 `configuraciones`.
- **Columna M vacía**: `mano_aplicable: false`, no se inventa I/D.
- **Párrafos sin módulo**: Registrados en QA como "orphans".
- **Páginas diagram/other**: Clasificadas y omitidas, registradas en QA.

## Arquitectura

```
procesaCatalogo_Fase2.py (CLI runner)
└─> src/core/procesaCatalogo_Fase2.py
    ├─> load_page_jsons()          # Cargar JSON de Fase 1
    ├─> classify_page()             # Clasificar tipo de página
    ├─> extract_section_context()  # Título y plataformas de sección
    ├─> segment_module_blocks()    # Segmentar por id_modulo
    ├─> parse_header_row()          # Detectar columnas y dimensión
    ├─> parse_data_row()            # Parsear variantes
    ├─> determine_mano_aplicable()  # R-MANO-01/02
    ├─> match_eps_to_module()       # Vincular EPS y plataformas
    ├─> process_module_blocks()     # Agrupar configuraciones
    └─> build_output()              # JSON final

└─> src/core/fase2_qa.py
    ├─> generate_qa_report()        # Métricas y warnings
    └─> print_qa_summary()          # Resumen a consola
```

## Tests

Suite completa de tests en `tests/test_fase2.py` con pytest:

- **Clasificación de páginas**: 20 spec, 1 diagram.
- **Módulos del pantallazo**: 1169, 1116, 1133, 1132, 1131 con precios verificados.
- **IDs duplicados**: 1325 con 2 configuraciones.
- **Plataformas**: Sección tiene `["A","B","D","E","F"]`, módulos tienen `null`.
- **Trazabilidad**: Todos los módulos con `source` completo.
- **Conteos totales**: ≥100 módulos extraídos.

## Changelog

### v1.0.0 (2026-02-12)

- Implementación completa de Fase 2
- Extracción de 150+ módulos desde 20 páginas spec
- QA automatizado con clasificación INFO/WARNING/ERROR
- Tests con pytest cubriendo casos del pantallazo y edge cases
- Documentación completa de reglas y garantías

## Autor

Desarrollado siguiendo estrictamente las reglas de `contexto_catalogo_IDML.txt` y los históricos de correcciones en `docs/`.
