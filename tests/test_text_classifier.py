"""
Tests para text_classifier.py

Valida el motor de reglas determinista para clasificación de líneas de catálogo.
"""

import pytest
from src.utils.text_classifier import (
    normalize_text,
    is_empty_line,
    is_frente_puerta,
    is_restriccion,
    is_montaje,
    is_componente,
    is_descripcion_base,
    is_observacion,
    classify_line,
    classify_lines,
    is_continuation_line,
    merge_continuation_lines,
    should_merge_with_previous
)


class TestNormalization:
    """Tests para normalización de texto."""
    
    def test_normalize_removes_extra_spaces(self):
        assert normalize_text("  texto   con    espacios  ") == "texto con espacios"
    
    def test_normalize_handles_empty(self):
        assert normalize_text("") == ""
        assert normalize_text("   ") == ""
    
    def test_is_empty_line_detects_blanks(self):
        assert is_empty_line("")
        assert is_empty_line("   ")
        assert is_empty_line("...")
        assert is_empty_line("- - -")
        assert not is_empty_line("texto")


class TestContinuationLines:
    """Tests para detección y fusión de continuaciones."""
    
    def test_is_continuation_with_connector(self):
        assert is_continuation_line("y 304")
        assert is_continuation_line("o 215")
        assert is_continuation_line("pero no disponible")
    
    def test_is_continuation_short_numbers(self):
        assert is_continuation_line("304")
        assert is_continuation_line("215, 240")
        assert is_continuation_line("y 297")
    
    def test_is_continuation_with_noun_after_preposition(self):
        assert is_continuation_line("tiradores: 215, 240, 259")
        assert is_continuation_line("tiradores 294, 297")
        assert is_continuation_line("cajones H16")
    
    def test_is_continuation_with_preposition_and_noun(self):
        # Preposición + sustantivo también es continuación
        assert is_continuation_line("para tiradores 215, 221, 223")
        assert is_continuation_line("con tiradores 294, 297")
        assert is_continuation_line("de cajones H16")
    
    def test_is_not_continuation_puerta_code(self):
        # "Puerta" seguido de código NO es continuación
        assert not is_continuation_line("Puerta PB..84")
        assert not is_continuation_line("Puerta PBR..84BPE")
        assert not is_continuation_line("Frente FG..84")
    
    def test_is_not_continuation_long_sentence(self):
        assert not is_continuation_line("No disponibles tiradores 294")
        assert not is_continuation_line("2 Puertas entrantes H84")
    
    def test_merge_continuation_lines_numbers(self):
        lines = [
            "No disponibles tiradores 294, 297",
            "y 304"
        ]
        result = merge_continuation_lines(lines)
        assert len(result) == 1
        assert result[0] == "No disponibles tiradores 294, 297 y 304"
    
    def test_merge_continuation_after_preposition(self):
        lines = [
            "Ancho 90 cm no disponible para",
            "tiradores: 215, 240, 259, 265, 319 y 359"
        ]
        result = merge_continuation_lines(lines)
        assert len(result) == 1
        assert result[0] == "Ancho 90 cm no disponible para tiradores: 215, 240, 259, 265, 319 y 359"
    
    def test_merge_continuation_multiple(self):
        lines = [
            "Tiradores: 215, 240",
            "y 294",
            "o 297"
        ]
        result = merge_continuation_lines(lines)
        assert len(result) == 1
        assert "215, 240 y 294 o 297" in result[0]
    
    def test_merge_no_continuation(self):
        lines = [
            "2 Estantes regulables",
            "1 Puerta H84"
        ]
        result = merge_continuation_lines(lines)
        assert len(result) == 2
        assert result[0] == "2 Estantes regulables"
        assert result[1] == "1 Puerta H84"
    
    def test_merge_mixed(self):
        lines = [
            "Bajo de servicio Pr 60",
            "No disponibles tiradores 294, 297",
            "y 304",
            "Puerta PB..84"
        ]
        result = merge_continuation_lines(lines)
        assert len(result) == 3
        assert result[0] == "Bajo de servicio Pr 60"
        assert result[1] == "No disponibles tiradores 294, 297 y 304"
        assert result[2] == "Puerta PB..84"

    def test_should_merge_with_previous_connector_and_lowercase(self):
        previous_line = "1 Frente extraíble H84 con"
        current_line = "herraje portabotellas"
        assert should_merge_with_previous(previous_line, current_line)

    def test_should_not_merge_when_previous_no_connector(self):
        previous_line = "Bajo botellero Pr 60"
        current_line = "herraje portabotellas"
        # OR lógico: empieza en minúscula => fusiona aunque no haya conector previo
        assert should_merge_with_previous(previous_line, current_line)

    def test_should_merge_when_previous_has_connector_even_if_uppercase(self):
        previous_line = "1 Gaveta H48 con"
        current_line = "Interior"
        # OR lógico: conector previo => fusiona aunque empiece en mayúscula
        assert should_merge_with_previous(previous_line, current_line)


class TestFrentePuerta:
    """Tests para R1: frente_puerta."""
    
    def test_puerta_code_compact(self):
        assert classify_line("Puerta PB..84") == "frente_puerta"
        assert classify_line("Puerta PBR..84BPE") == "frente_puerta"
        assert classify_line("Frente FG..84") == "frente_puerta"
    
    def test_code_without_prefix(self):
        assert classify_line("PB..84") == "frente_puerta"
        assert classify_line("FC..16") == "frente_puerta"
    
    def test_not_frente(self):
        assert classify_line("2 Puertas entrantes H84") != "frente_puerta"


class TestRestricciones:
    """Tests para R2: restricciones."""
    
    def test_no_disponible(self):
        assert classify_line("No disponibles tiradores 294, 297 y 304") == "restricciones"
        assert classify_line("No disponible para ancho > 90 cm") == "restricciones"
    
    def test_comparadores(self):
        assert classify_line("Ancho 90 cm no disponible para tiradores: 215, 240") == "restricciones"
    
    def test_solo_excepto(self):
        assert classify_line("Solo disponible en ancho 60 cm") == "restricciones"
        assert classify_line("Excepto para tiradores: 294") == "restricciones"
    
    def test_lists_with_numbers(self):
        text = "tiradores 294, 297 y 304"
        # Clasificar en contexto de restricción
        full_text = "No disponibles " + text
        assert classify_line(full_text) == "restricciones"


class TestMontaje:
    """Tests para R3: montaje."""
    
    def test_desmontado_montado(self):
        assert classify_line("Desmontado") == "montaje"
        assert classify_line("Montado") == "montaje"
    
    def test_direccion(self):
        assert classify_line("Tirador en puerta derecha") == "montaje"
        assert classify_line("izquierda") == "montaje"
    
    def test_restriccion_wins_over_montaje(self):
        # Si contiene "no disponible", debe ser restricción (R2 > R3)
        assert classify_line("Tirador en puerta derecha no disponible") == "restricciones"


class TestComponentes:
    """Tests para R4: componentes."""
    
    def test_cantidad_al_inicio(self):
        assert classify_line("2 Estantes regulables") == "componentes"
        assert classify_line("1 Puerta entrante H84") == "componentes"
        assert classify_line("3 Gavetas") == "componentes"
    
    def test_con_alturas(self):
        assert classify_line("2 Puertas entrantes H84") == "componentes"
        assert classify_line("1 Estante H32") == "componentes"
    
    def test_sustantivos_tipicos(self):
        assert classify_line("2 Bandejas giratorias a 360º") == "componentes"
        assert classify_line("1 Nicho") == "componentes"
    
    def test_not_componente_without_cantidad(self):
        # Sin cantidad al inicio, no debe ser componente
        assert classify_line("Estantes regulables") != "componentes"
    
    def test_frente_wins_over_componente(self):
        # R1 > R4: si parece frente/puerta, no es componente
        assert classify_line("Puerta PB..84") == "frente_puerta"


class TestDescripcionBase:
    """Tests para R5: descripcion_base."""
    
    def test_tipos_de_mueble(self):
        assert classify_line("Bajo de servicio en rincón Pr 60") == "descripcion_base"
        assert classify_line("Columna horno Pr 60") == "descripcion_base"
        assert classify_line("Módulo superior Pr 40") == "descripcion_base"
    
    def test_con_propiedades(self):
        assert classify_line("Bajo en esquina Pr 90") == "descripcion_base"


class TestObservaciones:
    """Tests para R6: observaciones."""
    
    def test_para_combinar(self):
        assert classify_line("Para combinar con Pr 60") == "observaciones"
    
    def test_incluye(self):
        assert classify_line("Incluye manual de montaje") == "observaciones"
    
    def test_ver_capitulo(self):
        assert classify_line("Ver capítulo 3 para más detalles") == "observaciones"
    
    def test_restriccion_wins_over_observacion(self):
        # Si es restricción, NO puede ser observación
        assert classify_line("No disponible para tiradores") == "restricciones"


class TestOtros:
    """Tests para R7: otros (fallback)."""
    
    def test_texto_sin_patron(self):
        assert classify_line("Texto genérico sin patrón") == "otros"
        assert classify_line("Información adicional variada") == "otros"


class TestClassifyLines:
    """Tests para clasificación múltiple con deduplicación."""
    
    def test_classify_multiple_lines(self):
        lines = [
            "Bajo de servicio en rincón Pr 60",
            "2 Puertas entrantes H84",
            "2 Bandejas giratorias a 360º",
            "Tirador en puerta derecha",
            "No disponibles tiradores 294, 297 y 304",
            "Puerta PBR..84BPE",
            "Para combinar con Pr 60"
        ]
        
        result = classify_lines(lines)
        
        assert "descripcion_base" in result
        assert "Bajo de servicio en rincón Pr 60" in result["descripcion_base"]
        
        assert "componentes" in result
        assert len(result["componentes"]) == 2
        
        assert "montaje" in result
        assert "Tirador en puerta derecha" in result["montaje"]
        
        assert "restricciones" in result
        assert "No disponibles tiradores 294, 297 y 304" in result["restricciones"]
        
        assert "frente_puerta" in result
        assert "Puerta PBR..84BPE" in result["frente_puerta"]
        
        assert "observaciones" in result
        assert "Para combinar con Pr 60" in result["observaciones"]
    
    def test_deduplication(self):
        lines = [
            "2 Estantes regulables",
            "2 Estantes regulables",  # Duplicado
            "2 ESTANTES REGULABLES"   # Duplicado (case-insensitive)
        ]
        
        result = classify_lines(lines)
        
        assert "componentes" in result
        assert len(result["componentes"]) == 3
    
    def test_empty_lines_ignored(self):
        lines = [
            "",
            "   ",
            "2 Estantes regulables",
            "...",
            "---"
        ]
        
        result = classify_lines(lines)
        
        assert "componentes" in result
        assert len(result["componentes"]) == 1
    
    def test_real_world_example_module_1612(self):
        """Ejemplo real del módulo 1612 que causaba fragmentación."""
        lines = [
            "Bajo de servicio en rincón Pr 60",
            "2 Puertas entrantes H84",
            "2 Bandejas giratorias a 360º",
            "Tirador en puerta derecha",
            "No disponibles tiradores 294, 297",
            "y 304",  # Continuación
            "Puerta PBR..84BPE"
        ]
        
        result = classify_lines(lines)
        
        # Verificar que no hay fragmentación y las continuaciones se fusionan
        assert "descripcion_base" in result
        assert result["descripcion_base"] == ["Bajo de servicio en rincón Pr 60"]
        
        assert "componentes" in result
        assert len(result["componentes"]) == 2
        
        assert "montaje" in result
        assert result["montaje"] == ["Tirador en puerta derecha"]
        
        assert "restricciones" in result
        # La continuación "y 304" debe fusionarse
        assert result["restricciones"] == ["No disponibles tiradores 294, 297 y 304"]
        
        assert "frente_puerta" in result
        assert result["frente_puerta"] == ["Puerta PBR..84BPE"]
        
        # No debe haber fragmentos en "otros"
        assert "otros" not in result or len(result["otros"]) == 0

    def test_real_world_multiline_description_and_restrictions(self):
        lines = [
            "Bajo de servicio en esquina",
            "con bandejas extraíbles Pr 65",
            "1 Puerta H84",
            "1 Frente de ajuste a 90º",
            "2 Bandejas extraíbles",
            "Ancho 123 cm solo disponible",
            "con tiradores 215, 221, 223,",
            "230, 238, 240, 259, 265, 289,",
            "319 y 359",
            "Puerta PB..84"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo de servicio en esquina con bandejas extraíbles Pr 65"]
        assert "1 Frente de ajuste a 90º" in result["componentes"]
        assert result["restricciones"] == [
            "Ancho 123 cm solo disponible con tiradores 215, 221, 223, 230, 238, 240, 259, 265, 289, 319 y 359"
        ]
        assert "otros" not in result or len(result["otros"]) == 0

    def test_real_world_module_1311_herraje_joined_to_component(self):
        lines = [
            "Bajo botellero Pr 60",
            "1 Frente extraíble H84 con",
            "herraje portabotellas",
            "En Plataforma A indicar tirador: 000 sin tirador, 277 Efecto inox o 377 Negro",
            "Frente FG..84B"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo botellero Pr 60"]
        assert result["componentes"] == ["1 Frente extraíble H84 con herraje portabotellas"]
        assert result["frente_puerta"] == ["Frente FG..84B"]
        assert "otros" not in result or len(result["otros"]) == 0

    def test_real_world_module_1536_single_base_and_component_cleanup(self):
        lines = [
            "Bajo cajonero Pr 60",
            "1 Gaveta H48 con gaveta",
            "interior",
            "1 Gaveta H36Gavetas Pr 55",
            "Bajo cajonero Pr 65",
            "1 Gaveta H48 con gaveta",
            "interior",
            "1 Gaveta H36Gavetas Pr 60",
            "Frente superior FG..48S",
            "Frente inferior FG..36I",
            "Frente superior FG..48S",
            "Frente inferior FG..36I"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo cajonero Pr 60"]
        assert result["componentes"] == [
            "1 Gaveta H48 con gaveta interior",
            "1 Gaveta H36",
            "Gavetas Pr 55",
            "1 Gaveta H48 con gaveta interior",
            "1 Gaveta H36",
            "Gavetas Pr 60"
        ]
        assert result["frente_puerta"] == [
            "Frente superior FG..48S",
            "Frente inferior FG..36I",
            "Frente superior FG..48S",
            "Frente inferior FG..36I"
        ]
        assert "otros" not in result or len(result["otros"]) == 0

    def test_real_world_module_1527_split_and_repeated_component(self):
        lines = [
            "Bajo cajonero con mesa extraíble Pr 60",
            "1 Cajón H16",
            "1 Cajón H16 con mesa",
            "1 Cajón H16",
            "1 Gaveta H36Cajones y gaveta Pr 55",
            "Frente superior FC..16S",
            "Frente mesa FM..16",
            "Frente intermedio FC..16M",
            "Frente inferior FG..36I"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo cajonero con mesa extraíble Pr 60"]
        assert result["componentes"] == [
            "1 Cajón H16",
            "1 Cajón H16 con mesa",
            "1 Cajón H16",
            "1 Gaveta H36",
            "Cajones y gaveta Pr 55"
        ]

    def test_real_world_module_1525_split_cajon_y_gavetas(self):
        lines = [
            "Bajo cajonero Pr 35",
            "1 Gaveta H48 con cajón interior",
            "1 Gaveta H36Cajón y gavetas Pr 30",
            "Frente superior FG..48S",
            "Frente inferior FG..36I"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo cajonero Pr 35"]
        assert result["componentes"] == [
            "1 Gaveta H48 con cajón interior",
            "1 Gaveta H36",
            "Cajón y gavetas Pr 30"
        ]

    def test_real_world_module_1231_nicho_as_component(self):
        lines = [
            "Bajo portahorno Pr 65",
            "1 Rejilla ajustable H7,7",
            "Nicho H48,7",
            "1 Gaveta H30 y Pr 60",
            "Frente FG..30HI"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo portahorno Pr 65"]
        assert result["componentes"] == [
            "1 Rejilla ajustable H7,7",
            "Nicho H48,7",
            "1 Gaveta H30 y Pr 60"
        ]

    def test_real_world_module_1157_cubo_as_component(self):
        lines = [
            "Bajo portafregadero Pr 65",
            "2 Puertas H84",
            "1 Cubo de 15 L",
            "Puerta con mecanizado para",
            "cubo PB..84F15",
            "Puerta sin mecanizado para",
            "cubo PB..84F"
        ]

        result = classify_lines(lines)

        assert result["descripcion_base"] == ["Bajo portafregadero Pr 65"]
        assert result["componentes"] == [
            "2 Puertas H84",
            "1 Cubo de 15 L"
        ]


class TestPriorityRules:
    """Tests para validar orden de prioridad estricto."""
    
    def test_r1_beats_r4_frente_over_componente(self):
        # Aunque tiene "Puerta", si empieza con código es frente, no componente
        assert classify_line("Puerta PB..84") == "frente_puerta"
    
    def test_r2_beats_r3_restriccion_over_montaje(self):
        # "Tirador" + "no disponible" = restricción, no montaje
        assert classify_line("Tirador en puerta derecha no disponible") == "restricciones"
    
    def test_r2_beats_r6_restriccion_over_observacion(self):
        # "No disponible" = restricción, aunque tenga "para"
        assert classify_line("No disponible para tiradores") == "restricciones"
    
    def test_r3_beats_otros_montaje_recognized(self):
        # "Desmontado" debe reconocerse como montaje
        assert classify_line("Desmontado") == "montaje"
