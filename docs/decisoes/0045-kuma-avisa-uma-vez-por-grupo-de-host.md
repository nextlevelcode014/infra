# 0045. O Uptime Kuma avisa uma vez por grupo de host, pelo Mailserver da VPS

- **Status:** Aceita, complementada pela 0046
- **Data:** 2026-12-07

## Contexto

O aviso por e-mail ficava em cada monitor. Uma causa só derruba vários: o Pi
fora são ~15 monitores, e cada um mandava um e-mail ao cair e outro ao
voltar. Parar o container do Forgejo, que tem um monitor no grupo Proxmox e
outro no VPS, já dava quatro.

O canal também estava morto. O SMTP do Proton recusava todo envio
com `535 5.7.8 authentication failed` desde pelo menos 04/12, e o ensaio de
indisponibilidade de 06/12 não mandou e-mail nenhum (#120, comentário 3201).
O Mailserver já atende o domínio principal na mesma VPS, e o Vaultwarden
envia por ele.

## Decisão

- **Grupos de host avisam no grupo.** Raspberry Pi, Proxmox e VPS
  (`aviso_por_grupo: true`) levam o aviso no monitor de grupo, e os filhos
  não. O Uptime Kuma 2.5 põe os filhos fora na mensagem do grupo
  (`Child monitors down: Jellyfin, Sonarr`), então o e-mail ainda diz o que
  caiu.
- **Backups e Atualizações avisam por monitor.** As falhas deles são
  independentes e ficam abertas por horas ou dias (até o próximo backup, até
  o reboot), e são raras.
- **O e-mail sai pelo Mailserver,** com a conta de serviço `monitor@`, pelo
  nome do cliente (`cliente-piloto`), na rede Docker `mailserver_envio`, em
  que o Mailserver atende por esse nome. Os dois roles criam a rede, e os
  dois composes a declaram externa.

## Alternativas descartadas

- **Aviso no grupo em todos os cinco grupos:** um backup falho deixaria o
  grupo *Backups* fora até a noite seguinte, e um reboot pendente no Pi
  deixaria *Atualizações* fora por dias. Nesse tempo, a falha de outro host
  não mandaria e-mail.
- **Aviso por monitor com mais retentativas:** atrasa todos os avisos e não
  muda a contagem numa queda real.
- **Kuma pela 587 do host:** ela só existe na tailnet (`tailscale serve`
  no IP Tailscale), e um container da VPS não a alcança (testado: timeout).
  Abrir a 587 para a bridge do Docker no UFW ou publicá-la noutro IP
  mexeria no Mailserver só por causa de um cliente local.
- **Kuma pelo nome do container (`mailserver`):** o certificado não vale
  para esse nome, e o Kuma teria de ignorar o erro de TLS.
- **Rede criada só pelo compose do Mailserver:** o Kuma, único observador
  de fora, não subiria numa VPS nova antes do Mailserver inteiro (ACL, DNS,
  certificado), nem com o `mailserver.yml` falhando.

## Consequências

- Com um grupo de host já fora, um segundo serviço que cai nele não avisa.
  O e-mail de recuperação só chega quando todos voltam.
- Grupo novo decide o `aviso_por_grupo`: com uma causa comum que derruba
  vários monitores, sim; com falhas independentes e que ficam abertas por
  muito tempo, não.
- O Uptime Kuma sobe sem o Mailserver (VPS nova, Mailserver com falha), e
  só o e-mail espera por ele. Com o Mailserver fora, o Kuma monitora e não
  avisa; o segundo canal é o #120.
