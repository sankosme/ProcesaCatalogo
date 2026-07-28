# Consulta Hibrida: Catalogo + SQL

Actualizado: 2026-05-06

## Objetivo

Unificar dos vias de informacion complementarias para responder mejor sobre muebles del catalogo:

- `output/fase3/`:
  - fuente semantica derivada del catalogo procesado (Fase 1 + Fase 2 + Fase 3)
  - aporta contexto, interpretacion, componentes, limitaciones y peculiaridades
- `mcp_sqlserverPruebas -> ModulosColeccion`:
  - fuente estructurada/manual, creada a mano a partir del catalogo
  - aporta clasificacion interna, flags tecnicos, plataformas y tipologia formal

La idea no es sustituir una fuente por la otra, sino combinarlas.

## Fuentes activas

### 1) Fuente semantica local

Artefactos relevantes:

- `output/fase3/catalogo_global.json`
- `output/fase3/modulos_index.jsonl`
- `output/fase3/modulos_semanticos.jsonl`
- `output/fase3/contexto_index.jsonl`
- `output/fase3/lookup.json`

Herramientas:

- `query_fase3.py`
- `query_mueble_contexto.py`

Uso recomendado:

- preguntas de comprension:
  - que es este modulo
  - como esta construido
  - que variantes funcionales tiene
  - que limitaciones o peculiaridades lleva

### 2) Fuente SQL estructurada

Servidor MCP:

- `mcp_sqlserverPruebas`

Tabla principal:

- `ModulosColeccion`

Campos especialmente utiles:

- identificacion:
  - `Modulo`, `Serie`, `Catalogo`
- clasificacion:
  - `TipoModulo`, `TipoModulo2`, `ClaseModulo`
- estructura:
  - `Cajones`, `Cajones_Int`, `Lateral`, `Abatible`, `Elevable`, `Basculante`, `Plegable_aba`, `Plegable_Lat`
- plataformas:
  - `PA`, `PB`, `PC`, `PD`, `PE`, `PF`, `PS`, `PV`
- dimensionalidad:
  - `Alto`, `Ancho`, `Prof`
- otros:
  - `Mano`, `V22`, `CombinaCon`, `Activo`, `VIGENTE`

Uso recomendado:

- clasificacion formal de mueble
- validacion de tipologia interna
- flags tecnicos que no siempre quedan explicitos en Fase 3

### 2.1) Fuente SQL de acabados y colores

Servidor MCP:

- `mcp_sqlserverPruebas`

Tablas principales:

- `Colores`
- `GruposColores`
- `ColorCanto`

Uso recomendado:

- interpretar codigos de color/acabado (por ejemplo `448`)
- validar nombre interno, material, agrupacion y vigencia
- contrastar disponibilidad de un acabado con el contexto semantico del catalogo

Regla importante ya validada:

- campos tipo `ColXX` en `Colores` no representan espesor
- representan presencia/vigencia del acabado en una coleccion concreta
- ejemplos:
  - `Col18 = true` => el color figura en la coleccion 2018
  - `Col25 = true` => el color figura en la coleccion 2025
- por tanto, si en el futuro aparece `Col27`, debe leerse como coleccion 2027

Notas:

- no confundir `Col18`, `Col25`, etc. con tableros de 18 mm / 25 mm
- el espesor o la validez por espesor debe leerse en tablas como `GruposColores` (`Espesor`) o en reglas de producto, no en esos flags `ColXX`
- `Vigente` es el flag operativo principal del color:
  - `Vigente = false` => color descatalogado / no operativo
  - `Vigente = true` => color operativo
- `Vigencia`, por ahora, no debe usarse como criterio funcional en consultas normales
- Si ambos campos parecen contradictorios:
  - priorizar `Vigente`
  - tratar `Vigencia` como dato secundario no determinante
- `HGrupo` indica como agrupa el acabado:
  - `V` => hace grupo en vertical
  - `H` => hace grupo en horizontal
  - `N` => no hace grupo

### 2.2) Fuente SQL operativa de líneas por fecha

Servidor MCP:

- `mcp_sqlserverPruebas` (ruta operativa por defecto)

Tabla principal:

- `dbo.m_q_mete_lpedidos`

Nota de nombre:

- en consultas históricas puede citarse como `...lpedidos1`, pero la tabla activa detectada es `m_q_mete_lpedidos`

Naturaleza:

- cada fila representa una línea
- campos clave observados:
  - `id`, `año`, `ref1`, `ref2`, `linea`, `usuario`, `fecha`
- propósito operativo:
  - registrar el alta de líneas de mueble cuando entran al sistema
  - trazar quién introdujo cada línea (`usuario`)
  - trazar cuándo se introdujo cada línea (`fecha`)

Uso recomendado:

- volumen de líneas por día/semana
- distribución por día de la semana (lunes-viernes o semana completa)
- análisis operativo por calendario real

Reglas de consulta importantes:

- para análisis anual, priorizar corte por `fecha` (año calendario real)
- si se quiere coherencia con la codificación interna, combinar ambos filtros:
  - `año = YY`
  - `fecha` en rango de calendario (`YYYY-01-01` a `YYYY-12-31`)
- el campo `año` por sí solo puede incluir registros fuera del calendario estricto
- si hay diferencias de totales, revisar primero:
  - si se incluyeron sábado/domingo
  - y si el corte fue por `año`, por `fecha` o por ambos

Regla técnica para día de semana:

- usar un cálculo ISO independiente de `@@DATEFIRST` para no sesgar lunes-viernes

### 2.3) Regla funcional: serie 721 de muestras

Contexto funcional:

- la serie `721` identifica muebles de muestras
- no debe asumirse que todas las tablas reflejan `721` como serie visible del mueble

Fuentes fiables para detectar la serie de muestras:

- `etiquetas`
- `Lineas_pedido` / lineas de pedidos

Regla de interpretacion:

- cuando se necesite saber si un mueble corresponde a muestras por serie `721`, mirar la serie en `etiquetas` o en las lineas de pedidos
- en el resto de tablas donde aparezca la serie, puede figurar la serie original del mueble, no necesariamente `721`
- si hay discrepancia entre esas fuentes y otras tablas, tratar `etiquetas` / lineas de pedidos como la fuente relevante para esta regla funcional

### 2.4) Regla operativa: pieza de retranqueo (Colección 25)

Contexto funcional:

- en Colección 25 se indica: "un solo código para costados decorativos y pieza de retranqueo"
- la pieza pequeña de retranqueo ya no se maneja con etiqueta estándar de mueble propia
- en la práctica, sale asociada a la etiqueta de bulto de la línea principal

Impacto en planta:

- si no se anexa manualmente, el puesto no muestra correctamente la información de esa pieza pequeña al leer la etiqueta

Regla de proceso acordada:

- ejecutar en la BD de Benjamín la consulta:
  - `anexa_Retranqueo_Desmontados`
- objetivo:
  - insertar manualmente esas piezas de retranqueo en la tabla de desmontados
- resultado esperado:
  - cuando el operario lea la etiqueta del bulto, el programa mostrará también la información del costado pequeño de retranqueo

Puestos implicados:

- `Desmontados`:
  - puesto donde debe visualizarse la pieza pequeña de retranqueo anexada
- `Kuper`:
  - el costado principal (que va a prensa 116) sigue su flujo por este puesto

### 3) Fuente agregada de cocina

Servidor MCP:

- `mcp_sqlserver`

Tabla principal:

- `PuntosXCocina`

Naturaleza:

- 1 fila por cocina/pedido agregado
- no es detalle por línea ni por módulo
- sirve para interpretar composicion global, volumen y peso de una cocina

Fuente de referencia funcional:

- `puntosxcocina.txt` (funcion VB que genera la tabla)

Uso recomendado:

- contexto global de una cocina
- composicion de mecanismos
- mix de alturas y tipologias
- lectura de urgencias y reposiciones asumidas por empresa

## Regla de cruce

Clave principal:

- `id_modulo` (Fase 3) <-> `Modulo` (ModulosColeccion)

Notas:

- `Serie` puede ser relevante si en el futuro se necesita afinar por version/serie.
- Caso observado:
  - `Serie = SSSS` puede comportarse como valor generico/interno.

### Cruce de cocina

Clave principal:

- `año`, `ref1`, `ref2`

Uso:

- `PuntosXCocina` se cruza con cabeceras y líneas por la tripleta:
  - `año`
  - `ref1`
  - `ref2`

## Prioridad por tipo de dato

### Cuando usar Fase 3 como fuente principal

- descripcion del mueble
- componentes principales
- configuraciones y variantes
- contexto compartido
- limitaciones
- peculiaridades constructivas
- lectura explicativa “en lenguaje humano”

### Cuando usar ModulosColeccion como fuente principal

- tipologia formal interna
- flags estructurales binarios
- plataformas estructuradas
- clasificacion de modulo en la logica interna de empresa

### Cuando usar Colores / GruposColores como fuente principal

- nombre oficial de un acabado
- material y agrupacion interna del color
- vigencia del acabado
- pertenencia a colecciones (`Col18`, `Col25`, etc.)
- limites o disponibilidad por grupo/espesor cuando existan en `GruposColores`

### Cuando usar PuntosXCocina como fuente principal

- composicion global de una cocina
- cuantos muebles o lineas hay
- cuantos mecanismos especiales lleva
- volumen de puntos/euros de la cocina
- detectar cocina con reposiciones sin cargo
- analisis agregado por semana/agente/cliente/tipologia

### Cuando usar m_q_mete_lpedidos como fuente principal

- conteo real de líneas registradas por fecha
- series temporales diarias de carga operativa
- comparación de lunes-viernes frente a fines de semana
- auditoría de diferencias entre corte por `año` interno y calendario por `fecha`

### Si hay discrepancia

- no forzar reconciliacion
- indicar explicitamente:
  - que dice Fase 3
  - que dice SQL
  - y que la discrepancia queda pendiente de validacion

## Flujo recomendado de consulta

### Pregunta por un modulo concreto

1. Consultar `query_mueble_contexto.py --id-modulo <id>`
2. Leer primero la parte semantica
3. Validar tipologia/flags con `ModulosColeccion`
4. Responder indicando claramente:
   - contexto Fase 3
   - refuerzo estructural desde SQL

### Pregunta exploratoria

1. Consultar `query_fase3.py`
2. Localizar candidatos
3. Si se aterriza en uno o varios modulos concretos:
   - bajar luego a `query_mueble_contexto.py`

### Pregunta sobre una cocina/pedido completo

1. Consultar `PuntosXCocina`
2. Usar esa fila como resumen global de la cocina
3. Si hace falta detalle:
   - bajar a `Lineas_pedido` / `etiquetas`
4. Si se necesita interpretar módulos concretos:
   - enlazar luego con `ModulosColeccion` y `Fase 3`

## Herramientas actuales

### `query_fase3.py`

Consulta semantica sobre `output/fase3`.

Ejemplos:

```powershell
.\.venv\Scripts\python.exe query_fase3.py --root output/fase3 --tag escamoteable
.\.venv\Scripts\python.exe query_fase3.py --root output/fase3 --tipo bajo
.\.venv\Scripts\python.exe query_fase3.py --root output/fase3 --id-modulo 1934 --format full
```

### `query_mueble_contexto.py`

Consulta hibrida:

- Fase 3
- `ModulosColeccion`

Ejemplos:

```powershell
.\.venv\Scripts\python.exe query_mueble_contexto.py --id-modulo 1934
.\.venv\Scripts\python.exe query_mueble_contexto.py --id-modulo 1934 --format json
```

## Casos ya validados

### Modulo `2970`

- Fase 3:
  - `escamoteable`
  - `Sistema de puertas escamoteables`
- SQL:
  - `TipoModulo = ESCA`
  - `ClaseModulo = /Escamoteable`

### Modulo `1934`

- Fase 3:
  - `bajo`
  - `Módulos bajos suspendidos H36`
  - `Bajo cajonero suspendido Pr 45`
- SQL:
  - `TipoModulo = SSUSPENDID`
  - `ClaseModulo = /Living/Cajonero/Suspendido`
  - flag `Cajones = 1`

### Tabla `PuntosXCocina`

Validaciones funcionales confirmadas:

- `Valor`:
  - es el valor interno de cada punto
- `TotalPtosSCargo`:
  - son puntos sin cargo asumidos por la empresa
  - típicamente por reposiciones o cocinas urgentes derivadas de fallos de fabricación u otras causas no imputables al cliente
- urgencias:
  - `ref2 < 100`:
    - urgentes dentro del proceso semanal estándar
  - `ref2 > 1000`:
    - urgentes en un proceso separado

Conclusiones relevantes extraídas de `puntosxcocina.txt`:

- `PuntosXCocina` se construye agrupando una vista base por:
  - `año`, `ref1`, `ref2`
  - factura, fecha, tipo de cocina, tipología, cliente, agente, serie, neto, tarifa, valor punto y portes
- `NumMuebles`:
  - cuenta líneas con `modulo >= 1000` y `modulo <= 3999`
- `NumLineas`:
  - número total de líneas agregadas en la cocina
- `LineasConCargo`:
  - número de líneas con cargo
- `totalpuntos`:
  - suma de puntos con cargo
- `TotalPtosSCargo`:
  - suma de puntos sin cargo
- `Escamoteables`:
  - conteo de líneas con `TipoModulo = "ESCA"`
- `Coplanares`:
  - conteo de líneas con `TipoModulo = "COP"`
- `Persiana`:
  - conteo de líneas con `serieModulo = "325"`
- `Panelacion335`, `Panelacion363`, `Panelacion365`:
  - conteos por esas series de módulo
- `RailIluminacion`:
  - conteo de líneas con `serieModulo = "515"`
- `VitrinasMarco`:
  - conteo de líneas con `serieModulo = "A960"`
- `VitrinasNoir`:
  - conteo de líneas con `serieModulo = "A930"` o `serieModulo = "D931"`
- `Living`:
  - conteo de líneas con marca `Living = True`
- `NumCajones`, `NumHGABlancos`, `NumHGANegros`:
  - salen del despiece, contando códigos de cajón clasificados manualmente en listas
- `CambiosEnPlazo` / `CambiosFueraPlazo`:
  - salen de `View_CambiosPedidos_20semanas`
- `TotalEuros`:
  - se toma del neto de factura (`netoFactura / 100`)

Caso especial observado en la generación:

- para referencias en rango `2000..3000`:
  - `totalpuntos = 0`
  - `TotalPtosSCargo = 0`
  - y se usa `TotalEurosKit`
  - esto debe tratarse como lógica especial de kits / tratamiento económico diferenciado

### Tabla `m_q_mete_lpedidos` (año 25)

Validación operativa confirmada:

- con filtro combinado:
  - `año = 25`
  - `fecha` entre `2025-01-01` y `2025-12-31`
- total líneas del año: `605797`
- desglose:
  - lunes-viernes: `604411`
  - sábado-domingo: `1386`

Conclusión:

- para evitar desajustes de totales, documentar siempre si el corte se hizo:
  - solo por `año`
  - solo por `fecha`
  - o por ambos criterios a la vez

### Operativa retranqueo (Colección 25)

Validación funcional confirmada:

- la pieza pequeña de retranqueo no entra como etiqueta estándar de mueble independiente
- para que el puesto `Desmontados` la muestre al escanear la etiqueta del bulto principal, se debe ejecutar:
  - `anexa_Retranqueo_Desmontados` (BD de Benjamín)
- el costado principal asociado continúa su circuito por `Kuper` (prensa 116)

## Como documentar nuevos casos

Siempre que aparezca una nueva tabla, una nueva regla de cruce o una duda relevante, registrar:

1. Fuente:
   - tabla, vista, JSON o documento
2. Uso:
   - para que sirve
3. Clave de cruce:
   - con que campo enlaza al catalogo
4. Prioridad:
   - cuando manda esta fuente
5. Riesgos:
   - ambiguedades, valores no entendidos, campos codificados
6. Ejemplo validado:
   - al menos un modulo/caso real

Plantilla minima:

```md
### Nueva fuente: <nombre>
- Ubicacion:
- Aporta:
- Cruza con:
- Usar cuando:
- No usar para:
- Caso validado:
```

## Regla practica para el futuro

Si una nueva fuente mejora respuestas sobre muebles o componentes del catalogo:

- se incorpora al flujo de consulta
- se documenta en este archivo
- y, si afecta al comportamiento general del asistente, se resume tambien en `mcpContext.md`
