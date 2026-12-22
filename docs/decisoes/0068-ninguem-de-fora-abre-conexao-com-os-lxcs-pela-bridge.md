# 0068. Ninguém de fora abre conexão com os LXCs pela bridge

- **Status:** Aceita
- **Data:** 2026-12-22

## Contexto

O ADR 0009 pôs os LXCs na `vmbr1`, com NAT na saída. NAT não é firewall: com
o `ip_forward` ligado, o host encaminha também o que chega de fora com
destino à `vmbr1`. O ADR 0021 fechou isso para o lab e deixou a `vmbr1` como
decisão à parte.

O acesso aos serviços não usa esse caminho: cada LXC é um nó da tailnet, e o
SSH de administração salta pelo host.

## Decisão

O host descarta conexão nova que seria encaminhada para a `vmbr1`, venha de
onde vier. Passam a resposta a conexão aberta pelo LXC, o tráfego entre LXCs
e o que sai do próprio host (o salto do SSH).

A regra mora numa tabela própria do nftables, `inet lxc_rede`, como a do
runner, com prioridade anterior à `filter` do iptables. No `FORWARD` do
iptables, a ordem entre as chains de programas diferentes não é garantida.
Numa tabela anterior, o `drop` é definitivo e essa ordem não importa. **Regra nova de isolamento no host segue este modelo.**

A tabela carrega no `pre-up` da `vmbr1`, antes de a bridge subir, e em toda
execução do `proxmox.yml`.

## Alternativas descartadas

- **Chain do iptables no topo do `FORWARD`:** depende da ordem em relação às
  chains dos outros programas.
- **Política `DROP` no `FORWARD`:** pediria uma exceção para cada bridge, e
  um esquecimento cortaria a saída dos LXCs ou do runner.
- **Firewall do Proxmox (`pve-firewall`):** é ligado por datacenter e mexe em
  tudo para fechar um caminho (ADR 0021).

## Consequências

- Publicar a porta de um LXC na LAN, por DNAT ou rota, passa a exigir uma
  exceção explícita na tabela. O caminho normal continua sendo a tailnet.
- Anunciar a `10.50.0.0/24` como rota na tailnet também não funciona sem essa
  exceção.
- Um erro no `pre-up` não é garantia de que a bridge fique fora do ar: a
  conferência depois do reboot do host inclui a tabela.
