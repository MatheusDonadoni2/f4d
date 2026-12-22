# Opções e comportamento

Detalhes que não cabem no [README](../README.md). Para a lista completa de opções, rode `f4d --list-options` ou `fmtsql --list-options`.

## Interface gráfica

```powershell
formatador-gui          # ou: python -m formatador
```

- Abas **DELPHI** e **SQL** no cabeçalho (Ctrl+1 / Ctrl+2). **Ctrl+Enter** ou **F5** formata; *Colar e formatar*
  cola da área de transferência e formata.
- Painel **Configurações** (à direita; botão no cabeçalho mostra/oculta): grupos recolhíveis, busca de opções.
- **Exemplo antes/depois**: passe o mouse sobre qualquer opção e, após um instante, aparece um popup com um trecho de
  código de entrada e o resultado para cada valor da opção (o atual vem marcado). Os exemplos são gerados pelo
  próprio formatador, então sempre refletem o comportamento real.
- Tema **automático** (segue o sistema), claro ou escuro: menu `⋯` do cabeçalho.
- **Perfis**: só o perfil **Padrão** vem embutido. Todos os outros são seus:
  - *Novo perfil…* guarda as opções atuais com um nome; *Salvar* atualiza o perfil selecionado;
  - o menu `⋯` do painel importa um JSON como perfil novo, exporta a aba, restaura o padrão ou exclui o perfil;
  - arrastar um `.json` para a janela também importa. Importar nunca sobrescreve um perfil existente.
  - Cada linguagem tem sua própria lista de perfis. Um arquivo com as duas seções cria um perfil em cada aba.
- Dados do usuário ficam em `%APPDATA%\FormatadorDelphiSQL` (`profiles\delphi`, `profiles\sql`, `current.json`);
  a variável `FORMATADOR_HOME` troca essa pasta (uso portátil).

## Linha de comando

```powershell
f4d Unit1.pas                      # imprime o resultado (um arquivo)
f4d src --write                 # formata pasta inteira, gravando nos arquivos
f4d src --check                 # CI: código de saída 1 se algum arquivo mudaria
f4d Unit1.pas --diff               # mostra as diferenças
fmtsql script.sql -c formatador.json -w  # SQL com configuração exportada da interface
fmtsql script.sql -C keyword_case=lower -C comma_position=leading
get-content a.sql | fmtsql -             # entrada padrão
formatador delphi --list-options         # lista todas as opções e valores padrão
formatador --list-profiles                # perfis criados na interface
fmtsql script.sql --profile "Meu perfil" -w   # usa um perfil salvo na interface
f4d --init                        # cria um formatador.json com todas as opções, na pasta atual
f4d update --check                # há versão nova? (saída 1 se houver; não baixa nada)
f4d update                        # atualiza o programa (pergunta antes; -y para não perguntar)
formatador --validate-config formatador.json
```

- Sem `-c`, procura `formatador.json` (ou `.formatador.json`) na pasta do arquivo e acima.
- `-p/--profile NOME` aplica um perfil salvo na interface (`Padrão` = valores padrão); `-C chave=valor` vem por último.
- `f4d update` consulta as Releases do GitHub, baixa `f4d-setup-X.Y.Z.exe`, confere o SHA-256 com o `SHA256SUMS.txt` da mesma
  Release e só então roda o instalador, que fecha o `f4d` em uso e atualiza. Se o hash não bater, ou o `SHA256SUMS.txt` faltar,
  nada é executado. O endereço de download precisa ser `https://github.com/MatheusDonadoni2/f4d/releases/download/…`.
  Só instalações feitas pelo instalador se atualizam sozinhas; `f4d.exe` avulso, pacote portátil e pip recebem o aviso e o link.
  Toda versão `0.x` conta como versão normal; versões de teste (`1.0.0-rc1`) só entram com `--pre`.
  O hash protege contra download corrompido; contra uma Release adulterada só ajudaria assinatura de código (ainda não há).
- Códigos de saída: `0` ok · `1` `--check` encontrou arquivos a alterar · `2` erro.
- Codificação e fim de linha do arquivo são preservados (UTF-8, UTF-8 com BOM, ANSI/cp1252, CRLF/LF).
- Em pastas, `f4d` varre `.pas .dpr .dpk .inc`; `fmtsql` varre `.sql .ddl .dml .prc .fnc .pks .pkb`.

## Formato do JSON de configuração

```json
{
  "format": "formatador-delphi-sql",
  "version": 1,
  "name": "Meu perfil",
  "delphi": {
    "indentation":    { "indent_size": 2, "use_tabs": false, "continuation_indent": 1 },
    "line_breaks":    { "begin_style": "always", "wrap_column": 120 },
    "capitalization": { "keyword_case": "lower", "type_case": "canonical" }
  },
  "sql": {
    "casing":  { "keyword_case": "upper", "function_case": "upper" },
    "lists":   { "comma_position": "trailing" },
    "clauses": { "logical_operator_position": "before" }
  }
}
```

- Qualquer seção/opção pode faltar: o que faltar fica no padrão. Opções desconhecidas ou inválidas geram
  **avisos** (não erros) e são ignoradas.
- [`schema/formatador-config.schema.json`](../schema/formatador-config.schema.json) é o JSON Schema (autocompletar no VS Code: `"$schema": "…"`).
  Exemplo completo em [exemplos/config-exemplo.json](../exemplos/config-exemplo.json).

## Opções principais

**Delphi** — indentação (tamanho, TAB, continuação, `case`, visibilidade, rotinas aninhadas) · espaços
(operadores, `:=`, vírgula, `:`, `if (x)`) · quebras (manter as do usuário, posição do `begin`, uma instrução por linha,
`uses` um por linha, linhas em branco, coluna de quebra) · capitalização (reservadas, diretivas, tipos, `True/False/nil`) ·
alinhamento (declarações, `:=`, comentários) · diretivas `{$IFDEF}` na coluna 0 · fim de linha ·
**blocos**: *Sempre usar begin/end* envolve em `begin…end` o corpo de uma única instrução de `if/else/for/while/with/on…do`
(opcionalmente também dos ramos do `case`). `else if` continua encadeado, corpos que já têm `begin` não mudam, e corpos
com diretiva `{$IFDEF}` no meio são deixados como estão. *Linha em branco antes/depois de blocos* separa do código vizinho os `for/while/with/if/try/case/repeat` de várias
linhas (nunca logo após um `begin`, nem antes do último `end`). *Métodos anônimos* (padrão **expandido**): como argumento, o método
começa em nova linha depois do `(`, com `begin`/`end` alinhados ao cabeçalho e o `)` fechando em linha própria; a opção
*compacto* mantém o `begin` na linha do cabeçalho. `begin` dos ramos de `case` também vai para linha própria
(exceto com `begin_style` = "Sempre na mesma linha").

**SQL** — dialeto · capitalização (palavras reservadas, funções, tipos, `NULL/TRUE/FALSE`, identificadores) ·
indentação · vírgula no fim/início da linha · SELECT um item por linha ou compacto · JOIN/ON · AND/OR antes/depois ·
largura de expressão em parênteses · `CASE` expandido/compacto · `CREATE TABLE` alinhado · linhas entre comandos ·
`;` em linha própria · remover comentários. Execute `formatador --list-options` para a lista completa.

## SQL dentro de strings Delphi

Com *Formatar o SQL dentro das strings* ligada (padrão: desligada), o SQL que está em texto Delphi é formatado com as
opções da aba SQL. Reconhece:

- `Q.SQL.Text := '...' + '...'`, `CommandText`, e constantes ou variáveis com `sql`, `query`, `qry`, `consulta` ou `script` no nome;
- sequências de `Q.SQL.Add('...')` seguidas, que viram um SQL só e voltam como várias chamadas `Add`;
- `ExecSQL`, `Execute`, `Open`, `Format('...', [...])` e literais `'''...'''` do Delphi 12.

*Como escrever o SQL formatado*: **Como o código já estava** (padrão) mantém `'''` onde já existe e usa `+` nos demais;
**Uma linha por pedaço** usa `'...' +`; **Literal de várias linhas** usa `'''...'''` (só Delphi 12 ou mais novo).
O literal vai por inteiro nas linhas de baixo: o `'''` um nível dentro da instrução, o SQL mais um nível, e o `'''` de fechamento alinhado ao de abertura:

```pascal
const
  SQL_EXEMPLO =
    '''
      SELECT
          COLUNA_1,
          COLUNA_2
      FROM TESTE
      WHERE TESTE_1 = :TESTE
    ''';
```

Garantias: partes de código (`IntToStr(X)`, `QuotedStr(S)`) e marcadores do `Format` (`%s`, `%d`) ficam onde estão, e trechos
com código no meio sempre usam `+`, porque o `'''` não aceita código dentro. Só mexe em texto que começa com um comando SQL
(`select`, `insert`, `update`…), nunca em comparações (`Q.SQL.Text = '...'`) nem em `ShowMessage`. Antes de trocar, confere
que o SQL novo tem os mesmos tokens do antigo; se não tiver, deixa o trecho como estava e avisa.

## O que o formatador faz (e não faz)

- Delphi: baseado em tokens + pilha de blocos (`begin/try/case/class/record/var…`), **sem árvore sintática completa**;
  por isso aceita código incompleto. Casos como blocos `asm`, strings multilinha `'''`, genéricos `TList<T>`,
  diretivas de compilador e atributos são tratados. Alinhamentos e a indentação de métodos anônimos são simples.
- A opção de dialeto SQL ainda é **reservada**: não altera o resultado (o popup da opção avisa isso).
- SQL: reconhece SELECT/INSERT/UPDATE/DELETE/MERGE/CTE/UNION/CASE/subconsultas/CREATE TABLE e comandos T-SQL
  (`GO`, `BEGIN…END`, `IF/ELSE`). Outros comandos recebem espaçamento e capitalização, sem quebras elaboradas.
- Comentários e literais nunca são alterados. Marcações `// fmt:off` ainda **não** existem (ideia futura).

## Editor

O editor de cada aba mostra **números de linha** e **guias verticais de indentação**, uma por nível de aninhamento. A
guia do nível onde está o cursor fica destacada. As guias seguem o tamanho de indentação configurado na aba (ou a
largura do TAB, se "Usar TAB" estiver ligado). Linhas em branco herdam o menor nível entre as linhas vizinhas, e as guias
ficam contínuas dentro de um bloco. Os dois recursos podem ser desligados no menu `⋯` do cabeçalho (*Mostrar números de
linha* e *Mostrar guias de indentação*); a escolha fica guardada.

## Quebra de parâmetros (grupo "Quebras de linha")

Duas opções, desligadas por padrão, só agem quando a linha passa da **coluna de quebra automática**:

- *Um argumento por linha ao passar da coluna máxima*: a chamada quebra depois do `(`, cada argumento vai para uma
  linha e o `)` fecha em linha própria. Começa pelo parêntese mais externo e só desce para chamadas aninhadas se o
  pedaço ainda não couber.
- *Parâmetros da assinatura por tipo ao passar da coluna máxima*: o mesmo para a assinatura de um método. Cada grupo
  de parâmetros do mesmo tipo (`A, B: string;`) fica em uma linha. O formatador não junta nem separa parâmetros, usa os
  grupos que já estão no código.

Um `(` que já tem quebra logo depois continua com um argumento (ou grupo) por linha, mesmo que caiba na linha, e isso
mantém o resultado estável ao formatar de novo. Isso só vale com *Manter quebras de linha existentes* ligada. Em uma
chamada com método anônimo de várias linhas como argumento, a expansão acontece quando a primeira linha da chamada
(até o método anônimo) passa da coluna de quebra.

*Refazer as quebras do usuário em listas que passam da coluna máxima* (ligada por padrão): se os parâmetros de uma
chamada ou assinatura já estavam quebrados em várias linhas, mas, juntos, passam da coluna de quebra, as quebras do
usuário são ignoradas e o texto é reposicionado pela quebra padrão. O resultado é o mesmo de quem nunca quebrou a lista
à mão. Se a lista cabe na linha, as quebras do usuário ficam como estão. Listas com comentário, diretiva `{$IFDEF}` ou
método anônimo no meio não são mexidas. Desligada, as quebras do usuário continuam e a quebra automática se soma a elas.
Nas assinaturas, a quebra automática também pode acontecer depois de `;`, não só de `,`.

*Juntar os parâmetros da assinatura em uma linha quando cabem* (ligada por padrão): na declaração ou na implementação de
um método, se os parâmetros estavam em várias linhas mas, juntos, cabem na coluna de quebra, a assinatura vira uma linha
só. Se não couberem, vale a opção anterior. Chamadas que cabem na linha continuam com as quebras que você fez. Assinaturas
com comentário ou diretiva no meio não mudam, e com a coluna de quebra em 0 nada é juntado.

*Linha em branco antes e depois de assinatura quebrada em várias linhas* (desligada por padrão): separa do código vizinho
a declaração (ou o cabeçalho da implementação) de um método cujos parâmetros ocupam mais de uma linha. Não coloca linha em
branco logo depois de `private`/`public`, nem antes do `end` da classe, nem entre o cabeçalho e o `begin` ou `var` do
corpo, e um comentário colado na assinatura vai junto com ela.

## Layout do `case`

Com *Indentar rótulos do case* e *begin do ramo do case alinhado ao rótulo* ligadas (padrão), o `case` sai assim: o
rótulo (`1, 2:` ou `else`) e o seu `begin` ficam no mesmo nível, o corpo um nível dentro e o `end;` alinhado ao `begin`.
Desligando a segunda opção, o `begin` fica um nível dentro do rótulo.

## Qual configuração a linha de comando usa

Para **cada arquivo**, na ordem:

1. `-c ARQ`, se foi informado: vale para todos os arquivos.
2. Senão, o `formatador.json` (ou `.formatador.json`) **mais próximo**, procurado na **pasta do arquivo** e depois em cada
   pasta acima, até a raiz do disco. Em uma mesma pasta, `formatador.json` tem preferência. A pasta de onde você roda o
   comando não importa.
3. Senão, os padrões embutidos.

Depois disso entram `--profile` e `-C chave=valor`, por cima. Regras que evitam surpresa:

- **Não há mistura.** A configuração mais próxima vale sozinha. O que ela não define volta ao padrão, e não ao que o
  `formatador.json` de uma pasta acima define.
- **Cada arquivo procura a sua.** Subpastas com o próprio `formatador.json` usam o delas.
- **Entrada padrão (`-`):** não há pasta de arquivo, então a busca começa na **pasta atual**.
- `--no-config` ignora todo `formatador.json` (usa os padrões embutidos). `-c`, `--profile` e `-C` continuam valendo.

Para conferir antes de formatar, sem alterar nada:

```powershell
f4d src --which-config
```
```
D:\proj\src\uA.pas  <-  D:\proj\formatador.json
D:\proj\src\legado\uB.pas  <-  D:\proj\src\legado\formatador.json
D:\outro\uC.pas  <-  padrões embutidos (nenhum formatador.json encontrado)
```

Dica: deixe **um** `formatador.json` na raiz do projeto e só crie outros em subpastas que realmente precisem de regras
diferentes. Em integração contínua, passe `-c formatador.json` para não depender da busca.
