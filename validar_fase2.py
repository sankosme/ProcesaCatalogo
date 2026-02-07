#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de validación para catalogo_fase2.json
Ejecuta los tests definidos en testFase2.txt
"""

import sys
import io
import json
from pathlib import Path
from typing import Dict, List, Tuple

# Configurar encoding UTF-8 para stdout en Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

class ValidadorFase2:
    def __init__(self, json_path: str):
        with open(json_path, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        self.resultados = []
        
    def ejecutar_todos_tests(self):
        """Ejecuta todos los tests definidos en testFase2.txt"""
        print("=" * 80)
        print("VALIDACIÓN FASE 2 - TESTS DE CONTROL")
        print("=" * 80)
        print()
        
        modulos = self.data.get('modulos', {})
        
        for id_modulo, modulo in modulos.items():
            print(f"\n{'='*80}")
            print(f"MÓDULO: {id_modulo}")
            print(f"{'='*80}")
            
            # Tests BLOQUEANTES
            print("\n--- TESTS BLOQUEANTES ---")
            self.test_f2_01(id_modulo, modulo)
            self.test_f2_02(id_modulo, modulo)
            self.test_f2_03(id_modulo, modulo)
            self.test_f2_04(id_modulo, modulo)
            self.test_f2_05(id_modulo, modulo)
            self.test_f2_06(id_modulo, modulo)
            self.test_f2_07(id_modulo, modulo)
            
            # Tests AVISO
            print("\n--- TESTS DE AVISO ---")
            self.test_f2_08(id_modulo, modulo)
            self.test_f2_09(id_modulo, modulo)
            self.test_f2_10(id_modulo, modulo)
            
        # Resumen final
        self.mostrar_resumen()
        
    def registrar_resultado(self, test_id: str, severidad: str, resultado: bool, mensaje: str, modulo_id: str):
        """Registra el resultado de un test"""
        self.resultados.append({
            'modulo': modulo_id,
            'test_id': test_id,
            'severidad': severidad,
            'resultado': resultado,
            'mensaje': mensaje
        })
        
        icono = "✓" if resultado else "✗"
        color = "OK" if resultado else "FALLO"
        print(f"  {icono} [{test_id}] {severidad}: {color} - {mensaje}")
        
    def test_f2_01(self, id_modulo: str, modulo: Dict):
        """T-F2-01: Integridad mínima de módulo"""
        try:
            # 1) id_modulo existe y es string numérica de 4 dígitos y > 1000
            if not id_modulo or not id_modulo.isdigit():
                self.registrar_resultado('T-F2-01', 'BLOQUEANTE', False, 
                    f"id_modulo no es numérico: {id_modulo}", id_modulo)
                return
            
            if len(id_modulo) != 4 or int(id_modulo) <= 1000:
                self.registrar_resultado('T-F2-01', 'BLOQUEANTE', False, 
                    f"id_modulo debe ser 4 dígitos y >1000: {id_modulo}", id_modulo)
                return
            
            # 2) configuraciones existe y len >= 1
            configuraciones = modulo.get('configuraciones', [])
            if not configuraciones or len(configuraciones) < 1:
                self.registrar_resultado('T-F2-01', 'BLOQUEANTE', False, 
                    "Sin configuraciones", id_modulo)
                return
            
            # 3) fuentes existe y len >= 1
            fuentes = modulo.get('fuentes', [])
            if not fuentes or len(fuentes) < 1:
                self.registrar_resultado('T-F2-01', 'BLOQUEANTE', False, 
                    "Sin fuentes", id_modulo)
                return
            
            self.registrar_resultado('T-F2-01', 'BLOQUEANTE', True, "OK", id_modulo)
            
        except Exception as e:
            self.registrar_resultado('T-F2-01', 'BLOQUEANTE', False, 
                f"Error: {str(e)}", id_modulo)
    
    def test_f2_02(self, id_modulo: str, modulo: Dict):
        """T-F2-02: Integridad mínima de configuración"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            
            try:
                # 1) id_configuracion no vacío
                if not config_id:
                    self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                        "id_configuracion vacío", id_modulo)
                    continue
                
                # 2) referencias existe y len >= 1
                referencias = config.get('referencias', [])
                if not referencias or len(referencias) < 1:
                    self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                        "Sin referencias", id_modulo)
                    continue
                
                # 3) precios.grupos_precio existe y len >= 1
                precios = config.get('precios', {})
                grupos_precio = precios.get('grupos_precio', [])
                if not grupos_precio or len(grupos_precio) < 1:
                    self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                        "Sin grupos de precio", id_modulo)
                    continue
                
                # 4) precios.puntos.por_ancho existe y len >= 1
                puntos = precios.get('puntos', {})
                por_ancho = puntos.get('por_ancho', {})
                if not por_ancho or len(por_ancho) < 1:
                    self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                        "Sin puntos por_ancho", id_modulo)
                    continue
                
                # 5) fuentes_configuracion existe y len >= 1
                fuentes_config = config.get('fuentes_configuracion', [])
                if not fuentes_config or len(fuentes_config) < 1:
                    self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                        "Sin fuentes_configuracion", id_modulo)
                    continue
                
                self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-02[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_03(self, id_modulo: str, modulo: Dict):
        """T-F2-03: Coherencia de profundidad (Pr) dentro de configuración"""
        configuraciones = modulo.get('configuraciones', [])
        disponibilidad = modulo.get('disponibilidad', {})
        profundidades_validas = set(disponibilidad.get('profundidades_pr', []))
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            referencias = config.get('referencias', [])
            
            if not referencias:
                continue
            
            try:
                # Obtener todas las profundidades de las referencias
                profundidades = set()
                for ref in referencias:
                    pr = ref.get('profundidad_pr')
                    if pr is not None:
                        profundidades.add(pr)
                
                # Verificar que todas sean idénticas
                if len(profundidades) > 1:
                    self.registrar_resultado(f'T-F2-03[{config_id}]', 'BLOQUEANTE', False, 
                        f"Mezcla de profundidades: {profundidades}", id_modulo)
                    continue
                
                # Verificar que la profundidad esté en disponibilidad
                if profundidades and not profundidades.issubset(profundidades_validas):
                    self.registrar_resultado(f'T-F2-03[{config_id}]', 'BLOQUEANTE', False, 
                        f"Profundidad no válida: {profundidades} (válidas: {profundidades_validas})", id_modulo)
                    continue
                
                self.registrar_resultado(f'T-F2-03[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-03[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_04(self, id_modulo: str, modulo: Dict):
        """T-F2-04: Coherencia de anchos: referencias vs rango_anchos_cm"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            referencias = config.get('referencias', [])
            rango_anchos = config.get('rango_anchos_cm', [])
            
            if not referencias or not rango_anchos or len(rango_anchos) != 2:
                continue
            
            try:
                min_ancho, max_ancho = rango_anchos
                anchos_fuera_rango = []
                
                for ref in referencias:
                    ancho = ref.get('ancho_cm')
                    if ancho is not None and not (min_ancho <= ancho <= max_ancho):
                        anchos_fuera_rango.append(ancho)
                
                if anchos_fuera_rango:
                    self.registrar_resultado(f'T-F2-04[{config_id}]', 'BLOQUEANTE', False, 
                        f"Anchos fuera de rango [{min_ancho}, {max_ancho}]: {anchos_fuera_rango}", id_modulo)
                    continue
                
                self.registrar_resultado(f'T-F2-04[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-04[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_05(self, id_modulo: str, modulo: Dict):
        """T-F2-05: Coherencia de precios: existencia de puntos para cada referencia"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            referencias = config.get('referencias', [])
            precios = config.get('precios', {})
            grupos_precio = precios.get('grupos_precio', [])
            puntos = precios.get('puntos', {})
            por_ancho = puntos.get('por_ancho', {})
            
            if not referencias or not grupos_precio:
                continue
            
            try:
                errores = []
                
                for ref in referencias:
                    ancho = ref.get('ancho_cm')
                    if ancho is None:
                        continue
                    
                    ancho_str = str(ancho)
                    
                    # 1) Verificar que existe entrada para este ancho
                    if ancho_str not in por_ancho:
                        errores.append(f"Falta ancho {ancho} en por_ancho")
                        continue
                    
                    # 2) Verificar que existen todos los grupos
                    precios_ancho = por_ancho[ancho_str]
                    for grupo in grupos_precio:
                        grupo_key = f"GRUPO_{grupo}"
                        if grupo_key not in precios_ancho:
                            errores.append(f"Falta {grupo_key} para ancho {ancho}")
                
                if errores:
                    self.registrar_resultado(f'T-F2-05[{config_id}]', 'BLOQUEANTE', False, 
                        "; ".join(errores[:3]), id_modulo)  # Limitamos a 3 errores
                    continue
                
                self.registrar_resultado(f'T-F2-05[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-05[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_06(self, id_modulo: str, modulo: Dict):
        """T-F2-06: Mano: aplicabilidad y valores permitidos"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            referencias = config.get('referencias', [])
            mano_aplicable = config.get('mano_aplicable', False)
            
            if not referencias:
                continue
            
            try:
                errores = []
                
                for ref in referencias:
                    codigo = ref.get('codigo_referencia', 'sin_codigo')
                    mano = ref.get('mano')
                    
                    if not mano_aplicable:
                        # No debe tener mano o debe ser null
                        if mano is not None and mano != '':
                            errores.append(f"Referencia {codigo} tiene mano pero no aplica")
                    else:
                        # Debe tener mano = "I/D"
                        if mano != "I/D":
                            errores.append(f"Referencia {codigo} sin mano válida (esperado 'I/D')")
                
                if errores:
                    self.registrar_resultado(f'T-F2-06[{config_id}]', 'BLOQUEANTE', False, 
                        errores[0], id_modulo)  # Mostramos el primer error
                    continue
                
                self.registrar_resultado(f'T-F2-06[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-06[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_07(self, id_modulo: str, modulo: Dict):
        """T-F2-07: Grupos de precio coherentes (no inferidos)"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            precios = config.get('precios', {})
            grupos_precio = set(precios.get('grupos_precio', []))
            puntos = precios.get('puntos', {})
            por_ancho = puntos.get('por_ancho', {})
            
            if not grupos_precio:
                continue
            
            try:
                # Obtener todos los grupos que aparecen en los puntos
                grupos_en_puntos = set()
                for ancho_data in por_ancho.values():
                    for key in ancho_data.keys():
                        if key.startswith('GRUPO_'):
                            grupo_num = int(key.split('_')[1])
                            grupos_en_puntos.add(grupo_num)
                
                # Verificar coherencia
                if grupos_precio != grupos_en_puntos:
                    self.registrar_resultado(f'T-F2-07[{config_id}]', 'BLOQUEANTE', False, 
                        f"Grupos declarados {grupos_precio} != grupos en puntos {grupos_en_puntos}", id_modulo)
                    continue
                
                self.registrar_resultado(f'T-F2-07[{config_id}]', 'BLOQUEANTE', True, 
                    "OK", id_modulo)
                
            except Exception as e:
                self.registrar_resultado(f'T-F2-07[{config_id}]', 'BLOQUEANTE', False, 
                    f"Error: {str(e)}", id_modulo)
    
    def test_f2_08(self, id_modulo: str, modulo: Dict):
        """T-F2-08: Composición presente (AVISO)"""
        configuraciones = modulo.get('configuraciones', [])
        
        sin_composicion = 0
        for config in configuraciones:
            composicion = config.get('composicion', {})
            componentes = composicion.get('componentes', [])
            frentes = composicion.get('frentes', {})
            
            if not componentes and not frentes:
                sin_composicion += 1
        
        if sin_composicion > 0:
            self.registrar_resultado('T-F2-08', 'AVISO', False, 
                f"Composición vacía en {sin_composicion} configuración(es)", id_modulo)
        else:
            self.registrar_resultado('T-F2-08', 'AVISO', True, "OK", id_modulo)
    
    def test_f2_09(self, id_modulo: str, modulo: Dict):
        """T-F2-09: Duplicados de referencia (AVISO)"""
        configuraciones = modulo.get('configuraciones', [])
        
        for idx, config in enumerate(configuraciones):
            config_id = config.get('id_configuracion', f'config_{idx}')
            referencias = config.get('referencias', [])
            
            codigos = [ref.get('codigo_referencia') for ref in referencias if ref.get('codigo_referencia')]
            duplicados = [cod for cod in set(codigos) if codigos.count(cod) > 1]
            
            if duplicados:
                self.registrar_resultado(f'T-F2-09[{config_id}]', 'AVISO', False, 
                    f"Referencias duplicadas: {duplicados}", id_modulo)
            else:
                self.registrar_resultado(f'T-F2-09[{config_id}]', 'AVISO', True, 
                    "OK", id_modulo)
    
    def test_f2_10(self, id_modulo: str, modulo: Dict):
        """T-F2-10: Cobertura de fuentes (AVISO)"""
        configuraciones = modulo.get('configuraciones', [])
        
        sin_fuentes_completas = 0
        for config in configuraciones:
            fuentes = config.get('fuentes_configuracion', [])
            for fuente in fuentes:
                if not all(key in fuente for key in ['pagina_pdf', 'fichero_json', 'tipo_pagina']):
                    sin_fuentes_completas += 1
                    break
        
        if sin_fuentes_completas > 0:
            self.registrar_resultado('T-F2-10', 'AVISO', False, 
                f"Fuentes incompletas en {sin_fuentes_completas} configuración(es)", id_modulo)
        else:
            self.registrar_resultado('T-F2-10', 'AVISO', True, "OK", id_modulo)
    
    def mostrar_resumen(self):
        """Muestra resumen de resultados"""
        print("\n" + "="*80)
        print("RESUMEN DE VALIDACIÓN")
        print("="*80)
        
        bloqueantes_ok = sum(1 for r in self.resultados if r['severidad'] == 'BLOQUEANTE' and r['resultado'])
        bloqueantes_fail = sum(1 for r in self.resultados if r['severidad'] == 'BLOQUEANTE' and not r['resultado'])
        avisos_ok = sum(1 for r in self.resultados if r['severidad'] == 'AVISO' and r['resultado'])
        avisos_fail = sum(1 for r in self.resultados if r['severidad'] == 'AVISO' and not r['resultado'])
        
        print(f"\nTests BLOQUEANTES:")
        print(f"  ✓ Pasados: {bloqueantes_ok}")
        print(f"  ✗ Fallidos: {bloqueantes_fail}")
        
        print(f"\nTests de AVISO:")
        print(f"  ✓ Pasados: {avisos_ok}")
        print(f"  ✗ Fallidos: {avisos_fail}")
        
        print(f"\nTotal de tests ejecutados: {len(self.resultados)}")
        
        # Mostrar módulos con fallos bloqueantes
        modulos_con_fallos = {}
        for r in self.resultados:
            if r['severidad'] == 'BLOQUEANTE' and not r['resultado']:
                modulo = r['modulo']
                if modulo not in modulos_con_fallos:
                    modulos_con_fallos[modulo] = []
                modulos_con_fallos[modulo].append(r['test_id'])
        
        if modulos_con_fallos:
            print(f"\n{'='*80}")
            print("MÓDULOS CON FALLOS BLOQUEANTES:")
            print("="*80)
            for modulo, tests in modulos_con_fallos.items():
                print(f"\n  Módulo {modulo}:")
                for test in tests:
                    print(f"    - {test}")
        
        # Estadística final
        total_modulos = len(set(r['modulo'] for r in self.resultados))
        modulos_invalidos = len(modulos_con_fallos)
        modulos_validos = total_modulos - modulos_invalidos
        
        print(f"\n{'='*80}")
        print(f"Total módulos analizados: {total_modulos}")
        print(f"Módulos válidos: {modulos_validos}")
        print(f"Módulos inválidos: {modulos_invalidos}")
        print("="*80)


def main():
    json_file = Path(__file__).parent / 'infoCatalogo' / 'catalogo_fase2.json'
    
    if not json_file.exists():
        print(f"Error: No se encuentra el archivo {json_file}")
        return
    
    print(f"Cargando: {json_file}")
    print()
    
    validador = ValidadorFase2(str(json_file))
    validador.ejecutar_todos_tests()


if __name__ == '__main__':
    main()
