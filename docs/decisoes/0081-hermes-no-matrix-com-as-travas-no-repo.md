# 0081. O Hermes conversa pelo Matrix, com as travas e a skill das tarefas no repo

- **Status:** Aceita
- **Data:** 2026-12-29

## Contexto

O Hermes escreve no próprio `config.yaml` e no próprio `.env` (ADR 0075). Ao
ganhar um canal de mensagens e um token (ADR 0080), parte da configuração não
pode depender dele.

## Decisão

- **No repo fica o que ele não deve mudar:** a cifra obrigatória e a recusa de
  "todos os usuários", em `/etc/hermes/.env`, e a skill das tarefas, em
  `/opt/skills`. Os dois são montados só para leitura, e o primeiro vence a
  configuração dele.
- **No Hermes fica o resto:** modelo, tokens, usuários permitidos, `SOUL.md`,
  memória e agendamentos. O backup leva tudo isso.
- **O Tuwunel cifra toda sala nova.** `MATRIX_E2EE_MODE=required` só impede o
  Hermes de subir sem suporte à cifra; numa sala aberta, ele responde em texto
  aberto.
- **O usuário permitido é escolhido na tela do Hermes.** Fixá-lo no repo não o
  prende: a lista soma o pareamento e o `GATEWAY_ALLOWED_USERS`, que ficam nos
  dados dele. Quem barra estranhos é o servidor, sem cadastro e sem federação
  (ADR 0078).
- **O token das tarefas entra pela skill,** que o declara. O script só escreve
  no `tarefas`; o limite de verdade é o token.

## Alternativas descartadas

- **Usuário permitido no SOPS:** mais um segredo para uma trava que o próprio
  Hermes contorna.
- **Servidor MCP do Forgejo:** pronto, mas é mais um processo com o token, e
  oferece dezenas de ferramentas para um uso de sete comandos.
- **Skill nos dados do Hermes:** ele a reescreveria, e a mudança não passaria
  por PR.
- **`SOUL.md` no repo:** descreve a pessoa, e este repo é público.

## Consequências

- O role passa a garantir no `config.yaml`, além das chaves do Webapp (0075), o
  caminho das skills. O Hermes ainda pode tirá-lo; a próxima aplicação repõe.
- Uma skill com o mesmo nome nos dados do Hermes vence a do repo. A trava é
  contra mudança por engano, não contra um Hermes comprometido.
- Sala criada antes da mudança no Tuwunel, e a sala *Admin*, seguem sem cifra.
- Mudar uma trava recria o container.
