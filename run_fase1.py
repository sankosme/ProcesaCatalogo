"""
Script principal para ejecutar Fase 1 - Extracción IDML
Procesa archivos InDesign IDML y genera JSONs por página para Fase 2.
"""

import sys
import argparse
import json
import shutil
from pathlib import Path
from datetime import datetime


INVALID_DIR_CHARS = '<>:"/\\|?*'


def safe_dir_name(name: str) -> str:
    """Devuelve nombre de carpeta seguro conservando legibilidad del nombre original."""
    sanitized = ''.join('_' if ch in INVALID_DIR_CHARS else ch for ch in str(name))
    sanitized = sanitized.strip().strip('.')
    return sanitized or "idml_sin_nombre"


def prepare_output_dir(target_dir: Path, if_exists: str) -> str:
    """
    Gestiona destino existente según política.
    Retorna: 'ready' | 'skip'
    """
    if not target_dir.exists():
        target_dir.mkdir(parents=True, exist_ok=True)
        return 'ready'

    if if_exists == 'skip':
        return 'skip'

    if if_exists == 'fail':
        raise FileExistsError(f"Directorio de salida ya existe: {target_dir}")

    if if_exists == 'overwrite':
        shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        return 'ready'

    if if_exists == 'backup':
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_dir = target_dir.parent / f"{target_dir.name}__backup_{ts}"
        suffix = 2
        while backup_dir.exists():
            backup_dir = target_dir.parent / f"{target_dir.name}__backup_{ts}_{suffix}"
            suffix += 1
        target_dir.rename(backup_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        return 'ready'

    raise ValueError(f"Politica --if-exists no soportada: {if_exists}")


def write_fase1_manifest(
    output_dir: Path,
    idml_file: Path,
    mapping: dict,
    legacy_graphics_filter: bool,
    if_exists_policy: str
) -> None:
    manifest = {
        'phase': 'fase1',
        'generated_at': datetime.now().isoformat(),
        'source_idml': idml_file.name,
        'source_idml_path': str(idml_file.resolve()),
        'output_dir': str(output_dir.resolve()),
        'legacy_graphics_filter': legacy_graphics_filter,
        'if_exists_policy': if_exists_policy,
        'stats': mapping,
        'files': {
            'page_mapping': 'page_mapping_idml.json',
            'pages_pattern': 'page_<n>.json'
        }
    }
    with open(output_dir / 'manifest.json', 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def main():
    """Punto de entrada principal para procesamiento IDML"""
    parser = argparse.ArgumentParser(
        description="Procesa archivos IDML del catálogo y genera JSONs RAW por archivo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Procesar todos los IDML del directorio
  python run_fase1.py
  
  # Procesar un archivo concreto
  python run_fase1.py --idml-file "0.1.INF. Información 2024-12-12 ES.idml"
  
  # Cambiar política cuando el destino ya existe
  python run_fase1.py --if-exists overwrite

  # Activar filtrado legacy de graficos
  python run_fase1.py --legacy-graphics-filter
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
        default='output/fase1',
        help='Directorio raíz de salida de Fase 1 (default: output/fase1)'
    )
    
    parser.add_argument(
        '--validate-only',
        action='store_true',
        help='Solo validar archivos IDML sin procesar'
    )

    parser.add_argument(
        '--legacy-graphics-filter',
        action='store_true',
        help='Activa filtrado semantico legacy de graphics (default: desactivado/raw completo)'
    )

    parser.add_argument(
        '--idml-file',
        type=str,
        default=None,
        help='Nombre exacto del archivo .idml a procesar dentro de --idml-dir'
    )

    parser.add_argument(
        '--if-exists',
        choices=['fail', 'overwrite', 'skip', 'backup'],
        default='fail',
        help='Politica si la carpeta destino del archivo ya existe (default: fail)'
    )
    
    args = parser.parse_args()
    
    idml_dir = Path(args.idml_dir)
    output_root = Path(args.output_dir)
    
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
    print(f"Directorio salida raíz: {output_root.absolute()}")
    print()
    
    # Importar y ejecutar procesamiento
    try:
        from src.core.procesaCatalogo_Fase1 import extract_idml_catalog
    except ImportError as e:
        print(f"ERROR: No se pudo importar módulos necesarios: {e}")
        print("\nAsegúrate de tener instaladas las dependencias:")
        print("  pip install SimpleIDML lxml")
        sys.exit(1)
    
    idml_files = sorted(idml_dir.glob('*.idml'))
    if args.idml_file:
        idml_files = [p for p in idml_files if p.name == args.idml_file]
        if not idml_files:
            print(f"ERROR: No se encontró '{args.idml_file}' en {idml_dir}")
            sys.exit(1)

    if not idml_files:
        print(f"WARNING: No hay archivos .idml en {idml_dir}")
        sys.exit(0)

    output_root.mkdir(parents=True, exist_ok=True)

    processed = 0
    skipped = 0
    failed = 0
    total_pages = 0

    for idml_file in idml_files:
        target_dir = output_root / safe_dir_name(idml_file.stem)
        try:
            state = prepare_output_dir(target_dir, args.if_exists)
            if state == 'skip':
                print(f"SKIP: {idml_file.name} -> {target_dir}")
                skipped += 1
                continue

            print(f"\n--- Fase1 archivo: {idml_file.name}")
            print(f"Destino: {target_dir}")

            mapping = extract_idml_catalog(
                idml_dir=idml_dir,
                output_dir=target_dir,
                legacy_graphics_filter=args.legacy_graphics_filter,
                idml_files=[idml_file]
            )
            write_fase1_manifest(
                output_dir=target_dir,
                idml_file=idml_file,
                mapping=mapping,
                legacy_graphics_filter=args.legacy_graphics_filter,
                if_exists_policy=args.if_exists
            )

            processed += 1
            total_pages += int(mapping.get('total_pages', 0))
            print(f"OK: {idml_file.name} -> {mapping.get('total_pages', 0)} paginas")
        except Exception as e:
            failed += 1
            print(f"ERROR: {idml_file.name}: {e}")
            import traceback
            traceback.print_exc()
            if args.if_exists == 'fail' and isinstance(e, FileExistsError):
                break

    print("\n" + "="*70)
    print("RESUMEN FASE 1")
    print("="*70)
    print(f"Procesados: {processed}")
    print(f"Omitidos:   {skipped}")
    print(f"Fallidos:   {failed}")
    print(f"Paginas:    {total_pages}")
    print(f"Raiz salida: {output_root.absolute()}")

    if failed > 0:
        sys.exit(1)


if __name__ == '__main__':
    main()
