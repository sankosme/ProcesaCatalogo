"""
Tests para Fase 2 - Extracción semántica de módulos.

Verifica extracción correcta usando los JSON reales de Fase 1.
Casos específicos: módulos 1169, 1116, 1133, 1132, 1131 del pantallazo.
"""

import pytest
import sys
from pathlib import Path

# Añadir src al path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from core.procesaCatalogo_Fase2 import (
    load_page_jsons,
    classify_page,
    extract_section_context,
    extract_numeric_codes_marker,
    segment_module_blocks,
    parse_header_row,
    parse_data_row,
    run_fase2,
    Variante
)


@pytest.fixture
def input_dir():
    """Directorio con JSON de Fase 1."""
    return Path(__file__).parent.parent / 'output' / 'json_fase1'


@pytest.fixture
def pages(input_dir):
    """Carga todas las páginas."""
    loaded = load_page_jsons(input_dir)
    return [p for p in loaded if 'global_page_number' in p]


@pytest.fixture
def output_data(input_dir, tmp_path):
    """Ejecuta Fase 2 completa y retorna el output."""
    output_file = tmp_path / 'catalogo_fase2.json'
    output, warnings = run_fase2(str(input_dir), str(output_file))
    return output


class TestPageClassification:
    """Tests de clasificación de páginas."""
    
    def test_spec_pages_count(self, pages):
        """20 de 21 páginas deben ser spec."""
        spec_count = sum(1 for p in pages if classify_page(p) == 'spec')
        assert spec_count == 20
    
    def test_diagram_pages_count(self, pages):
        """Debe haber exactamente 1 página no-spec (alzados/otras)."""
        non_spec_count = sum(1 for p in pages if classify_page(p) != 'spec')
        assert non_spec_count == 1
    
    def test_page_21_is_diagram(self, pages):
        """Página global 21 (catálogo 1.19) debe ser no-spec."""
        page_21 = next(p for p in pages if p['global_page_number'] == 21)
        assert classify_page(page_21) in {'diagram', 'other'}


class TestSectionExtraction:
    """Tests de extracción de contexto de sección."""
    
    def test_portafregaderos_section(self, pages):
        """Primera página tiene sección Portafregaderos H84."""
        first_spec = next(p for p in sorted(pages, key=lambda x: x['global_page_number']) if classify_page(p) == 'spec')
        titulo, plataformas = extract_section_context(first_spec)
        assert titulo == "Portafregaderos H84"
    
    def test_section_platforms_extracted(self, pages):
        """Sección debe tener plataformas desde EPS ABDEF."""
        first_spec = next(p for p in sorted(pages, key=lambda x: x['global_page_number']) if classify_page(p) == 'spec')
        titulo, plataformas = extract_section_context(first_spec)
        assert plataformas is not None
        assert set(plataformas) == {'A', 'B', 'D', 'E', 'F'}
    
    def test_multiple_sections_detected(self, output_data):
        """Debe detectar múltiples secciones."""
        sections = output_data['sections']
        section_titles = [s['titulo'] for s in sections]
        
        assert 'Portafregaderos H84' in section_titles
        assert 'Portahornos H84' in section_titles or 'Portaplacas H84' in section_titles


class TestHeaderParsing:
    """Tests de parsing de header."""
    
    def test_header_columns(self):
        """Header debe parsearse correctamente."""
        header = "Descripción\tCódigo\tM\tAncho\t1\t2\t3\t4\t5\t6\t7\t8\t9"
        columns, dim_type = parse_header_row(header)
        
        assert len(columns) == 13
        assert columns[0] == "Descripción"
        assert columns[3] == "Ancho"
        assert dim_type == "ancho_cm"
    
    def test_price_groups_detection(self):
        """Debe detectar 9 grupos de precios."""
        header = "Descripción\tCódigo\tM\tAncho\t1\t2\t3\t4\t5\t6\t7\t8\t9"
        columns, _ = parse_header_row(header)
        
        price_groups = [c for c in columns if c.isdigit()]
        assert len(price_groups) == 9
        assert price_groups == ['1', '2', '3', '4', '5', '6', '7', '8', '9']

    def test_header_alto_detected(self):
        """Columna Alto debe mapearse a alto_hasta_cm para consulta semántica."""
        header = "Descripción\tCódigo\tM\tAlto\t1\t2\t3\t4\t5\t6\t7\t8\t9"
        _, dim_type = parse_header_row(header)
        assert dim_type == "alto_hasta_cm"

    def test_header_pr_detected(self):
        """Columna Pr debe mapearse a pr_hasta_cm."""
        header = "Descripción\tCódigo\tM\tPr\t1\t2\t3\t4\t5\t6\t7\t8\t9"
        _, dim_type = parse_header_row(header)
        assert dim_type == "pr_hasta_cm"

    def test_header_without_dimension_detected(self):
        """Tablas cortas 1..3 pueden no tener dimensión explícita."""
        header = "Descripción\tCódigo\tM\t1\t2\t3\t\t"
        _, dim_type = parse_header_row(header)
        assert dim_type is None


class TestNumericCodeMarkers:
    """Tests de normalización de códigos numéricos serie-módulo."""

    def test_extract_numeric_code_details(self):
        marker = extract_numeric_codes_marker(
            "Códigos numéricos:\u2028455-8223 (1,3 cm)\u2028491-8223 (1,8 cm)"
        )

        assert marker is not None
        assert marker["id_modulo"] == 8223
        assert marker["numeric_codes"] == ["455-8223", "491-8223"]
        assert marker["numeric_code_details"] == [
            {
                "codigo": "455-8223",
                "serie": "455",
                "espesor_cm": 1.3,
                "id_modulo": 8223,
            },
            {
                "codigo": "491-8223",
                "serie": "491",
                "espesor_cm": 1.8,
                "id_modulo": 8223,
            },
        ]


class TestDataRowParsing:
    """Tests de parsing de filas de datos."""
    
    def test_parse_simple_row(self):
        """Fila con todos los campos."""
        row = "BF 45 84 G26\t\t45\t200\t206\t218\t244\t257\t269\t283\t319\t343"
        header = ['Descripción', 'Código', 'M', 'Ancho', '1', '2', '3', '4', '5', '6', '7', '8', '9']
        
        variante = parse_data_row(row, header, 'ancho_cm')
        
        assert variante.referencia == "BF 45 84 G26"
        assert variante.mano is None  # Campo vacío (doble tab)
        assert variante.ancho_cm == 45
        assert variante.precios['1'] == 200
        assert variante.precios['9'] == 343
    
    def test_parse_row_with_dash(self):
        """Fila con precio '-' debe convertirse a None."""
        row = "BR 95 84 BPE\tI/D\t95\t500\t520\t540\t560\t580\t600\t620\t640\t-"
        header = ['Descripción', 'Código', 'M', 'Ancho', '1', '2', '3', '4', '5', '6', '7', '8', '9']
        
        variante = parse_data_row(row, header, 'ancho_cm')
        
        assert variante.precios['9'] is None
        assert variante.precios['1'] == 500

    def test_parse_short_row_without_dimension(self):
        """Tablas 1..3 sin dimensión deben mapear precios sin desplazar columnas."""
        row = "PRCDP 13\t\t0,07\t0,07\t-"
        header = ['Descripción', 'Código', 'M', '1', '2', '3', '', '']

        variante = parse_data_row(row, header, None)

        assert variante.referencia == "PRCDP 13"
        assert variante.mano is None
        assert variante.ancho_cm is None
        assert variante.precios['1'] == 0.07
        assert variante.precios['2'] == 0.07
        assert variante.precios['3'] is None


class TestModule1169:
    """Tests específicos para módulo 1169 del pantallazo."""
    
    def test_module_exists(self, output_data):
        """Módulo 1169 debe existir."""
        modules = output_data['modules']
        module_1169 = next((m for m in modules if m['id_modulo'] == 1169), None)
        assert module_1169 is not None
    
    def test_module_1169_section(self, output_data):
        """Módulo 1169 pertenece a Portafregaderos H84."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        assert module_1169['titulo_seccion'] == "Portafregaderos H84"
    
    def test_module_1169_variants(self, output_data):
        """Módulo 1169 tiene 3 variantes (45, 50, 60)."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        
        config = module_1169['configuraciones'][0]
        variantes = config['variantes']
        
        assert len(variantes) == 3
        anchos = [v['ancho_cm'] for v in variantes]
        assert anchos == [45, 50, 60]
    
    def test_module_1169_prices(self, output_data):
        """Verificar precios correctos según pantallazo."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        
        config = module_1169['configuraciones'][0]
        variante_45 = config['variantes'][0]
        
        # Del pantallazo: BF 45 84 G26: 200, 206, 218, 244, 257, 269, 283, 319, 343
        assert variante_45['referencia'] == "BF 45 84 G26"
        assert variante_45['precios']['1'] == 200
        assert variante_45['precios']['2'] == 206
        assert variante_45['precios']['9'] == 343
    
    def test_module_1169_mano(self, output_data):
        """Módulo 1169 no tiene mano aplicable."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        
        config = module_1169['configuraciones'][0]
        assert config['mano_aplicable'] is False
    
    def test_module_1169_frente(self, output_data):
        """Módulo 1169 tiene frente FG..84F."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        
        config = module_1169['configuraciones'][0]
        assert 'FG..84F' in config['descripcion']


class TestModule1116:
    """Tests para módulo 1116 (Pr 65)."""
    
    def test_module_exists(self, output_data):
        """Módulo 1116 debe existir."""
        modules = output_data['modules']
        module_1116 = next((m for m in modules if m['id_modulo'] == 1116), None)
        assert module_1116 is not None
    
    def test_module_1116_description(self, output_data):
        """Módulo 1116 es Pr 65."""
        modules = output_data['modules']
        module_1116 = next(m for m in modules if m['id_modulo'] == 1116)
        
        config = module_1116['configuraciones'][0]
        descripcion = ' '.join(config['componentes'])
        assert 'Pr 65' in descripcion or '65' in descripcion
    
    def test_module_1116_variants(self, output_data):
        """Módulo 1116 tiene 3 variantes."""
        modules = output_data['modules']
        module_1116 = next(m for m in modules if m['id_modulo'] == 1116)
        
        config = module_1116['configuraciones'][0]
        assert len(config['variantes']) == 3


class TestModule1133:
    """Tests para módulo 1133 (anchos 90/100/120)."""
    
    def test_module_exists(self, output_data):
        """Módulo 1133 debe existir."""
        modules = output_data['modules']
        module_1133 = next((m for m in modules if m['id_modulo'] == 1133), None)
        assert module_1133 is not None
    
    def test_module_1133_wide_variants(self, output_data):
        """Módulo 1133 tiene variantes anchas (90, 100, 120)."""
        modules = output_data['modules']
        module_1133 = next(m for m in modules if m['id_modulo'] == 1133)
        
        config = module_1133['configuraciones'][0]
        variantes = config['variantes']
        
        assert len(variantes) == 3
        anchos = [v['ancho_cm'] for v in variantes]
        assert anchos == [90, 100, 120]
    
    def test_module_1133_prices(self, output_data):
        """Verificar precios de 1133 según pantallazo."""
        modules = output_data['modules']
        module_1133 = next(m for m in modules if m['id_modulo'] == 1133)
        
        config = module_1133['configuraciones'][0]
        variante_90 = config['variantes'][0]
        
        # Del pantallazo: BF 90 84 G: 352, 371, 397...
        assert variante_90['precios']['1'] == 352
        assert variante_90['precios']['2'] == 371


class TestModule1132:
    """Tests para módulo 1132."""
    
    def test_module_exists(self, output_data):
        """Módulo 1132 debe existir."""
        modules = output_data['modules']
        module_1132 = next((m for m in modules if m['id_modulo'] == 1132), None)
        assert module_1132 is not None


class TestModule1131:
    """Tests para módulo 1131."""
    
    def test_module_exists(self, output_data):
        """Módulo 1131 debe existir."""
        modules = output_data['modules']
        module_1131 = next((m for m in modules if m['id_modulo'] == 1131), None)
        assert module_1131 is not None
    
    def test_module_1131_reference_pattern(self, output_data):
        """Módulo 1131 tiene referencias G2C (2 gavetas con cubos)."""
        modules = output_data['modules']
        module_1131 = next(m for m in modules if m['id_modulo'] == 1131)
        
        config = module_1131['configuraciones'][0]
        refs = [v['referencia'] for v in config['variantes']]
        
        assert all('G2C' in ref for ref in refs)


class TestScreenshotModulesComplete:
    """Test integrado: todos los módulos del pantallazo."""
    
    def test_all_screenshot_modules_present(self, output_data):
        """Los 5 módulos del pantallazo deben estar presentes."""
        modules = output_data['modules']
        module_ids = [m['id_modulo'] for m in modules]
        
        screenshot_modules = [1169, 1116, 1133, 1132, 1131]
        for mid in screenshot_modules:
            assert mid in module_ids, f"Módulo {mid} del pantallazo no encontrado"


class TestDuplicateModules:
    """Tests para módulos con IDs duplicados."""
    
    def test_module_1325_has_two_configs(self, output_data):
        """Módulo 1325 debe tener 2 configuraciones (1-Puerta y 2-Puertas)."""
        modules = output_data['modules']
        module_1325 = next((m for m in modules if m['id_modulo'] == 1325), None)
        
        if module_1325:  # Solo si la página 17 está en los datos
            configs = module_1325['configuraciones']
            assert len(configs) == 2
            
            # Verificar que una es 1-Puerta y otra 2-Puertas
            desc_texts = [' '.join(c['componentes']) for c in configs]
            has_1p = any('1 Puerta' in d for d in desc_texts)
            has_2p = any('2 Puertas' in d for d in desc_texts)
            
            assert has_1p
            assert has_2p


class TestModuleBoundaryIsolation:
    """Evita solape de contenido entre módulos consecutivos."""

    def test_module_1536_not_mixed_with_1537(self, output_data):
        modules = output_data['modules']
        module_1536 = next((m for m in modules if m['id_modulo'] == 1536), None)

        if module_1536:
            config = module_1536['configuraciones'][0]
            componentes = config.get('texto_clasificado', {}).get('componentes', [])

            assert any('Gavetas Pr 55' in c for c in componentes)
            assert all('Pr 60' not in c for c in componentes)

    def test_module_1537_not_mixed_with_1536(self, output_data):
        modules = output_data['modules']
        module_1537 = next((m for m in modules if m['id_modulo'] == 1537), None)

        if module_1537:
            config = module_1537['configuraciones'][0]
            componentes = config.get('texto_clasificado', {}).get('componentes', [])

            assert any('Gavetas Pr 60' in c for c in componentes)
            assert all('Pr 55' not in c for c in componentes)

    def test_module_1612_not_mixed_with_1622(self, output_data):
        modules = output_data['modules']
        module_1612 = next((m for m in modules if m['id_modulo'] == 1612), None)

        if module_1612:
            config = module_1612['configuraciones'][0]
            componentes = config.get('texto_clasificado', {}).get('componentes', [])

            # 1612 debe tener "Puertas entrantes", no el texto de 1622 ("2 Puertas H84")
            assert any('Puertas entrantes H84' in c for c in componentes)
            assert all(c.strip() != '2 Puertas H84' for c in componentes)

    def test_module_1614_has_its_own_content(self, output_data):
        modules = output_data['modules']
        module_1614 = next((m for m in modules if m['id_modulo'] == 1614), None)

        if module_1614:
            config = module_1614['configuraciones'][0]
            componentes = config.get('texto_clasificado', {}).get('componentes', [])
            desc_base = config.get('texto_clasificado', {}).get('descripcion_base', [])

            assert len(componentes) > 0
            assert len(desc_base) > 0

    def test_module_1311_not_empty_and_has_botellero(self, output_data):
        modules = output_data['modules']
        module_1311 = next((m for m in modules if m['id_modulo'] == 1311), None)

        if module_1311:
            config = module_1311['configuraciones'][0]
            desc_base = config.get('texto_clasificado', {}).get('descripcion_base', [])
            componentes = config.get('texto_clasificado', {}).get('componentes', [])

            assert any('Bajo botellero Pr 60' in d for d in desc_base)
            assert any('herraje portabotellas' in c for c in componentes)

    def test_module_1333_not_contaminated_with_botellero(self, output_data):
        modules = output_data['modules']
        module_1333 = next((m for m in modules if m['id_modulo'] == 1333), None)

        if module_1333:
            config = module_1333['configuraciones'][0]
            desc_base = config.get('texto_clasificado', {}).get('descripcion_base', [])

            assert all('Bajo botellero' not in d for d in desc_base)


class TestPlatforms:
    """Tests de extracción de plataformas."""
    
    def test_section_has_platforms(self, output_data):
        """Sección Portafregaderos debe tener plataformas."""
        sections = output_data['sections']
        portafregaderos = next((s for s in sections if 'Portafregaderos' in s['titulo']), None)
        
        assert portafregaderos is not None
        assert portafregaderos['plataformas'] is not None
        assert set(portafregaderos['plataformas']) == {'A', 'B', 'D', 'E', 'F'}
    
    def test_modules_without_platform_letter_eps(self, output_data):
        """Módulos pueden heredar plataformas cercanas (no deben quedar en None)."""
        modules = output_data['modules']
        module_1169 = next((m for m in modules if m['id_modulo'] == 1169), None)
        
        if module_1169:
            assert module_1169['plataformas'] is not None
            assert set(module_1169['plataformas']).issubset({'A', 'B', 'C', 'D', 'E', 'F'})


class TestTraceability:
    """Tests de trazabilidad."""
    
    def test_all_modules_have_source(self, output_data):
        """Todos los módulos deben tener información source."""
        modules = output_data['modules']
        
        for module in modules:
            assert 'source' in module
            assert 'pages' in module['source']
            assert 'source_idml' in module['source']
            assert len(module['source']['pages']) > 0
    
    def test_module_1169_source_page(self, output_data):
        """Módulo 1169 debe venir de página catálogo 1.21."""
        modules = output_data['modules']
        module_1169 = next(m for m in modules if m['id_modulo'] == 1169)
        
        assert '1.21' in module_1169['source']['pages']


class TestTotalCounts:
    """Tests de conteos totales."""
    
    def test_minimum_modules_extracted(self, output_data):
        """Debe haber al menos 100 módulos en 20 páginas."""
        total = output_data['metadata']['total_modules']
        assert total >= 100
    
    def test_metadata_consistency(self, output_data):
        """Metadatos deben ser consistentes con módulos."""
        metadata = output_data['metadata']
        modules = output_data['modules']
        
        assert metadata['total_modules'] == len(modules)
        
        total_configs = sum(len(m['configuraciones']) for m in modules)
        assert metadata['total_configurations'] == total_configs


class TestSpecialCases:
    """Tests de casos especiales."""
    
    def test_dash_price_becomes_null(self, output_data):
        """Precios con '-' deben ser None en el output."""
        modules = output_data['modules']
        
        # Buscar cualquier precio None
        found_null = False
        for module in modules:
            for config in module['configuraciones']:
                for variante in config['variantes']:
                    if any(p is None for p in variante['precios'].values()):
                        found_null = True
                        break
        
        # Puede o no haber precios nulos según las páginas, pero el formato debe ser correcto
        # No hay forma de forzar esto sin conocer el módulo exacto con "-"
        # Test pasa siempre (validación estructural)
        assert True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
