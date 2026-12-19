# 0065. Opsec é o estilo do que se publica: só entra o que serve a quem lê

- **Status:** Aceita
- **Data:** 2026-12-18

## Contexto

O repo é público: código, docs, ADRs, mensagens de commit, PRs e issues
ficam abertos a qualquer um. A regra até aqui era sobre segredo: valor de
credencial, nome da tailnet e IP Tailscale não aparecem em texto puro, e o
`verificar.py privacidade` e o hook barram isso.

Um texto pode não ter segredo nenhum e ainda assim contar a um estranho como
a infra funciona: um incidente narrado com o que foi exposto, a lista do que
roda em cada máquina, a cadeia por onde algo é publicado, ou a falha de uma
defesa que ainda não foi corrigida. Nada disso ajuda quem lê o repo para
usar ou manter a coisa, e tudo isso ajuda quem procura por onde entrar.

## Decisão

Além do segredo, o critério do que entra é **servir a quem lê**:

- **O porquê técnico fica; a narrativa sai.** ADR guarda o problema, as
  forças em jogo e o que foi descartado. Armadilha descreve o mecanismo e a
  correção. Não entram o que aconteceu, quando e com qual host.
- **Fica de fora, mesmo sem segredo:** incidente e vazamento, inclusive o
  que foi exposto e se ainda vale; inventário e especificação além do que o
  código declara; a cadeia de hospedagem e publicação; a defesa de um host
  específico e as falhas dela; motivo ou plano pessoal.
- **Evidência do PR na forma genérica.** O contrato de evidências continua:
  classe do risco, o que não foi comprovado, versões. O detalhe que serviria
  a um atacante vai numa issue privada, que o PR pode citar ("resultado
  sanitizado referenciado", `docs/fluxo-de-mudanca.md`).
- **O destino privado é o repo `ops`**, criado para isso: issues com o
  contexto que sai daqui. O `agent` tem `read`, que basta para ler e abrir
  issue. A pendência que é uma falha de defesa também vai para lá, e não
  para uma issue do infra; a issue pública que já descreve uma falha aberta
  é copiada para lá e apagada aqui (fechar não basta: issue fechada continua
  visível). A regra depende de ele continuar privado: confira com
  `gt api repos/nextlevelcode/ops -q .private` (deve dar `true`).
- **Vale para o texto novo.** O que já existe é limpo por PR. Num ADR
  aceito, a limpeza tira só a narrativa e não muda a decisão: é uma exceção
  ao "ADR aceito não se reescreve", que existe para preservar a decisão, e
  ela fica preservada.

## Alternativas descartadas

- **Só o grep do hook.** Pega valor com forma conhecida (nome da tailnet,
  IP), não contexto em prosa.
- **Guardar o contexto no `claude-config`**, que já é privado. Lá é a
  config do agente; misturar plano, lacuna e falha aberta com instrução
  dificulta achar os dois.
- **Tornar o repo privado.** O repo público mostra o trabalho e serve de
  referência; o que precisa sair é pouco e cabe numa regra de escrita.

## Consequências

- O `AGENTS.md` tem a regra, e o `revisor-infra` confere no diff (item 10).
  Mensagem de commit, PR e issue ficam com quem escreve, e a rotina de
  entrega do agente relê esses textos antes de publicar (o `/entregar` e a
  skill do Codex, no `claude-config`).
- Issue aberta que descreve uma falha de defesa sai do tracker público e
  vai para o privado.
- A mesma regra vale no `lab` e nas instruções globais do agente.
