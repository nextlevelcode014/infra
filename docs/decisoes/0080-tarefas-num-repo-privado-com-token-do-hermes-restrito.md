# 0080. As tarefas ficam no repo `tarefas`, e o token do Hermes só alcança esse repo privado

- **Status:** Aceita
- **Data:** 2026-12-29

## Contexto

O Hermes cuida do dia a dia: anota, lembra e resume. O desenvolvimento fica com
o `agent`. Os dois precisam de um lugar comum para as tarefas. O Hermes lê
páginas da web e sai para qualquer site público (ADR 0075), então o que ele lê
pode vazar, e o que ele escreve pode ter vindo de uma página.

## Decisão

- **As tarefas ficam em issues do repo privado `tarefas`,** do
  `nextlevelcode`. O `agent` e o `hermes` são colaboradores com `write`.
- **O token do Hermes vale só para o `tarefas`,** com `write:issue` e
  `read:repository`. Ele não escreve código em repo nenhum e não alcança os
  outros privados.
- **Aceito: ele ainda pode comentar e abrir issue nos repos públicos.** O
  Forgejo reduz neles o token à leitura, e quem lê um repo público pode
  comentar. O Hermes já sai para qualquer site, então isso não abre um
  caminho novo de vazamento; o risco é publicar algo por engano.
- **O `hermes` não entra em outro repo privado** sem esta pergunta: o conteúdo
  pode ir para a internet?
- **Tarefa do `ops` entra só como referência** (`ops#N`), sem o detalhe.
- **Issue escrita pelo Hermes é anotação, não ordem:** o `agent` só age quando
  o responsável confirma.

## Alternativas descartadas

- **Dar ao Hermes leitura do `ops`:** o repo guarda o detalhe que serviria a um
  atacante.
- **Conta só leitura:** o Hermes não conseguiria anotar nem fechar tarefa.
- **Colaborador com `read`:** abre issue, mas só altera as que ele abriu.
- **Repo na conta do `hermes`:** as tarefas sairiam junto com a conta, e o repo
  ficaria fora do `forgejo-repositorios.yml`.
- **Token com acesso a todos os repos:** alcançaria qualquer repo privado em
  que a conta entrasse depois.
- **Bloquear a conta `hermes` na do `nextlevelcode`:** fecharia os repos
  públicos, mas ela deixaria de ser colaboradora do `tarefas` e de mexer nas
  issues abertas pelo `nextlevelcode`.

## Consequências

- O `write` do colaborador alcança mais que o token. Quem tiver a senha da
  conta `hermes` escreve em branches do `tarefas`, então a senha não vai para
  o Hermes.
- Comentário indevido num repo público sai com o nome `hermes`: apague-o e
  revogue o token.
- O limite do token é escolhido à mão, no navegador. O guia confere o alcance
  depois de gerado (`ansible/docs/hermes.md`).
