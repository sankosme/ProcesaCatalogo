# Estructura del Proyecto - Procesador de Catálogos IDML

## 📁 Organización de Directorios

```
procesaCatalogo/
├── src/                          # Código fuente principal
│   ├── core/                     # Módulos core del sistema
│   │   ├── idml_extractor.py    # Extractor IDML con corrección de geometría
│   │   ├── procesaCatalogo_Fase1.py
│   │   ├── procesaCatalogo_Fase2.py
│   │   └── extractor_fase2_idml_v2.py
│   └── utils/                    # Utilidades
│       └── table_parser.py
│
├── scripts/                      # Scripts auxiliares
│   ├── debug/                    # Scripts de depuración
│   ├── validation/               # Scripts de validación
│   └── analysis/                 # Scripts de análisis
│
├── tests/                        # Tests unitarios
│
├── docs/                         # Documentación
│   ├── errores_solucionados.md  # Timeline de correcciones
│   └── CORRECCION_SEPARACION_CODIGOS.md
│
├── data/                         # Datos de entrada
│   └── input/
│       ├── idml/                 # Archivos IDML originales
│       ├── indd/                 # Archivos InDesign
│       └── catalogo/             # Info del catálogo
│
├── output/                       # Salidas del procesamiento
│   ├── json_fase1/              # JSON extraídos de IDML
│   ├── json_fase2/              # JSON procesados semánticamente
│   └── reports/                  # Reportes de validación
│
├── logs/                         # Archivos de log
│
├── run_fase1_idml.py            # 🚀 Ejecutar Fase 1
├── run_fase2_idml.py            # 🚀 Ejecutar Fase 2
└── requirements.txt              # Dependencias Python
```

## 🚀 Scripts Principales

### Fase 1: Extracción IDML → JSON
```bash
python run_fase1_idml.py --idml-dir data/input/idml --output-dir output/json_fase1
```

### Fase 2: Procesamiento Semántico
```bash
python run_fase2_idml.py
```

## 📚 Documentación Importante

- **errores_solucionados.md**: Timeline de bugs críticos resueltos
- **CORRECCION_SEPARACION_CODIGOS.md**: Documentación técnica de correcciones

## 🔧 Desarrollo

Todos los módulos core están en `src/core/`. Para modificar el comportamiento principal:
- Extracción IDML: `src/core/idml_extractor.py`
- Procesamiento Fase 1: `src/core/procesaCatalogo_Fase1.py`
- Procesamiento Fase 2: `src/core/procesaCatalogo_Fase2.py`
