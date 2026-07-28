"""
Compatibilidad para ejecutar el wrapper desde la raiz del repo.

La implementacion real vive en tools/catalogo_llm/catalogo_wrapper.py.
"""

from tools.catalogo_llm.catalogo_wrapper import *  # noqa: F401,F403
from tools.catalogo_llm.catalogo_wrapper import main


if __name__ == "__main__":
    main()
