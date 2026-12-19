# Exemplo: componente de cálculo (árvore de pastas)

Projeto Delphi fictício, só para testar o formatador em **vários arquivos e pastas aninhadas**. Os `.pas` estão
propositalmente mal formatados (sem espaços em operadores, `begin` colado, tudo em uma linha etc.). Não é para compilar.

```
Calculadora.dpr                     programa principal (testa a extensão .dpr)
src/
  core/         uTipos, uExcecoes, uCalculoBase      records, enums, exceções, interface com GUID, classe abstrata, genéricos
  operacoes/    uOperacoesBasicas, uOperacoesFinanceiras, uOperacaoFactory
                                                     case com faixas, repeat/while, métodos anônimos (inclusive com var local)
  componente/   uCalculadora                         TComponent, published, eventos, overload, Register, {$R *.dcr}
  dados/        uRepositorioHistorico, uConfiguracao SQL em strings, try/finally, with, singleton, initialization/finalization
  util/         uMatematica, uFormatacao, Calculadora.inc   inline, overload, goto/label, bloco asm, diretivas, arquivo .inc
  ui/forms/     ufrmCalculadora, ufrmHistorico       .pas + .dfm
  ui/frames/    ufraTeclado                          .pas + .dfm
casos/
  01_ja_formatado/             já está no padrão: não deve mudar nada
  02_tudo_em_uma_linha/        unit inteira em uma linha só
  03_comentarios_e_diretivas/  // { } (* *) comentários, {$IFDEF}, {$REGION}, comentários colados no código
  04_codigo_incompleto/        código quebrado de propósito (parênteses e blocos sem fechar)
  05_codificacao/              cp1252 + CRLF, UTF-8 com BOM + CRLF, LF sem quebra no fim
```

## Como testar

Estes comandos usam os padrões embutidos, porque não há `formatador.json` nesta pasta. Para conferir
(`f4d exemplos\calculadora -r --which-config`) ou testar com outra configuração, use
`-c exemplos\config-exemplo.json`.

```powershell
f4d exemplos\calculadora -r --check          # lista o que mudaria (código de saída 1)
f4d exemplos\calculadora\src\core\uTipos.pas --diff
f4d exemplos\calculadora\src\core\uTipos.pas # imprime o resultado
```

Para gravar sem perder o original, trabalhe em uma cópia:

```powershell
Copy-Item exemplos\calculadora $env:TEMP\calc -Recurse
f4d $env:TEMP\calc -r --write
f4d $env:TEMP\calc -r --check                # agora deve sair com 0
```

Opções para variar o resultado (`-C chave=valor`, pode repetir):

```powershell
f4d $env:TEMP\calc -r --check -C wrap_column=90 -C wrap_call_args_one_per_line=true -C wrap_signature_params_by_type=true
f4d $env:TEMP\calc -r --check -C always_begin_end=true -C blank_line_before_blocks=true -C use_tabs=true
```

## O que observar

- Os `.dfm` **não são lidos nem alterados**: a pasta é varrida só por `.pas .dpr .dpk .inc`.
- `casos/05_codificacao`: depois de `--write`, o arquivo cp1252 continua cp1252, o UTF-8 mantém o BOM e o CRLF
  continua CRLF.
- `casos/04_codigo_incompleto`: o formatador não falha nem avisa, mas depois do trecho quebrado o recuo fica
  torto, porque ele não sabe onde os blocos terminam. É esperado em código que não compila.
- `uOperacaoFactory.pas`: métodos anônimos passados como argumento, um deles com seção `var` local.
- `uRepositorioHistorico.pas` e `uTipos.pas`: assinaturas e listas longas para as opções de quebra por coluna.
