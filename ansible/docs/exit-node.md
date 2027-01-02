# Exit node (Tailscale + Mullvad) no Raspberry Pi

`playbooks/exit-node.yml` sobe o exit node `vpn-exit`: um nó Tailscale em
container que encaminha o tráfego de quem o escolhe para a Mullvad. Com ele
ligado no celular, a navegação sai pela Mullvad e os serviços da tailnet
continuam acessíveis.

| O quê | Onde |
|---|---|
| Nó na tailnet | `vpn-exit` (`tag:containers`) |
| Stack | `/opt/exit-node`: `gluetun-exit` (túnel WireGuard) e `tailscale-exit` (na rede dele) |
| Identidade do nó | volume Docker `exit-node_tailscale-exit-state`, no data-root do Docker (LUKS) |
| Saída | cidade fixa: `exit_node_server_countries` e `exit_node_server_cities` |

As regras de roteamento, a trava contra vazamento e o motivo da cidade fixa
estão nos comentários do compose (`roles/exit_node/templates/compose.yml.j2`). O
projeto Compose é fixo em `exit-node` (`name:` do compose), e é isso que
mantém o volume, e o nó, entre aplicações.

## Antes de aplicar

- **Config WireGuard própria**, no SOPS (`vault_exit_node_wireguard_private_key`
  e `vault_exit_node_wireguard_addresses`, em `inventory/group_vars/all.sops.yaml`, [`docs/segredos.md`](../../docs/segredos.md)),
  gerada na Mullvad como a do gluetun (`docs/gluetun.md`, "Antes de
  aplicar"), mas **outra**: a mesma chave em dois lugares derruba um dos
  túneis. Por isso o playbook mira só o `rpi`, nunca o pi-lab.
- **Auth key** do Tailscale (`vault_exit_node_ts_authkey`, também no SOPS), com
  `tag:containers`. Só é usada quando o nó não tem estado (volume novo).
- **ACL** (`tailscale/policy.hujson`), já na política: membros →
  `autogroup:internet`, que é o que deixa usar um exit node.

## Instalação

1. **Aplicar** (só no Pi; não há teste no pi-lab, pela chave única):

   ```bash
   ansible-playbook playbooks/exit-node.yml --check --diff
   ansible-playbook playbooks/exit-node.yml
   ```

   Confira (no Pi):

   ```bash
   docker exec gluetun-exit wget -qO- https://ipinfo.io/ip
   docker exec tailscale-exit tailscale status
   ```

   O IP é da Mullvad, não o da sua casa, e o nó aparece conectado.

2. **Aprovar o exit node, só com nó novo.** O `autoApprovers` da política
   cobre nós de usuário, não nós com tag: no console → Machines → `vpn-exit`
   → Edit route settings → *Use as exit node*. É manual porque a aprovação
   é do console.

   Confira: o `vpn-exit` aparece na lista de exit nodes do app.

3. **Testar no celular:** app do Tailscale → *Exit Node* → `vpn-exit`.

   Confira: `ipinfo.io` mostra o IP do passo 1, e um serviço da tailnet
   (Vaultwarden, Jellyfin) abre **com o exit node ligado**: é o ponto do
   exercício inteiro.

4. **Killswitch** (abaixo, "Operação"): teste uma vez depois de instalar.

## Backup

Nenhum: a config vem do repo e do SOPS. A identidade do nó mora num volume
Docker; perdido o volume, o nó volta novo com a auth key, e o passo 2 da
instalação se repete.

## Operação

### Atualizar

As imagens são as mesmas do resto do Pi, em `group_vars/all`:
`gluetun_image` (`latest`, ADR 0011) e `tailscale_image` (`latest`, ADR 0010). O
`pi-atualizar.yml` traz as duas, e o nó continua o mesmo na tailnet (a
identidade fica no volume).

### Trocar de país

Mude `exit_node_server_countries` e `exit_node_server_cities` juntos (senão os
dois filtros não casam com nenhum servidor e o gluetun não sobe), e reaplique.
Os nomes são os da lista do gluetun, sem acento:

```bash
docker run --rm qmcgaw/gluetun:latest format-servers -mullvad | grep -i brazil
```

Depois rode `docker exec gluetun-exit wget -qO- https://ipinfo.io/json` e veja
se a cidade bate.

### Killswitch (fail-closed)

Testar isso pelo IP de saída do container **não serve**: mede a chain `OUTPUT`,
não o caminho do celular. O teste certo pergunta ao kernel por onde sairia o
tráfego encaminhado, com o túnel caído:

```bash
docker exec gluetun-exit ip link set tun0 down
docker exec gluetun-exit ip route get 1.1.1.1 from <ip-tailnet-do-celular> iif tailscale0
```

- `RTNETLINK answers: Invalid argument` → correto, sem rota de fuga.
- `via 172.20.0.1 dev eth0` → **vazando** pelo IP de casa; as regras 97/98 não
  estão aplicadas (confira com `docker exec gluetun-exit ip rule`).

O gluetun restaura o túnel sozinho em alguns segundos. Se quiser forçar:

```bash
docker compose -f /opt/exit-node/compose.yml up -d --force-recreate gluetun-exit
```

### Diagnóstico: "conectei no exit node e não tem internet"

Nesse cenário o `tailscale status` mente: ele mostra o nó saudável e
anunciando exit node de qualquer jeito. O que localiza a falha é o
**contador**:

```bash
docker exec gluetun-exit iptables -L ts-forward -n -v
```

- **A chain `ts-forward` nem existe** → o tailscaled não conseguiu escrever as
  regras. Confirme com `docker logs tailscale-exit | grep -i "can't initialize"`.
  É o problema do backend legacy vs nft (comentário do `tailscale-exit` no compose).
- **Chain existe mas com tudo em zero** → os pacotes não chegam ao encaminhamento;
  o problema é de **rota**, não de firewall. Confirme para onde o kernel manda a
  resposta:

  ```bash
  docker exec gluetun-exit ip route get <ip-tailnet-do-celular>
  ```

  `dev tun0 table 51820` é o buraco negro (comentário da regra de prioridade 99 no compose);
  `dev tailscale0 table 52` é o correto.
- **Contadores subindo nas duas direções** → o encaminhamento está bom. Se ainda
  assim carrega texto e trava em página pesada, o suspeito é MTU: teste
  `WIREGUARD_MTU` entre 1380 e 1420.

## Limitações

### Velocidade

Duas coisas limitam, e nenhuma delas é config:

- **O download no celular é limitado pelo *upload* da casa.** O caminho é
  `internet → Mullvad → Pi → uplink de casa → celular`.
- **Relay DERP, e não conexão direta, é o provável.** O túnel passa pelo NAT da
  VPN, e a Mullvad não tem port forwarding (ADR 0088) para abrir uma porta ao
  tailscaled. Confira com `docker exec tailscale-exit tailscale netcheck`:
  `MappingVariesByDestIP: true` é NAT simétrico, em que a conexão direta
  costuma falhar. A porta 41642 publicada só ajuda peers na mesma LAN.

Com relay, **a localização dele é a alavanca**, e ela depende de onde o túnel
sai, porque o Tailscale mede latência de DERP através do túnel. É por isso que
a cidade de saída é fixa: um servidor perto do relay que se quer usar derruba a
latência medida até ele.

Se o download for lento com upload rápido, o suspeito é MTU: testar
`WIREGUARD_MTU` entre 1380 e 1420.
