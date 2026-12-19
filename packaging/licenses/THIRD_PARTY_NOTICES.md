# Componentes de terceiros

O Formatador Delphi & SQL (f4d) é distribuído sob a licença MIT (veja `LICENSE-f4d-MIT.txt`).
Os pacotes de instalação incluem os componentes abaixo, cada um sob a sua licença.

| Componente | Para que serve | Licença |
|---|---|---|
| **Qt 6** e **PySide6** (inclui o shiboken6) | A janela do aplicativo | LGPL-3.0 (também oferecido em GPL-2.0 e GPL-3.0; este projeto usa a opção LGPL-3.0) |
| **Python** | Interpretador embutido no executável | Licença da Python Software Foundation (PSF) |
| **PyInstaller** (só o programa de partida) | Empacota o Python e o código em executáveis | GPL-2.0 com exceção que permite distribuir qualquer programa gerado por ele |

## Qt / PySide6 (LGPL-3.0)

O aplicativo usa o Qt por ligação dinâmica e **não modifica** o Qt. As bibliotecas do Qt ficam em
`app\_internal\PySide6` (arquivos `Qt6*.dll` e a pasta `plugins`), separadas do executável. Você pode substituí-las por
outra compilação compatível do Qt/PySide6 da mesma versão e o aplicativo continua funcionando.

O código-fonte do f4d e os scripts que geram os executáveis (`packaging/` e `scripts/build_windows.ps1`) estão em
<https://github.com/MatheusDonadoni2/f4d>. O código-fonte do Qt e do PySide6 está em <https://code.qt.io>.

Os textos completos das licenças ficam nesta pasta (`LGPL-3.0.txt` e `GPL-3.0.txt`) quando o pacote é gerado.
