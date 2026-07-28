# Estado de procesamiento IDML (Fase1 + Fase2)

Actualizado: 2026-03-02

## Objetivo operativo
- Procesar IDML de forma incremental, lote por lote.
- Mantener Fase1 como extraccion RAW completa.
- Mantener Fase2 como capa semantica modular y de contexto.
- Dejar trazabilidad para retomar trabajo en un chat nuevo sin perdida.

## Estructura de salida acordada
- Entrada IDML: `ficheros_idml/<archivo>.idml`
- Fase1 RAW por lote: `output/fase1/<idml_stem>/`
- Fase2 por lote: `output/fase2/<idml_stem>/`

En cada lote Fase2:
- `catalogo_fase2.json` (modulos)
- `catalogo_contexto_fase2.json` (contexto no modular)
- `fase2_qa_report.json`
- `manifest.json`

## Politica de sobrescritura
- Disponible en runners: `--if-exists {fail,overwrite,skip,backup}`
- Recomendado para trabajo iterativo: `backup` o `overwrite` controlado.

## Cambios implementados (resumen tecnico)

### Fase1
- RAW por defecto en graficos (sin filtro semantico obligatorio).
- Modo legacy opcional: `--legacy-graphics-filter`.
- Soporte de master spreads en dos rutas:
  - `Spreads/MasterSpread_*.xml`
  - `MasterSpreads/MasterSpread_*.xml`
- Robustez Windows en consola (prints ASCII, sin simbolos Unicode problemáticos).
- Runner por lote IDML con manifests.

Archivos clave:
- `src/core/procesaCatalogo_Fase1.py`
- `run_fase1.py`

### Fase2
- `load_page_jsons` solo carga `page_<n>.json` y excluye mapping.
- Matching EPS de modulo endurecido con regex estricta.
- Salida paralela de contexto: `catalogo_contexto_fase2.json`.
- Nuevo pipeline modular de contexto en:
  - `src/core/catalog_info_processors.py`
- Deteccion de titulo de pagina robustecida:
  - cuando hay multiples encabezados `Enc_*`, se prioriza el encabezado superior (menor `y_pos`)
- Heuristica ampliada para `croquis`:
  - detecta paginas `Distribucion de cubos` (anchos + variantes + EPS)
  - detecta paginas `Portahornos` con estructura tabular por plataforma/codigos + EPS
  - detecta paginas `Portaplacas` con bloque "Espacio disponible para la instalacion de la placa" + plataforma + EPS
- QA ajustado:
  - `precios_nulos` suprimido (valor `-`/`null` aceptado como regla de negocio)
  - `modules_duplicados` solo reporta duplicados reales de configuracion (no por tener varias configuraciones validas, ej. 1/2 puertas)

Tipos de contexto activos:
- `croquis`
- `compatibilidad_tiradores`
- `series_colores`
- `matriz_series_plataforma`
- `equivalencia_colores`
- `estructura_codigo`
- `ficha_plataforma`
- `pagina_blanca`
- `limitaciones`
- `funcionamiento`
- `informacion_general`
- `otros` (fallback)

Archivos clave:
- `src/core/procesaCatalogo_Fase2.py`
- `src/core/catalog_info_processors.py`
- `run_fase2.py`

## Reglas ya confirmadas con usuario

### Compatibilidad de tiradores
- `H` => disponible, orientacion `horizontal`
- `•` / `·` / `.` => disponible, sin orientacion
- `-` => no disponible

### Series y colores
- Páginas tipo `Series <nombre>` se registran como `series_colores`.
- Se guarda relacion color->EPS cuando existe por codigo (ej. `110` -> `110_00_00_001.eps`).
- En contexto se conserva `link_uri` para reutilizacion futura (dashboard, buscador, previews, etc.).

### Fichas de plataforma
- Páginas tipo `Plataforma X` se registran como `ficha_plataforma`.
- Se extraen `series_disponibles`, `description_lines` y `hero_graphics` (incluye `link_uri` del EPS de portada si existe).
- Página con solo pie/folio (ej. `0.60`) se marca como `pagina_blanca`.

## Estado de lotes procesados

### Lote: `0.1.INF. Información 2024-12-12 ES.idml`
- Fase1: `output/fase1/0.1.INF. Información 2024-12-12 ES`
- Fase2: `output/fase2/0.1.INF. Información 2024-12-12 ES`
- Paginas: 25
- Contexto (by_tipo):
  - `croquis`: 7
  - `funcionamiento`: 4
  - `informacion_general`: 5
  - `limitaciones`: 6
  - `otros`: 3

### Lote: `0.2.Plataforma+series 2024-12-17 ES.idml`
- Fase1: `output/fase1/0.2.Plataforma+series 2024-12-17 ES`
- Fase2: `output/fase2/0.2.Plataforma+series 2024-12-17 ES`
- Paginas: 59
- Contexto (by_tipo):
  - `compatibilidad_tiradores`: 8
  - `equivalencia_colores`: 1
  - `ficha_plataforma`: 5
  - `funcionamiento`: 21
  - `limitaciones`: 11
  - `matriz_series_plataforma`: 1
  - `pagina_blanca`: 1
  - `series_colores`: 11
  - `otros`: 0

Pendientes actuales en `otros` (lote 0.2):
- Ninguno.

### Lote: `1.1 Especificaciones 2025-01-27 ES.idml`
- Fase1: `output/fase1/1.1 Especificaciones 2025-01-27 ES`
- Fase2: `output/fase2/1.1 Especificaciones 2025-01-27 ES`
- Paginas: 13
- Modulos Fase2: 0
- Contexto (by_tipo):
  - `croquis`: 10
  - `estructura_codigo`: 1
  - `funcionamiento`: 1
  - `limitaciones`: 1
- Pendientes actuales en `otros` (lote 1.1):
  - Ninguno.

### Lote: `1.2 Módulos H84 2024-12-13 ES_1.idml`
- Fase1: `output/fase1/1.2 Módulos H84 2024-12-13 ES_1`
- Fase2: `output/fase2/1.2 Módulos H84 2024-12-13 ES_1`
- Paginas: 21
- Modulos Fase2: 104
- Configuraciones Fase2: 112
- Variantes Fase2: 576
- Contexto (by_tipo):
  - `croquis`: 1
- Pendientes actuales en `otros` (lote 1.2):
  - Ninguno.

### Lote: `1.3 Módulos H78 2024-12-13 ES.idml`
- Fase1: `output/fase1/1.3 Módulos H78 2024-12-13 ES`
- Fase2: `output/fase2/1.3 Módulos H78 2024-12-13 ES`
- Paginas: 18
- Modulos Fase2: 94
- Configuraciones Fase2: 100
- Variantes Fase2: 494
- Contexto (by_tipo):
  - `croquis`: 1
- Pendientes actuales en `otros` (lote 1.3):
  - Ninguno.

### Lote: `1.4 Módulos H66 2024-12-13 ES.idml`
- Fase1: `output/fase1/1.4 Módulos H66 2024-12-13 ES`
- Fase2: `output/fase2/1.4 Módulos H66 2024-12-13 ES`
- Paginas: 15
- Modulos Fase2: 58
- Configuraciones Fase2: 60
- Variantes Fase2: 383
- Contexto (by_tipo):
  - `croquis`: 5
- Pendientes actuales en `otros` (lote 1.4):
  - Ninguno.

### Lote: `1.5.Módulos de extracción+series 2024-12-13 ES.idml`
- Fase1: `output/fase1/1.5.Módulos de extracción+series 2024-12-13 ES`
- Fase2: `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES`
- Paginas: 21
- Modulos Fase2: 50
- Configuraciones Fase2: 54
- Variantes Fase2: 341
- Contexto (by_tipo):
  - `funcionamiento`: 2
  - `limitaciones`: 3
  - `pagina_blanca`: 1
  - `otros`: 4
- Pendientes actuales en `otros` (lote 1.5):
  - `1.92` Utilidades para cajón
  - `1.94` Utilidades para gaveta
  - `1.96` Utilidades para gaveta
  - `1.97` Utilidades para gaveta

## Timeline de ejecuciones y trazabilidad

### 2026-02-25 - Ejecucion lote `1.1 Especificaciones 2025-01-27 ES.idml`
- Comando Fase1:
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-file "1.1 Especificaciones 2025-01-27 ES.idml" --if-exists backup
```
- Resultado Fase1:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`, `Paginas: 13`
  - Manifest Fase1 generado en `output/fase1/1.1 Especificaciones 2025-01-27 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Comando Fase2:
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.1 Especificaciones 2025-01-27 ES" --if-exists backup
```
- Resultado Fase2:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 13`
  - `total_modules: 0`, `total_configurations: 0`, `total_variantes: 0`
  - `warnings_total: 13`, `qa_status: OK` (todos `INFO` por pagina `other` omitida, sin `WARNING` ni `ERROR`)
  - Manifest Fase2 generado en `output/fase2/1.1 Especificaciones 2025-01-27 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Ficheros procesados/generados:
  - Entrada: `ficheros_idml/1.1 Especificaciones 2025-01-27 ES.idml`
  - Fase1:
    - `output/fase1/1.1 Especificaciones 2025-01-27 ES/page_mapping_idml.json`
    - `output/fase1/1.1 Especificaciones 2025-01-27 ES/page_1.json ... page_13.json`
    - `output/fase1/1.1 Especificaciones 2025-01-27 ES/manifest.json`
  - Fase2:
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES/catalogo_fase2.json`
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES/catalogo_contexto_fase2.json`
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES/fase2_qa_report.json`
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES/manifest.json`

- Modificaciones de codigo:
  - Ninguna durante esta ejecucion.

### 2026-02-25 - Ajuste clasificacion croquis + re-ejecucion Fase2 lote `1.1`
- Contexto funcional confirmado por usuario para:
  - `1.5` Distribucion de cubos -> `croquis`
  - `1.6` Distribucion de cubos -> `croquis`
  - `1.8` Portahornos H78 -> `croquis`
  - `1.9` Portahornos H66 -> `croquis`
  - Requisito: conservar `items.graphics[].link_uri` en todos los croquis (OK).

- Modificacion de codigo:
  - Archivo: `src/core/catalog_info_processors.py`
  - Cambio: extension de `_match_croquis(...)` con heuristicas para `Distribucion de cubos` y `Portahornos` en paginas con EPS/estructura tabular.

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.1 Especificaciones 2025-01-27 ES" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 13`
  - `total_modules: 0`, `total_configurations: 0`, `total_variantes: 0`
  - `warnings_total: 13`, `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - Se crea backup del lote previo en:
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES__backup_20260225_090624`

- Delta de clasificacion de contexto (lote 1.1):
  - Antes: `croquis: 3`, `otros: 5`
  - Despues: `croquis: 7`, `otros: 1`
  - `otros` pendiente: `1.15` (`Estructura del código`)

### 2026-02-25 - Ajuste clasificacion croquis de Portaplacas + re-ejecucion Fase2 lote `1.1`
- Contexto funcional confirmado por usuario para `1.12`:
  - pagina de croquis por plataforma para portaplacas H66.
  - detalle textual capturado: en plataforma E aparece `Gaveta H63 con cajón interior` (no `H62`).
  - el valor `6,2` no aparece en texto RAW; queda en el croquis EPS (se conserva `link_uri`).

- Modificacion de codigo:
  - Archivo: `src/core/catalog_info_processors.py`
  - Cambio: extension de `_match_croquis(...)` para detectar paginas `Portaplacas` con:
    - `espacio disponible para la instalacion de la placa`
    - contenido tabular con `plataforma`
    - presencia de EPS/graficos

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.1 Especificaciones 2025-01-27 ES" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - Se crea backup adicional del lote previo en:
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES__backup_20260225_091257`

- Delta de clasificacion de contexto (lote 1.1):
  - Antes: `croquis: 7`, `funcionamiento: 4`, `otros: 1`
  - Despues: `croquis: 10`, `funcionamiento: 1`, `otros: 1`
  - Reclasificadas a `croquis`: `1.10`, `1.11`, `1.12`

### 2026-02-25 - Nueva categoria `estructura_codigo` + re-ejecucion Fase2 lote `1.1`
- Contexto funcional confirmado por usuario para `1.15`:
  - pagina clave de estructura de codigos y familias.
  - decision: no usar OCR por ahora.

- Modificacion de codigo:
  - Archivo: `src/core/catalog_info_processors.py`
  - Cambios:
    - nuevo matcher `estructura_codigo` para pagina "Estructura del código".
    - nuevo builder `items.estructura_codigo` con extraccion de:
      - `familias` (codigo -> descripcion)
      - `dimensiones_nicho` (N5/N6 con min/max en cm)
      - `frentes_utilidades` (codigo -> descripcion)
      - `eps_referencias` (incluye `link_uri`)

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.1 Especificaciones 2025-01-27 ES" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - Se crea backup adicional del lote previo en:
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES__backup_20260225_092235`

- Delta de clasificacion de contexto (lote 1.1):
  - Antes: `croquis: 10`, `funcionamiento: 1`, `limitaciones: 1`, `otros: 1`
  - Despues: `croquis: 10`, `estructura_codigo: 1`, `funcionamiento: 1`, `limitaciones: 1`
  - Reclasificada: `1.15` de `otros` -> `estructura_codigo`

- Extraccion estructurada validada en `1.15`:
  - `familias`: 24 entradas
  - `dimensiones_nicho`: 2 entradas (`N6`, `N5`)
  - `frentes_utilidades`: 17 entradas
  - `eps_referencias`: 4 (con `link_uri`)

### 2026-02-25 - Correccion de titulo en paginas con doble encabezado + re-ejecucion Fase2 lote `1.1`
- Hallazgo de QA funcional:
  - En `1.14` se detectaba `titulo = Frentes de ajuste`, pero visualmente el encabezado principal es `Módulos en rincón`.
  - Causa: `_detect_title(...)` tomaba el primer `Enc_*` por orden interno de texto y no por posicion en pagina.

- Modificacion de codigo:
  - Archivo: `src/core/catalog_info_processors.py`
  - Cambio: `_detect_title(...)` ahora:
    - recopila candidatos `Enc_*`
    - convierte `y_pos` a numerico (soporte `,` decimal)
    - elige el encabezado superior (menor `y_pos`)

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.1 Especificaciones 2025-01-27 ES" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - Se crea backup adicional del lote previo en:
    - `output/fase2/1.1 Especificaciones 2025-01-27 ES__backup_20260225_095445`

- Validacion clave:
  - `1.14` queda como `titulo: Módulos en rincón`, `tipo: croquis`.

### 2026-02-25 - Ejecucion lote `1.2 Módulos H84 2024-12-13 ES_1.idml`
- Comando Fase1:
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-file "1.2 Módulos H84 2024-12-13 ES_1.idml" --if-exists backup
```
- Resultado Fase1:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`, `Paginas: 21`
  - Manifest Fase1 generado en `output/fase1/1.2 Módulos H84 2024-12-13 ES_1/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Comando Fase2:
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.2 Módulos H84 2024-12-13 ES_1" --if-exists backup
```
- Resultado Fase2:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 21`
  - `total_modules: 104`, `total_configurations: 112`, `total_variantes: 576`
  - `warnings_total: 1`, `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - QA: `precios_nulos: 1` (`BR 95 84 BPE`, grupo `9`), `modules_duplicados: 8`
  - Manifest Fase2 generado en `output/fase2/1.2 Módulos H84 2024-12-13 ES_1/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Ficheros procesados/generados:
  - Entrada: `ficheros_idml/1.2 Módulos H84 2024-12-13 ES_1.idml`
  - Fase1:
    - `output/fase1/1.2 Módulos H84 2024-12-13 ES_1/page_mapping_idml.json`
    - `output/fase1/1.2 Módulos H84 2024-12-13 ES_1/page_1.json ... page_21.json`
    - `output/fase1/1.2 Módulos H84 2024-12-13 ES_1/manifest.json`
  - Fase2:
    - `output/fase2/1.2 Módulos H84 2024-12-13 ES_1/catalogo_fase2.json`
    - `output/fase2/1.2 Módulos H84 2024-12-13 ES_1/catalogo_contexto_fase2.json`
    - `output/fase2/1.2 Módulos H84 2024-12-13 ES_1/fase2_qa_report.json`
    - `output/fase2/1.2 Módulos H84 2024-12-13 ES_1/manifest.json`

- Modificaciones de codigo:
  - Ninguna durante esta ejecucion.

### 2026-02-25 - Ajuste clasificacion croquis de alzados por plataforma + re-ejecucion Fase2 lote `1.2`
- Contexto funcional confirmado por usuario para `1.19`:
  - pagina de `Alzados plataformas módulos bajos H84`.
  - decision: clasificar como `croquis`.

- Modificacion de codigo:
  - Archivo: `src/core/catalog_info_processors.py`
  - Cambio: extension de `_match_croquis(...)` para detectar paginas de `alzados` por `plataforma` con referencia a `Frente fijo` / `Nicho electrodoméstico` y EPS.

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.2 Módulos H84 2024-12-13 ES_1" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_modules: 104`, `total_configurations: 112`, `total_variantes: 576`
  - `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - Se crea backup del lote previo en:
    - `output/fase2/1.2 Módulos H84 2024-12-13 ES_1__backup_20260225_103011`

- Delta de clasificacion de contexto (lote 1.2):
  - Antes: `otros: 1` (`1.19`)
  - Despues: `croquis: 1`, `otros: 0`
  - Validado: `1.19` conserva `items.graphics[].link_uri` en 5 EPS.

### 2026-02-25 - Ejecucion lote `1.3 Módulos H78 2024-12-13 ES.idml`
- Comando Fase1:
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-file "1.3 Módulos H78 2024-12-13 ES.idml" --if-exists backup
```
- Resultado Fase1:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`, `Paginas: 18`
  - Manifest Fase1 generado en `output/fase1/1.3 Módulos H78 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Comando Fase2:
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.3 Módulos H78 2024-12-13 ES" --if-exists backup
```
- Resultado Fase2:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 18`
  - `total_modules: 94`, `total_configurations: 100`, `total_variantes: 494`
  - `warnings_total: 1`, `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - QA: `precios_nulos: 1` (`BR 95 78 BPE`, grupo `9`), `modules_duplicados: 6`
  - Manifest Fase2 generado en `output/fase2/1.3 Módulos H78 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Ficheros procesados/generados:
  - Entrada: `ficheros_idml/1.3 Módulos H78 2024-12-13 ES.idml`
  - Fase1:
    - `output/fase1/1.3 Módulos H78 2024-12-13 ES/page_mapping_idml.json`
    - `output/fase1/1.3 Módulos H78 2024-12-13 ES/page_1.json ... page_18.json`
    - `output/fase1/1.3 Módulos H78 2024-12-13 ES/manifest.json`
  - Fase2:
    - `output/fase2/1.3 Módulos H78 2024-12-13 ES/catalogo_fase2.json`
    - `output/fase2/1.3 Módulos H78 2024-12-13 ES/catalogo_contexto_fase2.json`
    - `output/fase2/1.3 Módulos H78 2024-12-13 ES/fase2_qa_report.json`
    - `output/fase2/1.3 Módulos H78 2024-12-13 ES/manifest.json`

- Modificaciones de codigo:
  - Ninguna durante esta ejecucion.

### 2026-02-25 - Ajuste QA (precios nulos + duplicados reales) + re-ejecucion Fase2 lote `1.3`
- Contexto funcional confirmado por usuario:
  - `precios_nulos`: correcto cuando no lleva precio (suprimir warning/ruido de QA).
  - `modules_duplicados`: correcto que un mismo codigo tenga configuraciones validas (ej. 1 puerta / 2 puertas), no reportar como duplicado.
  - `1.43`: correcta como pagina de croquis en contexto.

- Modificacion de codigo:
  - Archivo: `src/core/fase2_qa.py`
  - Cambios:
    - se suprime el reporte de `precios_nulos` (queda en `0` y detalle vacio).
    - `modules_duplicados` pasa a detectar solo configuraciones realmente duplicadas por firma de contenido.
    - ajuste de texto en resumen de consola para reflejar la nueva politica QA.

- Comando Fase2 (reproceso):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.3 Módulos H78 2024-12-13 ES" --if-exists backup
```
- Resultado Fase2 (reproceso):
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_modules: 94`, `total_configurations: 100`, `total_variantes: 494`
  - QA: `precios_nulos: 0`, `modules_duplicados: 0`, `qa_status: OK`
  - Se crea backup del lote previo en:
    - `output/fase2/1.3 Módulos H78 2024-12-13 ES__backup_20260225_114529`

### 2026-02-25 - Ejecucion lote `1.4 Módulos H66 2024-12-13 ES.idml`
- Comando Fase1:
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-file "1.4 Módulos H66 2024-12-13 ES.idml" --if-exists backup
```
- Resultado Fase1:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`, `Paginas: 15`
  - Manifest Fase1 generado en `output/fase1/1.4 Módulos H66 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Comando Fase2:
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.4 Módulos H66 2024-12-13 ES" --if-exists backup
```
- Resultado Fase2:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 15`
  - `total_modules: 58`, `total_configurations: 60`, `total_variantes: 383`
  - `warnings_total: 5`, `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - QA: `precios_nulos: 0`, `modules_duplicados: 0`
  - INFO (paginas `other` omitidas): `1.74`, `1.75`, `1.76`, `1.77`, `1.63`
  - Manifest Fase2 generado en `output/fase2/1.4 Módulos H66 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Ficheros procesados/generados:
  - Entrada: `ficheros_idml/1.4 Módulos H66 2024-12-13 ES.idml`
  - Fase1:
    - `output/fase1/1.4 Módulos H66 2024-12-13 ES/page_mapping_idml.json`
    - `output/fase1/1.4 Módulos H66 2024-12-13 ES/page_1.json ... page_15.json`
    - `output/fase1/1.4 Módulos H66 2024-12-13 ES/manifest.json`
  - Fase2:
    - `output/fase2/1.4 Módulos H66 2024-12-13 ES/catalogo_fase2.json`
    - `output/fase2/1.4 Módulos H66 2024-12-13 ES/catalogo_contexto_fase2.json`
    - `output/fase2/1.4 Módulos H66 2024-12-13 ES/fase2_qa_report.json`
    - `output/fase2/1.4 Módulos H66 2024-12-13 ES/manifest.json`

- Modificaciones de codigo:
  - Ninguna durante esta ejecucion.

### 2026-02-25 - Ejecucion lote `1.5.Módulos de extracción+series 2024-12-13 ES.idml`
- Comando Fase1:
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-dir "imdl_modulos" --idml-file "1.5.Módulos de extracción+series 2024-12-13 ES.idml" --if-exists backup
```
- Resultado Fase1:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`, `Paginas: 21`
  - Manifest Fase1 generado en `output/fase1/1.5.Módulos de extracción+series 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Comando Fase2:
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "1.5.Módulos de extracción+series 2024-12-13 ES" --if-exists backup
```
- Resultado Fase2:
  - `Procesados: 1`, `Omitidos: 0`, `Fallidos: 0`
  - `total_pages_processed: 21`
  - `total_modules: 50`, `total_configurations: 54`, `total_variantes: 341`
  - `warnings_total: 10`, `qa_status: OK` (sin `WARNING` ni `ERROR`)
  - QA: `precios_nulos: 0`, `modules_duplicados: 0`
  - INFO (paginas `other` omitidas): `1.91`, `1.92`, `1.93`, `1.94`, `1.95`, `1.96`, `1.97`, `1.98`, `1.99`, `1.100`
  - Manifest Fase2 generado en `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES/manifest.json`
  - Sin errores de ejecucion.
  - Sin backup creado (no existia carpeta destino previa para este lote).

- Ficheros procesados/generados:
  - Entrada: `imdl_modulos/1.5.Módulos de extracción+series 2024-12-13 ES.idml`
  - Fase1:
    - `output/fase1/1.5.Módulos de extracción+series 2024-12-13 ES/page_mapping_idml.json`
    - `output/fase1/1.5.Módulos de extracción+series 2024-12-13 ES/page_1.json ... page_21.json`
    - `output/fase1/1.5.Módulos de extracción+series 2024-12-13 ES/manifest.json`
  - Fase2:
    - `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES/catalogo_fase2.json`
    - `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES/catalogo_contexto_fase2.json`
    - `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES/fase2_qa_report.json`
    - `output/fase2/1.5.Módulos de extracción+series 2024-12-13 ES/manifest.json`

- Modificaciones de codigo:
  - Ninguna durante esta ejecucion.

## Timeline de incidencias y soluciones (consolidado reciente)

### 2026-02-26 a 2026-03-02 - Fase2: soporte para codigos `serie-modulo`
- Problema:
  - Algunos lotes no siguen el patron clasico de `id_modulo` de 4 digitos aislado.
  - Casos detectados: `420-8793`, `605-8655`, `325-3716`, `A331-2492`.
- Causa:
  - El segmentador de bloques solo detectaba `^\d{4}$` y el matching EPS asumia nombres puramente numericos.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Segmentacion ampliada a `^(?:([A-Z0-9]{1,6})-)?(\d{4})$`.
  - Nuevo campo `module_code_full` en `ModuleBlock`.
  - Agrupacion por `module_code_full` cuando existe, para no mezclar series distintas con mismo sufijo.
  - Matching EPS ampliado para usar el codigo completo y fallback quitando prefijo alfabetico (`A331-2492` -> `331-2492`).
- Impacto:
  - Se recuperan modulos/utilidades previamente omitidos o mal agrupados.
  - Se evita mezclar configuraciones de series distintas.

### 2026-02-26 a 2026-03-02 - Fase2: utilidades y tablas `Color principal / GP`
- Problema:
  - Paginas de utilidades (`1.91`, `1.94`, `1.95`, `1.98`, `3.47`, bloque `5.*`) caian en `other` o quedaban incompletas.
  - Varias usan columna `Precio` en vez de grupos `1..9`, y algunas incluyen tabla adicional `Color principal / GP`.
- Causa:
  - El detector de contexto dependia demasiado del titulo exacto y de la estructura estandar de modulos.
- Solucion:
  - `src/core/catalog_info_processors.py`
  - `_match_utilidades(...)` ampliado por titulo y por firma estructural (cabecera + codigo serie + filas de precio).
  - `_build_utilidades_data(...)` ampliado para extraer `serie`, `codigo_modulo`, y filas `Color principal / GP`.
  - Se mantiene `link_uri`/rutas EPS para reutilizacion posterior.
- Impacto:
  - Las utilidades pasan a contexto estructurado e interpretable, no quedan como ruido en `other`.

### 2026-02-26 a 2026-03-02 - Fase2: normalizacion de tablas de `acabados / limitaciones`
- Problema:
  - Paginas como `3.3` eran legibles visualmente, pero no quedaban normalizadas para consulta posterior.
- Causa:
  - La informacion tabular se conservaba solo como texto plano, sin filas/columnas reutilizables.
- Solucion:
  - `src/core/catalog_info_processors.py`
  - Nuevo extractor `_build_acabados_limitaciones_data(...)`.
  - Se guarda tabla normalizada en `items.acabados_limitaciones`.
- Impacto:
  - Consultas futuras pueden inferir, por ejemplo:
    - `118 Beige` -> `GP=1`
    - disponible en `1,3` y `1,8`
    - ancho maximo `275`

### 2026-02-27 - Fase2: exclusion explicita de backups
- Problema:
  - Directorios `__backup_*` podian contaminar reprocesados o dashboards si se leian como lotes activos.
- Causa:
  - No habia filtro explicito en todos los puntos de carga.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `load_page_jsons(...)` rechaza carpetas `__backup_*` y solo carga `page_<n>.json`.
- Impacto:
  - El pipeline y el visor trabajan sobre la salida activa, no sobre snapshots historicos.

### 2026-02-27 - Fase2: filas placeholder y configuraciones vacias
- Problema:
  - En lotes como `4` y `4.29` aparecian filas basura (`xxxx`) o configuraciones sin variantes reales.
- Causa:
  - El parser aceptaba algunas filas sin valores numericos validos.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `parse_data_row(...)` descarta filas placeholder sin precio numerico.
  - Configuraciones sin variantes validas no se emiten.
- Impacto:
  - Se limpia salida falsa y mejora el QA real del lote.

### 2026-02-27 - Fase2: numeros con coma decimal
- Problema:
  - Algunas dimensiones/precios con coma (`65,5`, `5,12`) se parseaban mal o quedaban como texto.
- Causa:
  - La conversion numerica esperaba formato con punto.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Normalizacion previa `, -> .` para dimensiones y precios.
- Impacto:
  - Se mantiene coherencia numerica en variantes especiales y complementos.

### 2026-03-02 - Fase1/Fase2: preservacion de saltos internos (`U+2028`) y fusion correcta
- Problema:
  - En Gradio, algunos componentes aparecian "cortados", por ejemplo en modulo `1976`:
    - `1 Gaveta H26 y Pr 50 con`
    - `frente inclinado`
  - Parecia perdida de informacion, pero en realidad era una mala reconstruccion.
- Causa:
  - En Fase1 el texto si conserva saltos internos de InDesign dentro del mismo parrafo mediante `U+2028`.
  - En Fase2, al clasificar, `frente inclinado` se interpretaba como `frente_puerta` por una regex demasiado amplia (`^(puerta|frente)\s+[A-Z]` en lowercase).
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `split_logical_lines(...)` ya convierte `U+2028`/`U+2029` a saltos logicos.
  - `src/utils/text_classifier.py`
  - `is_frente_puerta(...)` endurecido:
    - detecta codigos reales (`PB..84`, `FCZ..26`, etc.)
    - evita falso positivo en frases como `frente inclinado`.
  - `is_strong_new_block_start(...)` solo trata `Puerta/Frente` como nuevo bloque si son codigo real.
- Impacto:
  - Ejemplo verificado: modulo `1976` ahora queda como:
    - `componentes`: `1 Gaveta H26 y Pr 50 con frente inclinado`
    - `frente_puerta`: `Frente FCZ..26`
    - `observaciones`: `Incluye SAA-MC`
  - Queda documentado que Fase1 SI conserva el salto; el problema estaba en la interpretacion de Fase2.

### 2026-03-02 - Fase2: override validado contra catalogo final (`6.2`, pagina `6.26`)
- Problema:
  - En `6.2.Módulos Living 2025-01-10 ES`, pagina `6.26`, una o mas filas salian incompletas desde IDML.
- Causa:
  - El IDML de origen trae al menos una fila truncada/incompleta.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Se mantiene `KNOWN_VARIANT_OVERRIDES` con correccion manual validada contra catalogo final para:
    - `L BCS 50 66 35 GGI`
    - `L BCS 60 66 35 GGI`
  - Valores fijados `1..9`:
    - `306, 320, 322, 323, 339, 356, 376, 423, 445`
- Impacto:
  - QA final del lote `6.2`:
    - `total_modules=164`
    - `total_configurations=160`
    - `total_variantes=1000`
    - `modules_sin_eps=0`
    - `variantes_incompletas=0`

### 2026-03-02 - Fase2: EPS mal nombrado pero visualmente vinculado (`7`, modulo `4714`)
- Problema:
  - En `7.9`, el modulo `4714` si tiene un EPS vinculado en maqueta, pero el archivo apunta a `4734_00_00_001.eps`.
  - El matcher exacto por nombre lo descartaba, dejando `eps_vinculo=null`.
- Causa:
  - Error probable de nomenclatura o vinculacion en el propio IDML.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Nuevo `KNOWN_CONFIG_EPS_OVERRIDES` acotado por:
    - `source_idml`
    - `page_number`
    - `id_modulo`
    - `config_index`
  - Para:
    - lote `7. Frentes y puertas 2024-12-19 ES.idml`
    - pagina `7.9`
    - modulo `4714`
    - config `0`
  - Se fuerza:
    - `eps_vinculo = .../4734_00_00_001.eps`
- Impacto:
  - El modulo `4714` conserva:
    - `plataformas = ["A"]`
    - `eps_vinculo = 4734_00_00_001.eps`
  - QA del lote `7` queda con:
    - `modules_sin_plataforma=0`
    - `modules_sin_eps=0`

### 2026-03-02 - Fase2: soporte para bloques con `Códigos numéricos` y dimensión `Pr`
- Problema:
  - En `8. Complementos decorativos`, páginas como `8.9`, `8.10`, `8.17`, `8.18`, `8.21` a `8.28` no seguían el patrón clásico de marcador.
  - El "id" del bloque no venía como código aislado, sino dentro de un párrafo:
    - `Códigos numéricos:`
    - `455-8223 (1,3 cm)`
    - `491-8223 (1,8 cm)`
  - Además, la columna de dimensión previa a precios puede venir como `Pr` (o semánticamente `Pr hasta`), no solo como `Ancho` o `Alto`.
- Causa:
  - El segmentador solo aceptaba marcadores:
    - `1234`
    - `serie-1234`
  - Y el parser de cabecera no interpretaba `Pr` como dimensión válida.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Nuevo extractor `extract_numeric_codes_marker(...)` para reconocer párrafos `Códigos numéricos`.
  - Esos bloques pasan a generar:
    - `id_modulo` = sufijo de 4 dígitos (ej. `8223`)
    - `source.module_code_full` = primer código numérico (ej. `455-8223`)
    - `config.codigos_numericos` = lista completa (ej. `["455-8223", "491-8223"]`)
  - Nuevo campo de variante:
    - `pr_hasta_cm`
  - `parse_header_row(...)` ahora distingue:
    - `Ancho` / `Ancho hasta`
    - `Alto`
    - `Pr` / `Pr hasta`
  - `src/core/fase2_qa.py`
    - `pr_hasta_cm` cuenta como dimensión válida en QA.
  - `scripts/dashboard_gradio.py`
    - la búsqueda incluye también `config.codigos_numericos`
    - la tabla de variantes usa columna genérica `Dimension`
- Impacto:
  - El lote `8` pasa de:
    - `57 módulos / 55 configuraciones / 357 variantes`
  - a:
    - `99 módulos / 96 configuraciones / 622 variantes`
  - `8.9` y páginas análogas dejan de caer en `sin bloques de módulo detectados`.
  - QA del lote `8` queda:
    - `modules_sin_eps=0`
    - `variantes_incompletas=0`

### 2026-03-02 - Fase2: normalización explícita `serie -> espesor` en `Códigos numéricos`
- Problema:
  - `config.codigos_numericos` guardaba la lista de códigos, pero no dejaba explícita la semántica:
    - `455-8223` corresponde a `1,3 cm`
    - `491-8223` corresponde a `1,8 cm`
  - Eso servía para búsqueda, pero no para inferencia robusta en consultas posteriores.
- Causa:
  - El extractor de `Códigos numéricos` solo retenía el código completo.
  - No descomponía el dato en:
    - `serie`
    - `espesor_cm`
    - `id_modulo`
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `extract_numeric_codes_marker(...)` ahora extrae y normaliza:
    - `codigo`
    - `serie`
    - `espesor_cm`
    - `id_modulo`
  - Nuevo campo estructurado en cada configuración:
    - `codigos_numericos_detalle`
  - Ejemplo:
    - `{"codigo":"455-8223","serie":"455","espesor_cm":1.3,"id_modulo":8223}`
    - `{"codigo":"491-8223","serie":"491","espesor_cm":1.8,"id_modulo":8223}`
  - `scripts/dashboard_gradio.py`
    - muestra una línea adicional:
      - `Series / Espesor`
- Impacto:
  - El sistema puede inferir de forma directa relaciones:
    - serie `455` <-> espesor `1.3 cm`
    - serie `491` <-> espesor `1.8 cm`
  - El lote `8` queda mejor preparado para consultas posteriores desde el chat.

### 2026-03-02 - Fase2: corrección de páginas mixtas con marcadores `header` y `footer`
- Problema:
  - En páginas como `8.32` conviven en la misma página:
    - bloques con `Códigos numéricos` (el marcador abre bloque)
    - bloques con marcador clásico `serie-modulo` o `id_modulo` (el marcador cierra bloque)
  - La lógica anterior elegía un único modo para toda la página.
  - Resultado observado:
    - filas finales de un bloque podían desplazarse al siguiente.
    - Ejemplo: en `8.32`, `BR 13 65` y `BR 13 70` se estaban asignando al bloque `4573`.
- Causa:
  - El segmentador resolvía:
    - todo `header`
    - o todo `footer`
  - pero no una mezcla real dentro de la misma página.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - En páginas mixtas, para cada línea se evalúan ambos candidatos:
    - marcador `header` más cercano por arriba
    - marcador `footer` más cercano por abajo
  - Se asigna el bloque con menor distancia vertical.
- Impacto:
  - `8.32` queda correcto:
    - `357-4572` -> `BR 13 35`, `45`, `60`, `65`, `70`
    - `357-4573` -> `BR 13 35 I`, `BR 13 60 I`
    - `361-4572` se mantiene como bloque independiente
  - Se evita mezclar filas entre bloques en páginas híbridas.

### 2026-03-02 - Fase2: soporte para tablas cortas `1..3` y cabecera por bloque
- Problema:
  - Páginas como `8.31` y `8.33` usan tablas cortas:
    - estilo de filas `Txt_8_Der_tab_1_3`
    - cabecera `Txt_10_cab_1_5`
  - Algunas páginas mezclan en la misma hoja:
    - una tabla `1..9` con dimensión
    - y otra tabla `1..3` sin dimensión
  - La versión anterior:
    - clasificaba `spec` solo con patrón `1..9`
    - ignoraba filas `1..3`
    - y aplicaba una única cabecera a toda la página
- Causa:
  - El parser asumía:
    - una sola tabla por página
    - mismo esquema de columnas para todos los bloques de esa página
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `classify_page(...)` ahora acepta también:
    - `Txt_10_cab_1_5`
    - `Txt_8_Der_tab_1_3`
  - `segment_module_blocks(...)` incorpora filas `Txt_8_Der_tab_1_3`.
  - Se extraen todas las cabeceras de la página y se resuelve la cabecera correcta por bloque según:
    - posición vertical
    - tipo de tabla (`1..3` vs `1..9`)
  - `parse_header_row(...)` ya puede devolver `dimension_type = None`.
  - `parse_data_row(...)` soporta tablas sin dimensión explícita.
- Impacto:
  - En `8.31` aparecen correctamente:
    - `600-8688`
    - `600-8685`
    - `600-8686`
  - En `8.33` aparecen correctamente:
    - `101-8603`
    - `101-8581`
  - El lote `8` pasa a:
    - `101 módulos`
    - `101 configuraciones`
    - `627 variantes`

### 2026-03-02 - Fase2: herencia de contexto compartido por subsección (`Enc_14`)
- Problema:
  - En páginas con varios bloques bajo un mismo subtítulo `Enc_14`, el texto introductorio de la subsección
    (por ejemplo características o limitaciones antes del primer código) quedaba solo en el primer módulo,
    o incluso podía caer en un bloque posterior por proximidad vertical.
  - Casos detectados:
    - `8.33`: la nota general aparecía en `101-8603` pero no en `101-8581`
    - `8.31`: el contexto de protectores debía aplicar a `600-8688`, `600-8685` y `600-8686`
- Causa:
  - Esos párrafos se estaban asignando como texto normal a un único bloque.
  - No existía una noción de "contexto compartido de subsección".
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Se detectan párrafos entre:
    - un `Enc_14`
    - y el primer marcador de módulo de esa subsección
  - Esos textos se guardan como contexto compartido y se heredan a todos los bloques de esa subsección.
  - Además, se excluyen de la asignación normal por cercanía para evitar fugas a bloques erróneos.
- Impacto:
  - `101-8603` y `101-8581` comparten correctamente la misma nota general.
  - `600-8688`, `600-8685` y `600-8686` comparten correctamente el contexto de protectores.
  - Se evita que una nota de una subsección termine asociada al primer bloque de la siguiente.

### 2026-03-02 - QA: no marcar como incompletas las tablas sin dimensión explícita
- Problema:
  - Tras soportar tablas cortas `1..3`, el QA seguía marcando esas variantes como:
    - `sin_dimension`
  - En esos casos no era un error de extracción; el origen no trae columna de dimensión.
- Causa:
  - El QA asumía que toda variante debía tener:
    - `ancho`
    - `alto`
    - o `pr`
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
    - cada configuración ahora guarda `dimension_type`
    - cuando la tabla no trae dimensión, ese valor queda en `null`
  - `src/core/fase2_qa.py`
    - solo marca `sin_dimension` cuando `dimension_type` indica que la dimensión era esperable
- Impacto:
  - En el lote `8`, `variantes_incompletas` pasa de `5` a `0`
  - Se conservan los avisos reales sin penalizar tablas cortas válidas.

### 2026-03-02 - Fase2: soporte para tablas de `Precio` simple y códigos `serie-0xxx`
- Problema:
  - En `8.34` (`Carro multifunción`) no se estaban registrando:
    - `630-7931`
    - `630-7932`
    - `630-0209`
    - `630-0210`
  - La página usa un patrón distinto:
    - filas `Txt_8_Der_tab_precio`
    - cabecera `Descripción | Código | M | Precio`
    - códigos con sufijo de 4 dígitos menor de `1000` (`0209`, `0210`)
- Causa:
  - El parser no trataba `Txt_8_Der_tab_precio` como fila de datos.
  - Las cabeceras `Precio` simple no generaban grupo de precio utilizable.
  - La validación de `id_modulo` descartaba sufijos `<1000` incluso cuando venían con serie.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - `classify_page(...)` acepta también `Txt_8_Der_tab_precio`.
  - `segment_module_blocks(...)` agrega ese estilo como fila de datos.
  - Para cabeceras con `Precio` simple se crea un grupo de precio efectivo (`1`) para no perder el valor.
  - Los marcadores `serie-xxxx` ahora son válidos aunque el sufijo sea `<1000`.
  - Se amplía el contexto compartido para heredar también:
    - tablas informativas
    - tablas de color previas al primer código bajo una cabecera
- Impacto:
  - `8.34` queda con 4 módulos extraídos:
    - `630-7931`
    - `630-7932`
    - `630-0209`
    - `630-0210`
  - Todos con:
    - EPS vinculado
    - precio registrado
    - contexto técnico y de acabados reflejado en JSON
  - El lote `8` pasa a:
    - `105 módulos`
    - `105 configuraciones`
    - `631 variantes`

### 2026-03-02 - Fase2/Gradio: normalización de tablas `Color principal / GP`
- Problema:
  - Las tablas de la derecha con:
    - `Color principal`
    - `GP`
  - quedaban conservadas solo como texto plano dentro de `contexto_compartido`.
  - En Gradio se veían como una línea corrida difícil de leer.
  - Semánticamente no existía una relación estructurada `color -> GP`.
- Causa:
  - El parser heredaba las líneas, pero no las interpretaba como tabla.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Nuevo normalizador `parse_color_gp_table(...)` que extrae:
    - familias de acabados
    - código de color
    - nombre de color
    - grupo de precio (`gp`)
  - Nuevo campo por configuración:
    - `tabla_colores_gp`
  - `scripts/dashboard_gradio.py`
    - renderiza `tabla_colores_gp` como tabla visual separada
    - excluye esas líneas del bloque textual de `Contexto compartido` para evitar duplicado visual
    - añade colores y GP al índice de búsqueda
- Impacto:
  - Ya queda inferible de forma directa:
    - `141 Nogal Tierra H -> GP 1`
    - `239 Roble Claro Sincro H -> GP 2`
    - `451 Fresno Olivo H -> GP 3`
  - Casos como `243-5168` se muestran de forma legible y estructurada en Gradio.

### 2026-03-02 - Fase2: evitar fuga del contexto del primer bloque a módulos inferiores
- Problema:
  - En páginas con una única cabecera de tabla y varios módulos debajo (ej. `11.13`),
    el texto situado entre la cabecera y el primer código numérico:
    - `Color principal 000`
    - restricciones del primer bloque
    - observaciones del primer bloque
  - se propagaba a todos los módulos de la página.
- Causa:
  - El span de contexto `header -> primer marcador` se aplicaba a todos los bloques
    cubiertos por esa cabecera.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Los spans de contexto creados desde cabeceras de tabla ahora usan
    `distribution_mode = first_block`.
  - Excepción mantenida:
    - si el span contiene una tabla multi-grupo `Color principal / GP`,
      se sigue repartiendo grupo a grupo entre módulos por orden vertical.
- Impacto:
  - `580-8711` ya no hereda la información de `580-8715`.
  - El primer bloque conserva su contexto y los módulos inferiores solo su texto propio.

### 2026-03-02 - Fase2: reutilización explícita de EPS para `338-8810`
- Problema:
  - En `11.9`, el módulo `338-8810` no tenía EPS vinculado.
- Regla validada:
  - Al ser un `canto`, comparte imagen con `338-8808`.
- Solucion:
  - Override en `KNOWN_CONFIG_EPS_OVERRIDES`:
    - `11. Varios 2024-12-19 ES.idml`
    - página `11.9`
    - módulo `8810`
    - config `0`
    - EPS reutilizado: `338-8808_00_00_001.eps`
- Impacto:
  - El lote `11` queda con `modules_sin_eps = 0`.

### 2026-03-02 - Fase2: soporte de estilos `_C` en tablas de encimeras
- Problema:
  - Varias páginas de `12. Encimeras` (`12.21`, `12.23`, parte alta de `12.24`)
    usan estilos de tabla con sufijo `_C`:
    - `Txt_10_cab_1_5_C`
    - `Txt_8_Der_tab_1_5_C`
  - El parser no los reconocía como páginas `spec`, por lo que se omitían
    o se procesaban de forma parcial.
- Solucion:
  - `src/core/procesaCatalogo_Fase2.py`
  - Se amplió el conjunto de estilos válidos para:
    - cabeceras de tabla
    - filas de datos
    - resolución de cabecera por bloque
- Impacto:
  - `12.21` ya extrae correctamente:
    - `114-9100`
    - `114-9200`
    - `116-9100`
    - `116-9200`
  - `12.23` ya extrae:
    - `351-4505`
    - `359-4505`
  - `12.24` ya extrae también los bloques superiores:
    - `429-9150`
    - `429-9151`
    - `429-9310`
    - `429-9311`
    - `429-9304`

### 2026-03-02 - Fase2: parseo robusto de tablas de `Precio` simple con tabs vacíos
- Problema:
  - En filas como:
    - `V CAL50\t\t6`
  - el parser tomaba el primer campo vacío tras la referencia y dejaba
    el precio a `null`.
- Solucion:
  - En tablas con un único precio y sin dimensión, se compactan los campos
    vacíos y se usa el último valor no vacío como precio efectivo.
- Impacto:
  - En `12.27`:
    - `102-8509` queda con precio `3`
    - `102-8505` queda con precio `6`

### 2026-03-02 - Fase2: override de EPS para `351-4505`
- Problema:
  - En `12.23`, el módulo `351-4505` no tenía EPS directo.
- Evidencia:
  - El IDML vincula `353-4505_00_00_001.eps`.
- Solucion:
  - Override en `KNOWN_CONFIG_EPS_OVERRIDES` para registrar el vínculo real.
- Impacto:
  - El lote `12` queda con `modules_sin_eps = 0`.

### 2026-03-02 - Contexto: normalización de `VAR.57` (Variantes incompatibles)
- Problema:
  - La página `14.57` conservaba la tabla completa en `texto_raw`, pero no quedaba
    estructurada para consultas automáticas.
  - Los párrafos `Txt_8_Izq_var_incomp` usan múltiples filas dentro del mismo párrafo
    separadas por `U+2028`, por lo que `table_rows` no era una matriz fiable.
- Solucion:
  - `src/core/catalog_info_processors.py`
  - Nuevo tipo de contexto:
    - `variantes_incompatibles`
  - Nuevo extractor:
    - `_build_variantes_incompatibles_data(...)`
  - Se serializa una estructura:
    - `pairs_raw`
    - `map`
    - `rows`
  - Además se aplica cierre simétrico:
    - si `A` declara incompatibilidad con `B`, se registra también `B -> A`.
- Impacto:
  - Ya se puede consultar de forma directa:
    - `PS -> 01, 03, 04, 20`
    - `CP -> IC, 8E`
    - `LM -> IC, LC`
  - La información deja de depender de releer `texto_raw`.

### 2026-03-02 - Módulación `C2`: EPS de módulo con sufijo de plataforma
- Problema:
  - En páginas de modulación (ej. `C.33`), los EPS de módulo usan basename con sufijo alfabético:
    - `1188C_00_00_001.eps`
  - El matcher de `match_eps_to_module(...)` solo aceptaba sufijos `A-F`.
  - Resultado:
    - no se vinculaba el EPS técnico del módulo,
    - y la plataforma quedaba incompleta en casos con EPS de plataforma combinados (ej. `CS_00_00_001.eps`).
- Solucion:
  - Se amplió el matcher de EPS de módulo para aceptar sufijos alfabéticos `A-Z`.
  - Se mantiene la herencia por cercanía del EPS de plataforma.
- Impacto:
  - Reprocesado `C2.Módulación 2025-01-27 ES`.
  - El módulo `1188` queda con:
    - EPS técnico `1188C_00_00_001.eps`
    - plataformas `C, S`
  - QA del lote:
    - `modules_sin_eps = 0`
    - `modules_sin_plataforma = 0`

### 2026-03-02 - Clasificador: `Regleta(s) canteada(s)` como observación
- Problema:
  - Líneas como `Regleta canteada 4 lados` o `Regletas canteadas 3 lados`
    quedaban en `otros` por fallback.
  - En la UI podían verse correctamente por el campo `descripcion`, pero la
    clasificación semántica no era consistente entre módulos similares.
- Solucion:
  - En `src/utils/text_classifier.py`, la regla `R6_observaciones` reconoce ahora:
    - `^regletas? canteadas?`
- Impacto:
  - Reprocesado `C2.Módulación 2025-01-27 ES`.
  - Casos como `4259` y `4261` quedan alineados:
    - `Regleta(s) canteada(s) ...` se registran como `observaciones`.

### Regla operativa para continuar
- Cuando una captura del catalogo final contradice o completa el IDML:
  - priorizar el catalogo final como fuente de verdad para correcciones puntuales.
  - dejar la correccion trazada como override acotado por:
    - `source_idml`
    - `page_number`
    - `referencia`
- Objetivo:
  - no contaminar el parser general con heuristicas fragiles cuando el problema es un dato puntual del origen.

## Comandos base para continuar

Procesar Fase1 (todos los IDML de `ficheros_idml`):
```powershell
.\.venv\Scripts\python.exe run_fase1.py --if-exists overwrite
```

Procesar Fase1 (un solo IDML):
```powershell
.\.venv\Scripts\python.exe run_fase1.py --idml-file "0.2.Plataforma+series 2024-12-17 ES.idml" --if-exists overwrite
```

Procesar Fase2 (todos los lotes de Fase1):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --if-exists overwrite
```

Procesar Fase2 (un lote):
```powershell
.\.venv\Scripts\python.exe run_fase2.py --source-folder "0.2.Plataforma+series 2024-12-17 ES" --if-exists overwrite
```

## Nota para nuevo chat
Para retomar rapido, compartir estos archivos:
- `docs/ESTADO_PROCESAMIENTO_IDML.md`
- `output/fase2/<lote>/catalogo_contexto_fase2.json`
- `output/fase2/<lote>/manifest.json`
