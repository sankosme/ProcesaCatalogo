"""
Runner CLI para Fase 3: consolidacion global de lotes Fase 2.

Uso:
    python run_fase3.py
    python run_fase3.py --input-dir output/fase2 --output-dir output/fase3
"""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent / "src"))

from core.procesaCatalogo_Fase3 import run_fase3


def prepare_output_dir(target_dir: Path, if_exists: str) -> str:
    if not target_dir.exists():
        target_dir.mkdir(parents=True, exist_ok=True)
        return "ready"

    if if_exists == "skip":
        return "skip"
    if if_exists == "fail":
        raise FileExistsError(f"Directorio de salida ya existe: {target_dir}")
    if if_exists == "overwrite":
        shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        return "ready"
    if if_exists == "backup":
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = target_dir.parent / f"{target_dir.name}__backup_{ts}"
        suffix = 2
        while backup_dir.exists():
            backup_dir = target_dir.parent / f"{target_dir.name}__backup_{ts}_{suffix}"
            suffix += 1
        target_dir.rename(backup_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        return "ready"
    raise ValueError(f"Politica --if-exists no soportada: {if_exists}")


def write_fase3_manifest(output_dir: Path, input_dir: Path, result: dict, if_exists_policy: str) -> None:
    metadata = result.get("metadata", {}) or {}
    manifest = {
        "phase": "fase3",
        "generated_at": datetime.now().isoformat(),
        "input_dir": str(input_dir.resolve()),
        "output_dir": str(output_dir.resolve()),
        "if_exists_policy": if_exists_policy,
        "stats": {
            "total_lotes": metadata.get("total_lotes", 0),
            "total_sections": metadata.get("total_sections", 0),
            "total_modules": metadata.get("total_modules", 0),
            "total_configurations": metadata.get("total_configurations", 0),
            "total_variantes": metadata.get("total_variantes", 0),
            "total_context_entries": metadata.get("total_context_entries", 0),
            "total_semantic_modules": metadata.get("total_semantic_modules", 0),
        },
        "files": {
            "catalog": "catalogo_global.json",
            "modules_index": "modulos_index.jsonl",
            "context_index": "contexto_index.jsonl",
            "semantic_modules": "modulos_semanticos.jsonl",
            "lookup": "lookup.json",
        },
    }
    with open(output_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fase 3: consolidacion global de lotes Fase 2"
    )
    parser.add_argument(
        "--input-dir",
        default="output/fase2",
        help="Directorio raiz con lotes Fase 2 (default: output/fase2)",
    )
    parser.add_argument(
        "--output-dir",
        default="output/fase3",
        help="Directorio destino del indice global (default: output/fase3)",
    )
    parser.add_argument(
        "--if-exists",
        choices=["fail", "overwrite", "skip", "backup"],
        default="fail",
        help="Politica si la carpeta destino ya existe (default: fail)",
    )

    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)

    if not input_dir.exists():
        print(f"ERROR: Directorio de entrada no existe: {input_dir}")
        sys.exit(1)

    try:
        state = prepare_output_dir(output_dir, args.if_exists)
    except Exception as exc:
        print(f"ERROR preparando salida: {exc}")
        sys.exit(1)

    if state == "skip":
        print(f"SKIP: {output_dir}")
        return

    print("=" * 60)
    print("FASE 3 - INDICE GLOBAL")
    print("=" * 60)
    print(f"Input root:  {input_dir}")
    print(f"Output dir:  {output_dir}")
    print(f"If exists:   {args.if_exists}")

    try:
        result = run_fase3(str(input_dir), str(output_dir))
        write_fase3_manifest(output_dir, input_dir, result, args.if_exists)
    except Exception as exc:
        print(f"ERROR durante consolidacion: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    metadata = result.get("metadata", {}) or {}
    print()
    print(f"OK: Lotes consolidados: {metadata.get('total_lotes', 0)}")
    print(f"OK: Secciones:          {metadata.get('total_sections', 0)}")
    print(f"OK: Modulos:            {metadata.get('total_modules', 0)}")
    print(f"OK: Configuraciones:    {metadata.get('total_configurations', 0)}")
    print(f"OK: Variantes:          {metadata.get('total_variantes', 0)}")
    print(f"OK: Contexto:           {metadata.get('total_context_entries', 0)}")
    print(f"OK: Vista semantica:    {metadata.get('total_semantic_modules', 0)}")
    print(f"OK: Catalogo global:    {output_dir / 'catalogo_global.json'}")
    print(f"OK: Indice modulos:     {output_dir / 'modulos_index.jsonl'}")
    print(f"OK: Indice contexto:    {output_dir / 'contexto_index.jsonl'}")
    print(f"OK: Vista semantica:    {output_dir / 'modulos_semanticos.jsonl'}")
    print(f"OK: Lookup:             {output_dir / 'lookup.json'}")
    print(f"OK: Manifest:           {output_dir / 'manifest.json'}")


if __name__ == "__main__":
    main()
