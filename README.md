# f4d — Formatador Delphi & SQL

[![CI](https://github.com/MatheusDonadoni2/f4d/actions/workflows/ci.yml/badge.svg)](https://github.com/MatheusDonadoni2/f4d/actions/workflows/ci.yml)

Formata código **Delphi** e **SQL**, pela janela ou pela linha de comando, com as mesmas regras.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/janela-escura.png">
  <img alt="Janela do formatador, com as abas DELPHI e SQL e o painel de opções" src="docs/img/janela-clara.png">
</picture>

> **Beta (0.4.0).** Teste em uma cópia antes de usar `--write` em um projeto de verdade.
>
> **[⬇ Baixar para Windows](https://github.com/MatheusDonadoni2/f4d/releases)**

## Recursos

- **Duas abas**, DELPHI e SQL, com realce de sintaxe, números de linha e guias de indentação.
- **72 opções** (41 Delphi, 31 SQL). Passe o mouse em qualquer uma e veja o **antes e depois**.
- **Perfis:** crie os seus, importe e exporte em JSON. Só o perfil Padrão já vem pronto.
- **SQL dentro do Delphi:** formata o SQL de `Query.SQL.Text := '...'`, `SQL.Add('...')`, `Format('...')` e escreve com `+` ou com `'''...'''` (Delphi 12).
- **Linha de comando:** `f4d` (Delphi) e `fmtsql` (SQL) formatam pastas inteiras. [Todos os comandos](#comandos).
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

## Comandos

Três nomes, as mesmas regras. Tudo funciona em pastas inteiras (com as subpastas).

| Comando | Para quê |
|---|---|
| `f4d` | formata **Delphi**. Com a palavra `sql`, formata SQL também: `f4d sql script.sql` |
| `fmtsql` | formata **SQL** |
| `formatador-gui` | abre a **janela** |

O jeito de usar é sempre o mesmo: **comando + o que formatar + o que fazer**. Os exemplos usam `f4d`; com `fmtsql` é igual.

### Formatar

| Escreva | O que acontece |
|---|---|
| `f4d Unit1.pas` | mostra o resultado na tela, sem mexer no arquivo |
| `f4d src --check` | lista o que mudaria e **não altera nada**. Sai com 1 se houver algo (use no CI) |
| `f4d src --diff` | mostra o que mudaria, linha a linha |
| `f4d src --write` | formata e **grava** nos arquivos (atalho: `-w`) |
| `f4d src --write --backup` | grava e guarda uma cópia `.bak` de cada original |
| `f4d src --no-recursive` | só os arquivos da pasta, sem entrar nas subpastas |
| `f4d --changed --write` | formata **só o que mudou no git**: alterados, preparados e novos (a partir da pasta atual) |
| `f4d --staged --check` | confere só o que já está preparado (`git add`). Serve para o hook de pré-commit |
| `f4d sql scripts` | formata os `.sql` de uma pasta |
| `Get-Content Unit1.pas \| f4d -` | formata o que vem pela entrada padrão (o `-` é o "arquivo") |

### Escolher as regras

Sem nada, vale o `formatador.json` mais próximo do arquivo (na pasta dele ou acima); sem ele, os padrões.

| Escreva | O que acontece |
|---|---|
| `f4d --init` | cria um `formatador.json` com todas as opções, na pasta atual, para você editar |
| `-c regras.json` | usa este arquivo em todos os arquivos |
| `-p "Meu perfil"` | usa um perfil que você criou na janela |
| `-C wrap_column=100` | muda uma opção só desta vez (pode repetir) |
| `--no-config` | ignora todo `formatador.json` |
| `--which-config` | mostra qual configuração vale para cada arquivo, sem formatar |

### Consultar

Estes não formatam nada.

| Escreva | O que acontece |
|---|---|
| `f4d --list-options` | lista todas as opções e os valores padrão |
| `f4d --list-profiles` | lista os perfis criados na janela |
| `f4d --dump-config` | mostra na tela a configuração que valeria (as opções e seus valores) |
| `f4d --validate-config formatador.json` | confere se o arquivo está correto |

### Atualizar

| Escreva | O que acontece |
|---|---|
| `f4d update --check` | diz se há versão nova (sai com 1 se houver). Não baixa nem instala nada |
| `f4d update` | pergunta, baixa o instalador da versão nova, **confere o hash** e atualiza (`-y` não pergunta) |

Só quem instalou pelo instalador se atualiza sozinho; o `f4d.exe` avulso e o pacote portátil recebem o aviso e o link. A internet só é usada quando você roda este comando.

### Outros

| Escreva | O que acontece |
|---|---|
| `-q` | só mostra erros |
| `--no-color` | sem cores (o padrão só colore no terminal; a variável `NO_COLOR` também desliga) |
| `--color=always` | força as cores, mesmo redirecionando a saída |
| `--ext .dpr2` | trata também esta extensão ao varrer pastas |
| `--encoding cp1252` | força a codificação de leitura (o padrão detecta sozinho) |
| `--no-safety` | desliga a checagem que devolve o original se algo além de espaços e maiúsculas mudar |
| `-V` | mostra a versão |
| `-h` | mostra a ajuda, em português e com exemplos |

**Cores:** no terminal, o `--diff` mostra o que saiu em vermelho e o que entrou em verde, com o trecho que mudou destacado (útil para ver espaços). Erros ficam em vermelho e avisos em amarelo. O código formatado nunca recebe cor, e ao redirecionar para um arquivo ou outro comando as cores somem sozinhas.

Sem argumentos, o comando mostra uma ajuda curta. Se você errar o nome de uma opção, ele sugere a certa.

### Códigos de saída

| Código | Quer dizer |
|---|---|
| `0` | tudo certo |
| `1` | `--check` achou arquivos que mudariam |
| `2` | erro (arquivo não encontrado, opção inválida, configuração com problema…) |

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
