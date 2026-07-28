#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
test_eps.py - Extractor de enlaces EPS de los JSON de Fase 1

Extrae y clasifica todos los enlaces EPS de imágenes de módulos y plataformas
desde los archivos JSON generados en la Fase 1.
"""

import json
import re
from pathlib import Path
from collections import defaultdict


def extraer_nombre_eps(link_uri: str) -> str:
    """Extrae el nombre del archivo EPS de la URI completa."""
    if not link_uri:
        return ""
    # Obtener solo el nombre del archivo
    return link_uri.split("/")[-1]


def clasificar_eps(nombre_eps: str) -> tuple[str, str]:
    """
    Clasifica un archivo EPS y extrae su identificador.
    
    Returns:
        (tipo, identificador) donde tipo es 'modulo', 'plataforma', 'icono_plataforma' u 'otro'
    """
    if not nombre_eps:
        return ("otro", "")
    
    # Patrón para plataformas: CAP1-PLAT{letra}-H84_00_00_001.eps
    match_plat = re.search(r'PLAT([A-Z])', nombre_eps, re.IGNORECASE)
    if match_plat:
        return ("plataforma", f"PLAT-{match_plat.group(1).upper()}")
    
    # Patrón para iconos de plataforma: ABDEF, ADEF, ABEF, A, etc. (solo letras A-F)
    # Estos son combinaciones de letras que indican compatibilidad con plataformas
    match_icono = re.match(r'^([ABCDEF]+)_00_00_001\.eps$', nombre_eps, re.IGNORECASE)
    if match_icono:
        return ("icono_plataforma", match_icono.group(1).upper())
    
    # Patrón para módulos: {4 dígitos}_00_00_001.eps (ej: 1130_00_00_001.eps)
    match_modulo = re.match(r'^(\d{4})_', nombre_eps)
    if match_modulo:
        return ("modulo", match_modulo.group(1))
    
    # Otros (decorativos, genéricos)
    return ("otro", nombre_eps.split("_")[0] if "_" in nombre_eps else nombre_eps)


def cargar_json_fase1(directorio: Path) -> list[tuple[int, dict]]:
    """Carga todos los archivos page_N.json del directorio (excluye page_mapping_idml.json).
    
    Returns:
        Lista de tuplas (numero_archivo, datos_json)
    """
    archivos = []
    for f in directorio.glob("page_*.json"):
        match = re.match(r'^page_(\d+)$', f.stem)
        if match:
            archivos.append((int(match.group(1)), f))
    
    archivos.sort(key=lambda x: x[0])
    
    datos = []
    for num_archivo, archivo in archivos:
        with open(archivo, 'r', encoding='utf-8') as f:
            datos.append((num_archivo, json.load(f)))
    
    return datos


def extraer_eps_de_paginas(datos: list[tuple[int, dict]]) -> list[dict]:
    """
    Extrae todos los enlaces EPS de todas las páginas.
    
    Returns:
        Lista de diccionarios con: pagina (número de archivo JSON), tipo, identificador, enlace_eps
    """
    resultados = []
    
    for num_archivo, pagina_data in datos:
        graphics = pagina_data.get("graphics", [])
        
        for graphic in graphics:
            link_uri = graphic.get("link_uri", "")
            if not link_uri or not link_uri.lower().endswith(".eps"):
                continue
            
            nombre_eps = extraer_nombre_eps(link_uri)
            tipo, identificador = clasificar_eps(nombre_eps)
            
            resultados.append({
                "pagina": num_archivo,  # Número del archivo JSON (page_N.json)
                "tipo": tipo,
                "identificador": identificador,
                "enlace_eps": link_uri,
                "nombre_eps": nombre_eps
            })
    
    return resultados


def imprimir_resultados(resultados: list[dict]):
    """Imprime los resultados en formato tabular."""
    
    # Separar por tipo
    modulos = [r for r in resultados if r["tipo"] == "modulo"]
    plataformas = [r for r in resultados if r["tipo"] == "plataforma"]
    iconos_plat = [r for r in resultados if r["tipo"] == "icono_plataforma"]
    otros = [r for r in resultados if r["tipo"] == "otro"]
    
    print("=" * 100)
    print("EXTRACCIÓN DE ENLACES EPS - FASE 1")
    print("Nota: 'Pág' = número del archivo JSON (page_N.json)")
    print("=" * 100)
    
    # Módulos
    print(f"\n{'='*50}")
    print(f"MÓDULOS ({len(modulos)} encontrados)")
    print(f"{'='*50}")
    print(f"{'Pág':<6} {'Código':<10} {'Archivo EPS'}")
    print("-" * 80)
    for r in modulos:
        print(f"{r['pagina']:<6} {r['identificador']:<10} {r['nombre_eps']}")
    
    # Plataformas (CAP1-PLAT*)
    print(f"\n{'='*50}")
    print(f"PLATAFORMAS CAP1-PLAT* ({len(plataformas)} encontrados)")
    print(f"{'='*50}")
    print(f"{'Pág':<6} {'ID':<10} Enlace EPS completo")
    print("-" * 120)
    for r in plataformas:
        print(f"{r['pagina']:<6} {r['identificador']:<10} {r['enlace_eps']}")
    
    # Iconos de plataforma (ABDEF, ADEF, etc.)
    print(f"\n{'='*50}")
    print(f"ICONOS PLATAFORMA - ABDEF y variantes ({len(iconos_plat)} encontrados)")
    print(f"{'='*50}")
    print(f"{'Pág':<6} {'Combo':<10} Enlace EPS completo")
    print("-" * 120)
    for r in iconos_plat:
        print(f"{r['pagina']:<6} {r['identificador']:<10} {r['enlace_eps']}")
    
    # Otros
    print(f"\n{'='*50}")
    print(f"OTROS ({len(otros)} encontrados)")
    print(f"{'='*50}")
    print(f"{'Pág':<6} {'ID':<10} Enlace EPS completo")
    print("-" * 120)
    for r in otros:
        print(f"{r['pagina']:<6} {r['identificador']:<10} {r['enlace_eps']}")
    
    # Estadísticas
    print(f"\n{'='*50}")
    print("RESUMEN ESTADÍSTICO")
    print(f"{'='*50}")
    print(f"Total EPS encontrados: {len(resultados)}")
    print(f"  - Módulos:          {len(modulos)}")
    print(f"  - Plataformas:      {len(plataformas)}")
    print(f"  - Iconos plataforma:{len(iconos_plat)}")
    print(f"  - Otros:            {len(otros)}")
    
    # Plataformas únicas
    plat_unicas = sorted(set(r["identificador"] for r in plataformas))
    if plat_unicas:
        print(f"\nPlataformas CAP1-PLAT* detectadas: {', '.join(plat_unicas)}")
    
    # Iconos únicos
    iconos_unicos = sorted(set(r["identificador"] for r in iconos_plat))
    if iconos_unicos:
        print(f"Iconos plataforma únicos: {', '.join(iconos_unicos)}")
    
    # Distribución por página
    print(f"\n{'='*50}")
    print("DISTRIBUCIÓN POR PÁGINA (archivo JSON)")
    print(f"{'='*50}")
    
    por_pagina = defaultdict(lambda: {"modulos": 0, "plataformas": 0, "icono_plataformas": 0, "otros": 0})
    for r in resultados:
        tipo_key = f"{r['tipo']}s"
        if tipo_key == "icono_plataformas":
            por_pagina[r["pagina"]]["icono_plataformas"] += 1
        else:
            por_pagina[r["pagina"]][tipo_key] += 1
    
    print(f"{'Pág':<6} {'Módulos':<10} {'Plat':<6} {'Iconos':<8} {'Otros'}")
    print("-" * 45)
    for pag in sorted(por_pagina.keys()):
        stats = por_pagina[pag]
        print(f"{pag:<6} {stats['modulos']:<10} {stats['plataformas']:<6} {stats['icono_plataformas']:<8} {stats['otros']}")


def main():
    # Directorio de JSON de Fase 1
    directorio = Path(__file__).parent / "output" / "json_fase1"
    
    if not directorio.exists():
        print(f"ERROR: No se encuentra el directorio {directorio}")
        return
    
    print(f"Buscando JSONs en: {directorio}")
    
    # Cargar datos
    datos = cargar_json_fase1(directorio)
    print(f"Archivos JSON cargados: {len(datos)}")
    
    # Extraer EPS
    resultados = extraer_eps_de_paginas(datos)
    
    # Imprimir resultados
    imprimir_resultados(resultados)


if __name__ == "__main__":
    main()
