"""Ponto de entrada do executável avulso da linha de comando (PyInstaller).

O mesmo arquivo é copiado como f4d.exe e fmtsql.exe; o modo vem do nome (veja cli.main_by_name).
"""
from formatador.cli import main_by_name

if __name__ == "__main__":
    main_by_name()
