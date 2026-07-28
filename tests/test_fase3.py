"""
Tests para Fase 3 - consolidacion global de lotes Fase 2.
"""

import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from core.procesaCatalogo_Fase3 import run_fase3


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _build_catalogo_fase2(
    module_id: int,
    lot_idml: str,
    page_number: str,
    referencia: str,
    section_title: str,
    componente: str,
    extra_context: str = "",
    observation: str = "Montaje con guia corredera",
) -> dict:
    return {
        "metadata": {
            "total_modules": 1,
            "total_configurations": 1,
            "total_variantes": 1,
            "total_pages_processed": 1,
            "phase2_version": "1.0.0",
        },
        "sections": [
            {
                "titulo": section_title,
                "plataformas": ["A"],
                "pages": [1],
            }
        ],
        "modules": [
            {
                "id_modulo": module_id,
                "titulo_seccion": section_title,
                "plataformas": ["A"],
                "configuraciones": [
                    {
                        "config_index": 0,
                        "componentes": [componente],
                        "contexto_compartido": [item for item in ["Frente FG..84F", extra_context] if item],
                        "descripcion": "",
                        "texto_clasificado": {
                            "descripcion_base": [componente],
                            "observaciones": [observation],
                        },
                        "codigos_numericos": ["455-8223"],
                        "codigos_numericos_detalle": [
                            {
                                "codigo": "455-8223",
                                "serie": "455",
                                "espesor_cm": 1.3,
                                "id_modulo": 8223,
                            }
                        ],
                        "variantes": [
                            {
                                "referencia": referencia,
                                "ancho_cm": 45,
                                "precios": {"1": 181},
                            }
                        ],
                        "eps_vinculo": "file://SANTOSNAS/demo/1130_00_00_001.eps",
                    }
                ],
                "source": {
                    "pages": [page_number],
                    "source_idml": lot_idml,
                    "module_code_full": "455-8223",
                },
            }
        ],
    }


def _build_contexto_fase2(lot_idml: str, page_number: str, titulo: str) -> dict:
    return {
        "metadata": {
            "total_pages_input": 1,
            "total_info_pages": 1,
            "catalog_info_version": "1.0.0",
        },
        "summary": {
            "by_tipo": {"croquis": 1},
            "by_page_type": {"other": 1},
        },
        "catalog_info": [
            {
                "tipo": "croquis",
                "page_type": "other",
                "titulo": titulo,
                "texto_raw": f"{titulo}\nDetalle tecnico",
                "items": {
                    "text_lines": [],
                    "graphics": [
                        {
                            "basename": "DEMO_00_00_001.eps",
                            "link_uri": "file://SANTOSNAS/demo/DEMO_00_00_001.eps",
                        }
                    ],
                },
                "source": {
                    "source_idml": lot_idml,
                    "page_number": page_number,
                    "global_page_number": 1,
                },
            }
        ],
    }


def _build_empty_catalogo_fase2() -> dict:
    return {
        "metadata": {
            "total_modules": 0,
            "total_configurations": 0,
            "total_variantes": 0,
            "total_pages_processed": 0,
            "phase2_version": "1.0.0",
        },
        "sections": [],
        "modules": [],
    }


def test_run_fase3_builds_global_index(tmp_path):
    input_root = tmp_path / "fase2"
    output_root = tmp_path / "fase3"

    lot_a = input_root / "Lote A"
    lot_b = input_root / "Lote B"
    backup_lot = input_root / "Lote C__backup_20260303_110000"

    _write_json(
        lot_a / "catalogo_fase2.json",
        _build_catalogo_fase2(
            1130,
            "LoteA.idml",
            "1.1",
            "BF 45 84 G",
            "Modulos escamoteables H204",
            "Costado lateral",
            "Apertura escamoteable",
            "Montaje con guia corredera",
        ),
    )
    _write_json(
        lot_a / "catalogo_contexto_fase2.json",
        _build_contexto_fase2("LoteA.idml", "1.5", "Croquis A"),
    )

    _write_json(
        lot_b / "catalogo_fase2.json",
        _build_catalogo_fase2(
            2210,
            "LoteB.idml",
            "2.2",
            "BR 60 78",
            "Muebles altos H78",
            "Puerta superior",
            "",
            "Montaje superior fijo",
        ),
    )
    _write_json(
        lot_b / "catalogo_contexto_fase2.json",
        _build_contexto_fase2("LoteB.idml", "2.7", "Croquis B"),
    )

    # Debe ignorarse por ser backup.
    _write_json(
        backup_lot / "catalogo_fase2.json",
        _build_catalogo_fase2(
            9999,
            "Backup.idml",
            "9.9",
            "SHOULD IGNORE",
            "Backup",
            "Backup",
        ),
    )

    result = run_fase3(str(input_root), str(output_root))

    assert result["metadata"]["total_lotes"] == 2
    assert result["metadata"]["total_modules"] == 2
    assert result["metadata"]["total_context_entries"] == 2

    global_catalog = json.loads((output_root / "catalogo_global.json").read_text(encoding="utf-8"))
    assert len(global_catalog["modules"]) == 2
    assert len(global_catalog["catalog_info"]) == 2

    module_doc_keys = [module["doc_key"] for module in global_catalog["modules"]]
    assert "Lote A::module::1130" in module_doc_keys
    assert "Lote B::module::2210" in module_doc_keys

    modules_index_lines = [
        json.loads(line)
        for line in (output_root / "modulos_index.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(modules_index_lines) == 2
    assert any(row["id_modulo"] == 1130 for row in modules_index_lines)

    semantic_rows = [
        json.loads(line)
        for line in (output_root / "modulos_semanticos.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(semantic_rows) == 2

    escamoteable_row = next(row for row in semantic_rows if row["id_modulo"] == 1130)
    alto_row = next(row for row in semantic_rows if row["id_modulo"] == 2210)

    assert escamoteable_row["tipo_principal"] == "escamoteable"
    assert "escamoteable" in escamoteable_row["semantic_tags"]
    assert "corredera" in escamoteable_row["mecanismos"]
    assert escamoteable_row["height_family"] == "H204"

    assert alto_row["tipo_principal"] == "alto"
    assert "alto" in alto_row["semantic_tags"]
    assert alto_row["height_family"] == "H78"

    lookup = json.loads((output_root / "lookup.json").read_text(encoding="utf-8"))
    lookup_data = lookup["lookup"]

    assert lookup_data["by_id_modulo"]["1130"] == ["Lote A::module::1130"]
    assert lookup_data["by_referencia"]["bf 45 84 g"] == ["Lote A::module::1130"]
    assert lookup_data["by_numeric_code"]["455-8223"] == ["Lote A::module::1130", "Lote B::module::2210"]
    assert lookup_data["by_serie"]["455"] == ["Lote A::module::1130", "Lote B::module::2210"]
    assert lookup_data["by_context_tipo"]["croquis"] == [
        "Lote A::context::1.5",
        "Lote B::context::2.7",
    ]
    assert lookup_data["by_semantic_tag"]["escamoteable"] == ["Lote A::module::1130"]
    assert lookup_data["by_tipo_principal"]["alto"] == ["Lote B::module::2210"]
    assert lookup_data["by_mecanismo"]["corredera"] == ["Lote A::module::1130"]
    assert lookup_data["by_height_family"]["H204"] == ["Lote A::module::1130"]


def test_run_fase3_tags_dossier_context_as_collection_presentation(tmp_path):
    input_root = tmp_path / "fase2"
    output_root = tmp_path / "fase3"

    dossier_lot = input_root / "Dossier_Coleccion2025"

    _write_json(
        dossier_lot / "catalogo_fase2.json",
        _build_empty_catalogo_fase2(),
    )
    _write_json(
        dossier_lot / "catalogo_contexto_fase2.json",
        _build_contexto_fase2("Dossier_Coleccion2025.idml", "30", "Cambios Variantes"),
    )

    result = run_fase3(str(input_root), str(output_root))

    assert result["metadata"]["total_lotes"] == 1
    assert result["metadata"]["total_context_entries"] == 1

    global_catalog = json.loads((output_root / "catalogo_global.json").read_text(encoding="utf-8"))
    context_entry = global_catalog["catalog_info"][0]
    annotation = context_entry["context_annotation"]

    assert annotation["scope"] == "presentacion_coleccion"
    assert annotation["collection"] == "coleccion_2025"
    assert annotation["source_kind"] == "dossier"

    context_rows = [
        json.loads(line)
        for line in (output_root / "contexto_index.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert context_rows[0]["context_scope"] == "presentacion_coleccion"
    assert context_rows[0]["context_collection"] == "coleccion_2025"
    assert context_rows[0]["context_source_kind"] == "dossier"

    lookup = json.loads((output_root / "lookup.json").read_text(encoding="utf-8"))
    lookup_data = lookup["lookup"]
    assert lookup_data["by_context_scope"]["presentacion_coleccion"] == [
        "Dossier_Coleccion2025::context::30"
    ]
    assert lookup_data["by_context_collection"]["coleccion_2025"] == [
        "Dossier_Coleccion2025::context::30"
    ]
