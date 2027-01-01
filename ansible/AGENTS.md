# AGENTS.md

Configuração das máquinas do homelab. **Criar container é o `../terraform/`;
aqui só se configura o que roda dentro da máquina.**

## Comandos

```bash
ansible-playbook playbooks/<serviço>.yml --limit <host> --check --diff
ansible-playbook site.yml --limit 'all:!pi_staging'
```

O normal é o playbook do serviço que mudou. O `site.yml` aplica tudo e
**recusa o pi-lab** (uma play no começo aborta se o `pi_staging` estiver no
alvo): os playbooks do Pi miram `pi_hosts`, que inclui o pi-lab, e sem o
limit cada um rodaria lá também. `-e site_inclui_pi_lab=true` desliga a
trava.

Os segredos moram no `inventory/group_vars/all.sops.yaml`, cifrado com
SOPS e age e versionado, com os nomes `vault_*` da época do Ansible Vault
(ADR 0052, [`docs/segredos.md`](../docs/segredos.md)). O vars plugin
`community.sops.sops` decifra o arquivo em todo comando com a chave age da
máquina, sem pedir senha nenhuma. Segredo novo vai direto para o SOPS:
quem grava o valor é o usuário, com `sops` no arquivo. Os valores saem
mascarados (`$REDACTED$`) na saída do Ansible, mas não na do `sops`: o
agente não roda `sops`, `sops -d` nem `--extract` (o hook do plugin
`nextlevelcode` barra, ADR 0056 e 0059). Nem grava um segredo em arquivo para lê-lo depois
(`-m copy content=…`): a máscara vale só para a saída.

A exceção são os mapas de contas e aliases do Mailserver, no
`vars/mailserver.sops.yaml` (ADR 0053): cada mapa é um texto YAML num
valor só, porque o SOPS não cifra chaves e as chaves são os nomes das
caixas. Só os playbooks do Mailserver o leem (`roles/mailserver/tasks/segredos.yml`),
sem máscara; toda task que usa esses valores leva `no_log`.

## Inventário

`ansible.cfg` aponta para o diretório `inventory/`, que junta quatro fontes:

| Arquivo | Onde rodam | Grupos |
|---|---|---|
| `static.ini` | Proxmox (`pve`) | `proxmox` |
| `pi.yml` | Raspberry Pi 5 (`nextlevelcode`, user `ubuntu`) e o grupo das máquinas que se passam por ele | `pi_hosts` → `rpi`, `pi_staging` |
| `vps.yml` | VPS da Hetzner (`hetzner`, user `hetzner`, Tailscale SSH) | `vps` |
| `terraform.yml` | plugin `cloud.terraform`, lendo o state do terraform | `lxc`, `forgejo_runners` |

Os containers **não** estão em arquivo nenhum: aparecem como recursos
`ansible_host` dentro do state do OpenTofu, local e cifrado em
`../terraform` (ADR 0050). O plugin roda `tofu show -json` lá: sem
`tofu apply`, sem `tofu init` ou sem a chave age que abre a passphrase do state
(`../terraform/AGENTS.md`, "Configurar uma máquina"), o grupo `lxc` fica
vazio e os playbooks não acham ninguém.

Exceção de inventário: `playbooks/forgejo-repositorios.yml` roda localmente
com `-i localhost,`, sem consultar o state ou os hosts. Lê só a credencial
da API, do `all.sops.yaml`, com `community.sops.load_vars` (o vars plugin
não roda sem o `group_vars`); sintaxe e regressões usam o arquivo fictício
do role (`forgejo_repositorios_segredos_ficticios`). `--check` consulta o Forgejo real e não é offline.
Aplicação exige autorização própria e `forgejo_repositorios_aplicar=true`.
`forgejo_repositorios_alvos` seleciona uma lista explícita de `owner/repo`;
vazia processa todos os declarados, e alvo inexistente interrompe antes da API.

Cada host do grupo `lxc` chega com `ansible_host` (IP fixo na `vmbr1`, a bridge
só do Proxmox; o SSH salta por ele, `group_vars/lxc/vars.yml`),
`ansible_user=root`, `ansible_ssh_private_key_file` e `lxc_vmid` — os quatro
definidos em `inventory.tf`, em `../terraform/`.

`requirements.yml` traz itens que nenhum playbook usa: a collection
`community.proxmox` e os roles `geerlingguy.pip` e `geerlingguy.security`.
Ficam de propósito: serão usados depois.

## O papel de cada playbook

| Playbook | Hosts | Faz |
|---|---|---|
| `playbooks/lxc.yml` | `proxmox`, depois `lxc` | flags do container, depois a config base de todos |
| `playbooks/lxc-dns.yml` | `lxc` | DNS público por TLS e MagicDNS privado, incluindo pi-lab; pode reiniciar Docker |
| `playbooks/tailscale-sem-snat.yml` | `lxc` (sem o pi-lab) | só o `--snat-subnet-routes=false` do Tailscale, sem o resto da base (ADR 0064, [guia](docs/tailscale-sem-snat.md)) |
| `playbooks/proxmox.yml` | `proxmox` | host do Proxmox (o notebook): modo de carga da bateria, a `vmbr1` dos LXCs, com NAT, a `vmbr2` do lab, isolada, e o timer que repõe a ACL do `lab@pve` (`docs/proxmox.md`); antes do `tofu apply` |
| `playbooks/caddy.yml` | `caddy` | binário custom com plugin DNS-01 + Caddyfile + drop-in |
| `playbooks/forgejo.yml` | `forgejo` | stack do Forgejo + backup Borg |
| `playbooks/forgejo-runner-rede.yml` | `proxmox` | bridge e filtro exclusivos da VM do CI |
| `playbooks/forgejo-runner-conferir.yml` | `forgejo_runners` | só confere o isolamento da VM (Proxmox, VM, container de teste, drops do filtro), sem mudar nada nem ligar o runner; o mesmo que o gancho do `proxmox-atualizar.yml` roda ([guia](docs/forgejo-runner.md)) |
| `playbooks/forgejo-runner.yml` | `forgejo_runners` | rede e DNS da VM (cloud-init só no primeiro boot, ADR 0035), Docker, firewall e serviço do CI; registro e imagem declarados em `group_vars/forgejo_runners` (ADR 0034, [guia](docs/forgejo-runner.md)) |
| `playbooks/forgejo-repositorios.yml` | `localhost` | colaboradores, proteção de branches, preferências de merge e etiquetas pela API; execução própria, fora do `site.yml` |
| `playbooks/vaultwarden.yml` | `vaultwarden` | stack do Vaultwarden + backup Borg |
| `playbooks/bread-of-life.yml` | `bread-of-life` | sincronização Bread of Life, com HTTPS pelo Caddy do Proxmox e backup Borg (`docs/bread-of-life.md`) |
| `playbooks/hermes.yml` | `hermes` | Hermes Agent, só com saída para a internet por proxy, e backup Borg (`docs/hermes.md`) |
| `playbooks/observabilidade.yml` | `observabilidade` | Prometheus, Loki, Grafana (`grafana.lab`) com as regras de alerta, o ntfy dos avisos (`ntfy.lab`), a entrega do relatório pelo Matrix e o investigador, sem backup (ADR 0037, 0038, 0047 e 0048, [guia](docs/observabilidade.md)) |
| `playbooks/pi.yml` | `pi_hosts` | base do Pi (LUKS, Docker, redes, disk-guard, watchdog) |
| `playbooks/gluetun.yml` | `pi_hosts` | gateway VPN do Pi |
| `playbooks/arr-stack.yml` | `pi_hosts` | stack Arr do Pi + backup Borg |
| `playbooks/searxng.yml` | `pi_hosts` | SearXNG do Pi (sai pela VPN do gluetun) |
| `playbooks/pi-recuperacao.yml` | `pi_hosts` | Forgejo e Vaultwarden em standby no Pi (parados, prontos para o restore); com `proxmox_fora: true`, no ar e com backup |
| `playbooks/adguard.yml` | `pi_hosts` | AdGuard do Pi: DNS na LAN e na tailnet, web pelo Caddy, backup Borg |
| `playbooks/fmd.yml` | `pi_hosts` | FMD do Pi: Funnel público para emergência (atrás do Anubis) + fmd.lab pelo Caddy, backup Borg |
| `playbooks/audiobookshelf.yml` | `pi_hosts` | Audiobookshelf do Pi (audiolivros e podcasts), em `audiobook.lab` pelo Caddy, lendo os livros do qBittorrent; backup Borg ([guia](docs/audiobookshelf.md)) |
| `playbooks/exit-node.yml` | `rpi` | exit node Tailscale saindo pela ProtonVPN (nunca no pi-lab) |
| `playbooks/nextcloud.yml` | `rpi` | mastercontainer do Nextcloud AIO + coturn + `tailscale serve` do host |
| `playbooks/vps.yml` | `vps` | base da VPS: UFW, sshd endurecido, atualização automática, fail2ban; os playbooks da VPS já a aplicam |
| `playbooks/caddy-pi.yml` | `pi_hosts` | Caddy reserva do `*.lab` no Pi: sempre no ar, só no IP Tailscale; atende quando o `*.lab` da Cloudflare aponta para o Pi |
| `playbooks/caddy-vps.yml` | `vps` | Caddy da VPS: domínios públicos (forge, o site, status page do Uptime Kuma, Matrix) + sites privados em `*.lab` que moram nela |
| `playbooks/site-publico.yml` | `vps` | gera o site (repo `nextlevelcode.pro`) no computador, a partir do commit, e o publica; o Caddy da VPS o serve; fora do `site.yml`, porque precisa do `bun` e do clone do site ([guia](docs/site-publico.md), ADR 0073) |
| `playbooks/anubis.yml` | `vps` | Anubis (prova de trabalho anti-bot) na frente dos domínios públicos da VPS; aplicar antes do `caddy-vps.yml` |
| `playbooks/mailserver.yml`, `playbooks/mailserver-dns.yml`, `playbooks/mailserver-migracao.yml` | `vps` | Docker Mailserver (envio do Vaultwarden e do Uptime Kuma; adoção do domínio em etapas, #115), etapas de DNS dos subdomínios, o DMARC dos três domínios (ADR 0054) e a migração dos registros do domínio principal; fora do `site.yml`, então rodar é sempre escolha explícita ([guia](docs/mailserver.md)) |
| `playbooks/tuwunel.yml` | `matrix` | servidor Matrix de `nextlevelcode.pro` (Tuwunel) + backup Borg; sem banco, prepara e não sobe ([guia](docs/tuwunel.md), ADR 0078 e 0086) |
| `playbooks/livekit.yml` | `vps` | LiveKit das chamadas do Matrix; aplicar depois do `tuwunel.yml` e antes do `caddy-vps.yml` ([guia](docs/tuwunel.md), ADR 0082 e 0086) |
| `playbooks/uptime-kuma.yml` | `vps` | Uptime Kuma na VPS (fora de casa), em `uptime.lab` pelo Caddy da VPS |
| `playbooks/alloy-vps.yml` | `vps` | Alloy da VPS: journal do Caddy e log do Uptime Kuma (driver `journald`, ADR 0049) ao Loki da observabilidade, pela tailnet; aplicar depois do `observabilidade.yml` |
| `playbooks/alloy-pi.yml` | `rpi` | Alloy do Pi: kernel e systemd do journal ao Loki, no tenant `pi` (nunca no pi-lab); aplicar depois do `observabilidade.yml` |
| `playbooks/alloy-caddy.yml` | `caddy` | Alloy do LXC do Caddy do Proxmox: journal do Caddy ao Loki, no tenant `caddy-proxmox` (ADR 0060); aplicar depois do `observabilidade.yml` e do `caddy.yml` |
| `playbooks/alloy-proxmox.yml` | `proxmox` | Alloy do host do Proxmox, pelo `.deb` (ADR 0061): kernel e systemd do journal ao Loki, no tenant `proxmox`; aplicar depois do `observabilidade.yml` |
| `playbooks/node-exporter.yml` | `proxmox`, `rpi`, `vps`, `matrix` | `node_exporter` do apt, só no IP Tailscale, para o Prometheus da observabilidade (ADR 0042) |
| `playbooks/immich.yml` | `pi_hosts` | Immich do Pi + backup Borg |
| `playbooks/pi-completo.yml` | `pi_hosts` | Pi inteiro na ordem certa; com `-e pi_restaurar_tudo=RESTAURAR_PI` traz os dados do Borg antes (`docs/pi-reconstrucao.md`) |
| `playbooks/pi-atualizar.yml` | `pi_hosts` | atualização sob demanda: `apt dist-upgrade` + pull + `up -d` das stacks + dependentes do gluetun + prune; só imagem, sem config; registra as versões antes e depois; não reinicia, avisa se o SO pedir |
| `playbooks/vps-atualizar.yml` | `vps` | o mesmo na VPS, com o role `atualizar_maquina` (stacks de `/opt/*/compose.yml`), sem gluetun nem LUKS (`docs/vps.md`, "Atualizar") |
| `playbooks/proxmox-atualizar.yml` | `lxc` + `forgejo_runners` (sem `pi_hosts`), depois `proxmox` | o mesmo para tudo do Proxmox, com o role `atualizar_maquina`: a escolha é o `--limit`; ganchos por grupo (o runner espera o job e confere a rede) (`docs/proxmox.md`, "Atualizar"; ADR 0033) |
| `playbooks/pi-lab-limpar.yml` | `pi_staging` | depois de um ensaio: derruba as stacks, apaga os dados restaurados e as credenciais do Borg do pi-lab |
| `playbooks/*-restore.yml` | o grupo do serviço | restore Borg explícito (ver `docs/`) |

A config base (em `lxc.yml`) é `common` → `artis3n.tailscale.machine` →
`tailscale_sem_snat` → `lxc_dns` → `geerlingguy.docker` → `atualizacao_seguranca` → `reboot_watch`
(só o apt), aplicada ao grupo `lxc` menos `pi_hosts`. O `pi-lab` é
LXC mas se passa pelo Pi: do `lxc.yml` recebe só as flags. Serviços específicos
entram em playbook próprio, como Caddy, Forgejo e Vaultwarden já fazem.

Ao preparar um LXC individual, passe `-e '{"lxc_flags_alvos":["<host>"]}'`
junto com `--limit proxmox,<host>`. O limite seleciona os hosts das plays.
A lista restringe o loop das flags que roda dentro do Proxmox.

O Pi não passa pela base de `lxc.yml`: é host físico com LUKS em
`/mnt/secure`. A base dele é o role `pi_host`, e **todo role de serviço do Pi
o declara em `meta/main.yml`** junto com `borg_client` e, se precisar,
`secure_links`. Assim cada playbook de serviço prepara o host sozinho. A
receita para um serviço novo e o staging (`pi-lab`, sempre com
`--limit pi_staging`) estão em `docs/pi.md`. Ensaio com dados de produção
termina sempre com `playbooks/pi-lab-limpar.yml`.

O Ansible configura o Pi inteiro, menos o que exige a passphrase do LUKS ou
login interativo (Tailscale no host, `luksFormat`, `secure-unlock` a cada
boot) — esses passos estão em `docs/pi.md`.

O Caddy do homelab atende `*.lab.nextlevelcode.pro`, acessível via Tailscale
split DNS dentro da tailnet. O Caddy público (VPS) é o que serve os
domínios voltados para a internet, e também é gerido aqui
(`playbooks/caddy-vps.yml`, `Caddyfile.vps.j2`): os domínios públicos e os
sites privados que moram na VPS. Todo playbook da VPS põe o role `vps_host`
antes do serviço, como o Pi faz com o `pi_host`. Um site privado na VPS
precisa de um registro A específico na Cloudflare apontando para o IP
Tailscale dela, porque o curinga `*.lab` aponta para o Caddy do Proxmox. VPS nova: `docs/vps.md`.

**Contingência (Proxmox fora):** `proxmox_fora: true` em `group_vars/all`
põe o Forgejo e o Vaultwarden do Pi no ar com backup e o Anubis do `forge` no
Pi. O `*.lab` não é variável: o Pi tem um **Caddy reserva** sempre no ar
(`playbooks/caddy-pi.yml`, só no IP Tailscale), e quem decide se ele atende é
o registro `*.lab` da Cloudflare. A VPS não atende o `*.lab`. As rotas que vão
para o Pi ficam em `caddy_lab_pi_routes`, lidas pelo Caddy do Proxmox e pelo
reserva: serviço novo do Pi entra ali, não no Caddyfile. Todo site `*.lab`
precisa de monitor no `group_vars/vps/monitors.yml`; o teste
`roles/uptime_kuma/tests/test_cobertura.py` recusa o que falta. Ida e volta em
`docs/pi-recuperacao.md`.

## Roles

Role de serviço segue `docs/padrao-de-role.md`: estrutura, nomes de
variável, imagem com tag fixa, `compose_stack`. O que ainda não segue está
listado lá, em "Fora do padrão"; ao mexer num desses roles, migre e tire a
linha.

| Role | O que é |
|---|---|
| `common` | timezone + NTP de máquina física |
| `lxc_dns` | DNS público por TLS independente do Pi; stub do Docker e MagicDNS privado nos LXCs da tailnet |
| `artis3n.tailscale.machine` | instala e sobe na tailnet, com `--ssh` |
| `tailscale_sem_snat` | `tailscale set --snat-subnet-routes=false` quando o `NoSNAT` está desligado, para o container atrás de porta publicada ver o IP Tailscale de quem chama (ADR 0064); nada faz sem Tailscale; no `lxc.yml` e no playbook próprio; o Pi fica de fora pelo gluetun |
| `proxmox_host` | base do notebook do Proxmox (com `atualizacao_seguranca` e `reboot_watch` no `meta`): bateria em `Long_Life` (conservation mode); `vmbr1` dos LXCs com `ip_forward` e NAT, sem tocar a `vmbr0`, e a tabela nftables `lxc_rede`, que barra conexão nova de fora para ela (ADR 0068); `lab-acl.timer`, que repõe a ACL do `lab@pve` nos VMIDs 900–999 (ADR 0017); `vmbr2` do lab, que só sai para a internet, pela tabela nftables `lab_rede` (ADR 0021 e 0069) |
| `lxc_flags` | exceção: aplica flags do container (ver abaixo) |
| `docker_daemon` | o único que escreve o `/etc/docker/daemon.json`, com o `docker_daemon_config` do grupo (ADR 0062, `docs/docker-daemon.md`); para se o host tem opção não declarada e só reinicia o Docker se o conteúdo mudou; chamado por `lxc_dns`, `pi_host`, `vps_host` e `forgejo_runner`, antes de instalar o Docker |
| `caddy` | binário custom (DNS-01) + Caddyfile + systemd drop-in; `caddy_caddyfile_template` escolhe o Caddyfile do host (Proxmox, VPS ou Pi); binário amd64 ou arm64 pela arquitetura |
| `compose_stack` | ciclo do compose de todo role de serviço: diretório (`tasks_from: dir`), bind no IP Tailscale antes de ele existir (`tasks_from: bind-tailnet`, para LXC), render do `compose.yml.j2` de quem chamou, `up` com `pull: missing` ou standby (`docs/padrao-de-role.md`, "Compose") |
| `forgejo` | compose do Forgejo + Postgres |
| `forgejo_repositorios` | permissões, proteção, preferências de merge e etiquetas pela API, executado na estação de operação |
| `vaultwarden` | compose do Vaultwarden |
| `bread_of_life` | servidor de sincronização do Bread of Life e proxy HTTPS no Tailscale; backup Borg parando o servidor e conferindo o SQLite (`conferir-sqlite.sh`), que o restore também usa |
| `hermes` | Hermes Agent em rede sem saída: entra-se por um Caddy, sai-se por um Smokescreen que recusa LAN e tailnet (ADR 0075); no `config.yaml` principal, garante só as chaves do Webapp, das skills e dos perfis; cria o perfil `skynet`, das salas com outras pessoas, e garante o modelo, o modelo e a ferramenta das fotos (ADR 0087), as outras ferramentas e a memória desligada (ADR 0084), sem tocar no `SOUL.md` dele (ADR 0085); as travas e a skill das tarefas são montadas só para leitura (ADR 0081) |
| `pi_host` | base do Pi: LUKS no crypttab/fstab, `secure-unlock`, Docker com data-root cifrado, redes, disk-guard, watchdog de hardware no systemd (pula LXC) |
| `secure_links` | symlinks para o LUKS de caminhos fixos que um compose usa fora dele (a stack Arr); recebe `secure_links_paths` |
| `borg_client` | Borg + chave + senha + known_hosts + borgmatic com um timer por host; dependência de todo role com backup/restore. `tasks_from: backup` gera o config de um serviço (`docs/backup.md`) |
| `gluetun` | gateway VPN do Pi (ProtonVPN, killswitch); recria os dependentes presos a um gluetun antigo |
| `arr_stack` | stack Arr do Pi (Jellyfin, *arr, qBittorrent pela VPN, decluttarr) |
| `searxng` | SearXNG do Pi; `settings.yml` renderizado, porta publicada pelo gluetun |
| `adguard` | AdGuard do Pi; DNS em `lan_ip` e `ts_ip`, sem sidecar. No mesmo compose, o dnscrypt-proxy (relays anônimos) e o Unbound de reserva, com imagens construídas no host e aviso no Uptime Kuma (ADR 0076) |
| `adguard_dns` | upstreams, fallback, bootstrap, modo e timeout declarados; compartilhado pelo deploy e restore, preserva as demais opções |
| `fmd` | FMD do Pi; sidecar com Funnel opcional (`fmd_tailscale_sidecar`), Anubis no caminho do Funnel (`fmd_anubis`) |
| `audiobookshelf` | Audiobookshelf do Pi, sem root e com as pastas dos torrents só leitura; o backup deixa de fora o que dá para baixar de novo |
| `exit_node` | exit node `vpn-exit` saindo pela ProtonVPN, com config WireGuard própria |
| `nextcloud` | mastercontainer do AIO (os outros containers são do próprio AIO), coturn e o serve do host |
| `anubis` | Anubis da VPS, uma instância por serviço (`anubis_instances`), com `metricas_porta` opcional para o Caddy repassar o `/metrics`; `tasks_from: policy` só renderiza a política, para um Anubis em outra stack (FMD) |
| `vps_host` | base de toda VPS: UFW (só 80/443 + `tailscale0`), sshd sem senha nem root, fail2ban de fallback; `common`, `atualizacao_seguranca` e `reboot_watch` no `meta` |
| `atualizacao_seguranca` | `unattended-upgrades` só com a origem de segurança, sem reboot; no Debian troca a lista do pacote (`#clear`), que inclui o point release. VPS, host do Proxmox, LXCs e VM do runner |
| `atualizar_maquina` | fluxo do `proxmox-atualizar.yml` e do `vps-atualizar.yml` para uma máquina: gancho de antes, `apt dist-upgrade`, stacks de `/opt/*/compose.yml` com container rodando (as paradas ficam de fora) e registro de versões, gancho de depois, aviso de reboot (kernel novo no Debian), com o como reiniciar em `atualizar_maquina_reboot_como`. O gancho é um role em `atualizar_maquina_ganchos`, com `tasks/atualizar-antes.yml` e `tasks/atualizar-depois.yml`. `tasks_from: pacotes` (apt que sobrevive à queda da conexão) e `tasks_from: esperar-borgmatic` (trava antes do `up -d`) também servem ao `pi-atualizar.yml` |
| `registro_versoes` | nome, imagem, digest e versão de cada container antes (`tasks_from: antes`) e depois (`tasks_from: depois`) de uma atualização; log em `/var/log/atualizar` |
| `reboot_watch` | timer de hora em hora que avisa um monitor push quando o reboot está pendente há 3+ dias (no Debian, kernel novo em `/boot`), o `apt-daily-upgrade` falhou ou um repositório do apt não responde; dependência do `vps_host`, do `pi_host` e do `proxmox_host`; pula LXC, menos com `reboot_watch_em_lxc` (o `lxc.yml` liga, só com o apt); instala o `curl` do aviso, que o template dos LXCs não traz |
| `mailserver` | Docker Mailserver na VPS, certificado DNS-01, acesso pela tailnet e backup Borg |
| `observabilidade` | Prometheus, Loki, Grafana e ntfy em compose, com o Loki atrás de um Caddy que de fora só aceita o envio, cada fonte no seu tenant pelo IP de origem (ADR 0040 e 0041); painéis, fontes e regras de alerta provisionados por arquivo, alvos em `observabilidade_alvos`; o hash dos usuários do ntfy sai do próprio ntfy; a `entrega-matrix` (Go, mautrix-go com `goolm`) é construída no LXC, com tag pelo resumo do código, e fica fora do `up` até a chave de recuperação estar no SOPS (ADR 0047); o `investigador` e a `saida` (Smokescreen) também são construídos no LXC, o investigador fica fora do `up` sem o token do Claude no SOPS, e o role cria a conta de serviço Viewer do MCP pela API (ADR 0048) |
| `alloy` | Alloy lendo o journal do host só com o grupo `systemd-journal`; unidades em `alloy_unidades`, containers com o driver `journald` em `alloy_containers` (pelo nome, ADR 0049), o kernel em `alloy_kernel_servico`; tira as cores ANSI; descarta a linha mais velha do que o Loki aceita; `tasks_from: pacote` instala pelo `.deb` em vez do container, para host sem Docker (ADR 0061) |
| `node_exporter` | pacote do apt sem *Recommends*, escutando só no IP Tailscale, com `Restart=always` para o boot antes do `tailscaled` (ADR 0042) |
| `site_publico` | site estático: build no computador, uma pasta por versão na VPS e o link `atual` que o Caddy serve; `site_publico_versao` escolhe o commit |
| `tuwunel` | servidor Matrix sem root e com o disco só leitura; cadastro fechado e federação desligada, conferidos a cada aplicação; conta nasce por comando; sem banco fica preparado e parado, a não ser com `tuwunel_banco_novo` (`docs/tuwunel.md`) |
| `livekit` | chamadas do Matrix na VPS; publica a mídia no IPv4 dela e avisa o Tuwunel pela tailnet, conferido a cada aplicação (`docs/tuwunel.md`) |
| `uptime_kuma` | Uptime Kuma + AutoKuma + Docker na VPS, sem o usuário no grupo `docker`; monitores em `group_vars/vps/monitors.yml`; o log do Kuma (não o do AutoKuma) vai ao journal, para o Loki |
| `immich` | Immich do Pi, acesso só pelo Caddy; backup num repositório próprio (ADR 0016) |
| `borg_restore` | miolo de todos os restores: escolhe o archive (prefixo + máquina de origem), extrai (no Pi, dentro do LUKS) e valida |
| `*_restore` | restore Borg do serviço, exige `-e <svc>_restore_confirmation`; `-e restore_on_pi=true` restaura no Pi de recuperação |
| `geerlingguy.docker` | vendido, instala o engine |
| `borgbase.ansible_role_borgbackup` | vendido, usado só pelo `borg_client`: instala o borgmatic, renderiza cada config e o timer |
| `geerlingguy.pip`, `geerlingguy.security` | vendidos, sem uso ainda |

`lxc_flags` é o único que foge da regra deste repo: ele **provisiona**, não
configura. Existe porque o Proxmox reserva `keyctl` e o device passthrough ao
`root@pam`, e o Terraform usa token. Detalhes em `roles/lxc_flags/README.md`.

## Armadilhas já encontradas

Vale não repetir:

- **`-e chave=true` chega como string, não booleano.** Desde o ansible-core
  2.19 o `when` recusa: `Conditional result (True) was derived from value of
  type 'str'`. Pior é o `not` num template, que não falha: `not "false"` dá
  `false`. Variável que se passa por `-e` (os `<svc>_standby`, o
  `restore_on_pi`) passa por `| bool` onde é lida.
- **`community.general.timezone` usa `name`**, não `timezone`. Passando errado o
  erro sai genérico: `one of the following is required: hwclock, name`.
- **NTP dentro de LXC não existe.** O template Ubuntu 26.04 não traz
  `systemd-timesyncd`, e mesmo trouxesse não funcionaria: o relógio é o do
  kernel do host. As tasks de NTP do role `common` só rodam fora de container.
- **Ubuntu 26.04 usa chrony, não timesyncd.** No Pi o NTP é o chrony com NTS
  (autenticado) nos servidores da Canonical. O `common` só configura o
  timesyncd onde ele existe; o chrony fica como a distro entregou.
- **Fatos com prefixo `ansible_` estão depreciados.** Use
  `ansible_facts.virtualization_type`; a forma antiga sai no ansible-core 2.24.
- **Uma mesma auth key serve para todos os LXCs.** Se ela for efêmera
  ou de uso único, só o primeiro host sobe. O role `artis3n.tailscale.machine`
  já cuida do `no_log`; não precisa repetir.
- **O Compose interpola `$` no `.env` e no `env_file`.** Uma senha com `$v7`
  vira a variável `v7` (vazia) e chega cortada, com só um aviso ("The "v7"
  variable is not set"). Em template que gera `.env` ou valor do compose, use
  `| replace('$', '$$')`. No AutoKuma, o sintoma é
  `authIncorrectCreds`.
- **O AutoKuma trata todo valor como template Tera** (mesma sintaxe `{% %}` /
  `{{ }}` do Liquid e do Jinja). Valor com essa sintaxe precisa ir em
  `{% raw %}…{% endraw %}`; senão a entidade falha ao parsear e o AutoKuma
  **despeja o arquivo inteiro no log, com segredos**. O corpo de e-mail em
  Liquid é o caso típico.
- **O AutoKuma compara o `config` do aviso pela contagem de campos.** Campo que
  o Uptime Kuma acrescenta sozinho e o arquivo não tem (o `applyExisting`, que
  ele grava sempre como `false`) faz o aviso ser regravado a cada 5 s, para
  sempre. E a mescla é rasa: o `config` do arquivo substitui o do banco
  inteiro, então tirar um campo do arquivo o **apaga** no Uptime Kuma.
- **O Anubis responde 500 sem o IP do cliente.** Ele exige `X-Real-Ip` (ou um
  `X-Forwarded-For` com IP público): no Caddy, `header_up X-Real-Ip
  {remote_host}`. IP da tailnet (`100.64.0.0/10`) ele descarta sempre, então
  quem chega pela tailnet a um Anubis atrás do `tailscale serve` leva 500: lá
  vai `USE_REMOTE_ADDRESS=true`, e a tailnet se separa do Funnel pelo header
  `Tailscale-Funnel-Request` (o FMD faz assim). E a
  página de desafio responde **200**: monitor apontado para a raiz fica verde
  com o serviço fora do ar; aponte para um caminho liberado na política.
- **`handle` no Caddyfile roda antes de `abort`.** O Caddyfile reordena as
  diretivas por uma ordem fixa, e um `import so_tailnet` seguido de `handle`
  com catch-all nunca chega ao `abort`: quem vem de fora recebe a resposta.
  Com `handle` no site, envolva tudo num `route { }`, que mantém a ordem
  escrita (o site de métricas da VPS faz assim).
- **`redir` do Caddy com um argumento só que começa com `/`** lê o caminho como
  matcher e falha no `adapt`. Use `redir * /destino`.
- **O role da borgbase pensa em um config por host.** Com
  `config.create: true`, o timer roda só o último config gravado. Por isso o
  `borg_client` cria o timer com `config.create: false` e `-c /etc/borgmatic`
  nas flags, e cada serviço grava o seu com `timer.type: none`. Na v2.1.0, o
  `ssh.create: false` ainda exige `_borgbackup_ssh_key_path` definido; sem
  ele, o configure falha com `'_borgbackup_ssh_key_path' is undefined`.
- **O `validate` de `copy`/`template` não passa por shell.** O Ansible faz
  `shlex.split` + `execvp`, então `VAR=x comando` falha com
  `No such file or directory: 'VAR=x'` (procura um binário com esse nome).
  Para env var inline use `/usr/bin/env VAR=x comando`.
- **`RequiresMountsFor` no LUKS pede a passphrase.** Ele não espera o mount,
  ele **monta**: o mount puxa o `systemd-cryptsetup@secure`, que fica
  esperando senha desde o boot e aparece no terminal no próximo
  `systemctl start` (o `secure-unlock` pedia três vezes). Unit que só deve
  rodar com o volume aberto usa `ConditionPathIsMountPoint`, como o
  `disk-guard`. O drop-in do Docker mantém o `RequiresMountsFor` de propósito.
- **Handler de reload antes do de restart quebra host novo.** O `apt install
  caddy` já sobe o Caddy do pacote, sem o plugin da Cloudflare; o reload
  manda o Caddyfile novo para esse processo e ele recusa com `unknown module:
  dns.providers.cloudflare`, e o restart nunca roda. No role `caddy` o
  restart vem primeiro: com os dois notificados, o reload depois é inócuo.
- **`sshd -t` falha com `Missing privilege separation directory: /run/sshd`**
  no Ubuntu com `ssh.socket`: o `ssh.service` só sobe na primeira conexão e é
  ele que cria o diretório. Com acesso só pelo Tailscale SSH, ele nunca subiu.
  O `vps_host` cria o `/run/sshd` antes do `validate` e reinicia com
  `systemctl try-restart` (não liga o serviço parado).
- **O `caddy.service` do pacote roda com `--environ`** e imprime o ambiente
  no journal a cada start, token da Cloudflare junto. O drop-in do role
  `caddy` troca o `ExecStart` (com um `ExecStart=` vazio antes, senão o
  systemd recusa o segundo). Vale para qualquer unit de pacote que receba
  segredo por `EnvironmentFile`: confira o `ExecStart` antes.
- **Serviço que escuta no IP Tailscale falha no boot** com `bind: cannot
  assign requested address` se subir antes do `tailscaled` atribuir o IP.
  `Restart=on-failure` com `RestartSec` resolve sem depender da ordem do boot.
  Em container o `restart: unless-stopped` não cobre esse caso: no LXC, use o
  `compose_stack` com `tasks_from: bind-tailnet`.

## ACL do Tailscale

`tailscale/policy.hujson` é a cópia revisada da política da tailnet; quem
aplica é o console, colando à mão depois do merge (`tailscale/README.md`).
Serviço novo com porta fora da 443, ou rota nova no Caddy, quase sempre pede um
grant lá — sem ele o serviço sobe e fica inacessível sem erro.

## Segredos

Os backups vão para um repositório Borg só (BorgBase, plano pago), com
prefixo por serviço. As exceções são as fotos, na mesma conta: o Immich num
repositório próprio com a mesma chave e senha (`borg_immich_repo`, ADR
0016), e o Nextcloud AIO com o Borg dele (`docs/nextcloud.md`). Quem faz backup é o
borgmatic, e cada backup avisa um monitor push no Uptime Kuma, com token
derivado da senha do Borg (`docs/backup.md`). O que não é segredo
(caminho da chave, passcommand, opções de SSH, retenção, compressão, horário
de cada host) fica em `borg_*` no `group_vars/all/vars.yml`; o SOPS guarda
só repo, senha, chave e known_host (`vault_borg_*`; os do repositório do
Immich são `vault_borg_immich_*`).

Os segredos moram no `inventory/group_vars/all.sops.yaml` (ADR 0052,
[`docs/segredos.md`](../docs/segredos.md)), e os mapas do Mailserver no
`vars/mailserver.sops.yaml` (ADR 0053). Não há mais `vault.yml`, nem
`--ask-vault-pass`.

O repo é público. O nome da tailnet e os IPs Tailscale não são segredo, mas
também ficam cifrados no SOPS (`vault_tailnet`, `vault_*_tailscale_ip`) e entram no
resto como `tailnet`, `proxmox_host`, `pi_tailscale_ip` e
`forgejo_tailscale_ip`. Nos docs eles aparecem como `<tailnet>.ts.net` e
`<proxmox_host>`. Valor novo desse tipo vai para o SOPS (cifrado), nunca em
texto puro no repo.

Todo runbook manual vai em arquivo `.md` no repo, em ordem de execução, com o
comando literal e como conferir que funcionou. O padrão dos docs (um por
serviço, um de restore por playbook de restore, as seções e as regras) e o
índice estão em `docs/README.md`: doc novo ou reescrito segue o modelo de lá.
