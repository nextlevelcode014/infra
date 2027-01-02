# gluetun no Raspberry Pi

`playbooks/gluetun.yml` sobe o gateway VPN do Pi: um túnel WireGuard da
Mullvad, com killswitch, por onde saem o qBittorrent e o SearXNG. Os dois
rodam dentro da rede do gluetun (`network_mode: container:gluetun`), então as
portas deles são publicadas por ele.

| Porta | Para quê |
|---|---|
| `8090` | WebUI do qBittorrent |
| `6881` TCP/UDP | qBittorrent (peers e DHT) |
| `ts_ip:8082` | WebUI do SearXNG, só no IP Tailscale, para o Caddy |
| `8888` | proxy HTTP do gluetun |
| `8001` | control server do gluetun |

| O quê | Onde |
|---|---|
| Stack | `/opt/gluetun` (`gluetun_dir`): `compose.yml` e `.env` |
| Dependentes | `gluetun_dependents` (`group_vars/pi_hosts/vars.yml`): `qbittorrent`, `searxng-core` |

O gluetun sorteia um servidor da Mullvad a cada conexão, em qualquer país.
Todos aceitam P2P, e nenhum tem port forwarding (ADR 0088): o qBittorrent
baixa e envia, mas não recebe conexão de fora. O `arr-stack.yml` e o
`searxng.yml` já aplicam este role como dependência.

## Antes de aplicar

- **Config WireGuard da Mullvad**, no SOPS
  (`inventory/group_vars/all.sops.yaml`, [`docs/segredos.md`](../../docs/segredos.md);
  `vault_gluetun_wireguard_private_key` e
  `vault_gluetun_wireguard_addresses`): na conta, em
  mullvad.net → *WireGuard configuration*, gere uma chave para Linux, baixe
  o arquivo e copie o `PrivateKey` e o `Address` do `[Interface]`. Do
  `Address`, só o IPv4 (`10.x.x.x/32`): o container não tem IPv6. Apague o
  arquivo depois. É manual porque pede o login na conta.
- **Uma config por máquina.** A mesma chave em dois lugares derruba o túnel
  de um deles: o pi-lab usa a sua (`vault_gluetun_staging_*`), e o exit node
  também tem a dele (`docs/exit-node.md`). São três dos cinco
  dispositivos que a conta aceita.
- **ACL** (`tailscale/policy.hujson`), já na política: `tag:caddy` →
  `tag:pi:8082`, para o Caddy chegar ao SearXNG.

## Instalação

1. **Testar no pi-lab:**

   ```bash
   ansible-playbook playbooks/gluetun.yml --limit pi_staging
   ```

   Confira: `ssh root@10.50.0.203 docker exec gluetun wget -qO- https://ipinfo.io/ip`
   mostra um IP da Mullvad, não o da sua casa.

2. **Aplicar no Pi:**

   ```bash
   ansible-playbook playbooks/gluetun.yml --limit rpi --check --diff
   ansible-playbook playbooks/gluetun.yml --limit rpi
   ```

   Confira:

   ```bash
   ssh ubuntu@nextlevelcode.<tailnet>.ts.net docker exec gluetun wget -qO- https://ipinfo.io/ip
   ssh ubuntu@nextlevelcode.<tailnet>.ts.net docker ps --filter name=gluetun --format '{{.Status}}'
   ```

   O IP é da Mullvad, e o status termina em `(healthy)`.

Os dependentes sobem com o playbook de cada um: `docs/arr-stack.md` e
`docs/searxng.md`.

## Backup

Nenhum: o gluetun não guarda dado. A config inteira vem do repo e do SOPS.

## Operação

- **Dependentes sem rede depois de recriar o gluetun.** O `network_mode:
  container:gluetun` vira o ID do container na criação. Recriado o gluetun
  (imagem nova, config nova), quem dependia dele aponta para um ID que não
  existe mais; reiniciar não resolve, só recriar. O role faz isso sozinho
  (`tasks/dependentes.yml`, que o `pi-atualizar.yml` também chama): compara
  os IDs e recria só quem ficou preso. Se acontecer fora do Ansible, reaplique:

  ```bash
  ansible-playbook playbooks/gluetun.yml --limit rpi
  ```

  Confira: `docker exec qbittorrent curl -s https://ipinfo.io/ip` mostra o
  IP da Mullvad.

- **Trocar a config WireGuard** (chave revogada, outra conta): gere uma nova
  como em "Antes de aplicar", troque no SOPS
  (`sops inventory/group_vars/all.sops.yaml`) e reaplique. O gluetun é
  recriado, e os dependentes junto.

- **Dependente novo** (outro serviço saindo pela VPN): o nome do container
  entra em `gluetun_dependents`, e a porta dele no `compose.yml` do gluetun
  (`roles/gluetun/templates/compose.yml.j2`).
- **Atualizar:** `gluetun_image` (em `group_vars/all`, a mesma do exit node)
  é o `latest`, a branch principal (ADR 0011): a lista de servidores da
  VPN vem dentro da imagem, e a da última versão publicada envelhece. O `pi-atualizar.yml` traz a imagem nova e recria os dependentes.
- **Gluetun tentando servidor atrás de servidor** (`restarting VPN because it
  failed to pass the healthcheck`, um `Connecting to` novo a cada poucos
  segundos): a lista de servidores da imagem envelheceu. Atualize a imagem
  (`pi-atualizar.yml`); ver o ADR 0011 para o que fazer se nem o `latest`
  conectar.
