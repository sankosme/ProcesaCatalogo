"""
Tests para catalogo_wrapper.py.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def _load_module():
    module_path = Path(__file__).parent.parent / "catalogo_wrapper.py"
    spec = importlib.util.spec_from_file_location("catalogo_wrapper_module", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False))
            f.write("\n")


def _build_kb(root: Path) -> None:
    _write_jsonl(
        root / "modulos.jsonl",
        [
            {
                "doc_key": "Lote A::module::1115",
                "lote": "Lote A",
                "source_idml": "LoteA.idml",
                "id_modulo": 1115,
                "tipo_principal": "bajo",
                "semantic_tags": ["bajo", "gavetero"],
                "semantic_subtypes": ["portafregadero"],
                "height_family": "H84",
                "mecanismos": ["gaveta"],
                "componentes_principales": ["Bajo portafregadero sin cubos"],
                "frentes": ["Frente FG..84F"],
                "limitaciones": ["No disponible en ancho 90"],
                "page_numbers": ["1.20"],
                "titulo_seccion": "Portafregaderos H84",
            },
            {
                "doc_key": "Lote B::module::2970",
                "lote": "Lote B",
                "source_idml": "LoteB.idml",
                "id_modulo": 2970,
                "tipo_principal": "escamoteable",
                "semantic_tags": ["escamoteable"],
                "height_family": "H204",
                "mecanismos": ["escamoteable"],
                "componentes_principales": ["Sistema de puertas escamoteables"],
                "frentes": [],
                "limitaciones": [],
                "page_numbers": ["2.10"],
                "titulo_seccion": "Escamoteables",
            },
        ],
    )
    _write_jsonl(
        root / "referencias.jsonl",
        [
            {
                "doc_key": "Lote A::module::1115",
                "lote": "Lote A",
                "source_idml": "LoteA.idml",
                "id_modulo": 1115,
                "referencia": "BF 45 84 GSC",
                "referencia_normalizada": "BF 45 84 GSC",
                "componentes": ["Bajo portafregadero sin cubos"],
                "page_numbers": ["1.20"],
            }
        ],
    )
    _write_jsonl(
        root / "componentes.jsonl",
        [
            {
                "doc_key": "Lote A::module::1115",
                "lote": "Lote A",
                "id_modulo": 1115,
                "tipo": "gaveta",
                "cantidad": 1,
                "texto": "1 Gaveta H84",
                "page_numbers": ["1.20"],
            }
        ],
    )
    _write_jsonl(
        root / "variantes.jsonl",
        [
            {
                "codigo": "62",
                "aliases": ["V-62"],
                "descripcion_candidatos": ["Variante demo"],
                "fuentes": [
                    {
                        "lote": "14.Variantes",
                        "source_idml": "14.Variantes.idml",
                        "page_number": "14.6",
                    }
                ],
                "mentions_count": 1,
            }
        ],
    )
    _write_jsonl(
        root / "contextos_catalogo.jsonl",
        [
            {
                "doc_key": "0.1::context::0.10",
                "lote": "0.1",
                "source_idml": "0.1.idml",
                "tipo": "limitaciones",
                "titulo": "Caracteristicas tecnicas",
                "page_number": "0.10",
                "search_text": "limitaciones generales de frentes y medidas",
            },
            {
                "doc_key": "0.2::context::0.20",
                "lote": "0.2",
                "source_idml": "0.2.idml",
                "tipo": "series_colores",
                "titulo": "Series",
                "page_number": "0.20",
                "search_text": "series colores plataforma",
            },
        ],
    )


def test_search_modulos_returns_json_contract(tmp_path):
    wrapper = _load_module()
    kb_root = tmp_path / "kb"
    _build_kb(kb_root)

    args = wrapper.parse_args(
        [
            "search",
            "--kb-root",
            str(kb_root),
            "--fase3-root",
            str(tmp_path / "fase3"),
            "--dataset",
            "modulos",
            "--text",
            "portafregadero",
        ]
    )
    response = args.func(args)

    assert response["ok"] is True
    assert response["command"] == "search"
    assert response["count"] == 1
    assert response["sources_used"] == ["kb_normalizada"]
    assert response["results"][0]["dataset"] == "modulos"
    assert response["results"][0]["doc_key"] == "Lote A::module::1115"


def test_lookup_referencia_and_get_doc_key(tmp_path):
    wrapper = _load_module()
    kb_root = tmp_path / "kb"
    _build_kb(kb_root)

    lookup_args = wrapper.parse_args(
        [
            "lookup",
            "--kb-root",
            str(kb_root),
            "--fase3-root",
            str(tmp_path / "fase3"),
            "--kind",
            "referencia",
            "--value",
            "BF4584GSC",
        ]
    )
    lookup_response = lookup_args.func(lookup_args)
    assert lookup_response["count"] == 1
    assert lookup_response["results"][0]["record"]["id_modulo"] == 1115

    get_args = wrapper.parse_args(
        [
            "get",
            "--kb-root",
            str(kb_root),
            "--fase3-root",
            str(tmp_path / "fase3"),
            "--doc-key",
            "Lote A::module::1115",
        ]
    )
    get_response = get_args.func(get_args)
    assert get_response["count"] == 3
    assert {result["dataset"] for result in get_response["results"]} == {
        "modulos",
        "referencias",
        "componentes",
    }


def test_topic_variantes_and_sql_warning(tmp_path):
    wrapper = _load_module()
    kb_root = tmp_path / "kb"
    _build_kb(kb_root)

    args = wrapper.parse_args(
        [
            "topic",
            "--kb-root",
            str(kb_root),
            "--fase3-root",
            str(tmp_path / "fase3"),
            "--name",
            "variantes",
            "--text",
            "V-62",
            "--include-sql",
        ]
    )
    response = args.func(args)

    assert response["ok"] is True
    assert response["count"] == 1
    assert response["results"][0]["dataset"] == "variantes"
    assert "sql_not_available_in_v1" in response["warnings"]


def test_no_results_is_success(tmp_path):
    wrapper = _load_module()
    kb_root = tmp_path / "kb"
    _build_kb(kb_root)

    args = wrapper.parse_args(
        [
            "search",
            "--kb-root",
            str(kb_root),
            "--fase3-root",
            str(tmp_path / "fase3"),
            "--dataset",
            "modulos",
            "--text",
            "no existe",
        ]
    )
    response = args.func(args)

    assert response["ok"] is True
    assert response["count"] == 0
    assert response["results"] == []
