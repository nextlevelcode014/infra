# Tailscale sem SNAT nos LXCs

`playbooks/tailscale-sem-snat.yml` grava `--snat-subnet-routes=false` no
Tailscale dos LXCs (ADR 0064). Com isso, um container atrás de porta
publicada pelo Docker vê o IP Tailscale de quem chamou, e não o gateway da
rede do compose (`172.x`).

| O quê | Onde |
|---|---|
| Role | `roles/tailscale_sem_snat` (`tailscale debug prefs` e, se preciso, `tailscale set`) |
| Hosts | `lxc`, sem o pi-lab, que não entra na tailnet |
| Também aplicado por | `lxc.yml`, depois do `artis3n` |
| LXC novo | já sobe sem SNAT: o flag está no `tailscale_args` do `group_vars/lxc` |

## Por que existe

O Tailscale faz SNAT de todo tráfego que ele **encaminha** a partir do
`tailscale0` (o `MASQUERADE` da chain `ts-postrouting`), pensando em
subnet router. Uma porta publicada pelo Docker é encaminhada para o kernel:
o DNAT manda o pacote do `tailscale0` para a bridge do compose, e o SNAT do
Tailscale troca a origem pelo IP do host nessa bridge.

```
quem chama (100.x) ─► tailscale0 ─► DNAT do Docker ─► FORWARD (marca 0x40000)
                                                          │
                       com SNAT:  container vê 172.x  ◄───┤ ts-postrouting MASQUERADE
                       sem SNAT:  container vê 100.x  ◄───┘
```

Serviço nativo (o Caddy do LXC 200) e porta em `127.0.0.1` não passam por
isso. Quem decide pela origem atrás do Docker precisa do SNAT desligado: é
o caso da `loki-entrada`, que escolhe o tenant pelo IP (ADR 0041). Atrás do
Caddy do Proxmox, o container passa a ver o IP Tailscale do LXC do Caddy; o
do usuário continua vindo no `X-Forwarded-For`.

**Sintoma:** o container só vê `172.x` como origem. Na `loki-entrada`, todo
envio leva `403` e o Alloy registra `status=403` com `dropping data`.

## Aplicar

De dentro de `ansible/`. Para um LXC só, acrescente `--limit <nome>`.

1. **Veja o estado de antes:**

   ```bash
   ansible 'lxc:!pi_staging' -o -m shell -a 'tailscale debug prefs | grep NoSNAT'
   ```

   Confira: `"NoSNAT": false` nos LXCs que ainda fazem SNAT.

2. **Aplique:**

   ```bash
   log=~/.local/share/sbx-agente/snat-$(date +%H%M).log; ansible-playbook playbooks/tailscale-sem-snat.yml > "$log" 2>&1; tail -10 "$log"
   ```

   Confira: `failed=0`, com `changed=1` em cada LXC que estava com `false`.
   No `--check`, a task *Gravar --snat-subnet-routes=false* sai `skipping`:
   ela é um comando, e o `--check` não o roda. O passo 1 é o que mostra
   quem vai mudar.

   O Ansible chega aos LXCs pela `vmbr1`, saltando pelo Proxmox, e não pelo
   Tailscale do LXC: a conexão dele não depende do que o `set` muda.

3. **Confira o SNAT fora:**

   ```bash
   ansible 'lxc:!pi_staging' -o -m shell -a 'tailscale debug prefs | grep NoSNAT; iptables -t nat -S ts-postrouting | grep -c MASQUERADE || true'
   ```

   Confira: `"NoSNAT": true` e `0` em todos, com `CHANGED` (o módulo
   `shell` sempre se declara assim). O `|| true` existe porque o `grep -c`
   sai com código 1 quando conta zero, e sem ele o Ansible marcaria o
   resultado esperado como `FAILED`.

4. **Reabra as conexões que importam.** O conntrack guarda o NAT decidido
   quando a conexão abriu: as que já estavam abertas seguem com `172.x` até
   fecharem. Reinicie o container que decide pela origem. Para a
   `loki-entrada`:

   ```bash
   ssh root@proxmox 'pct exec 205 -- docker restart observabilidade-loki-entrada-1'
   ```

   Confira: as origens que ela vê são da lista (`docs/observabilidade.md`,
   "Se o Alloy levar 403").

## Voltar atrás

A ordem importa. Com o flag fora do `tailscale_args` e o `NoSNAT` ainda
ligado no host, o `tailscale up` do `artis3n` recusa (ele exige repetir toda
preferência que não é a padrão) e o `lxc.yml` falha em todos os LXCs.

1. **Reverta o código** (o PR), para o role não desligar o SNAT de novo.
   Não rode o `lxc.yml` nem o `site.yml` ainda.
2. **Religue o SNAT em cada LXC:**

   ```bash
   ansible 'lxc:!pi_staging' -o -m command -a 'tailscale set --snat-subnet-routes=true'
   ```

   Confira: `"NoSNAT": false` no comando do passo 1 de "Aplicar".
3. **Só então** o `lxc.yml` volta a poder rodar.
4. **Reinicie o container que decide pela origem**, pelo mesmo motivo do
   conntrack do passo 4 de "Aplicar".

## Limitações

- **O Pi fica de fora.** Ele também faz o SNAT, mas o SearXNG e o
  qBittorrent publicam pela netns do gluetun, onde a regra de prioridade 101
  manda quase todo destino para o túnel, inclusive a tailnet (o mesmo que o
  `exit_node` já contorna). Hoje eles respondem a `172.x`, que está ligado
  direto à interface; sem o SNAT, a resposta a `100.x` iria para a
  ProtonVPN. Antes de incluir o Pi, isso precisa de rota própria no
  gluetun (#229).
- A VPS também fica de fora: ela não publica porta de container no IP
  Tailscale. O Docker dela escuta em `127.0.0.1` ou no IP público, e o que
  vem da tailnet passa pelo `tailscale serve` (Mailserver), que não é
  encaminhamento do kernel.
