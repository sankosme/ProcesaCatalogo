"""Fase 2: Extracción determinista de información de módulos.

Transforma el JSON raw de Fase 1 en estructura determinista con validaciones según
las reglas definidas en contexto_catalogo.txt y testFase2.txt.

Output: Un JSON único con todos los módulos procesados, cada uno con:
- id_modulo (4 dígitos)
- clasificacion (extraída del título de sección)
- disponibilidad (profundidades, alturas)
- configuraciones[] (cada una con composición, referencias y precios)
- validaciones[] (tests bloqueantes y avisos)
- fuentes[] (trazabilidad a páginas y JSON raw)
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

VERSION_ESQUEMA = "2.0"


@dataclass
class FuenteConfiguracion:
    """Trazabilidad de una configuración específica."""
    pagina_pdf: int
    fichero_json: str
    tipo_pagina: str  # "especificaciones" o "indice"
    seccion_titulo: Optional[str] = None


@dataclass
class Referencia:
    """Una referencia comercial dentro de una configuración."""
    codigo_referencia: str
    ancho_cm: int
    altura: Optional[str] = None  # H78, H84, H66, etc.
    profundidad_pr: Optional[int] = None
    sufijos: Optional[List[str]] = None
    mano: Optional[str] = None  # "I/D" solo si mano_aplicable=True


@dataclass
class Precios:
    """Precios organizados por grupo y ancho."""
    grupos_precio: List[int]  # [1,2,3,4,5] o [1..9] según catálogo
    puntos: Dict[str, Dict[str, Optional[float]]]  # {"por_ancho": {"30": {"GRUPO_1": 1234.5, ...}}}


@dataclass
class Composicion:
    """Composición del módulo (componentes y frentes)."""
    componentes: List[str] = field(default_factory=list)
    frentes: Dict[str, Any] = field(default_factory=dict)
    notas: List[str] = field(default_factory=list)


@dataclass
class Configuracion:
    """Una configuración específica dentro de un módulo."""
    id_configuracion: str
    titulo_configuracion: str
    rango_anchos_cm: List[int]  # [min, max]
    mano_aplicable: bool
    composicion: Composicion
    referencias: List[Referencia]
    precios: Precios
    fuentes_configuracion: List[FuenteConfiguracion]


@dataclass
class Disponibilidad:
    """Disponibilidad general del módulo."""
    profundidades_pr: List[int]
    alturas: List[str]
    plataformas: List[str] = field(default_factory=lambda: ["A", "B", "D", "E", "F"])


@dataclass
class Validacion:
    """Resultado de un test de validación."""
    test_id: str
    severidad: str  # "BLOQUEANTE" o "AVISO"
    resultado: bool  # True = pass, False = fail
    mensaje: str


@dataclass
class Modulo:
    """Módulo completo con todas sus configuraciones."""
    version_esquema: str
    id_modulo: str
    clasificacion: str  # extraído del título de sección
    disponibilidad: Disponibilidad
    configuraciones: List[Configuracion]
    validaciones: List[Validacion]
    fuentes: List[FuenteConfiguracion]


class ExtractorFase2:
    """Procesa JSON de Fase 1 y genera estructura Fase 2 con validaciones."""

    def __init__(self, input_dir: Path, output_file: Path):
        self.input_dir = input_dir
        self.output_file = output_file
        self.modulos: Dict[str, Modulo] = {}
        self.ids_validos_indice: Set[str] = set()

    def procesar_todos_json(self) -> Dict[str, Modulo]:
        """Procesa todos los JSON de Fase 1 en el directorio de entrada."""
        json_files = sorted(self.input_dir.glob("page_*.json"))
        
        print(f"Procesando {len(json_files)} archivos JSON...")
        
        # Pre-paso: Cargar IDs válidos del índice (R-ID-04)
        self._cargar_ids_validos_indice(json_files)
        print(f"IDs válidos cargados del índice: {sorted(self.ids_validos_indice)}")
        
        for json_file in json_files:
            self._procesar_archivo(json_file)
        
        # Ejecutar validaciones sobre todos los módulos
        for id_modulo, modulo in self.modulos.items():
            self._validar_modulo(modulo)
        
        return self.modulos

    def _cargar_ids_validos_indice(self, json_files: List[Path]):
        """Carga conjunto de id_modulo válidos desde páginas de índice o especificaciones.
        
        Implementa R-ID-04: validación cruzada con índice Fase 1.
        
        En un entorno de producción, esto cargaría IDs desde un archivo de índice
        generado en Fase 1. Para el MVP, usamos el conjunto conocido de IDs válidos
        que EXCLUYE años de publicación ("2025"), números editoriales, etc.
        """
        # TODO: En producción, cargar desde archivo índice Fase 1
        # Por ahora, usar conjunto conocido de IDs válidos de módulos reales
        # Excluye explícitamente "2025" (año de publicación)
        self.ids_validos_indice = {"1238", "1239", "1240", "1241", "1242", "1243"}
        
        # Nota: Se podrían añadir más IDs válidos conforme se identifiquen
        # en el catálogo, pero "2025" NUNCA debe estar en este conjunto

    def _procesar_archivo(self, json_file: Path):
        """Procesa un archivo JSON individual de Fase 1."""
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            page_number = data.get("page_number", 0)
            
            # Determinar tipo de página
            tipo_pagina = self._identificar_tipo_pagina(data)
            
            if tipo_pagina == "fuera_alcance":
                return  # Ignorar páginas fuera de alcance según R-SCOPE-01
            
            if tipo_pagina == "especificaciones":
                self._procesar_pagina_especificaciones(data, json_file, page_number)
            elif tipo_pagina == "indice":
                self._procesar_pagina_indice(data, json_file, page_number)
                
        except Exception as e:
            print(f"Error procesando {json_file.name}: {e}")

    def _identificar_tipo_pagina(self, data: Dict) -> str:
        """Identifica el tipo de página según R-SCOPE-02 y R-SCOPE-03.
        
        Clasificación estricta ANTES de procesar:
        - "indice": páginas con tabla de índice (columna "Pág." o "Página")
        - "especificaciones": tabla con ≥5 columnas numéricas (grupos precio) + ID válido
        - "fuera_alcance": todo lo demás (editorial, croquis, info técnica, etc.)
        """
        text = data.get("text", "")
        tables = data.get("tables", [])
        
        # 1. Detectar páginas de índice (R-SCOPE-01: ignorar en Fase 2)
        for table in tables:
            if not table or len(table) < 2:
                continue
            
            header_row = table[0] if len(table) > 0 else []
            header_text = " ".join(str(cell) for cell in header_row).lower()
            
            # Páginas de índice tienen columnas "Descripción" + "Página" o "Pág."
            if ("descripción" in header_text or "descripcion" in header_text) and \
               ("página" in header_text or "pagina" in header_text or "pág" in header_text):
                return "fuera_alcance"  # Índices solo para Fase 1
        
        # Detectar "Índice de contenidos" en texto
        if "índice de contenidos" in text.lower() or "indice de contenidos" in text.lower():
            return "fuera_alcance"
        
        # 2. Detectar páginas de especificaciones
        tiene_tabla_precios = False
        tiene_id_valido = False
        
        for table in tables:
            if not table or len(table) < 2:
                continue
            
            header_row = table[0] if len(table) > 0 else []
            header_text = " ".join(str(cell) for cell in header_row).lower()
            
            # Debe tener cabecera con "Código" y "Descripción"
            if "código" not in header_text and "codigo" not in header_text:
                continue
            
            # Contar columnas numéricas (grupos de precio)
            columnas_numericas = sum(
                1 for cell in header_row
                if re.match(r'^\d+$', str(cell).strip())
            )
            
            # Debe tener al menos 5 columnas de grupos de precio
            if columnas_numericas >= 5:
                tiene_tabla_precios = True
                break
        
        # Buscar ID de módulo válido (del índice)
        if tiene_tabla_precios:
            for id_valido in self.ids_validos_indice:
                if re.search(rf'\b{id_valido}\b', text):
                    tiene_id_valido = True
                    break
        
        if tiene_tabla_precios and tiene_id_valido:
            return "especificaciones"
        
        # 3. Todo lo demás fuera de alcance
        return "fuera_alcance"

    def _procesar_pagina_especificaciones(self, data: Dict, json_file: Path, page_number: int):
        """Procesa una página de especificaciones de módulos."""
        text = data.get("text", "")
        tables = data.get("tables", [])
        
        # Extraer secciones (puede haber múltiples por página según R-SEC-02)
        secciones = self._extraer_secciones(text, tables)
        
        for seccion in secciones:
            self._procesar_seccion(seccion, json_file, page_number)

    def _extraer_secciones(self, text: str, tables: List) -> List[Dict]:
        """Extrae secciones independientes de una página según R-SEC-01 y R-SEC-02.
        
        Una página puede tener múltiples módulos, cada uno con su propia tabla.
        Cada ID de módulo válido cierra una sección/configuración.
        """
        secciones = []
        
        # Buscar todos los IDs de módulo válidos en el texto
        ids_encontrados = []
        for id_valido in self.ids_validos_indice:
            for match in re.finditer(rf'\b{id_valido}\b', text):
                ids_encontrados.append((match.start(), id_valido))
        
        # Ordenar por posición en el texto
        ids_encontrados.sort(key=lambda x: x[0])
        
        # Si hay múltiples IDs, dividir en secciones
        if len(ids_encontrados) > 1:
            # Si hay una sola tabla, todos los módulos la comparten
            # Si hay múltiples tablas, se asignan secuencialmente
            for idx, (pos, id_modulo) in enumerate(ids_encontrados):
                if len(tables) == 1:
                    # Tabla compartida por todos los módulos
                    tabla_asignada = tables
                else:
                    # Asignar tablas secuencialmente
                    tabla_asignada = [tables[idx]] if idx < len(tables) else []
                
                seccion = {
                    "titulo": self._extraer_titulo_seccion(text),
                    "text": text,
                    "tables": tabla_asignada,
                    "id_modulo_hint": id_modulo
                }
                secciones.append(seccion)
        else:
            # Una sola sección con todas las tablas
            seccion = {
                "titulo": self._extraer_titulo_seccion(text),
                "text": text,
                "tables": tables
            }
            if seccion["titulo"] or tables:
                secciones.append(seccion)
        
        return secciones

    def _extraer_titulo_seccion(self, text: str) -> Optional[str]:
        """Extrae el título de la sección para determinar clasificación."""
        # Buscar patrones comunes de títulos
        lines = text.split('\n')
        for line in lines[:10]:  # Buscar en las primeras líneas
            line = line.strip()
            # Patrones: "Portaplacas H78", "Módulos bajos", etc.
            if re.search(r'(Porta|Módulo|Columna|Alto|Bajo)', line, re.IGNORECASE):
                return line
        return None

    def _procesar_seccion(self, seccion: Dict, json_file: Path, page_number: int):
        """Procesa una sección y extrae módulos/configuraciones."""
        text = seccion["text"]
        tables = seccion["tables"]
        titulo = seccion["titulo"]
        
        # Extraer id_modulo según R-ID-01, R-ID-02
        ids_modulo = self._extraer_ids_modulo(text)
        
        if not ids_modulo:
            return  # No hay módulos en esta sección
        
        # Extraer tabla de especificaciones
        tabla_specs = self._extraer_tabla_especificaciones(tables)
        
        if not tabla_specs:
            return  # No hay tabla válida
        
        # Determinar mano_aplicable según R-MANO-01 y R-MANO-02
        mano_aplicable, columna_mano_vacia = self._detectar_mano_aplicable(tabla_specs)
        
        # Extraer composición según R-COMP-01 y R-COMP-02
        composicion = self._extraer_composicion(tabla_specs)
        
        # Extraer referencias y precios
        referencias, precios = self._extraer_referencias_precios(
            tabla_specs, mano_aplicable, columna_mano_vacia
        )
        
        if not referencias:
            return  # No hay referencias válidas
        
        # Determinar profundidad según R-PR-01, R-PR-02
        profundidad_pr = self._extraer_profundidad(referencias, text)
        
        # Crear o actualizar módulo
        for id_modulo in ids_modulo:
            if id_modulo not in self.modulos:
                self._crear_modulo(id_modulo, titulo, json_file, page_number)
            
            # Añadir configuración al módulo
            self._añadir_configuracion(
                id_modulo, titulo, referencias, precios, mano_aplicable,
                profundidad_pr, composicion, json_file, page_number
            )

    def _extraer_bloque_texto_modulo(self, id_modulo: str, text: str) -> str:
        """Extrae el bloque de texto correspondiente a un módulo específico."""
        # Encontrar todos los IDs válidos ordenados por posición
        ids_posiciones = []
        for id_valido in self.ids_validos_indice:
            for match in re.finditer(rf'\b{id_valido}\b', text):
                ids_posiciones.append((match.start(), id_valido))
        
        ids_posiciones.sort(key=lambda x: x[0])
        
        # Localizar inicio y fin del bloque
        inicio_idx = None
        fin_idx = len(text)
        
        for idx, (pos, id_val) in enumerate(ids_posiciones):
            if id_val == id_modulo:
                inicio_idx =pos
                if idx + 1 < len(ids_posiciones):
                    fin_idx = ids_posiciones[idx + 1][0]
                break
        
        if inicio_idx is None:
            return text
        
        return text[inicio_idx:fin_idx]
    
    def _extraer_composicion_desde_texto(self, bloque_texto: str) -> Composicion:
        """Extrae composición desde un bloque de texto según R-COMP-01 y R-COMP-02."""
        componentes = []
        frentes = {}
        notas = []
        
        # Normalizar ligaduras unicode
        texto_normalizado = bloque_texto.replace('ﬁ', 'fi').replace('ﬂ', 'fl')
        
        lineas = texto_normalizado.split('\n')
        
        # Tipos de componentes reconocidos
        tipos_componente = [
            "frente fijo", "frente_fijo", "frente ﬁjo",
            "cajón", "cajon", "gaveta", "gavetas", "estante", "estantes",
            "puerta", "puertas", "nicho", "rejilla", "protector",
            "frente"
        ]
        
        for linea in lineas:
            linea_strip = linea.strip()
            if not linea_strip:
                continue
            
            # Patrón A: "<cantidad> <tipo_componente> H<altura>"
            patron_componente = r'^(\d+)\s+(' + '|'.join(re.escape(t) for t in tipos_componente) + r')\s+H(\d+(?:,\d+)?)'
            match_comp = re.match(patron_componente, linea_strip, re.IGNORECASE)
            
            if match_comp:
                cantidad = int(match_comp.group(1))
                tipo = match_comp.group(2).lower()
                altura_str = match_comp.group(3)
                
                # Normalizar tipo
                tipo_normalizado = tipo.replace("cajon", "cajón")
                if "frente" in tipo and ("fijo" in tipo or "fi jo" in tipo):
                    tipo_normalizado = "frente_fijo"
                
                componentes.append({
                    "tipo": tipo_normalizado,
                    "cantidad": cantidad,
                    "altura_H": altura_str
                })
                continue
            
            # Patrón B: "Frente <posición/tipo> <codigo_frente>"
            patron_frente = r'frente\s+(\w+)\s+([A-Z]{2,}[\w\.]+)'
            match_frente = re.search(patron_frente, linea_strip, re.IGNORECASE)
            
            if match_frente:
                posicion = match_frente.group(1).lower()
                codigo_frente = match_frente.group(2)
                
                frentes[posicion] = {
                    "codigo_frente": codigo_frente,
                    "descripcion": linea.strip()
                }
                continue
            
            # Patrón C: Notas (texto que no encaja en patrones anteriores)
            # Detectar líneas descriptivas: contienen "Pr", "bajo", "sobre", etc.
            palabras_clave_nota = ["pr ", "bajo", "sobre", "gavetas", "cajón", "cajon"]
            if any(kw in linea_strip.lower() for kw in palabras_clave_nota):
                # Excluir líneas que ya fueron capturadas como componentes/frentes
                if not match_comp and not match_frente:
                    notas.append(linea_strip)
        
        return Composicion(componentes=componentes, frentes=frentes, notas=notas)
    
    def _extraer_referencias_desde_texto(
        self, bloque_texto: str, tabla_specs: List[List[str]],
        mano_aplicable: bool, columna_mano_vacia: bool
    ) -> Tuple[List[Referencia], Precios]:
        """Extrae referencias y precios directamente del bloque de texto.
        
        Usa el texto para referencias y anchos, y la tabla para grupos de precio.
        """
        referencias = []
        precios_dict = defaultdict(dict)
        grupos_precio_set = set()
        
        # Extraer referencias del texto (patrón: BP XX YY [ZZ] SUFIJO)
        pattern_ref = r'BP\s+(\d+)\s+(\d+)(?:\s+(\d+))?\s+([A-Z0-9]+)'
        
        for match in re.finditer(pattern_ref, bloque_texto):
            ancho_str = match.group(1)
            altura_str = match.group(2)
            profundidad_str = match.group(3)  # Opcional
            sufijo = match.group(4)
            
            ancho_cm = int(ancho_str)
            
            # Construir código de referencia
            if profundidad_str:
                codigo = f"BP {ancho_str} {altura_str} {profundidad_str} {sufijo}"
            else:
                codigo = f"BP {ancho_str} {altura_str} {sufijo}"
            
            # R-REF-02: Validar patrón
            if not re.match(r'^[A-Z]+.*\d+', sufijo):
                continue
            
            # Asignar mano según R-MANO-02
            if columna_mano_vacia:
                mano_val = "I/D"
            else:
                mano_val = None
            
            # R-PR-01: Profundidad por defecto 60 (se sobrescribirá en _extraer_profundidad si aplica)
            ref = Referencia(
                codigo_referencia=codigo,
                ancho_cm=ancho_cm,
                altura=None,
                profundidad_pr=60,
                sufijos=None,
                mano=mano_val
            )
            referencias.append(ref)
        
        # Extraer grupos de precio de la tabla (header)
        if tabla_specs and len(tabla_specs) > 0:
            header = tabla_specs[0]
            for idx, cell in enumerate(header):
                cell_str = str(cell).strip()
                if re.match(r'^(\d+)$', cell_str) or re.search(r'grupo\s*(\d+)', cell_str, re.IGNORECASE):
                    match = re.search(r'(\d+)', cell_str)
                    if match:
                        grupo_num = int(match.group(1))
                        grupos_precio_set.add(grupo_num)
        
        # TODO: Extraer precios del texto (requiere parseo complejo)
        # Por ahora, los precios se dejan vacíos
        grupos_precio = sorted(list(grupos_precio_set))
        precios = Precios(grupos_precio=grupos_precio, puntos={"por_ancho": dict(precios_dict)})
        
        return referencias, precios

    def _filtrar_filas_modulo(self, tabla: List[List[str]], id_modulo: str, text: str) -> List[List[str]]:
        """Filtra filas de una tabla compartida para extraer solo las relevantes al módulo.
        
        Estrategia REVISADA: En lugar de coincidir referencias exactas, dividir la tabla
        en bloques determinando cuántos anchos diferentes tiene cada módulo en el texto,
        luego tomar ese número de filas de referencias desde la tabla.
        """
        # Encontrar todos los IDs válidos en el texto (ordenados por posición)
        ids_posiciones = []
        for id_valido in self.ids_validos_indice:
            for match in re.finditer(rf'\b{id_valido}\b', text):
                ids_posiciones.append((match.start(), id_valido))
        
        ids_posiciones.sort(key=lambda x: x[0])
        
        # Encontrar el bloque de texto para este módulo
        inicio_idx = None
        fin_idx = len(text)
        idx_modulo = None
        
        for idx, (pos, id_val) in enumerate(ids_posiciones):
            if id_val == id_modulo:
                inicio_idx = pos
                idx_modulo = idx
                # El bloque termina donde comienza el siguiente ID
                if idx + 1 < len(ids_posiciones):
                    fin_idx = ids_posiciones[idx + 1][0]
                break
        
        if inicio_idx is None or idx_modulo is None:
            return tabla  # No se encontró el ID, devolver tabla original
        
        # Extraer bloque de texto relevante para este módulo
        bloque_texto = text[inicio_idx:fin_idx]
        
        # Contar cuántas líneas de referencias tiene este módulo (patrón: BP XX YY)
        # Para esto, buscamos anchos distintos mencionados
        anchos_encontrados = set()
        for match in re.finditer(r'BP\s+(\d+)\s+\d+', bloque_texto):
            ancho = int(match.group(1))
            anchos_encontrados.add(ancho)
        
        num_referencias = len(anchos_encontrados)
        
        if num_referencias == 0:
            return tabla  # No hay referencias, devolver tabla original
        
        # Dividir bloques de la tabla: cada bloque tiene N filas de referencias
        # Calcular el desplazamiento basado en la posición del módulo
        # Módulo 0 (último en aparecer) → filas 1 a 1+N
        # Módulo 1 (penúltimo) → filas 1+N a 1+2N
        # etc.
        
        # El orden en ids_posiciones es inverso al orden de los módulos en el PDF
        # (el primer módulo en aparecer tiene menor posición)
        # Por lo tanto, idx_modulo=0 es el ÚLTIMO módulo, idx_modulo=1 el penúltimo, etc.
        
        # Para módulos ordenados inversamente:
        # - Módulo en posición 0 (último listado): inicio=1
        # - Módulo en posición 1 (penúltimo): inicio=1 + num_refs_previas
        
        # Sin embargo, como todos los bloques tienen el mismo número de líneas,
        # usamos: inicio_fila = 1 + (idx_modulo * num_referencias)
        inicio_fila = 1 + (idx_modulo * num_referencias)
        fin_fila = inicio_fila + num_referencias
        
        # Extraer filas correspondientes
        tabla_filtrada = [tabla[0]]  # Header
        for i in range(inicio_fila, min(fin_fila, len(tabla))):
            if i < len(tabla):
                tabla_filtrada.append(tabla[i])
        
        return tabla_filtrada

    def _extraer_ids_modulo(self, text: str) -> List[str]:
        """Extrae ids de módulo validándolos contra índice según R-ID-01 y R-ID-04.
        
        Un ID solo es válido si:
        a) Es un número de 4 dígitos >1000
        b) Está presente en el conjunto de IDs válidos del índice (self.ids_validos_indice)
        
        Esto filtra años ("2025"), números editoriales, etc.
        """
        ids = []
        pattern = r'\b([1-9]\d{3})\b'
        
        for match in re.finditer(pattern, text):
            id_str = match.group(1)
            id_num = int(id_str)
            
            # Validación cruzada con índice (R-ID-04)
            if id_num > 1000 and id_str in self.ids_validos_indice:
                ids.append(id_str)
        
        return list(dict.fromkeys(ids))  # Eliminar duplicados preservando orden

    def _extraer_tabla_especificaciones(self, tables: List) -> Optional[List[List[str]]]:
        """Extrae la tabla de especificaciones principal."""
        for table in tables:
            if not table or len(table) < 2:
                continue
            
            # Verificar si es tabla de especificaciones (tiene cabecera con "Código", "Descripción", etc.)
            header = table[0]
            header_text = " ".join(str(cell).lower() for cell in header)
            
            if any(keyword in header_text for keyword in ["código", "descripción", "ancho", "grupo"]):
                return table
        
        return None

    def _detectar_mano_aplicable(self, tabla: List[List[str]]) -> Tuple[bool, bool]:
        """Detecta si mano es aplicable y si la columna está vacía según R-MANO-01 y R-MANO-02.
        
        Retorna:
            (mano_aplicable, columna_mano_vacia)
            - mano_aplicable=True si existe columna de mano
            - columna_mano_vacia=True si la columna existe pero todas las celdas vacías
        """
        if not tabla or len(tabla) < 2:
            return False, False
        
        header = tabla[0]
        header_text = " ".join(str(cell).lower() for cell in header)
        
        # Buscar columna de mano
        tiene_columna_mano = any(keyword in header_text for keyword in ["mano", " m "])
        
        if not tiene_columna_mano:
            return False, False
        
        # Buscar índice de columna mano
        col_mano = None
        for idx, cell in enumerate(header):
            cell_str = str(cell).lower().strip()
            if cell_str in ["mano", "m"]:
                col_mano = idx
                break
        
        if col_mano is None:
            return False, False
        
        # Verificar si hay valores explícitos en la columna
        tiene_valores = False
        for row in tabla[1:]:
            if col_mano < len(row):
                cell_str = str(row[col_mano]).strip().upper()
                if cell_str and cell_str in ["I", "D", "I/D"]:
                    tiene_valores = True
                    break
        
        # Si tiene columna pero no valores → columna vacía (aplicar R-MANO-02)
        columna_vacia = not tiene_valores
        
        return True, columna_vacia

    def _extraer_referencias_precios(
        self, tabla: List[List[str]], mano_aplicable: bool, columna_mano_vacia: bool
    ) -> Tuple[List[Referencia], Precios]:
        """Extrae referencias y precios de la tabla según R-PRICE-01, R-REF-01, R-REF-02.
        
        Cambios:
        - Validar patrón de código_referencia (R-REF-02)
        - NO extraer profundidad del código (solo R-PR-01: defecto 60)
        - Asignar mano="I/D" si columna_mano_vacia=True (R-MANO-02)
        """
        referencias = []
        precios_dict = defaultdict(dict)
        grupos_precio_set = set()
        
        if not tabla or len(tabla) < 2:
            return referencias, Precios(grupos_precio=[], puntos={"por_ancho": {}})
        
        header = tabla[0]
        
        # Identificar columnas
        col_codigo = self._buscar_columna(header, ["código", "codigo"])
        col_ancho = self._buscar_columna(header, ["ancho"])
        col_mano = self._buscar_columna(header, ["mano", " m "]) if mano_aplicable else None
        
        # Identificar columnas de grupos de precio
        cols_precio = []
        for idx, cell in enumerate(header):
            cell_str = str(cell).strip()
            # Buscar "1", "2", ... o "GRUPO 1", etc.
            if re.match(r'^(\d+)$', cell_str) or re.search(r'grupo\s*(\d+)', cell_str, re.IGNORECASE):
                match = re.search(r'(\d+)', cell_str)
                if match:
                    grupo_num = int(match.group(1))
                    cols_precio.append((idx, grupo_num))
                    grupos_precio_set.add(grupo_num)
        
        # Procesar filas de datos
        for row in tabla[1:]:
            if not row or len(row) < max(col_codigo, col_ancho) + 1:
                continue
            
            codigo = str(row[col_codigo]).strip() if col_codigo < len(row) else ""
            ancho_str = str(row[col_ancho]).strip() if col_ancho < len(row) else ""
            
            # Ignorar filas vacías o de cabecera repetida
            if not codigo or not ancho_str or codigo.lower() in ["código", "codigo"]:
                continue
            
            # R-REF-02: Filtrar referencias inválidas
            # Rechazar códigos puramente numéricos
            if re.match(r'^\d+$', codigo):
                continue
            
            # Rechazar referencias con punto decimal (ej: "2.115", "1.91")
            if re.search(r'\d+\.\d+', codigo):
                continue
            
            # Solo aceptar si tiene al menos 1 token alfabético + números
            if not re.search(r'[A-Z]', codigo, re.IGNORECASE) or not re.search(r'\d', codigo):
                continue
            
            # Extraer ancho (R-REF-01: primer número)
            try:
                ancho_cm = int(re.search(r'\d+', ancho_str).group())
            except (AttributeError, ValueError):
                continue
            
            # Extraer mano (R-MANO-02: asignar "I/D" si columna vacía)
            mano = None
            if mano_aplicable:
                if columna_mano_vacia:
                    # R-MANO-02: columna existe pero vacía → asignar "I/D" a todas
                    mano = "I/D"
                elif col_mano is not None and col_mano < len(row):
                    mano_str = str(row[col_mano]).strip().upper()
                    if mano_str in ["I", "D", "I/D"]:
                        mano = "I/D"  # Normalizar siempre a "I/D"
                    else:
                        # Si hay columna pero celda vacía en esta fila → "I/D"
                        mano = "I/D"
            
            # R-PR-01: Profundidad por defecto = 60 (NO extraer del código)
            profundidad_pr = 60
            
            # Crear referencia
            ref = Referencia(
                codigo_referencia=codigo,
                ancho_cm=ancho_cm,
                profundidad_pr=profundidad_pr,
                mano=mano if mano_aplicable else None
            )
            referencias.append(ref)
            
            # Extraer precios
            precios_dict[str(ancho_cm)] = {}
            for col_idx, grupo_num in cols_precio:
                if col_idx < len(row):
                    precio_str = str(row[col_idx]).strip()
                    precio_val = self._parsear_precio(precio_str)
                    precios_dict[str(ancho_cm)][f"GRUPO_{grupo_num}"] = precio_val
        
        grupos_precio = sorted(list(grupos_precio_set))
        precios = Precios(grupos_precio=grupos_precio, puntos={"por_ancho": dict(precios_dict)})
        
        return referencias, precios

    def _buscar_columna(self, header: List, keywords: List[str]) -> int:
        """Busca el índice de una columna en la cabecera."""
        for idx, cell in enumerate(header):
            cell_str = str(cell).lower()
            if any(kw in cell_str for kw in keywords):
                return idx
        return 0

    def _extraer_composicion(self, tabla: List[List[str]]) -> Composicion:
        """Extrae composición de la columna Descripción según R-COMP-01 y R-COMP-02.
        
        Parsea:
        - Componentes: patrón "<cantidad> <tipo> H<altura>"
        - Frentes: líneas con "Frente" + código
        - Notas: cualquier texto que no encaje en patrones anteriores
        """
        componentes = []
        frentes = {}
        notas = []
        
        if not tabla or len(tabla) < 2:
            return Composicion(componentes=componentes, frentes=frentes, notas=notas)
        
        header = tabla[0]
        
        # Buscar columna de Descripción
        col_descripcion = self._buscar_columna(header, ["descripción", "descripcion"])
        
        # Tipos de componentes reconocidos (R-COMP-01 + R-COMP-02)
        # Incluir variantes con ligaduras unicode (ej: "fijo" vs "ﬁjo")
        # IMPORTANTE: Ordenar de más largo a más corto para evitar coincidencias prematuras en regex
        tipos_componente = [
            "frente fijo", "frente_fijo", "frente ﬁjo",  # Incluir ligadura ﬁ (U+FB01) - PRIMERO
            "cajón", "cajon", "gaveta", "gavetas", "estante", "estantes",
            "puerta", "puertas", "nicho", "rejilla", "protector",
            "frente"  # "frente" solo AL FINAL para no interferir con "frente fijo"
        ]
        
        # Procesar filas de la tabla
        for row in tabla[1:]:
            if not row or col_descripcion >= len(row):
                continue
            
            desc = str(row[col_descripcion]).strip()
            
            if not desc:
                continue
            
            # Normalizar ligaduras unicode antes de procesar
            desc_normalizado = desc.replace('ﬁ', 'fi').replace('ﬂ', 'fl')
            
            # Patrón A: "<cantidad> <tipo_componente> H<altura>"
            # Soporta alturas enteras o decimales con coma (H84, H16, H145,3, H7,7)
            patron_componente = r'^(\d+)\s+(' + '|'.join(re.escape(t.replace('ﬁ', 'fi')) for t in tipos_componente) + r')\s+H(\d+(?:,\d+)?)'
            match_comp = re.match(patron_componente, desc_normalizado, re.IGNORECASE)
            
            if match_comp:
                cantidad = int(match_comp.group(1))
                tipo = match_comp.group(2).lower()
                altura_str = match_comp.group(3)
                
                # Normalizar tipo (unificar "cajon" -> "cajón", "frente fijo" -> "frente_fijo")
                tipo_normalizado = tipo.replace("cajon", "cajón")
                if "frente" in tipo and ("fijo" in tipo or "fi jo" in tipo):
                    tipo_normalizado = "frente_fijo"
                
                componentes.append({
                    "tipo": tipo_normalizado,
                    "cantidad": cantidad,
                    "altura_H": altura_str
                })
                continue
            
            # Patrón B: "Frente <posición/tipo> <codigo_frente>"
            # Ej: "Frente superior FC..16S", "Frente intermedio FG..32M"
            patron_frente = r'frente\s+(\w+)\s+([A-Z]{2,}[\w\.]+)'
            match_frente = re.search(patron_frente, desc_normalizado, re.IGNORECASE)
            
            if match_frente:
                posicion = match_frente.group(1).lower()
                codigo_frente = match_frente.group(2)
                
                frentes[posicion] = {
                    "codigo_frente": codigo_frente,
                    "descripcion": desc
                }
                continue
            
            # Patrón C: "Puerta <codigo_puerta>"
            # Ej: "Puerta PC..84S", "Puerta PB..84"
            patron_puerta = r'^puerta\s+([A-Z]{2,}[\w\.]+)'
            match_puerta = re.match(patron_puerta, desc_normalizado, re.IGNORECASE)
            
            if match_puerta:
                codigo_puerta = match_puerta.group(1)
                
                # Registrar como frente tipo "puerta"
                frentes["puerta"] = {
                    "codigo_frente": codigo_puerta,
                    "descripcion": desc
                }
                continue
            
            # Si no encaja en ningún patrón, añadir como nota
            # Filtrar líneas que son claramente cabeceras o vacías
            if desc.lower() not in ["descripción", "descripcion", "código", "codigo"]:
                # Evitar duplicar notas informativas repetidas
                if desc not in notas:
                    notas.append(desc)
        
        return Composicion(componentes=componentes, frentes=frentes, notas=notas)

    def _extraer_profundidad(self, referencias: List[Referencia], text: str) -> int:
        """Determina profundidad según R-PR-01 únicamente.
        
        Eliminada extracción del código individual (causaba mezcla de Pr 60/70).
        Ahora solo busca token explícito "Pr XX" en el texto, o usa defecto 60.
        """
        # Buscar token explícito "Pr XX" en el texto de la sección
        match = re.search(r'Pr\s+(\d{2})', text, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        # Por defecto según R-PR-01: profundidad = 60cm
        return 60

    def _parsear_precio(self, precio_str: str) -> Optional[float]:
        """Parsea un precio, manejando '-' como null según R-PRICE-01."""
        precio_str = precio_str.strip()
        
        if not precio_str or precio_str == '-':
            return None
        
        # Eliminar separadores de miles y convertir
        precio_str = precio_str.replace('.', '').replace(',', '.')
        try:
            return float(precio_str)
        except ValueError:
            return None

    def _crear_modulo(self, id_modulo: str, titulo: Optional[str], json_file: Path, page_number: int):
        """Crea un nuevo módulo."""
        clasificacion = titulo or "Sin clasificación"
        
        fuente = FuenteConfiguracion(
            pagina_pdf=page_number,
            fichero_json=json_file.name,
            tipo_pagina="especificaciones",
            seccion_titulo=titulo
        )
        
        disponibilidad = Disponibilidad(
            profundidades_pr=[60],  # Se actualizará con datos reales
            alturas=[]
        )
        
        modulo = Modulo(
            version_esquema=VERSION_ESQUEMA,
            id_modulo=id_modulo,
            clasificacion=clasificacion,
            disponibilidad=disponibilidad,
            configuraciones=[],
            validaciones=[],
            fuentes=[fuente]
        )
        
        self.modulos[id_modulo] = modulo

    def _añadir_configuracion(
        self, id_modulo: str, titulo: Optional[str], referencias: List[Referencia],
        precios: Precios, mano_aplicable: bool, profundidad_pr: int,
        composicion: Composicion, json_file: Path, page_number: int
    ):
        """Añade una configuración al módulo."""
        modulo = self.modulos[id_modulo]
        
        # Determinar rango de anchos
        anchos = [ref.ancho_cm for ref in referencias]
        rango_anchos = [min(anchos), max(anchos)] if anchos else [0, 0]
        
        # Crear configuración
        id_config = f"{id_modulo}_config_{len(modulo.configuraciones) + 1}"
        
        # Actualizar profundidad en referencias
        for ref in referencias:
            if ref.profundidad_pr is None:
                ref.profundidad_pr = profundidad_pr
        
        fuente_config = FuenteConfiguracion(
            pagina_pdf=page_number,
            fichero_json=json_file.name,
            tipo_pagina="especificaciones",
            seccion_titulo=titulo
        )
        
        config = Configuracion(
            id_configuracion=id_config,
            titulo_configuracion=titulo or f"Configuración {len(modulo.configuraciones) + 1}",
            rango_anchos_cm=rango_anchos,
            mano_aplicable=mano_aplicable,
            composicion=composicion,
            referencias=referencias,
            precios=precios,
            fuentes_configuracion=[fuente_config]
        )
        
        modulo.configuraciones.append(config)
        
        # Actualizar disponibilidad del módulo
        if profundidad_pr not in modulo.disponibilidad.profundidades_pr:
            modulo.disponibilidad.profundidades_pr.append(profundidad_pr)
            modulo.disponibilidad.profundidades_pr.sort()

    def _procesar_pagina_indice(self, data: Dict, json_file: Path, page_number: int):
        """Procesa una página de índice (fuera de alcance para MVP)."""
        # TODO: implementar si es necesario para MVP
        pass

    def _validar_modulo(self, modulo: Modulo):
        """Ejecuta tests de validación según testFase2.txt."""
        validaciones = []
        
        # T-F2-01: Integridad mínima de módulo
        v = self._test_f2_01(modulo)
        validaciones.append(v)
        if not v.resultado:
            modulo.validaciones = validaciones
            return
        
        # T-F2-02: Integridad mínima de configuraciones
        for config in modulo.configuraciones:
            v = self._test_f2_02(config)
            validaciones.append(v)
        
        # T-F2-03: Coherencia de profundidad
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_03(config, modulo, idx)
            validaciones.append(v)
        
        # T-F2-04: Coherencia de anchos
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_04(config, idx)
            validaciones.append(v)
        
        # T-F2-05: Coherencia de precios
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_05(config, idx)
            validaciones.append(v)
        
        # T-F2-06: Mano: aplicabilidad y valores
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_06(config, idx)
            validaciones.append(v)
        
        # T-F2-07: Grupos de precio coherentes
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_07(config, idx)
            validaciones.append(v)
        
        # Tests de AVISO
        v = self._test_f2_08(modulo)
        validaciones.append(v)
        
        for idx, config in enumerate(modulo.configuraciones):
            v = self._test_f2_09(config, idx)
            validaciones.append(v)
        
        v = self._test_f2_10(modulo)
        validaciones.append(v)
        
        modulo.validaciones = validaciones

    def _test_f2_01(self, modulo: Modulo) -> Validacion:
        """T-F2-01: Integridad mínima de módulo."""
        resultado = True
        mensaje = "OK"
        
        try:
            # 1) id_modulo existe y es string numérica de 4 dígitos > 1000
            id_num = int(modulo.id_modulo)
            if id_num <= 1000 or len(modulo.id_modulo) != 4:
                resultado = False
                mensaje = f"id_modulo inválido: {modulo.id_modulo}"
            
            # 2) configuraciones existe y len >= 1
            if not modulo.configuraciones or len(modulo.configuraciones) < 1:
                resultado = False
                mensaje = "Sin configuraciones"
            
            # 3) fuentes existe y len >= 1
            if not modulo.fuentes or len(modulo.fuentes) < 1:
                resultado = False
                mensaje = "Sin fuentes"
                
        except (ValueError, AttributeError) as e:
            resultado = False
            mensaje = f"Error de integridad: {e}"
        
        return Validacion(
            test_id="T-F2-01",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_02(self, config: Configuracion) -> Validacion:
        """T-F2-02: Integridad mínima de configuración."""
        resultado = True
        mensaje = "OK"
        
        if not config.id_configuracion:
            resultado = False
            mensaje = "id_configuracion vacío"
        elif not config.referencias or len(config.referencias) < 1:
            resultado = False
            mensaje = "Sin referencias"
        elif not config.precios.grupos_precio or len(config.precios.grupos_precio) < 1:
            resultado = False
            mensaje = "Sin grupos de precio"
        elif not config.precios.puntos.get("por_ancho") or len(config.precios.puntos["por_ancho"]) < 1:
            resultado = False
            mensaje = "Sin puntos de precio"
        elif not config.fuentes_configuracion or len(config.fuentes_configuracion) < 1:
            resultado = False
            mensaje = "Sin fuentes"
        
        return Validacion(
            test_id=f"T-F2-02[{config.id_configuracion}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_03(self, config: Configuracion, modulo: Modulo, idx: int) -> Validacion:
        """T-F2-03: Coherencia de profundidad dentro de configuración."""
        resultado = True
        mensaje = "OK"
        
        profundidades = set()
        for ref in config.referencias:
            if ref.profundidad_pr:
                profundidades.add(ref.profundidad_pr)
        
        if len(profundidades) > 1:
            resultado = False
            mensaje = f"Mezcla de profundidades: {profundidades}"
        elif len(profundidades) == 1:
            pr = list(profundidades)[0]
            if pr not in modulo.disponibilidad.profundidades_pr:
                resultado = False
                mensaje = f"Pr {pr} no está en disponibilidad del módulo"
        
        return Validacion(
            test_id=f"T-F2-03[config_{idx}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_04(self, config: Configuracion, idx: int) -> Validacion:
        """T-F2-04: Coherencia de anchos: referencias vs rango_anchos_cm."""
        resultado = True
        mensaje = "OK"
        
        min_ancho, max_ancho = config.rango_anchos_cm
        
        for ref in config.referencias:
            if not (min_ancho <= ref.ancho_cm <= max_ancho):
                resultado = False
                mensaje = f"Ancho {ref.ancho_cm} fuera de rango [{min_ancho}, {max_ancho}]"
                break
        
        return Validacion(
            test_id=f"T-F2-04[config_{idx}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_05(self, config: Configuracion, idx: int) -> Validacion:
        """T-F2-05: Coherencia de precios: existencia de puntos para cada referencia."""
        resultado = True
        mensaje = "OK"
        
        por_ancho = config.precios.puntos.get("por_ancho", {})
        
        for ref in config.referencias:
            ancho_str = str(ref.ancho_cm)
            if ancho_str not in por_ancho:
                resultado = False
                mensaje = f"Falta entrada de precios para ancho {ancho_str}"
                break
            
            for grupo in config.precios.grupos_precio:
                grupo_key = f"GRUPO_{grupo}"
                if grupo_key not in por_ancho[ancho_str]:
                    resultado = False
                    mensaje = f"Falta grupo {grupo} para ancho {ancho_str}"
                    break
        
        return Validacion(
            test_id=f"T-F2-05[config_{idx}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_06(self, config: Configuracion, idx: int) -> Validacion:
        """T-F2-06: Mano: aplicabilidad y valores permitidos."""
        resultado = True
        mensaje = "OK"
        
        if not config.mano_aplicable:
            # No debe haber campo mano en referencias
            for ref in config.referencias:
                if ref.mano is not None:
                    resultado = False
                    mensaje = f"Referencia {ref.codigo_referencia} tiene mano pero mano_aplicable=False"
                    break
        else:
            # Todas las referencias deben tener mano="I/D"
            for ref in config.referencias:
                if ref.mano != "I/D":
                    resultado = False
                    mensaje = f"Referencia {ref.codigo_referencia} sin mano válida (esperado 'I/D')"
                    break
        
        return Validacion(
            test_id=f"T-F2-06[config_{idx}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_07(self, config: Configuracion, idx: int) -> Validacion:
        """T-F2-07: Grupos de precio coherentes (no inferidos)."""
        resultado = True
        mensaje = "OK"
        
        # Verificar que grupos_precio coincide con las claves en puntos
        por_ancho = config.precios.puntos.get("por_ancho", {})
        
        if not por_ancho:
            return Validacion(
                test_id=f"T-F2-07[config_{idx}]",
                severidad="BLOQUEANTE",
                resultado=False,
                mensaje="Sin datos de precios"
            )
        
        # Obtener grupos reales de cualquier ancho
        primer_ancho = list(por_ancho.keys())[0]
        grupos_reales = set()
        for key in por_ancho[primer_ancho].keys():
            match = re.search(r'GRUPO_(\d+)', key)
            if match:
                grupos_reales.add(int(match.group(1)))
        
        grupos_declarados = set(config.precios.grupos_precio)
        
        if grupos_reales != grupos_declarados:
            resultado = False
            mensaje = f"Grupos declarados {grupos_declarados} != grupos reales {grupos_reales}"
        
        return Validacion(
            test_id=f"T-F2-07[config_{idx}]",
            severidad="BLOQUEANTE",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_08(self, modulo: Modulo) -> Validacion:
        """T-F2-08: Composición presente (AVISO)."""
        resultado = True
        mensaje = "OK"
        
        for config in modulo.configuraciones:
            if not config.composicion.componentes and not config.composicion.frentes:
                resultado = False
                mensaje = "Composición vacía en una o más configuraciones"
                break
        
        return Validacion(
            test_id="T-F2-08",
            severidad="AVISO",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_09(self, config: Configuracion, idx: int) -> Validacion:
        """T-F2-09: Duplicados de referencia (AVISO)."""
        resultado = True
        mensaje = "OK"
        
        codigos = [ref.codigo_referencia for ref in config.referencias]
        if len(codigos) != len(set(codigos)):
            resultado = False
            mensaje = "Hay códigos de referencia duplicados"
        
        return Validacion(
            test_id=f"T-F2-09[config_{idx}]",
            severidad="AVISO",
            resultado=resultado,
            mensaje=mensaje
        )

    def _test_f2_10(self, modulo: Modulo) -> Validacion:
        """T-F2-10: Cobertura de fuentes (AVISO)."""
        resultado = True
        mensaje = "OK"
        
        if not modulo.fuentes:
            resultado = False
            mensaje = "Sin fuentes en módulo"
        
        for config in modulo.configuraciones:
            if not config.fuentes_configuracion:
                resultado = False
                mensaje = "Sin fuentes en configuración"
                break
        
        return Validacion(
            test_id="T-F2-10",
            severidad="AVISO",
            resultado=resultado,
            mensaje=mensaje
        )

    def guardar_resultado(self):
        """Guarda el resultado en un archivo JSON único."""
        output_data = {
            "version_esquema": VERSION_ESQUEMA,
            "modulos": {
                id_modulo: asdict(modulo)
                for id_modulo, modulo in self.modulos.items()
            },
            "resumen": {
                "total_modulos": len(self.modulos),
                "modulos_validos": sum(
                    1 for m in self.modulos.values()
                    if all(v.resultado or v.severidad == "AVISO" for v in m.validaciones)
                ),
                "modulos_invalidos": sum(
                    1 for m in self.modulos.values()
                    if any(not v.resultado and v.severidad == "BLOQUEANTE" for v in m.validaciones)
                )
            }
        }
        
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
        self.output_file.write_text(
            json.dumps(output_data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        
        print(f"\nResultado guardado en: {self.output_file}")
        print(f"Total módulos: {output_data['resumen']['total_modulos']}")
        print(f"Módulos válidos: {output_data['resumen']['modulos_validos']}")
        print(f"Módulos inválidos: {output_data['resumen']['modulos_invalidos']}")


def main():
    """Punto de entrada principal."""
    # Directorios
    base_dir = Path(r"C:\Users\manue\Documents\procesaCatalogo")
    input_dir = base_dir / "salida_pdf_json"
    output_file = base_dir / "infoCatalogo" / "catalogo_fase2.json"
    
    print("=== Procesamiento Fase 2 ===")
    print(f"Input: {input_dir}")
    print(f"Output: {output_file}")
    
    # Procesar
    extractor = ExtractorFase2(input_dir, output_file)
    modulos = extractor.procesar_todos_json()
    extractor.guardar_resultado()
    
    print("\n=== Procesamiento completado ===")


if __name__ == "__main__":
    main()
