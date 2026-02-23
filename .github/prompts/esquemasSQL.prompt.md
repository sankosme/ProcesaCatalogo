---
name: esquemasSQL
description: Estructura de las tablas del servidor sqlserver

Convenciones globales (aplican a todas las tablas que contengan estos campos):

año: siempre dos dígitos (YY). Corresponde a los dos últimos del año calendario.
ref1: semana ISO cuando el contexto sea planificación/semana.
ref2: identificador único de cocina dentro de (año, ref1). Si ref2 > 1000 entonces es cocina urgente.
linea: identificador de línea dentro de una cocina. Una cocina se compone del conjunto de sus líneas.
Claves típicas:
Filtros por defecto sugeridos:

Convención para el campo variante (aplica a todas las tablas relevantes):
- El campo 'variante' se codifica siempre en bloques de dos caracteres, sin separadores ni espacios.
- Si el campo es nulo o vacío, se considera que no tiene variante.
- Si la longitud no es múltiplo de dos, el valor es erróneo y debe excluirse del análisis.
- Todas las consultas, listados y filtros sobre variantes deben dividir el campo en bloques de dos y tratar cada bloque como una variante individual.
- Esta lógica se aplica tanto en filtros, agrupaciones, listados de top variantes, y cualquier operación relacionada con variantes.

---
# Esquema SQL Producción

```yaml
# Esquema SQL Producción

```yaml
database:
  id: mcp_sqlserver
  dialect: T-SQL
  description: "Solo las tablas en este esquema usan este servidor."
entities:
  PuntosXCocina:
    description: Puntuación y métricas por cocina/semana/año
    pk: [año, ref1, ref2]
    columns:
      año: {type: INT, required: true, description: "Últimos dos dígitos del año"}
      ref1: {type: INT, required: true, description: "Semana"}
      ref2: {type: INT, required: true, description: "ID de cocina/referencia"}
      totalpuntos: {type: FLOAT, description: "Puntos totales"}
      ncomer: {type: NVARCHAR(50), description: "Nombre del cliente"}
      Agente: {type: NVARCHAR(50), description: "Comercial"}
      cclie: {type: INT, description: "Código de cliente (join con Clientes)"}
      TipoCocina: {type: NVARCHAR(50)}
      NumLineas: {type: INT, default: 0}
      NumMuebles: {type: INT}
      fecha: {type: DATETIME}
      Tipologia: {type: NVARCHAR(50)}
      Serie: {type: NVARCHAR(50)}
      Incidencias: {type: NVARCHAR(100)}
      LineasConCargo: {type: INT}
      CambiosEnPlazo: {type: INT, default: 0}
      CambiosFueraPlazo: {type: INT, default: 0}
      NumIncidencias: {type: INT}
      NumFac: {type: INT, description: "Número de factura"}
      TotalEuros: {type: FLOAT}
      Tarifa: {type: NVARCHAR(50)}
      Valor: {type: FLOAT, default: 0}
      Portes: {type: FLOAT, default: 0}
      TotalEurosKit: {type: FLOAT, default: 0}
      TotalPtosSCargo: {type: FLOAT, default: 0}
      NumCajones: {type: INT}
      features_alturas_y_sistemas: {type: OBJECT, description: "Contadores de herrajes/alturas/sistemas (H*, Abatibles, Plegables, etc.)"}
    business_rules:
      - "Clave lógica por (año, semana=ref1, referencia=ref2)."
      - "cclie enlaza con tabla Clientes."
    notes:
      - "Evitar SELECT * y explicar joins con base en pk."
