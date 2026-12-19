# f4d — Formatador Delphi & SQL

[![CI](https://github.com/MatheusDonadoni2/f4d/actions/workflows/ci.yml/badge.svg)](https://github.com/MatheusDonadoni2/f4d/actions/workflows/ci.yml)

Formata código **Delphi** e **SQL**, pela janela ou pela linha de comando, com as mesmas regras.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/janela-escura.png">
  <img alt="Janela do formatador, com as abas DELPHI e SQL e o painel de opções" src="docs/img/janela-clara.png">
</picture>

> **Beta (0.1.0).** Teste em uma cópia antes de usar `--write` em um projeto de verdade.
>
> **[⬇ Baixar para Windows](https://github.com/MatheusDonadoni2/f4d/releases)**

## Recursos

- **Duas abas**, DELPHI e SQL, com realce de sintaxe, números de linha e guias de indentação.
- **70 opções** (39 Delphi, 31 SQL). Passe o mouse em qualquer uma e veja o **antes e depois**.
- **Perfis:** crie os seus, importe e exporte em JSON. Só o perfil Padrão já vem pronto.
- **Linha de comando:** `f4d` (Delphi) e `fmtsql` (SQL) formatam pastas inteiras. `--check` serve para CI.
- **Configuração por projeto:** um `formatador.json` na raiz vale para a pasta e as subpastas.
- **Seguro:** se algo além de espaços, quebras de linha e maiúsculas mudar, devolve o original.
- **Aceita código incompleto** e preserva a codificação e o fim de linha do arquivo.

<img alt="Popup com o antes e o depois de uma opção" src="docs/img/popup-antes-depois.png" width="260">

## Instalar

**Windows:** baixe o `f4d-setup-*.exe` na página de [Releases](https://github.com/MatheusDonadoni2/f4d/releases).
Ele instala o aplicativo e os comandos `f4d` e `fmtsql`, sem pedir administrador. Só a linha de comando?
Baixe o `f4d.exe` avulso, que não precisa de instalação.

> O instalador não é assinado. Na primeira execução o Windows (SmartScreen) pode avisar:
> clique em **Mais informações** e depois em **Executar assim mesmo**.

**A partir do código**, com Python 3.10 ou mais novo (testado no 3.14):

```powershell
pip install ".[gui]"          # janela + linha de comando
pip install .                 # só a linha de comando, sem dependências
```

## Usar

```powershell
formatador-gui                 # abre a janela
f4d src -r --check             # lista o que mudaria (saída 1 se algo mudar)
f4d src -r --write             # formata a pasta
f4d Unit1.pas --diff           # mostra as diferenças
fmtsql script.sql --write      # SQL
f4d src -r --which-config      # mostra qual formatador.json vale para cada arquivo
```

## Configurar

Ajuste as opções na janela e exporte o JSON. Salve como `formatador.json` na raiz do projeto.
Para cada arquivo vale o `formatador.json` mais próximo, subindo as pastas. [Detalhes e todas as opções](docs/opcoes.md).

## Limites

- Não segue o formatador da Embarcadero nem lê os perfis dele. As opções são próprias.
- O Delphi é formatado por tokens, sem árvore sintática. Métodos anônimos e alinhamentos são simples.
- A opção de dialeto SQL ainda não altera o resultado.

Para contribuir, veja [docs/arquitetura.md](docs/arquitetura.md). Os exemplos para testar estão em [exemplos/](exemplos/).

## Licença

[MIT](LICENSE). Projeto independente, sem vínculo com a Embarcadero. Delphi é marca da Embarcadero.
A janela usa o [PySide6](https://doc.qt.io/qtforpython-6/) (Qt), sob LGPL.
