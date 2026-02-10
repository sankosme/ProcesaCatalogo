"""
Script principal para ejecutar Fase 1 - Extracción IDML
Procesa archivos InDesign IDML y genera JSONs por página para Fase 2.
"""

import sys
import argparse
from pathlib import Path


def main():
    """Punto de entrada principal para procesamiento IDML"""
    parser = argparse.ArgumentParser(
        description="Procesa archivos IDML del catálogo y genera JSONs de páginas",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Procesar directorio por defecto
  python run_fase1_idml.py
  
  # Procesar directorio específico
  python run_fase1_idml.py --idml-dir ficheros_idml
  
  # Especificar directorio de salida
  python run_fase1_idml.py --idml-dir ficheros_idml --output-dir output_json
        """
    )
    
    parser.add_argument(
        '--idml-dir',
        type=str,
        default='ficheros_idml',
        help='Directorio con archivos IDML (default: ficheros_idml)'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        default='output/json_fase1',
        help='Directorio de salida para JSONs (default: output/json_fase1)'
    )
    
    parser.add_argument(
        '--validate-only',
        action='store_true',
        help='Solo validar archivos IDML sin procesar'
    )
    
    args = parser.parse_args()
    
    idml_dir = Path(args.idml_dir)
    output_dir = Path(args.output_dir)
    
    # Validar que existe el directorio
    if not idml_dir.exists():
        print(f"ERROR: Directorio no encontrado: {idml_dir}")
        print(f"Ruta absoluta: {idml_dir.absolute()}")
        sys.exit(1)
    
    # Validación de archivos
    if args.validate_only:
        print("Modo validación únicamente\n")
        from scripts.validation.validate_idml_files import validate_directory, print_validation_report
        results = validate_directory(idml_dir)
        if results:
            print_validation_report(results)
        sys.exit(0)
    
    # Procesamiento completo
    print("="*70)
    print("FASE 1 - EXTRACCIÓN DE CONTENIDO DESDE IDML")
    print("="*70)
    print(f"Directorio IDML: {idml_dir.absolute()}")
    print(f"Directorio salida: {output_dir.absolute()}")
    print()
    
    # Importar y ejecutar procesamiento
    try:
        from src.core.procesaCatalogo_Fase1 import extract_idml_catalog
    except ImportError as e:
        print(f"ERROR: No se pudo importar módulos necesarios: {e}")
        print("\nAsegúrate de tener instaladas las dependencias:")
        print("  pip install SimpleIDML lxml")
        sys.exit(1)
    
    try:
        mapping = extract_idml_catalog(
            idml_dir=idml_dir,
            output_dir=output_dir
        )
        
        print("\n" + "="*70)
        print("PROCESAMIENTO COMPLETADO EXITOSAMENTE")
        print("="*70)
        print(f"Total páginas: {mapping['total_pages']}")
        print(f"Total archivos: {mapping['total_files']}")
        print(f"\nResultados guardados en: {output_dir.absolute()}")
        print(f"Mapeo de páginas: {output_dir / 'page_mapping_idml.json'}")
        
    except Exception as e:
        print(f"\nERROR durante el procesamiento: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
