# 0084. Em sala com outras pessoas fica o Skynet, um perfil do Hermes sem memória e só com a web

- **Status:** Aceita, substituída em parte pela 0085 (onde fica o `SOUL.md`) e pela
  0087 (as fotos e a ferramenta delas)
- **Data:** 2026-12-30
- **Aceite:** no merge do PR que a traz.

## Contexto

O Hermes principal carrega a memória, as tarefas e o terminal. Numa sala com outras
pessoas, qualquer resposta dele pode mostrar algo pessoal a todos, e uma instrução no
`SOUL.md` não é uma trava.

## Decisão

- **Um perfil à parte, `skynet`,** com conta própria no Matrix, atendido pelo mesmo
  gateway.
- **Só a busca na web,** sem memória, terminal, arquivos, skills nem MCP. É isso que
  o separa dos dados do principal.
- **Só o responsável o chama.** Os outros leem.
- **O role cria o perfil** e garante o modelo, as ferramentas, a memória desligada e
  o `SOUL.md`, que não é pessoal e pode ser público.
- **Ficam no Hermes, com backup:** o token, a lista de permitidos, as chaves da cifra
  e o plugin do modelo, como no principal (0081 e 0083).
- **Sem modelo reserva:** se o modelo gratuito falhar, a resposta falha, em vez de
  sair do pago.

## Alternativas descartadas

- **O Hermes principal na sala:** funciona, mas a separação dependeria de ele
  obedecer a um texto.
- **maubot:** maduro para comandos, mas para tirar dúvidas pediria um plugin de IA e
  mais um serviço com backup.
- **Container próprio:** isola de verdade, ao custo de outra stack, outra saída por
  proxy e outro backup. Fica para quando outras pessoas puderem chamá-lo.
- **Token no SOPS:** o Hermes guarda o do principal nos dados dele, e um segundo
  caminho não traria proteção.

## Consequências

- Perfil separa contexto, não é barreira de segurança: os dois rodam com o mesmo
  usuário, e um perfil sem login próprio consegue ler os logins do principal. Dar a
  ele terminal, arquivos ou MCP, ou deixar outras pessoas o chamarem, pede rever esta
  decisão.
- As tarefas auxiliares do Hermes, como resumir uma conversa longa, têm uma escolha
  própria de modelo, e podem usar o login do principal se o gratuito falhar.
- O role repõe só o que declara. Mudança feita na interface nessas chaves volta atrás
  na próxima aplicação; nas outras, o repo não fica sabendo.
