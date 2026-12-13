# 0061. O Alloy do host do Proxmox vem do .deb oficial, sem Docker

- **Status:** Aceita
- **Data:** 2026-12-13

## Contexto

O journal do host do Proxmox diz o que as métricas não dizem: o OOM killer
num LXC, erro de disco, serviço do Proxmox que falhou (#176). O role `alloy`
roda em container, e o host não tem Docker.

## Decisão

- **O Alloy entra pelo `.deb` do release no GitHub**, com versão e SHA-256
  fixos, pelo `tasks_from: pacote` do role `alloy`. A versão
  (`alloy_versao`) e o `config.alloy.j2` são os mesmos do container.
- **O systemd faz o papel do container:** usuário `alloy` só no grupo
  `systemd-journal` (o pacote o põe também no `adm`), sem capabilities,
  sistema de arquivos só leitura e `MemoryMax`.
- **Só o kernel e o systemd vão ao Loki,** no tenant `proxmox`
  (`kernel-proxmox` e `systemd-proxmox`), como no Pi. A falha de um serviço do
  Proxmox aparece na linha do systemd. O log do `pvedaemon` e o do
  `pveproxy`, que trazem usuário e acesso, ficam no host.
- **A *Fonte sem logs (proxmox)* é `aviso`.** O Loki roda nesse host: se o
  host cai, a regra cai junto. Ela só acusa o Alloy ou o caminho até o Loki.

## Alternativas descartadas

- **Docker no host:** um daemon com poder de root no hipervisor, que mexe no
  `iptables` onde estão o NAT e os isolamentos dos LXCs, para rodar um
  processo só.
- **Repositório apt da Grafana:** o `apt dist-upgrade` trocaria a versão
  sozinho, fora do ADR 0005, e o host confiaria em mais uma chave.
- **Alloy num LXC, com o journal do host montado:** um `mount point` do host
  no container, fora do Terraform, para evitar um pacote.
- **`systemd-journal-remote` ou `rsyslog`:** outra ferramenta, sem o filtro
  nem o ponto de leitura que o Alloy já tem.

## Consequências

- O `proxmox-atualizar.yml` não atualiza este Alloy. Trocar a versão é mudar
  `alloy_versao` e `alloy_pacote_sha256` juntos e reaplicar os quatro
  playbooks do Alloy.
- O `.deb` ocupa ~600 MB instalado.
- Se o host trava, estes logs não ajudam: o Loki trava com ele.
