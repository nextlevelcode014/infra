# 0078. Servidor Matrix próprio com Tuwunel, fechado e sem federação

- **Status:** Aceita, substituída em parte pela 0086 (onde o servidor roda)
- **Data:** 2026-12-29
- **Aceite:** no merge do PR que a traz.

## Contexto

Conversar com serviços próprios pelo Matrix pede uma conta para cada um. Num
servidor de terceiros, isso é depender dele para criar contas e deixar lá os
metadados. O nome do servidor entra em todo ID e não muda depois.

## Decisão

- **Tuwunel,** um processo só com o banco embutido, em versão exata com digest.
- **`server_name` é `nextlevelcode.pro`,** com a API em
  `matrix.nextlevelcode.pro`. O `/.well-known/matrix/client` do site liga os
  dois, então o servidor pode mudar de endereço sem mudar os IDs.
- **Na VPS, público e sem Anubis.** Os aplicativos não passam no desafio, e
  exigir a tailnet deixaria de fora quem não está nela. O Caddy só repassa
  `/_matrix/*`.
- **Cadastro fechado desde a primeira subida.** Conta nasce por comando, sem
  token de cadastro para guardar.
- **Federação desligada.** Ela aceita eventos de qualquer servidor, e é a maior
  parte da superfície de ataque. Ligá-la pede um ADR novo, com quem pode
  federar, a retenção da mídia de fora e o `/.well-known/matrix/server`.
- **Sem log de acesso,** porque o caminho das requisições leva o ID da sala e o
  da conta. O log de erro do Caddy guarda o IP e a hora, com o caminho cortado.
- **Backup com o servidor parado,** do banco e da mídia juntos.

## Alternativas descartadas

- **Synapse:** é a referência, mas pede um Postgres à parte e mais memória.
- **Continuwuity:** equivalente e ativo. Vem da mesma origem, mas o banco de um
  não serve garantidamente ao outro: trocar depois é migração, não atualização.
- **`matrix-docker-ansible-deploy`:** maduro, mas traz o próprio proxy e o
  próprio ciclo de containers, que aqui já existem.
- **`matrix.nextlevelcode.pro` como nome:** não depende do site, mas prende os
  IDs ao endereço do servidor.
- **Backup online do Tuwunel:** não leva a mídia, que sairia de outro instante.

## Consequências

- Só contas daqui conversam entre si, até a federação ser ligada.
- As salas criadas agora aceitam federação se ela for ligada um dia. Quem é de
  fora só entra com convite.
- O site fora do ar impede entrar num aparelho novo. Quem já entrou continua.
- O aplicativo aberto segura uma requisição por dezenas de segundos, à espera
  de novidade. O Caddy da VPS não separa as métricas por site (0072), então ela
  conta como lenta na *Latência alta* e no SLO do Forgejo. Separar os sites vem
  antes de ligar um cliente que fique sempre conectado, como um bot.
- Os avisos do Uptime Kuma e do investigador ficam no matrix.org (0046 e 0047).
