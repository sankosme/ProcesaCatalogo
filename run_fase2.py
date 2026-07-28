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
import json
import shutil
from pathlib import Path
from datetime import datetime

# Añadir src al path para imports
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from core.procesaCatalogo_Fase2 import run_fase2
from core.fase2_qa import generate_qa_report, print_qa_summary


INVALID_DIR_CHARS = '<>:"/\\|?*'


def is_backup_name(name: str) -> bool:
    """Detecta si un nombre corresponde a carpeta/archivo de backup."""
    return "__backup_" in str(name).lower()


def safe_dir_name(name: str) -> str:
    sanitized = ''.join('_' if ch in INVALID_DIR_CHARS else ch for ch in str(name))
    sanitized = sanitized.strip().strip('.')
    return sanitized or "lote_fase2"


def prepare_output_dir(target_dir: Path, if_exists: str) -> str:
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


def discover_fase1_jobs(input_dir: Path, source_folder: str | None) -> list[tuple[str, Path]]:
    """
    Descubre lotes de entrada:
    - nuevo esquema: input_dir/<idml_name>/page_*.json
    - compat legacy: input_dir/page_*.json
    """
    if source_folder:
        selected = input_dir / source_folder
        if is_backup_name(selected.name):
            raise ValueError(f"La carpeta seleccionada es backup y se excluye del proceso: {selected.name}")
        if not selected.exists() or not selected.is_dir():
            raise FileNotFoundError(f"No existe carpeta de lote: {selected}")
        if not (selected / 'page_mapping_idml.json').exists():
            raise ValueError(f"La carpeta no parece salida de Fase 1: {selected}")
        return [(selected.name, selected)]

    if (input_dir / 'page_mapping_idml.json').exists():
        if is_backup_name(input_dir.name):
            return []
        return [(safe_dir_name(input_dir.name), input_dir)]

    jobs = []
    for child in sorted(input_dir.iterdir()):
        if is_backup_name(child.name):
            continue
        if child.is_dir() and (child / 'page_mapping_idml.json').exists():
            jobs.append((child.name, child))
    return jobs


def read_source_idml_from_mapping(job_input_dir: Path) -> str | None:
    mapping_path = job_input_dir / 'page_mapping_idml.json'
    if not mapping_path.exists():
        return None
    try:
        with open(mapping_path, 'r', encoding='utf-8') as f:
            mapping = json.load(f)
        pages = mapping.get('pages', [])
        if pages:
            return pages[0].get('source_idml')
    except Exception:
        return None
    return None


def write_fase2_manifest(
    output_dir: Path,
    input_dir: Path,
    source_idml: str | None,
    output_data: dict,
    warnings: list[str],
    qa_status: str,
    if_exists_policy: str
) -> None:
    manifest = {
        'phase': 'fase2',
        'generated_at': datetime.now().isoformat(),
        'input_dir': str(input_dir.resolve()),
        'output_dir': str(output_dir.resolve()),
        'source_idml': source_idml,
        'if_exists_policy': if_exists_policy,
        'stats': {
            'total_modules': output_data.get('metadata', {}).get('total_modules', 0),
            'total_configurations': output_data.get('metadata', {}).get('total_configurations', 0),
            'total_variantes': output_data.get('metadata', {}).get('total_variantes', 0),
            'total_pages_processed': output_data.get('metadata', {}).get('total_pages_processed', 0),
            'warnings_total': len(warnings),
            'qa_status': qa_status,
        },
        'files': {
            'modules': 'catalogo_fase2.json',
            'context': 'catalogo_contexto_fase2.json',
            'qa_report': 'fase2_qa_report.json',
        }
    }
    with open(output_dir / 'manifest.json', 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(
        description='Fase 2: extracción semántica por lote desde salidas de Fase 1'
    )
    parser.add_argument(
        '--input-dir',
        default='output/fase1',
        help='Directorio raíz de entradas de Fase 1 (default: output/fase1)'
    )
    parser.add_argument(
        '--output-dir',
        default='output/fase2',
        help='Directorio raíz de salida Fase 2 (default: output/fase2)'
    )
    parser.add_argument(
        '--report-dir',
        default=None,
        help='Opcional: copia adicional de QA por lote en este directorio'
    )
    parser.add_argument(
        '--source-folder',
        default=None,
        help='Procesar solo una carpeta de lote dentro de --input-dir'
    )
    parser.add_argument(
        '--if-exists',
        choices=['fail', 'overwrite', 'skip', 'backup'],
        default='fail',
        help='Politica si la carpeta destino del lote ya existe (default: fail)'
    )
    
    args = parser.parse_args()
    
    input_dir = Path(args.input_dir)
    output_root = Path(args.output_dir)
    report_root = Path(args.report_dir) if args.report_dir else None
    
    # Validar input
    if not input_dir.exists():
        print(f"ERROR: Directorio de entrada no existe: {input_dir}")
        sys.exit(1)
    
    output_root.mkdir(parents=True, exist_ok=True)
    if report_root:
        report_root.mkdir(parents=True, exist_ok=True)

    try:
        jobs = discover_fase1_jobs(input_dir, args.source_folder)
    except Exception as e:
        print(f"ERROR detectando lotes de Fase 1: {e}")
        sys.exit(1)

    if not jobs:
        print(f"ERROR: No se encontraron lotes de Fase 1 en {input_dir}")
        print("Se espera: <input-dir>/<nombre_idml>/page_*.json + page_mapping_idml.json")
        sys.exit(1)
    
    print("="*60)
    print("FASE 2 - EXTRACCIÓN SEMÁNTICA")
    print("="*60)
    print(f"Input root:  {input_dir}")
    print(f"Output root: {output_root}")
    print(f"Lotes:       {len(jobs)}")
    print(f"If exists:   {args.if_exists}")
    if report_root:
        print(f"QA copia:    {report_root}")
    print()

    processed = 0
    skipped = 0
    failed = 0

    for job_name, job_input_dir in jobs:
        target_dir = output_root / safe_dir_name(job_name)
        try:
            state = prepare_output_dir(target_dir, args.if_exists)
            if state == 'skip':
                print(f"SKIP: {job_name} -> {target_dir}")
                skipped += 1
                continue
        except Exception as e:
            print(f"ERROR preparando salida para {job_name}: {e}")
            failed += 1
            if args.if_exists == 'fail':
                break
            continue

        output_file = target_dir / 'catalogo_fase2.json'
        context_file = target_dir / 'catalogo_contexto_fase2.json'
        qa_file = target_dir / 'fase2_qa_report.json'

        print(f"\n--- Lote Fase2: {job_name}")
        print(f"Input:   {job_input_dir}")
        print(f"Output:  {target_dir}")

        try:
            output_data, warnings = run_fase2(
                str(job_input_dir),
                str(output_file),
                str(context_file)
            )
            print(f"OK: Modulos extraidos: {output_data['metadata']['total_modules']}")
            print(f"OK: Configuraciones: {output_data['metadata']['total_configurations']}")
            print(f"OK: Variantes: {output_data['metadata']['total_variantes']}")
            print(f"OK: Salida guardada: {output_file}")
            print(f"OK: Contexto catalogo guardado: {context_file}")
        except Exception as e:
            print(f"ERROR durante extracción ({job_name}): {e}")
            import traceback
            traceback.print_exc()
            failed += 1
            continue

        try:
            qa_report = generate_qa_report(output_data, warnings, str(qa_file))
            print(f"OK: Informe QA guardado: {qa_file}")
            print_qa_summary(qa_report)

            if report_root:
                qa_copy = report_root / f"{safe_dir_name(job_name)}__fase2_qa_report.json"
                shutil.copy2(qa_file, qa_copy)

            source_idml = read_source_idml_from_mapping(job_input_dir)
            write_fase2_manifest(
                output_dir=target_dir,
                input_dir=job_input_dir,
                source_idml=source_idml,
                output_data=output_data,
                warnings=warnings,
                qa_status=qa_report.get('status', 'UNKNOWN'),
                if_exists_policy=args.if_exists
            )
        except Exception as e:
            print(f"ERROR generando QA/manifest ({job_name}): {e}")
            import traceback
            traceback.print_exc()
            failed += 1
            continue

        processed += 1
        if qa_report.get('status') == 'ERROR':
            failed += 1

    print("\n" + "="*60)
    print("RESUMEN FASE 2")
    print("="*60)
    print(f"Procesados: {processed}")
    print(f"Omitidos:   {skipped}")
    print(f"Fallidos:   {failed}")
    print(f"Output root: {output_root}")

    if failed > 0:
        sys.exit(1)


if __name__ == '__main__':
    main()
