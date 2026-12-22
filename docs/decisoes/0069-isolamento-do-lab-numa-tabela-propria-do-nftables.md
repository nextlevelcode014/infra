# 0069. O isolamento do lab mora numa tabela própria do nftables

- **Status:** Aceita
- **Data:** 2026-12-22

## Contexto

O ADR 0021 pôs o lab na `vmbr2` e o isolou por um script de iptables, que
subia e descia com a bridge. O ADR 0068 fixou outro modelo para as regras de
isolamento do host: uma tabela própria do nftables, anterior à `filter` do
iptables, onde a ordem entre as chains não importa. O runner e os LXCs já
seguem esse modelo.

## Decisão

O isolamento e o NAT do lab passam para a tabela `inet lab_rede`, que
substitui o script. A política é a do ADR 0021: o lab só abre conexão para a
internet, e ninguém abre conexão com ele. O lab não usa IPv6: o que sairia da
bridge é descartado.

Ela carrega no `pre-up` da `vmbr2` e em toda execução do `proxmox.yml`. Não
desce com a bridge: sem a `vmbr2`, as regras não casam com nada.

## Alternativas descartadas

- **Manter o script de iptables:** seriam dois modelos no mesmo host, com
  carga, conferência e correção diferentes.
- **Uma tabela só para todas as bridges:** cada uma tem um dono e uma política
  diferentes, e um erro numa derrubaria a proteção das outras.

## Consequências

- As três bridges do host seguem o mesmo modelo, cada uma com a sua política.
- O pacote da VM do lab para fora passa pelas regras sempre, e não só na
  abertura: um destino novo na lista de bloqueio corta também a conexão que já
  existia.
