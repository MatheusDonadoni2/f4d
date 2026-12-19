"""``python -m formatador``: sem argumentos abre a interface gráfica; com argumentos, a CLI."""

import sys


def main() -> None:
    if len(sys.argv) <= 1:
        from .gui.app import main as gui_main
        gui_main()
    else:
        from .cli import main_auto
        main_auto()


main()
