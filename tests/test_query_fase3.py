"""
Tests para query_fase3.py.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace


def _load_query_module():
    module_path = Path(__file__).parent.parent / "query_fase3.py"
    spec = importlib.util.spec_from_file_location("query_fase3_module", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False))
            f.write("\n")


def test_query_fase3_filters_and_full_detail(tmp_path):
    query_module = _load_query_module()
    phase3_root = tmp_path / "fase3"

    semantic_rows = [
        {
            "doc_key": "Lote A::module::1130",
            "lote": "Lote A",
            "source_idml": "LoteA.idml",
            "id_modulo": 1130,
            "titulo_seccion": "Modulos escamoteables H204",
            "page_numbers": ["1.1"],
            "tipo_principal": "escamoteable",
            "semantic_tags": ["escamoteable"],
            "semantic_subtypes": [],
            "height_family": "H204",
            "mecanismos": ["corredera"],
            "componentes_principales": ["Costado lateral"],
            "limitaciones": ["Solo para montaje interior"],
            "resumen_constructivo": "escamoteable: demo",
            "search_blob": "escamoteable costado lateral montaje interior",
        },
        {
            "doc_key": "Lote B::module::2210",
            "lote": "Lote B",
            "source_idml": "LoteB.idml",
            "id_modulo": 2210,
            "titulo_seccion": "Muebles altos H78",
            "page_numbers": ["2.2"],
            "tipo_principal": "alto",
            "semantic_tags": ["alto"],
            "semantic_subtypes": [],
            "height_family": "H78",
            "mecanismos": [],
            "componentes_principales": ["Puerta superior"],
            "limitaciones": [],
            "resumen_constructivo": "alto: demo",
            "search_blob": "alto puerta superior",
        },
    ]
    _write_jsonl(phase3_root / "modulos_semanticos.jsonl", semantic_rows)

    _write_json(
        phase3_root / "lookup.json",
        {
            "lookup": {
                "by_id_modulo": {
                    "1130": ["Lote A::module::1130"],
                    "2210": ["Lote B::module::2210"],
                },
                "by_tipo_principal": {
                    "escamoteable": ["Lote A::module::1130"],
                    "alto": ["Lote B::module::2210"],
                },
                "by_semantic_tag": {
                    "escamoteable": ["Lote A::module::1130"],
                    "alto": ["Lote B::module::2210"],
                },
                "by_mecanismo": {
                    "corredera": ["Lote A::module::1130"],
                },
                "by_height_family": {
                    "H204": ["Lote A::module::1130"],
                    "H78": ["Lote B::module::2210"],
                },
                "by_lote": {
                    "Lote A": ["Lote A::module::1130"],
                    "Lote B": ["Lote B::module::2210"],
                },
                "by_source_idml": {
                    "LoteA.idml": ["Lote A::module::1130"],
                    "LoteB.idml": ["Lote B::module::2210"],
                },
                "by_page_number": {
                    "1.1": ["Lote A::module::1130"],
                    "2.2": ["Lote B::module::2210"],
                },
            }
        },
    )

    _write_json(
        phase3_root / "catalogo_global.json",
        {
            "modules": [
                {"doc_key": "Lote A::module::1130", "id_modulo": 1130, "payload": "full-a"},
                {"doc_key": "Lote B::module::2210", "id_modulo": 2210, "payload": "full-b"},
            ]
        },
    )

    data = query_module.load_phase3_data(str(phase3_root))
    args = SimpleNamespace(
        doc_key=None,
        id_modulo=None,
        tipo=None,
        tag="escamoteable",
        mecanismo="corredera",
        height_family="H204",
        lote=None,
        source_idml=None,
        page=None,
        text="costado",
        limit=20,
        format="summary",
    )

    rows = query_module.query_semantic_modules(data, args)
    assert len(rows) == 1
    assert rows[0]["id_modulo"] == 1130

    summary = query_module.build_output(rows, args, data)
    assert "Modulo 1130" in summary
    assert "escamoteable" in summary

    args.format = "full"
    full_output = query_module.build_output(rows, args, data)
    assert full_output == [{"doc_key": "Lote A::module::1130", "id_modulo": 1130, "payload": "full-a"}]
