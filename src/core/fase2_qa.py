"""
Generación de informe QA para Fase 2.

Genera métricas, detecta anomalías y warnings sobre la extracción semántica.
"""

import json
from pathlib import Path
from typing import Dict, List, Any
from datetime import datetime


def generate_qa_report(output_data: Dict, warnings: List[str], output_file: str) -> Dict:
    """
    Genera informe QA completo.
    
    Métricas:
    - Total módulos, configuraciones, variantes
    - Módulos sin plataforma (INFO)
    - Módulos sin EPS vinculado (WARNING)
    - Variantes con precios nulos (INFO)
    - Módulos con configuraciones duplicadas (INFO)
    - Páginas omitidas
    
    Args:
        output_data: JSON de salida generado por Fase 2
        warnings: Lista de warnings acumulados durante extracción
        output_file: Ruta donde guardar el report
    
    Returns:
        Dict con el report generado.
    """
    modules = output_data.get('modules', [])
    metadata = output_data.get('metadata', {})
    
    # Métricas básicas
    total_modules = len(modules)
    total_configs = sum(len(m.get('configuraciones', [])) for m in modules)
    total_variantes = sum(
        len(c.get('variantes', []))
        for m in modules
        for c in m.get('configuraciones', [])
    )
    
    # Módulos sin plataforma (INFO - esperado)
    modules_sin_plataforma = []
    for m in modules:
        if m.get('plataformas') is None:
            modules_sin_plataforma.append(m['id_modulo'])
    
    # Módulos sin EPS (WARNING)
    modules_sin_eps = []
    for m in modules:
        for config in m.get('configuraciones', []):
            if config.get('eps_vinculo') is None:
                modules_sin_eps.append({
                    'id_modulo': m['id_modulo'],
                    'config_index': config.get('config_index')
                })
    
    # Precios nulos (INFO - "-" en catálogo)
    precios_nulos = []
    for m in modules:
        for config in m.get('configuraciones', []):
            for variante in config.get('variantes', []):
                ref = variante.get('referencia')
                precios = variante.get('precios', {})
                for grupo, precio in precios.items():
                    if precio is None:
                        precios_nulos.append({
                            'id_modulo': m['id_modulo'],
                            'config_index': config.get('config_index'),
                            'referencia': ref,
                            'grupo': grupo
                        })
    
    # Módulos con múltiples configuraciones (INFO)
    modules_duplicados = []
    for m in modules:
        configs = m.get('configuraciones', [])
        if len(configs) > 1:
            modules_duplicados.append({
                'id_modulo': m['id_modulo'],
                'num_configuraciones': len(configs),
                'descripciones': [c.get('componentes', c.get('descripcion', [])) for c in configs]
            })
    
    # Variantes incompletas (sin dimensión o sin precios)
    variantes_incompletas = []
    for m in modules:
        for config in m.get('configuraciones', []):
            for variante in config.get('variantes', []):
                issues = []
                
                # Sin dimensión
                if (variante.get('ancho_cm') is None and 
                    variante.get('ancho_hasta_cm') is None and 
                    variante.get('alto_hasta_cm') is None):
                    issues.append('sin_dimension')
                
                # Sin precios
                precios = variante.get('precios', {})
                if not precios or all(p is None for p in precios.values()):
                    issues.append('sin_precios')
                
                if issues:
                    variantes_incompletas.append({
                        'id_modulo': m['id_modulo'],
                        'config_index': config.get('config_index'),
                        'referencia': variante.get('referencia'),
                        'issues': issues
                    })
    
    # Clasificar warnings por nivel
    warnings_by_level = {
        'INFO': [],
        'WARNING': [],
        'ERROR': []
    }
    
    for w in warnings:
        if w.startswith('INFO:'):
            warnings_by_level['INFO'].append(w)
        elif w.startswith('WARNING:'):
            warnings_by_level['WARNING'].append(w)
        elif w.startswith('ERROR:'):
            warnings_by_level['ERROR'].append(w)
        else:
            warnings_by_level['INFO'].append(w)
    
    # Construir report
    report = {
        'generated_at': datetime.now().isoformat(),
        'fase2_version': metadata.get('phase2_version', '1.0.0'),
        'summary': {
            'total_modules': total_modules,
            'total_configurations': total_configs,
            'total_variantes': total_variantes,
            'modules_sin_plataforma': len(modules_sin_plataforma),
            'modules_sin_eps': len(modules_sin_eps),
            'precios_nulos': len(precios_nulos),
            'modules_duplicados': len(modules_duplicados),
            'variantes_incompletas': len(variantes_incompletas)
        },
        'details': {
            'modules_sin_plataforma': modules_sin_plataforma[:50],  # Limitar output
            'modules_sin_eps': modules_sin_eps[:50],
            'precios_nulos': precios_nulos[:100],
            'modules_duplicados': modules_duplicados,
            'variantes_incompletas': variantes_incompletas[:50]
        },
        'warnings': {
            'INFO': warnings_by_level['INFO'],
            'WARNING': warnings_by_level['WARNING'],
            'ERROR': warnings_by_level['ERROR']
        },
        'status': 'OK' if len(warnings_by_level['ERROR']) == 0 else 'ERROR'
    }
    
    # Guardar
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    return report


def print_qa_summary(report: Dict):
    """
    Imprime resumen del QA report a consola.
    """
    print("\n" + "="*60)
    print("INFORME QA - FASE 2")
    print("="*60)
    
    summary = report.get('summary', {})
    
    print(f"\nMódulos procesados: {summary.get('total_modules', 0)}")
    print(f"Configuraciones totales: {summary.get('total_configurations', 0)}")
    print(f"Variantes totales: {summary.get('total_variantes', 0)}")
    
    print("\n--- Información ---")
    print(f"Módulos sin plataforma: {summary.get('modules_sin_plataforma', 0)} (esperado)")
    print(f"Precios nulos ('-'): {summary.get('precios_nulos', 0)}")
    print(f"Módulos con múltiples configs: {summary.get('modules_duplicados', 0)}")
    
    print("\n--- Advertencias ---")
    print(f"Módulos sin EPS: {summary.get('modules_sin_eps', 0)}")
    print(f"Variantes incompletas: {summary.get('variantes_incompletas', 0)}")
    
    warnings = report.get('warnings', {})
    print(f"\nWarnings INFO: {len(warnings.get('INFO', []))}")
    print(f"Warnings WARNING: {len(warnings.get('WARNING', []))}")
    print(f"Warnings ERROR: {len(warnings.get('ERROR', []))}")
    
    print(f"\nEstado: {report.get('status', 'UNKNOWN')}")
    print("="*60 + "\n")
