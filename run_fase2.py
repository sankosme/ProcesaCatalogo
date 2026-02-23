"""
Runner CLI para Fase 2: Extracción semántica de módulos.

Uso:
    python procesaCatalogo_Fase2.py [--input-dir DIR] [--output-dir DIR] [--report-dir DIR]

Ejemplo:
    python procesaCatalogo_Fase2.py
    python procesaCatalogo_Fase2.py --input-dir output/json_fase1 --output-dir output/json_fase2
"""

import sys
import argparse
from pathlib import Path

# Añadir src al path para imports
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from core.procesaCatalogo_Fase2 import run_fase2
from core.fase2_qa import generate_qa_report, print_qa_summary


def main():
    parser = argparse.ArgumentParser(
        description='Fase 2: Extracción semántica de módulos desde JSON de Fase 1'
    )
    parser.add_argument(
        '--input-dir',
        default='output/json_fase1',
        help='Directorio con los JSON de Fase 1 (default: output/json_fase1)'
    )
    parser.add_argument(
        '--output-dir',
        default='output/json_fase2',
        help='Directorio de salida para JSON consolidado (default: output/json_fase2)'
    )
    parser.add_argument(
        '--report-dir',
        default='output/reports',
        help='Directorio para informes QA (default: output/reports)'
    )
    
    args = parser.parse_args()
    
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    report_dir = Path(args.report_dir)
    
    # Validar input
    if not input_dir.exists():
        print(f"ERROR: Directorio de entrada no existe: {input_dir}")
        sys.exit(1)
    
    # Crear directorios de salida
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    
    print("="*60)
    print("FASE 2 - EXTRACCIÓN SEMÁNTICA")
    print("="*60)
    print(f"Input:  {input_dir}")
    print(f"Output: {output_dir}")
    print(f"Report: {report_dir}")
    print()
    
    # Ejecutar Fase 2
    output_file = output_dir / 'catalogo_fase2.json'
    print("Ejecutando extracción...")
    
    try:
        output_data, warnings = run_fase2(str(input_dir), str(output_file))
        print(f"✓ Módulos extraídos: {output_data['metadata']['total_modules']}")
        print(f"✓ Configuraciones: {output_data['metadata']['total_configurations']}")
        print(f"✓ Variantes: {output_data['metadata']['total_variantes']}")
        print(f"✓ Salida guardada: {output_file}")
    except Exception as e:
        print(f"ERROR durante extracción: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Generar QA report
    print("\nGenerando informe QA...")
    qa_file = report_dir / 'fase2_qa_report.json'
    
    try:
        qa_report = generate_qa_report(output_data, warnings, str(qa_file))
        print(f"✓ Informe QA guardado: {qa_file}")
        
        # Mostrar resumen
        print_qa_summary(qa_report)
        
        # Exit code según status
        if qa_report.get('status') == 'ERROR':
            sys.exit(1)
        
    except Exception as e:
        print(f"ERROR generando QA report: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
