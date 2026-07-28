import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from core.catalog_info_processors import build_catalog_info_entry, classify_catalog_info_type


def test_classify_series_colores_page():
    paragraphs = [
        {"text": "Series FINE", "paragraph_style": "ParagraphStyle/Enc_14"},
        {"text": "Color principal", "paragraph_style": "ParagraphStyle/Txt_10_Izq"},
        {"text": "GP 1", "paragraph_style": "ParagraphStyle/Txt_8_Izq"},
        {"text": "110 Blanco Innsbruck", "paragraph_style": "ParagraphStyle/Txt_7_Izq"},
    ]
    page_type = classify_catalog_info_type(paragraphs, graphics=[])
    assert page_type == "series_colores"


def test_build_series_colores_includes_eps_refs():
    page_data = {
        "page_number": "0.36",
        "global_page_number": 33,
        "source_idml": "0.2.Plataforma+series 2024-12-17 ES.idml",
        "text": {
            "raw": "Series FINE\nColor principal\nGP 1\n110 Blanco Innsbruck\n147 Roble Natural H",
            "paragraphs": [
                {"text": "Series FINE", "paragraph_style": "ParagraphStyle/Enc_14", "x_pos": 0, "y_pos": 0},
                {"text": "Color principal", "paragraph_style": "ParagraphStyle/Txt_10_Izq", "x_pos": 0, "y_pos": 10},
                {"text": "A110\u2028B110\u2028Frente de grosor 1,3 cm canteado 4 lados.", "paragraph_style": "ParagraphStyle/Txt_8_Izq", "x_pos": 0, "y_pos": 15},
                {"text": "GP 1", "paragraph_style": "ParagraphStyle/Txt_8_Izq", "x_pos": 0, "y_pos": 20},
                {"text": "GP 2", "paragraph_style": "ParagraphStyle/Txt_8_Izq", "x_pos": 0, "y_pos": 60},
                {"text": "110 Blanco Innsbruck", "paragraph_style": "ParagraphStyle/Txt_7_Izq", "x_pos": 10, "y_pos": 30},
                {"text": "147 Roble Natural H", "paragraph_style": "ParagraphStyle/Txt_7_Izq", "x_pos": 10, "y_pos": 70},
            ],
        },
        "graphics": [
            {
                "link_uri": "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/1/11/110_00_00_001.eps",
                "element_type": "Rectangle",
                "assigned_page": "36",
                "item_rect": [0, 0, 1, 1],
            },
            {
                "link_uri": "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/1/14/147_00_00_001.eps",
                "element_type": "Rectangle",
                "assigned_page": "36",
                "item_rect": [0, 0, 1, 1],
            },
        ],
    }

    entry = build_catalog_info_entry(page_data, page_type="other")

    assert entry["tipo"] == "series_colores"
    assert entry["hints"]["is_series_colores"] is True

    series_block = entry["items"]["series_colores"]
    assert series_block is not None
    assert series_block["series_codes"] == ["A110", "B110"]
    assert "Frente de grosor 1,3 cm canteado 4 lados." in series_block["descripcion_serie"]

    colors = {row["codigo_color"]: row for row in series_block["colores"]}
    assert colors["110"]["grupo_precio"] == "GP 1"
    assert colors["110"]["has_eps"] is True
    assert colors["110"]["eps_refs"][0]["basename"] == "110_00_00_001.eps"
    assert colors["147"]["orientacion"] == "horizontal"
    assert colors["147"]["grupo_precio"] == "GP 2"

    graphics = entry["items"]["graphics"]
    assert graphics[0]["is_eps"] is True
    assert graphics[0]["eps_code"] == "110"


def test_classify_matriz_series_plataforma_page():
    paragraphs = [
        {"text": "Matriz de series por plataforma", "paragraph_style": "ParagraphStyle/Enc_14"},
        {
            "text": "FINE\t1,3\tA110\tB110\tD111\tE110\t-\t",
            "paragraph_style": "ParagraphStyle/Txt_8_Izq_Matriz_series",
        },
    ]
    page_type = classify_catalog_info_type(paragraphs, graphics=[])
    assert page_type == "matriz_series_plataforma"


def test_build_matriz_series_plataforma_data():
    page_data = {
        "page_number": "0.54",
        "global_page_number": 51,
        "source_idml": "0.2.Plataforma+series 2024-12-17 ES.idml",
        "text": {
            "raw": "Matriz de series por plataforma",
            "paragraphs": [
                {"text": "Matriz de series por plataforma", "paragraph_style": "ParagraphStyle/Enc_14"},
                {
                    "text": (
                        "Plataformas\n"
                        "Series\tfrente\tA\tB\tD\tE\tF\n"
                        "FINE\t1,3\tA110\tB110\tD111\tE110\t-\t\n"
                        "ELEA\t1,8\tA510\t-\tD511\tE510\tF510\t\n"
                    ),
                    "paragraph_style": "ParagraphStyle/Txt_8_Izq_Matriz_series",
                },
            ],
        },
        "graphics": [],
    }

    entry = build_catalog_info_entry(page_data, page_type="other")
    assert entry["tipo"] == "matriz_series_plataforma"
    assert entry["hints"]["is_matriz_series_plataforma"] is True

    matrix = entry["items"]["matriz_series_plataforma"]
    assert matrix is not None
    assert matrix["platforms"] == ["A", "B", "D", "E", "F"]
    assert len(matrix["rows"]) == 2

    fine = matrix["rows"][0]
    assert fine["serie"] == "FINE"
    assert fine["grosor_frente_cm"] == 1.3
    assert fine["plataformas"]["A"]["codigo_serie"] == "A110"
    assert fine["plataformas"]["F"]["codigo_serie"] is None
    assert fine["active_platforms"] == ["A", "B", "D", "E"]

    elea = matrix["rows"][1]
    assert elea["plataformas"]["B"]["disponible"] is False
    assert elea["plataformas"]["F"]["codigo_serie"] == "F510"


def test_classify_equivalencia_colores_page():
    paragraphs = [
        {"text": "Equivalencia de colores", "paragraph_style": "ParagraphStyle/Enc_14"},
        {"text": "Unicolores", "paragraph_style": "ParagraphStyle/Txt_10_Izq"},
        {"text": "110 Blanco Innsbruck\n880 Blanco SM", "paragraph_style": "ParagraphStyle/Txt_7_Izq"},
    ]
    page_type = classify_catalog_info_type(paragraphs, graphics=[])
    assert page_type == "equivalencia_colores"


def test_build_equivalencia_colores_data():
    page_data = {
        "page_number": "0.55",
        "global_page_number": 52,
        "source_idml": "0.2.Plataforma+series 2024-12-17 ES.idml",
        "text": {
            "raw": "Equivalencia de colores",
            "paragraphs": [
                {"text": "Equivalencia de colores", "paragraph_style": "ParagraphStyle/Enc_14"},
                {"text": "Unicolores", "paragraph_style": "ParagraphStyle/Txt_10_Izq", "x_pos": 100, "y_pos": -300},
                {
                    "text": "110 Blanco Innsbruck\u2028130 Blanco Sapporo Seda\u2028880 Blanco SM",
                    "paragraph_style": "ParagraphStyle/Txt_7_Izq",
                    "x_pos": 100,
                    "y_pos": -190,
                },
                {
                    "text": "122 Blanco Perla\u2028832 SM - 332 HG Blanco Perla",
                    "paragraph_style": "ParagraphStyle/Txt_7_Izq",
                    "x_pos": 200,
                    "y_pos": -190,
                },
                {"text": "Maderas", "paragraph_style": "ParagraphStyle/Txt_10_Izq", "x_pos": 100, "y_pos": 120},
                {
                    "text": "140 / 141 Nogal Tierra\u2028456 / 457 Nogal Americano",
                    "paragraph_style": "ParagraphStyle/Txt_7_Izq",
                    "x_pos": 100,
                    "y_pos": 240,
                },
            ],
        },
        "graphics": [
            {
                "link_uri": "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/1/11/110-EQUIV_00_00_001.eps",
                "element_type": "Rectangle",
                "assigned_page": "55",
                "item_rect": [100, -260, 190, -200],
            },
            {
                "link_uri": "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/1/14/140-EQUIV_00_00_001.eps",
                "element_type": "Rectangle",
                "assigned_page": "55",
                "item_rect": [100, 130, 190, 220],
            },
        ],
    }

    entry = build_catalog_info_entry(page_data, page_type="other")
    assert entry["tipo"] == "equivalencia_colores"
    assert entry["hints"]["is_equivalencia_colores"] is True

    eq = entry["items"]["equivalencia_colores"]
    assert eq is not None
    assert eq["sections"] == ["Unicolores", "Maderas"]
    assert len(eq["entries"]) == 3

    first = eq["entries"][0]
    assert first["section"] == "Unicolores"
    assert first["swatch_ref"]["eps_code"] == "110-EQUIV"
    assert first["parsed_lines"][0]["codigo"] == "110"

    second = eq["entries"][1]
    sm_hg = [line for line in second["parsed_lines"] if line["line_type"] == "equivalencia_sm_hg"][0]
    assert sm_hg["codigo_sm"] == "832"
    assert sm_hg["codigo_hg"] == "332"

    third = eq["entries"][2]
    assert third["section"] == "Maderas"
    par = [line for line in third["parsed_lines"] if line["line_type"] == "equivalencia_par"][0]
    assert par["codigos"] == ["140", "141"]


def test_classify_pagina_blanca():
    paragraphs = [
        {"text": "0.60", "paragraph_style": "ParagraphStyle/Txt_7_Izq"},
        {"text": "2025", "paragraph_style": "ParagraphStyle/Txt_7_Der"},
    ]
    page_type = classify_catalog_info_type(paragraphs, graphics=[])
    assert page_type == "pagina_blanca"


def test_build_ficha_plataforma_data():
    page_data = {
        "page_number": "0.2",
        "global_page_number": 58,
        "source_idml": "0.2.Plataforma+series 2024-12-17 ES.idml",
        "text": {
            "raw": "Plataforma A",
            "paragraphs": [
                {"text": "Plataforma A", "paragraph_style": "ParagraphStyle/Enc_14"},
                {"text": "Series disponibles", "paragraph_style": "ParagraphStyle/Txt_10_Izq"},
                {"text": "A110\u2028A120\u2028A510", "paragraph_style": "ParagraphStyle/Txt_8_Izq"},
                {"text": "Descripción", "paragraph_style": "ParagraphStyle/Txt_10_Izq_Interlineado_9"},
                {
                    "text": (
                        "Plataforma original, frentes con tiradores.\u2028"
                        "Ver incrementos tiradores en págs. 0.7 a 0.12."
                    ),
                    "paragraph_style": "ParagraphStyle/Txt_8_Izq",
                },
            ],
        },
        "graphics": [
            {
                "link_uri": "file://SANTOSNAS/Producto/MAQUETACION_FURNIPRINT/Pictures/SANTOS/EPS/P/PL/PLATA-SERIES_00_00_001.eps",
                "element_type": "Rectangle",
                "assigned_page": "2",
                "item_rect": [0, 0, 10, 10],
            }
        ],
    }

    entry = build_catalog_info_entry(page_data, page_type="other")
    assert entry["tipo"] == "ficha_plataforma"
    assert entry["hints"]["is_ficha_plataforma"] is True

    ficha = entry["items"]["ficha_plataforma"]
    assert ficha is not None
    assert ficha["plataforma"] == "A"
    assert ficha["series_disponibles"] == ["A110", "A120", "A510"]
    assert "Plataforma original, frentes con tiradores." in ficha["description_lines"]
    assert ficha["hero_graphics"][0]["basename"] == "PLATA-SERIES_00_00_001.eps"
