# 0046. O Uptime Kuma avisa também pelo Matrix, numa sala sem cifra no matrix.org

- **Status:** Aceita
- **Data:** 2026-12-07

## Contexto

O Kuma avisa só por e-mail, pelo Mailserver da mesma VPS (ADR 0045). Com o
Mailserver fora, ele monitora e não avisa: o canal morto já calou todos os
avisos de 04/12 a 06/12 sem ninguém perceber (#120, comentário 3201). O
Matrix já é o canal de emergência combinado com a segunda pessoa, e o
`matrix.org` fica fora da VPS e da casa.

A notificação de Matrix do Kuma 2.5 faz um `PUT` na API do servidor com o
token de uma conta, sem ser cliente Matrix completo: não cifra.

## Decisão

- **Matrix como segundo caminho, não como substituto.** O e-mail fica; os
  dois avisos vão nos mesmos lugares (`uptime_kuma_avisos`).
- **Conta de bot própria no `matrix.org` e uma sala só de avisos, sem
  cifra.** A conversa do dia ruim continua na sala cifrada; esta só recebe.
- **Mensagem com o mínimo:** estado, nome, hora e, nos grupos de host, os
  filhos fora (`files/matrix-body.txt`). Sem endereço, IP ou detalhe de
  erro, porque o `matrix.org` lê a mensagem.
- **Token por login com senha, sem refresh token,** numa sessão só do Kuma:
  não expira e se encerra sozinha (`/logout`).
- **O Ansible confere a sala a cada aplicação, por último:** o token
  aceito, o bot dentro (aceita o convite) e a sala sem evento
  `m.room.encryption`. Canal quebrado falha na aplicação, não calado numa
  queda. Por último porque o Kuma, o e-mail e o backup sobem antes e sem o
  `matrix.org`, pelo mesmo motivo do ADR 0045: o único observador de fora
  não pode esperar por outro serviço.

## Alternativas descartadas

- **Sala cifrada com um bot cliente completo (E2EE):** pede armazém de
  chaves com backup e verificação do aparelho, e um serviço a mais que pode
  cair. Fica para o investigador (etapa 3 do plano de observabilidade), cujo
  relatório traz trecho de log e justifica o custo.
- **Homeserver próprio:** só faria sentido fora da infra, na segunda VPS
  (#132). Na VPS do Kuma, cairia junto com ele.
- **`matrix-hookshot`:** é *appservice* e precisa de registro na
  configuração do homeserver, que no `matrix.org` não é nossa.
- **Token copiado do Element:** as sessões novas do `matrix.org` são OAuth,
  com token que expira e se renova pelo cliente; o Kuma não renova.

## Consequências

- O `matrix.org` vê o conteúdo de cada aviso e os metadados da sala (quem
  está nela, quando cada mensagem saiu). Os metadados ele veria com cifra
  também.
- Mensagem nova no modelo passa pela mesma regra: nada que o `matrix.org`
  não possa ler.
- Ligar a cifra da sala não tem volta; a aplicação seguinte falha e pede
  uma sala nova.
- Com a VPS fora, nenhum dos dois caminhos avisa: os dois saem do Kuma. O
  observador independente é a segunda VPS (#132).
