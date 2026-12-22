# Changelog

## [0.5.0] — 2026-12-22
- Nova opção *Juntar os parâmetros da assinatura em uma linha quando cabem* (ligada por padrão): declarações e implementações de método cujos parâmetros estavam em várias linhas, mas cabem na coluna máxima, viram uma linha só. Antes as quebras do usuário ficavam mesmo quando tudo cabia. Para manter o comportamento antigo, desligue a opção.
- Nova opção *Linha em branco antes e depois de assinatura quebrada em várias linhas* (desligada por padrão): separa do código vizinho o método cujos parâmetros ocupam mais de uma linha, sem linha em branco logo depois de `private`, antes do `end` da classe ou entre o cabeçalho e o corpo.
- Corrige o `f4d update` em cópias feitas pelo instalador: ele achava que o `f4d.exe` era o avulso e recusava atualizar, porque procurava o desinstalador só na pasta `cli`. Agora também olha a pasta do programa. Quem já tem a 0.4.0 ou anterior instalada precisa rodar o instalador novo uma vez; dali em diante o `f4d update` funciona.

## [0.4.0] — 2026-12-22
- Nova opção *Refazer as quebras do usuário em listas que passam da coluna máxima* (ligada por padrão): parâmetros de chamadas e assinaturas que já estavam quebrados à mão, mas que juntos passam da coluna de quebra, são reposicionados pela quebra padrão em vez de somar a quebra automática às do usuário. Listas que cabem na linha, ou que têm comentário, diretiva ou método anônimo no meio, não mudam. Nas assinaturas, a quebra automática também pode cair depois de `;`.
- O SQL escrito como literal `'''...'''` agora fica por inteiro nas linhas de baixo: o `'''` um nível dentro da instrução, o SQL mais um nível e o `'''` de fechamento alinhado ao de abertura (antes o `'''` ficava na linha do `:=` ou do `(`). Vale para atribuições, constantes e argumentos (`Add`, `Format`, `Open`).

## [0.3.0] — 2026-12-21
- Novo `f4d update`: atualiza o programa pela linha de comando. `--check` só diz se há versão nova; sem ele baixa o instalador da Release, confere o hash com o `SHA256SUMS.txt` e roda o instalador, depois de perguntar (`-y` não pergunta). Só quem instalou pelo instalador se atualiza sozinho; as outras cópias recebem o aviso e o link.
- **SQL dentro de strings Delphi** (opção nova, desligada por padrão): formata, com as opções de SQL, o texto de `Q.SQL.Text := '...' + '...'`, sequências de `Q.SQL.Add('...')`, `ExecSQL`, `Format('...')` e constantes com `sql`/`query` no nome. Partes de código e marcadores do `Format` ficam no lugar, e o trecho só é trocado se o SQL tiver os mesmos tokens de antes.
- Nova opção para escrever o SQL como literal de várias linhas `'''...'''` (Delphi 12) em vez de `'...' + '...'`; o padrão mantém o que o código já usa. O Delphi agora também lê literais de várias linhas com 5, 7… aspas.
- Novo `--changed`: formata só os arquivos que o git mostra como alterados, preparados ou novos (`f4d --changed --write`). Novo `--staged`: só os preparados com `git add`, bom para o hook de pré-commit (`f4d --staged --check`). Se nada mudou, sai com 0.

## [0.2.0] — 2026-12-20
- Ícone próprio no aplicativo, nos executáveis e no instalador.
- O rodapé do editor diz "1 linha" no singular.
- Linha de comando mais fácil de usar:
  - ajuda em português, agrupada e com exemplos no começo; sem argumentos mostra uma ajuda curta;
  - **pastas entram nas subpastas por padrão** (antes era preciso `-r`, que continua aceito; para o comportamento antigo use `--no-recursive`);
  - erro de digitação em uma opção sugere a certa (`--chek` → `--check`) e as mensagens de erro saem em português;
  - `f4d sql arquivo.sql` e `fmtsql delphi arquivo.pas`: a palavra da linguagem funciona em todos os comandos;
  - `f4d arquivo.sql` (ou `fmtsql arquivo.pas`) agora avisa que o arquivo é da outra linguagem, em vez de formatar errado;
  - `--check` e `--write` terminam com um resumo e dizem como aplicar as mudanças;
  - novo `--init` cria um `formatador.json` completo na pasta atual; novo `-V` para a versão;
  - cores no terminal: `--diff` em vermelho e verde, com o trecho alterado em destaque; erros em vermelho, avisos em amarelo, `seria alterado:` e `formatado:` coloridos. Só em terminal (`--no-color`, `--color=never|always` e `NO_COLOR` controlam); o código formatado nunca é colorido;
  - corrigido: `f4d --dump-config > formatador.json` falhava, porque o arquivo vazio criado pelo shell era lido como configuração.

## [0.1.0] — 2026-12-19
Primeira versão (beta).
- Interface com abas DELPHI e SQL, perfis, importação e exportação de JSON.
- Linha de comando `f4d` (Delphi) e `fmtsql` (SQL), com `--check`, `--diff`, `--write` e busca de `formatador.json`.
- 70 opções (39 Delphi, 31 SQL), cada uma com exemplo antes/depois.
