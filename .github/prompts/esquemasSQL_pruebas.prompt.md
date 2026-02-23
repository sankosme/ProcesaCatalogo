# Esquema SQL Producción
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


```yaml
database:
  id: mcp_sqlserverPruebas
  dialect: T-SQL
  description: "Por defecto usar siempre este servidor, todo lo relacionado con los pedidos se hace aquí."
entities:
  etiquetas:
    description: "Etiquetas de líneas de cocina (detalle de cada módulo o componente dentro de una cocina/semana/año)"
    pk: [año, ref1, ref2, linea]
    relations:
      - {type: many-to-one, with: PuntosXCocina, local_keys: [año, ref1, ref2], foreign_keys: [año, ref1, ref2]}
    columns:
      año: {type: SMALLINT, required: true, description: "Dos dígitos (YY), últimos del año calendario"}
      ref1: {type: SMALLINT, required: true, description: "Semana ISO (1–53)"}
      ref2: {type: INT, required: true, description: "Referencia única de cocina dentro de (año, semana),Cuando son mayores de 1000 son cocinas urgentes"}
      linea: {type: INT, required: true, description: "Identificador de línea o módulo dentro de la cocina"}
      cantidad: {type: INT, description: "Unidades por línea"}
      serie: {type: NVARCHAR(20), description: "Serie de producción o venta"}
      colorp: {type: INT, description: "Color principal (MS_Description: color principal)"}
      colora: {type: INT, description: "Color auxiliar (MS_Description: color auxiliar)"}
      ci: {type: INT, description: "Color interior (MS_Description: color interior)"}
      tirador: {type: INT, description: "Código de tirador o accesorio principal"}
      modulo: {type: INT, description: "Identificador de módulo de mobiliario"}
      ancho: {type: REAL, description: "Ancho del módulo en mm"}
      mano: {type: TINYINT, description: "Orientación de apertura (0=izq,1=der)"}
      variante: {type: NVARCHAR(20), description: "Variante o submodelo del módulo"}
      descripcion: {type: NVARCHAR(255), description: "Descripción general"}
      descripcionI: {type: NVARCHAR(255), description: "Descripción traducida (idioma alternativo)"}
      cargo: {type: BIT, required: true, description: "Indica si la línea tiene cargo al cliente (1=sí)"}
      obs: {type: BIT, required: true, description: "Requiere observación o validación especial"}
      anulado: {type: BIT, required: true, description: "Marca de anulación del ítem"}
      Vol: {type: REAL, description: "Volumen del módulo (m³)"}
      Valort: {type: FLOAT, description: ""}
      Valorp: {type: FLOAT, description: ""}
      fechaEmpaquetado: {type: DATETIME, description: "Fecha de empaquetado"}
      FechaCargado: {type: DATETIME, description: "Fecha de carga o envío"}
      PaletRef: {type: NVARCHAR(10), description: "Referencia de palet"}
      PaletNum: {type: INT, description: "Número de palet"}
      CarroMontaje: {type: NVARCHAR(50), description: "Carro de montaje asignado"}
      pefc: {type: NCHAR(1), description: "Certificación PEFC (Y/N)"}
      prensa: {type: INT, description: "Identifica linea de produccion a la que va dirigido el mueble"}
      orden: {type: INT, description: "orden de salida, indica el orden de fabricación que debe seguirse."}
      foto: {type: INT, required: true, description: "numero de fotos que le han sacado al mueble"}
      etiquetaImpresa: {type: BIT,description: "si la etiqueta está impresa es true"}
      m1: {type: INT, description: "alto en mm"}
      m2: {type: INT, description: "profunidad en mm"}
    business_rules:
      - "Cada registro representa una línea individual de una cocina identificada por (año, ref1, ref2, linea)."
      - "Se relaciona con PuntosXCocina mediante (año, ref1, ref2)."
      - "Excluir anulado=1 en métricas por defecto."
      - "Aplicar ref2 ≤ 1000 en entorno de producción (criterio global)."
      - "ref2 > 1000 indica cocinas clasificadas como  urgentes."
      - "Cantidad total de líneas = SUM(cantidad) por cocina."
      - "Colores principales: colorp (principal), colora (auxiliar), ci (interior)."
      
  ModulosColeccion:
    description: "Catálogo de módulos por Serie/Modulo (colección y atributos)"
    pk: [Modulo, Serie]
    columns:
      Procesar: {type: INT}
      Id: {type: INT, required: true}
      Colecion: {type: FLOAT}
      Catalogo: {type: NVARCHAR(255)}
      Modulo: {type: NUMERIC(18,0), required: true}
      Serie: {type: NVARCHAR(4), required: true}
      Cap: {type: FLOAT}
      Pag: {type: FLOAT}
      Pos: {type: FLOAT}
      Nbis: {type: FLOAT}
      NBisDoble: {type: INT}
      NEstantes: {type: FLOAT}
      NLentillas: {type: FLOAT}
      NLentillasDoble: {type: FLOAT}
      NTiradores: {type: FLOAT}
      NTiradoresD: {type: FLOAT}
      G_C_GI_CI: {type: NVARCHAR(4)}
      Lateral: {type: BIT}
      Abatible: {type: BIT}
      Rincon: {type: BIT}
      Esquina: {type: BIT}
      Cajones: {type: BIT}
      Cajones_Int: {type: BIT}
      Plegable_aba: {type: BIT}
      Plegable_Lat: {type: BIT}
      Basculante: {type: BIT}
      BORRAR: {type: BIT}
      Elevable: {type: BIT}
      FrenFijo: {type: BIT}
      CarroExtr: {type: BIT}
      Parrillas: {type: NVARCHAR(255)}
      Colgador: {type: NVARCHAR(255)}
      Vitrina: {type: INT}
      Cajones_Int_Lat: {type: BIT}
      tms: {type: BIT}
      GolaV: {type: BIT}
      PBase: {type: FLOAT}
      PisoElevado: {type: FLOAT}
      TipoModulo: {type: NVARCHAR(255)}
      MedidaPI: {type: INT}
      Revision: {type: NVARCHAR(255)}
      Nmodulos: {type: NVARCHAR(255)}
      PortaBombonas: {type: BIT}
      Portafregadero2Cajones: {type: BIT}
      ConSoporteCentral: {type: BIT}
      CampanaIntegrada: {type: BIT}
      PA: {type: BIT}
      PB: {type: BIT}
      PC: {type: BIT}
      PD: {type: BIT}
      PE: {type: BIT}
      PF: {type: BIT}
      PS: {type: BIT}
      PV: {type: BIT}
      HGENERICA: {type: NVARCHAR(255)}
      MedidaTrasera13: {type: NVARCHAR(255)}
      TipoModulo2: {type: NVARCHAR(255)}
      EsquinaConBandejas: {type: BIT}
      PCiega: {type: INT}
      Alto: {type: NVARCHAR(255)}
      Ancho: {type: NVARCHAR(255)}
      Prof: {type: NVARCHAR(255)}
      CV: {type: NVARCHAR(255)}
      DesmEstruct: {type: INT}
      Kit: {type: BIT}
      AltoEstandar: {type: INT}
      ProfEstandar: {type: INT}
      AnchoEstandar: {type: INT}
      VIGENTE: {type: TINYINT}
      NGN: {type: INT}
      NCN: {type: INT}
      NGI: {type: INT}
      NCI: {type: INT}
      AltoMax: {type: INT}
      AltoMin: {type: INT}
      ProfMax: {type: INT}
      ProfMin: {type: INT}
      AnchoMax: {type: INT}
      AnchoMin: {type: INT}
      CATprecio: {type: NVARCHAR(255)}
      CATprecio2: {type: NVARCHAR(255)}
      CATprecio3: {type: NVARCHAR(255)}
      CATprecio4: {type: NVARCHAR(255)}
      Mano: {type: NVARCHAR(255)}
      TipoPrecio: {type: NVARCHAR(255)}
      TipoMedidas: {type: NVARCHAR(255)}
      NB1B3C1C3: {type: INT}
      NTirB: {type: INT}
      NTirBDoble: {type: INT}
      NTirDE: {type: INT}
      NTirDEDoble: {type: INT}
      NTirFS: {type: INT}
      NTirFSDoble: {type: INT}
      GDisponible: {type: NVARCHAR(255)}
      NCjonesCubos: {type: INT}
      HuecoHorno: {type: INT}
      AltilloFrigos: {type: INT}
      Varios: {type: NVARCHAR(255)}
      ST: {type: TIMESTAMP, required: true}
      ProfCajones: {type: INT}
      Activo: {type: BIT}
      PAVO: {type: NVARCHAR(255)}
      PBVO: {type: NVARCHAR(255)}
      PCVO: {type: NVARCHAR(255)}
      PDVO: {type: NVARCHAR(255)}
      PEVO: {type: NVARCHAR(255)}
      PFVO: {type: NVARCHAR(255)}
      PSVO: {type: NVARCHAR(255)}
      PVVO: {type: NVARCHAR(255)}
      ModuloT: {type: NVARCHAR(20), required: true, default: "0"}
      CombinaCon: {type: INT}
      ClaseModulo: {type: NVARCHAR(100)}
    business_rules:
      - "Identificación única por (Modulo, Serie)."
      - "Usar Activo=1 y VIGENTE>0 para filtros por defecto (si aplica a tus análisis)."
      - "Cuando serie es SSSS indica que no se enlaza por serie-modulo, SSSS es comodin para cualquier serie."
      
   Cabecera_pedidos:
    description: "Cabecera de pedido (una cocina por (año, ref1, ref2)); metadatos comerciales y de planificación"
    pk: [año, ref1, ref2]
    relations:
      - {type: one-to-many, with: Lineas_pedido, local_keys: [año, ref1, ref2], foreign_keys: [año, ref1, ref2]}
      - {type: one-to-one,   with: PuntosXCocina, local_keys: [año, ref1, ref2], foreign_keys: [año, ref1, ref2]}
    columns:
      año:        {type: SMALLINT, required: true, default: 0, description: "YY"}
      ref1:       {type: SMALLINT, required: true, default: 0, description: "Semana ISO"}
      ref2:       {type: INT,      required: true, default: 0, description: "Referencia de cocina (>0 por CHECK)"}
      suref:      {type: NVARCHAR(50), description: "Referencia del cliente (descripción libre de la cocina)"}
      cliente:    {type: INT,      required: true, default: 0, description: "ID de cliente (join externo)"}
      serie:      {type: NVARCHAR(20), required: true, default: "A000"}
      colorp:     {type: SMALLINT, required: true, default: 0}
      colora:     {type: SMALLINT, required: true, default: 0}
      tirador:    {type: SMALLINT, required: true, default: 0}
      ci:         {type: SMALLINT, required: true, default: 0}
      hz:         {type: SMALLINT, required: true, default: 0}
      obs:        {type: NVARCHAR(80)}
      fp:         {type: SMALLDATETIME, required: true, description: "Fecha prevista"}
      fpre:       {type: SMALLDATETIME, description: "Fecha prevision alternativa"}
      ze:         {type: NVARCHAR(50), required: true}
      clasp:      {type: NVARCHAR(50)}
      refo:       {type: NVARCHAR(50)}
      tp:         {type: NVARCHAR(50), required: true}
      urg:        {type: BIT,      required: true, default: 0}
      cargo:      {type: BIT,      required: true, default: 0}
      tarifa:     {type: NVARCHAR(50), required: true}
      postira:    {type: NVARCHAR(50)}
      causa:      {type: NVARCHAR(50)}
      responsable:{type: NVARCHAR(50)}
      grupo:      {type: SMALLINT, required: true, default: 0}
      añoo:       {type: INT, default: 0}
      semanao:    {type: INT, default: 0}
      nro:        {type: INT, default: 0}
      envio_por:  {type: NVARCHAR(50)}
      Vendedor:   {type: NVARCHAR(50), default: "0"}
      IDIncidencia:{type: NVARCHAR(50), default: "0"}
      lote:       {type: INT, default: 0}
      Sent:       {type: INT, default: 0}
      st:         {type: TIMESTAMP}
      SPlano:     {type: BIT, default: 0}
      Confuso:    {type: BIT, default: 0}
      Coleccion:  {type: NVARCHAR(4)}
      Tipologia:  {type: NVARCHAR(50)}
      ColorC:     {type: BIT, required: true, default: 0}
      Gr_encimera:{type: FLOAT}
      V41:        {type: BIT, default: 0}
      ExpDirecta: {type: BIT, required: true, default: 0}
      V45:        {type: BIT, default: 0}
      Revision:   {type: INT, default: 0}
      V4a:        {type: BIT, default: 0}
      V4b:        {type: BIT, default: 0}
      V4c:        {type: BIT, default: 0}
      V4d:        {type: BIT, default: 0}
      IDCocina:   {type: NVARCHAR(4)}
      CausaUrg:   {type: NVARCHAR(50)}
      MailPersonaquePide: {type: NVARCHAR(60)}
      Telefono:   {type: NVARCHAR(20)}
      LE:         {type: NVARCHAR(300)}
      LE2:        {type: NVARCHAR(150)}
      LE3:        {type: NVARCHAR(150)}
      LE4:        {type: NVARCHAR(150)}
      Anotaciones:{type: NVARCHAR(100)}
    business_rules:
      - "Una fila por cocina; clave única (año, ref1, ref2)."
      - "Relacionar con líneas por (año, ref1, ref2); cliente via campo cliente."
      - "suref es referencia libre del cliente; útil para búsquedas/descripciones."
      - "Aplicar filtros globales (p. ej., ref2 ≤ 1000 en producción) si corresponden."

 
 
 Lineas_pedido:
    description: "Líneas de pedido a nivel de mueble; cada fila es un mueble de la cocina (año, ref1, ref2, linea)"
    pk: [año, ref1, ref2, linea]
    relations:
      - {type: many-to-one, with: PuntosXCocina, local_keys: [año, ref1, ref2], foreign_keys: [año, ref1, ref2]}
    columns:
      año:       {type: SMALLINT, required: true, default: 0, description: "YY"}
      ref1:      {type: SMALLINT, required: true, default: 0, description: "Semana ISO"}
      ref2:      {type: INT,      required: true, default: 0, description: "Referencia de cocina"}
      linea:     {type: INT,      required: true, default: 0, description: "Identificador de mueble dentro de la cocina"}
      cantidad:  {type: INT,      required: true, default: 0, description: "Unidades de ese mueble"}
      serie:     {type: NVARCHAR(20), required: true, default: "0"}
      colorp:    {type: INT,      required: true, default: 0}
      colora:    {type: INT,      required: true, default: 0}
      tirador:   {type: INT,      required: true, default: 0}
      modulo:    {type: INT,      required: true, default: 0}
      ancho:     {type: REAL,     required: true, default: 0}
      mano:      {type: TINYINT,  required: true, default: 0}
      cv:        {type: INT,      required: true, default: 0}
      colcv:     {type: INT,      required: true, default: 0}
      variante:  {type: NVARCHAR(20), default: " ",description:"Las variantes del mueble se dividen en grupos de dos dígitos empezando desde el  principio.Ejemplo:0362IC--> 03,62,IC"}
      ci:        {type: INT,      required: true, default: 0}
      valor:     {type: FLOAT,    required: true, default: 0, description: "Importe/valor línea"}
      postira:   {type: NVARCHAR(50)}
      patas:     {type: INT,      required: true, default: 0}
      cargo:     {type: BIT,      required: true, default: 0}
      ctrdes:    {type: INT}
      obs:       {type: BIT,      default: 0}
      grupo:     {type: INT,      required: true, default: 0}
      anulado:   {type: BIT,      required: true, default: 0, description: "1=línea anulada"}
      m1:        {type: INT}
      m2:        {type: INT}
      n_a:       {type: NVARCHAR(1)}
      lencim:    {type: INT}
      Accfr:     {type: INT,      default: 0}
      Accpl:     {type: INT,      default: 0}
      lote:      {type: INT,      default: 0}
      sent:      {type: INT,      default: 0}
      ts:        {type: TIMESTAMP}
      Vol:       {type: FLOAT,    required: true, default: 0}
      Peso:      {type: FLOAT,    default: 0}
      especial:  {type: NVARCHAR(100)}
      Incidencia:{type: BIT,      default: 0}
      Devolucion:{type: BIT,      default: 0}
      Des:       {type: NVARCHAR(100)}
      cit:       {type: INT,      required: true, default: 0}
      PreVar:    {type: NVARCHAR(255)}
      LineaP:    {type: INT}
      SubLineaP: {type: INT}
    business_rules:
      - "Cada fila representa un mueble; clave (año, ref1, ref2, linea)."
      - "Relacionar con PuntosXCocina por (año, ref1, ref2)."
      - "Excluir por defecto líneas anuladas (anulado=1) o con cantidad=0 en métricas/unidades."
      - "Cantidad efectiva = CASE WHEN anulado=1 THEN 0 ELSE cantidad END."
      - "Para conteos de muebles por cocina, usar COUNT(DISTINCT linea) con filtro efectivo."
      - "ref2 > 1000 indica cocinas clasificadas como  urgentes."
	
	
	Variantes:
    description: "Tabla maestra de variantes y sus descripciones multidioma"
    pk: [variantes]
    columns:
      variantes: {type: NVARCHAR(255), required: true, description: "Código único de variante"}
      des:       {type: NVARCHAR(255), description: "Descripción en español"}
      FRANCES:   {type: NVARCHAR(255), description: "Descripción en francés"}
      PORTUGUES: {type: NVARCHAR(255), description: "Descripción en portugués"}
      HOLANDES:  {type: NVARCHAR(255), description: "Descripción en holandés"}
      INGLES:    {type: NVARCHAR(255), description: "Descripción en inglés"}
      Vigente:   {type: INT, description: "Indicador de vigencia (1=activa, 0=inactiva)"}
    business_rules:
      - "Cada registro representa una variante única identificada por el campo variantes."
      - "Vigente=1 indica variante activa; si es null o 0 se considera no vigente."
      - "Las columnas de idioma permiten internacionalización sin duplicar código de variante."



Define the prompt content here. You can include instructions, examples, and any other relevant information to guide the AI's responses.