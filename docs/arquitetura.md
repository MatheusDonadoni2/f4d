# Arquitetura (para quem vai contribuir)

## Camadas

```
src/formatador/
  core/     esquema de opções, config JSON, perfis, leitura/gravação de arquivos, checagem de segurança
  delphi/   lexer, passo de begin/end, layout e quebra de linhas
  sql/      lexer e formatador
  gui/      janela (PySide6): editor, painel de opções, popup antes/depois
  cli.py    f4d, fmtsql, formatador
```

A interface e a linha de comando usam o **mesmo núcleo** e o **mesmo JSON**. Só `gui/` depende do PySide6.

## Ideias principais

- **Um esquema único** (`core/schema.py`). Cada `Option` gera sozinha o controle da janela, a validação do JSON, o
  JSON Schema, a ajuda da CLI e o exemplo do popup (`core/examples.py`). Para criar uma opção, acrescente um `Option`
  e um exemplo, e rode `python scripts/gerar_schema.py`.
- **Delphi por tokens**, com uma pilha de blocos, sem árvore sintática completa. Isso permite formatar código
  incompleto, ao custo de alinhamentos simples.
- **Rede de segurança** (`core/engine.py`): depois de formatar, compara a sequência de tokens. Só espaços, quebras e
  maiúsculas podem mudar. Se algo diferir, devolve o original e avisa. Também avisa quando formatar o resultado de novo daria outro texto.
- **Configuração por arquivo:** a CLI procura o `formatador.json` mais próximo de cada arquivo (`core/config.py`).

## Desenvolvimento

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[gui,dev]"
.\.venv\Scripts\python -m pytest
```

Os testes de janela rodam em modo `offscreen`. Os exemplos em `exemplos/` e os dados em `tests/data/` dependem dos
bytes exatos (codificação e fim de linha), por isso o `.gitattributes` impede o Git de converter esses arquivos.

## Inspirações

O catálogo de opções foi desenhado olhando o formatador do RAD Studio, o [pasfmt](https://github.com/integrated-application-development/pasfmt),
o JEDI Code Format, o formatador do SSMS, o [sql-formatter](https://github.com/sql-formatter-org/sql-formatter),
o [SQLFluff](https://docs.sqlfluff.com/) e o [pgFormatter](https://github.com/darold/pgFormatter).
O código é original: nada foi copiado desses projetos.
