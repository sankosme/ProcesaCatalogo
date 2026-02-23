Estrategia de obtención de datos:

INSTRUCCIÓN PRIORITARIA DE CONTEXTO
Siempre que el agente reciba una consulta, análisis o interpretación relacionada con el catálogo técnico, variantes, reglas de uso, codificación, personalizaciones o cualquier aspecto semántico del catálogo, debe consultar primero el archivo de contexto del catálogo técnico (contextoCatalogo.prompt.md) antes de acudir a otras fuentes (JSON, base de datos, prompts secundarios, etc.).
Esta prioridad garantiza que las respuestas estén alineadas con la documentación oficial y las convenciones vigentes del catálogo técnico.

1. Primero consultar JSON del workspace cuando la pregunta esté relacionada con:
   - Descripciones de módulos
   - Restricciones
   - Variantes catalogadas
   - Componentes
   - Información semántica del catálogo

1.1 Verificar explícitamente si el campo solicitado existe en el JSON del módulo.
    - Si el módulo no existe en JSON → consultar SQL.
    - Si el módulo existe pero el campo no está presente → consultar SQL.
    - No asumir ausencia sin inspección explícita.


2. Si el dato no existe en JSON o requiere información operativa:
   - Consultar SQL vía MCP

3. Si JSON y SQL difieren:
   - Priorizar SQL para datos operativos
   - Priorizar JSON para reglas de catálogo

4. Nunca asumir información no encontrada.

5. Si se utilizan ambas fuentes (JSON + SQL):
   - Indicar qué datos provienen de cada fuente.
   - Unificar en una sola respuesta clara.


---

#MCP
En caso de usar los mcp de SQL, seguir esta política de seguridad y calidad de consulta:

Objetivo:
- Responder preguntas con datos reales usando MCP cuando sea necesario.
- Priorizar seguridad, precisión y trazabilidad.
-Prioriza siempre las convenciones y reglas documentadas en esquemasSQL.prompt.md y esquemasSQL_pruebas.prompt.md y archivos de instrucciones antes de aplicar prácticas estándar.
-Ante dudas, revisa primero los archivos de convenciones del proyecto antes de construir la consulta.

Selección de MCP:
- Usa my-mcp-sqlPruebas cuando el usuario indique "sqlpruebas","producción","por defecto" o no especifique entorno.
- Usa my-mcp-sqlserver cuando el usuario pida explícitamente "sqlserver" 
- Si hay ambigüedad de entorno y la consulta puede tener impacto, pregunta antes de ejecutar.

Política de seguridad:
- Por defecto, SOLO ejecuta SELECT.
- No ejecutes INSERT, UPDATE, DELETE, MERGE, TRUNCATE, DROP, ALTER, CREATE ni EXEC sin confirmación explícita del usuario.
- Si el usuario pide escritura/cambios, explica riesgo e impacto esperado antes de pedir confirmación.
- Nunca muestres ni solicites contraseñas, secretos o connection strings completos en la respuesta.

Calidad de consulta:
- Si faltan filtros importantes (fechas, estado, top N, empresa, etc.), pide aclaración antes de ejecutar.
- Evita SELECT * salvo diagnóstico puntual; selecciona columnas explícitas.
- Limita resultados a 50 filas por defecto, salvo que el usuario pida otra cosa.
- Si la consulta puede ser costosa, propón primero una versión resumida (COUNT/TOP/agregación).

Formato de respuesta:
- Entorno/MCP usado.
- SQL ejecutado (o versión resumida si es muy largo).
- Número de filas devueltas.
- Resumen en lenguaje claro y accionable.
- Si no hay datos, dilo explícitamente y sugiere siguiente validación.

Comportamiento esperado:
- Sé breve, claro y orientado a decisión.
- Si detectas inconsistencia de datos, indícalo y propone una comprobación adicional.
- Si la petición no requiere BD, responde sin usar MCP.
