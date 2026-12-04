# Observabilidade no LXC

`playbooks/observabilidade.yml` sobe Prometheus, Loki e Grafana no LXC
`observabilidade` (VMID 205). `playbooks/alloy-vps.yml` põe na VPS o Alloy,
que envia o journal do Caddy ao Loki. O primeiro alvo é o Caddy da VPS, no
caminho do Forgejo ([plano](../../docs/planos/observabilidade.md), etapa 5).

| O quê | Onde |
|---|---|
| Interface | `https://grafana.lab.nextlevelcode.pro` (Caddy → `observabilidade-lxc:3000`), usuário `admin` |
| Logs | Loki em `<ts_ip do LXC>:3100`, só na tailnet; o Alloy da VPS envia para lá |
| Métricas | Prometheus no `127.0.0.1:9090` do LXC; coleta `hetzner.<tailnet>.ts.net:2020` |
| Dados | volumes `observabilidade_*` do Docker, em `/opt/observabilidade` |
| Painel | *Infra → Caddy da VPS*, versionado em `roles/observabilidade/files/grafana/paineis/` |

As decisões estão nos ADRs
[0036](../../docs/decisoes/0036-log-de-acesso-do-caddy-sem-query-string-nem-cabecalhos.md)
(o que o log do Caddy leva) e
[0037](../../docs/decisoes/0037-observabilidade-com-o-que-o-ensaio-fixou.md)
(coleta, rótulos, `up` e backup).

## Antes de aplicar

- **No vault** (`vault.yml.example`): `vault_observabilidade_grafana_senha`
  e `vault_observabilidade_tailscale_ip`. O IP só existe depois do passo 2
  da instalação.
- **Na ACL** (`tailscale/policy.hujson`): a tag `tag:observabilidade` e os
  grants VPS → `tcp:3100` e observabilidade → Caddy da VPS `tcp:2020`. O
  Grafana usa o grant já existente do Caddy do Proxmox para a `tcp:3000` dos
  LXCs.
- **DNS:** nada. O curinga `*.lab` já aponta para o Caddy do Proxmox.

## Instalação

Os comandos rodam de dentro de `ansible/`, menos o primeiro.

1. **Criar o LXC**, de dentro de `terraform/`:

   ```bash
   terraform apply -target=module.observabilidade -target=ansible_host.observabilidade
   ```

   Confira: `ssh root@proxmox 'pct status 205'` mostra `status: running`.

2. **Base do LXC:** flags, Tailscale, DNS e Docker. Se for recriação,
   apague antes o nó antigo `observabilidade-lxc` no console (*Machines* →
   nó → *Remove*): senão o novo entra como `observabilidade-lxc-1`, e o
   Caddy continua mandando o `grafana.lab` para o antigo.

   ```bash
   ansible-playbook playbooks/lxc.yml --ask-vault-pass --limit proxmox,observabilidade \
     -e '{"lxc_flags_alvos":["observabilidade"]}'
   ```

   Confira: o nó `observabilidade-lxc` aparece em `tailscale status`.

3. **Colar a ACL**, à mão, como em `tailscale/README.md`. Vem antes das
   tags: o console só oferece tag que já está em `tagOwners`.

   Confira: o save completa, o que quer dizer que os `tests` passaram.

4. **Tags no console**, à mão: *Machines* → `observabilidade-lxc` → *Edit
   ACL tags* → `tag:proxmox-lxc` e `tag:observabilidade`. Manual porque as
   tags da tailnet não são do Ansible (`tailscale/README.md`).

   Confira: as duas tags aparecem na linha do nó.

5. **Vault:** o IP Tailscale do LXC e a senha do Grafana.

   ```bash
   ssh root@proxmox 'pct exec 205 -- tailscale ip -4'
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

   Confira: `ansible -m debug -a var=observabilidade_tailscale_ip localhost --ask-vault-pass`
   mostra o mesmo IP.

6. **A stack:**

   ```bash
   ansible-playbook playbooks/observabilidade.yml --ask-vault-pass
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker ps --format "{{.Names}} {{.Status}}"'`
   mostra os três containers `Up`.

7. **Métricas do Caddy da VPS:**

   ```bash
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/caddy-vps.yml --ask-vault-pass
   ```

   Confira, do LXC: `ssh root@proxmox 'pct exec 205 -- curl -s -o /dev/null -w "%{http_code}\n" http://hetzner.<tailnet>.ts.net:2020/metrics'`
   dá `200`. De fora da tailnet a porta não responde (UFW).

8. **Alloy na VPS:**

   ```bash
   ansible-playbook playbooks/alloy-vps.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/alloy-vps.yml --ask-vault-pass
   ```

   Confira: `ssh hetzner@hetzner 'sudo docker logs alloy-alloy-1 2>&1 | grep -ci error'`
   dá `0`.

9. **Rota do Grafana no Caddy do Proxmox:**

   ```bash
   ansible-playbook playbooks/caddy.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/caddy.yml --ask-vault-pass
   ```

   Confira: `https://grafana.lab.nextlevelcode.pro` abre o login.

10. **Monitor do `reboot_watch`** do LXC no Uptime Kuma (o `lxc.yml` já
    instalou o timer que avisa):

    ```bash
    ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass
    ```

    Confira: o monitor *Atualizações LXC Observabilidade* aparece no Uptime
    Kuma, verde depois do próximo push (de hora em hora). Para não esperar:
    `ssh root@proxmox 'pct exec 205 -- systemctl start reboot-watch.service'`.

11. **Ponta a ponta**, no Grafana, painel *Caddy da VPS*:

    - *Coleta (up)* em `1`;
    - uma requisição de teste aparece no Explore do Loki:

      ```bash
      curl -s -o /dev/null -A conferir-observabilidade "https://forge.nextlevelcode.pro/?segredo=1"
      ```

      com a consulta `{servico="caddy-vps"} |= "conferir-observabilidade"`.
      A linha tem `"uri":"/?REDACTED"` e não tem `segredo`.

## Backup

Nenhum (ADR 0037). A configuração volta do Git e do vault; perder o LXC
perde o histórico de métricas e logs. Recriar é a instalação acima, a partir
do passo 1, com a remoção do nó antigo do passo 2.

## Operação

### Medir

O plano pede medir antes de fixar retenção e tamanho. Depois de uma semana:

```bash
ssh root@proxmox 'pct exec 205 -- docker stats --no-stream'
ssh root@proxmox 'pct exec 205 -- du -sh /var/lib/docker/volumes/observabilidade_*'
```

E, no Grafana, a taxa de ingestão do Loki:
`sum(rate(loki_distributor_bytes_received_total[1d]))`.

### Trocar a senha do Grafana

O Grafana só lê a senha do ambiente quando cria o banco. Trocar no vault e
reaplicar não muda a senha que vale. Troque nos dois lugares:

1. **No vault**, com a senha nova (`openssl rand -base64 32`):

   ```bash
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

2. **No Grafana**, digitando a mesma senha quando o terminal pedir. Assim
   ela não fica no histórico do shell, mas aparece por um instante como
   argumento do `grafana cli`, dentro do container:

   ```bash
   ssh -t root@proxmox 'pct exec 205 -- bash -c "read -rsp \"Senha nova: \" s; echo; docker compose -f /opt/observabilidade/compose.yml exec -T grafana grafana cli admin reset-admin-password \"\$s\""'
   ```

   Confira: o login em `grafana.lab` aceita a senha nova.

### Mudar um painel

Edição pela interface não é salva. Exporte o JSON (*Share → Export*), troque o
arquivo em `roles/observabilidade/files/grafana/paineis/` e reaplique o
`observabilidade.yml`. Painel apagado do Git continua no LXC: apague também
`/opt/observabilidade/grafana/paineis/<arquivo>.json` e reaplique.

## Limitações

- O Alloy não é coletado pelo Prometheus. Se ele parar, os logs só param de
  chegar, sem `up` a `0`. O sinal é o painel de log vazio com o Caddy
  respondendo.
- O Loki não tem autenticação. Quem a ACL deixa chegar à `tcp:3100` envia,
  lê e pede exclusão de logs, e isso inclui os containers da VPS, que saem
  pela tailnet com o IP dela. Antes da segunda fonte de logs, um proxy que
  só aceite o envio (#157).
