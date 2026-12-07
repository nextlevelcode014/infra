# 0038. Os alertas da observabilidade avisam pelo ntfy do próprio LXC

- **Status:** Aceita, complementada pela 0043 e pela 0047
- **Data:** 2026-12-04

## Contexto

Com o LXC de observabilidade no ar (ADR 0037), o
[plano](../planos/observabilidade.md) segue com as regras de alerta e o
aviso ao responsável. O canal foi escolhido em 02/12/2026: o ntfy, privado. O
ensaio (lab#27 e lab#30) fixou as regras de erros, latência e coleta, e o
aviso original independente do investigador. A produção não tinha ntfy; o
Uptime Kuma da VPS avisa por e-mail.

## Decisão

- **O ntfy roda no compose do LXC de observabilidade**, como no ensaio. O
  Grafana publica pela rede do compose, sem grant novo para isso. O celular
  (Android, com o Tailscale sempre ligado) lê por `ntfy.lab`, pelo Caddy do
  Proxmox, por conexão direta, sem upstream do ntfy.sh.
- **Tudo negado por padrão no ntfy.** O usuário `grafana` só publica no
  tópico `avisos`, por token; o `leitor` só lê. Senha e token no vault; o
  hash bcrypt é gerado pelo próprio ntfy no LXC.
- **Quatro regras, provisionadas por arquivo:**
  - *Alvo sem coleta:* `up` abaixo de 1 por 2 min, em todo alvo.
  - *Taxa de erros 5xx alta:* mais de 5 % **e** pelo menos 5 respostas `5xx`
    em 5 min, por 5 min. A razão sozinha dispara com uma falha isolada numa
    janela quieta.
  - *Latência alta:* p95 acima de 1 s por 10 min. 1 s é limite de faixa do
    histograma do Caddy, então ali o p95 é exato. O normal medido foi 0,25 s.
  - *Fonte sem logs:* nenhuma linha de uma fonte no Loki em 15 min. Cobre o
    Alloy, que não tem `up`. Mesmo de madrugada chegam ~1 linha/s do runner
    do Forgejo e 1/min do Uptime Kuma.
- **`4xx` continua fora**, como decidido em 04/12/2026, até a linha de base.
- **Tempos padrão do Alertmanager:** 30 s para juntar o grupo, 5 min para um
  alerta novo num grupo aberto, lembrete a cada 4 h.
- **A queda da própria observabilidade é do Uptime Kuma.** Monitores HTTP em
  `grafana.lab` e `ntfy.lab`, com aviso por e-mail.

## Alternativas descartadas

- **ntfy na VPS:** sobreviveria à queda da casa e poderia receber também os
  avisos do Kuma. Mas pediria grant do LXC para a VPS, um site privado no
  Caddy da VPS com registro A próprio e mais um serviço na máquina exposta à
  internet. A queda da casa já chega pelo Kuma, e sem a casa o Grafana não
  teria o que avisar.
- **E-mail pelo SMTP do Kuma:** nenhum serviço novo, mas foge do canal
  escolhido no plano, e o investigador vai precisar do ntfy para os
  relatórios.
- **ntfy.sh público com tópico secreto:** os avisos passariam por terceiros.
- **Só a razão de 5xx, como no ensaio:** com ~1 req/s, uma falha numa
  janela de poucas requisições passa de 5 %. O mínimo absoluto separa falha
  isolada de incidente.

## Consequências

- Fonte nova de logs ganha uma consulta na regra *Fonte sem logs*, com o
  `servico` dela: o `absent_over_time` só avisa da fonte que nomeia.
- Se o LXC cair, Grafana e ntfy caem juntos e o aviso vem só pelo e-mail do
  Kuma.
- Um iPhone, se entrar, precisa do `upstream-base-url` do ntfy.sh, que recebe
  só um hash do tópico e o ID da mensagem.
- O investigador, quando entrar, ganha a rota irmã desta, com `continue:
  true` e o reenvio abaixo da junção dele, como no ensaio.
