# Reconstruir o Raspberry Pi do zero

Para um Pi novo ou reformatado. `playbooks/pi-completo.yml` aplica a base, traz
os dados do Borg e sobe todos os serviços, nessa ordem: os dados voltam
**antes** de cada serviço subir pela primeira vez.

## O que precisa existir fora do Pi

Sem isto, a reconstrução trava. Confira agora, não no dia do problema.

Uma chave age que abra os arquivos SOPS (a da máquina ou a de backup) e a
passphrase do LUKS valem para a infra toda:
onde guardar e como copiar está em `docs/fora-da-infra.md`, na raiz do repo.
O que é só do Pi:

| O quê | Onde deve estar |
|---|---|
| Clone deste repo (`infra`) | no seu computador. Se o Forgejo estiver fora, é o único |
| Backups Borg (`arr-*`, `adguard-*`, `fmd-*`, `audiobookshelf-*`; `immich-*` no repositório `immich`) | BorgBase (senha e chave estão no SOPS; abrem com uma chave age, [`docs/segredos.md`](../../docs/segredos.md), "No dia ruim") |
| Senha de criptografia do backup do Nextcloud AIO | no KeePass, como em `docs/fora-da-infra.md`. O AIO pede para restaurar |
| Backup do Nextcloud | BorgBase, repositório `nextcloud-aio` (`docs/nextcloud.md`, "Backup") |

## 1. Sistema e acesso

1. Instalar Ubuntu Server 26.04 (ARM64) pelo Raspberry Pi Imager, com o usuário
   `ubuntu` e a `p3` reservada **antes do primeiro boot**: `docs/pi.md`,
   "Instalar o Ubuntu".
2. **Tailscale no host.** Antes, remova o nó antigo `nextlevelcode` no console,
   para o nome ficar livre:

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --ssh --hostname=nextlevelcode
   ```

   Confira: `ssh ubuntu@nextlevelcode.<tailnet>.ts.net true`.

   O Pi novo ganha **outro IP Tailscale**. Anote: ele substitui
   o `ts_ip` do Pi no nameserver do console (DNS do AdGuard) e em toda regra de
   ACL que use o IP em vez de nome ou tag. Ele vai também no SOPS, e daí
   para o Loki e para o Uptime Kuma, que reconhecem o Pi por ele:

   ```bash
   ssh ubuntu@nextlevelcode.<tailnet>.ts.net tailscale ip -4
   sops inventory/group_vars/all.sops.yaml   # vault_pi_tailscale_ip
   ansible localhost -m assert -e "ip=$(ssh ubuntu@nextlevelcode.<tailnet>.ts.net tailscale ip -4)" -a "that='pi_tailscale_ip == ip'"
   ansible-playbook playbooks/observabilidade.yml
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Confira: o `assert` passa (o valor sai mascarado, por isso a comparação
   em vez de um `debug`). Sem isso, o `pi-completo.yml` para na última
   play, a do Alloy, que confere o IP contra o SOPS.

3. **LUKS** na partição reservada, como em `docs/pi.md` ("Uma vez, num Pi
   zerado", passo 2), e o UUID novo em `pi_luks_uuid` (`inventory/pi.yml`).
   Deixe o volume aberto e montado em `/mnt/secure`: nesta primeira vez é à
   mão, porque o `secure-unlock` só passa a existir depois que o Ansible roda
   (passo 2 abaixo). Daí em diante, a cada boot:

   ```bash
   ssh -t ubuntu@nextlevelcode.<tailnet>.ts.net secure-unlock
   ```

4. **Roteador:** se o Pi trocou de placa, o MAC mudou. Atualize a reserva do
   DHCP no OpenWrt para o MAC novo (`docs/adguard.md`, "Instalação", passo 6).

## 2. Config, dados e serviços

```bash
ansible-playbook playbooks/pi-completo.yml --limit rpi \
  -e pi_restaurar_tudo=RESTAURAR_PI
```

| Etapa | O que acontece |
|---|---|
| `pi.yml` | Docker com data-root no LUKS, redes, disk-guard, `secure-unlock` |
| restores | Arr, AdGuard, FMD (com o estado do nó do Funnel) e Audiobookshelf voltam do Borg |
| serviços | gluetun, Arr, SearXNG, AdGuard, FMD, Immich, Audiobookshelf, exit-node, Nextcloud |
| `pi-recuperacao.yml` | Forgejo e Vaultwarden em standby, **sem** restore |
| `caddy-pi.yml` | Caddy reserva do `*.lab`, só no IP Tailscale; atende quando o `*.lab` da Cloudflare aponta para o Pi |
| `node-exporter.yml`, `alloy-pi.yml` | métricas e logs do Pi para a observabilidade; o `alloy-pi.yml` para se o IP Tailscale do Pi não for o do SOPS |

Sem o `-e pi_restaurar_tudo=RESTAURAR_PI`, nada é restaurado e os serviços
sobem vazios.

O AdGuard espera uma rota anônima do DNS responder (ADR 0076), e sem nenhuma o
playbook para ali, antes dos serviços seguintes. Com os relays fora, rode de
novo com `-e adguard_esperar_rota=false`: o DNS sobe pela reserva, e o
dnscrypt-proxy segue tentando sozinho.

## 3. O que ainda é manual

- **Nextcloud:** na primeira tela do AIO
  (`https://nextlevelcode.<tailnet>.ts.net:8080`), escolha restaurar de um
  backup, informe a URL do `nextcloud-aio` no BorgBase e a senha de
  criptografia do backup. O AIO novo gera outra chave SSH: a primeira
  tentativa falha e mostra a chave, que entra no BorgBase como no passo 3
  de `docs/nextcloud.md`, "Backup" (tire a chave do AIO antigo). O domínio
  (`nextcloud.lab.nextlevelcode.pro`) volta com o backup.
  Depois, ajuste o Talk como em `docs/nextcloud.md` ("Instalação", passo 3).
- **Immich:** sem restore automatizado ainda (#10). Os archives `immich-*`
  estão no repositório `immich` (`borg_immich_repo`), não no compartilhado.
- **exit node:** a identidade do nó não está no backup. Ele entra como um nó
  novo: remova o `vpn-exit` antigo no console antes, para o nome ficar livre.
- **Nós antigos no console:** remova o que sobrou do Pi anterior.
- **Tailscale DNS:** nameserver do AdGuard para o IP Tailscale novo do Pi.

## 4. Conferir

```bash
ssh ubuntu@nextlevelcode.<tailnet>.ts.net 'docker ps --format "{{.Names}} {{.Status}}" | sort'
dig +short @<ip-tailscale-novo> doubleclick.net
for h in jellyfin immich nextcloud searxng adguard fmd audiobook; do
  curl -s -o /dev/null -w "$h: %{http_code}\n" https://$h.lab.nextlevelcode.pro/
done
```

E, por serviço, as conferências do runbook de cada um (`docs/*.md`). Anote a
duração da reconstrução.

## Ensaio no pi-lab

O pi-lab ensaia a reconstrução com os archives reais. Lá ele **não**
restaura a stack Arr (`pi_completo_restaurar_arr: false`), porque o
`arr-stack.yml` subiria em seguida a config de produção, qBittorrent incluído.
O restore do Arr se ensaia sozinho (`docs/arr-stack-restore.md`).

```bash
ansible-playbook playbooks/pi-completo.yml --limit pi_staging \
  -e pi_restaurar_tudo=RESTAURAR_PI
```

Ele restaura os archives reais. No fim, limpe o pi-lab:

```bash
ansible-playbook playbooks/pi-lab-limpar.yml
```

Derruba todas as stacks, apaga os dados restaurados e tira a chave e a senha
do Borg do pi-lab. A base (Docker, redes, imagens) fica, para o próximo ensaio.
