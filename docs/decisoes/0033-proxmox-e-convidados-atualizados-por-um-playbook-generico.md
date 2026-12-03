# 0033. Proxmox e convidados atualizados por um playbook genérico, com segurança automática

- **Status:** Aceita
- **Data:** 2026-12-02
- **Fonte:** #19

## Contexto

O Pi e a VPS têm playbook de atualização (ADR 0003) e `unattended-upgrades`.
O lado do Proxmox não tinha nenhum dos dois. Em 2026-12-02 nem o host nem os
LXCs tinham o `unattended-upgrades` instalado: a imagem do Ubuntu 26.04 dos
LXCs não traz o pacote. O Forgejo e o Vaultwarden estavam sem `apt update`
desde a criação (2026-09-29), e o Docker dos LXCs em 29.8.1, com o do Pi em
29.10.0. A VM do runner (ADR 0027) também ficava de fora.

São máquinas diferentes: host Debian, LXCs Ubuntu com stacks, uma VM com
rede isolada e um serviço que não pode cair no meio de um job.

## Decisão

Um `playbooks/proxmox-atualizar.yml` com o mesmo fluxo para toda máquina
(role `atualizar_maquina`): `apt dist-upgrade`; se tiver Docker, registro de
versões, `pull` + `up -d` das stacks achadas em `/opt/*/compose.yml` e
`prune`; aviso de reboot, sem reiniciar. Os convidados (`lxc` e
`forgejo_runners`, menos `pi_hosts`) vão numa play e o host noutra, depois.
A escolha do que atualizar é o `--limit`.

O que é próprio de uma máquina entra por gancho, não por play: o grupo
declara `atualizar_maquina_ganchos: <role>` e o role tem
`tasks/atualizar-antes.yml` e `tasks/atualizar-depois.yml`. O runner usa os
dois: espera o job e para o serviço antes; confere o isolamento e religa
depois.

Host, LXCs e VM ganham o `unattended-upgrades` só com a origem de segurança
(role `atualizacao_seguranca`, extraído do `vps_host`). No Debian a lista do
pacote é trocada por `#clear`, porque o padrão inclui o point release. Host e
LXCs ganham também o `reboot_watch`: nos LXCs, só as checagens do apt.

## Alternativas descartadas

- **Uma play por tipo de máquina:** repetiria o fluxo três vezes, e cada
  correção (como o aviso de reboot do Debian) teria que acertar as três.
- **Dois playbooks (host e convidados):** o `--limit` já faz a escolha num
  playbook só, e a ordem convidados → host fica garantida sem lembrar de
  rodar os dois.
- **Só documentar os comandos:** foi o que deixou os LXCs dois meses sem
  atualização.
- **`reboot_watch` na VM do runner:** a rede isolada não alcança o Uptime
  Kuma, e abrir a tailnet para ela desfaria o ADR 0027. A VM fica só com o
  `unattended-upgrades`.

## Consequências

- O `reboot_watch` deixa de pular todo LXC: o `lxc.yml` liga
  `reboot_watch_em_lxc` e o script não olha reboot dentro do container. O
  pi-lab continua sem ele.
- No Debian a pendência de reboot é o kernel mais novo em `/boot`, contado
  pelo ctime do `vmlinuz`; o Debian não cria o `/var/run/reboot-required`.
- O host do Proxmox e o LXC do Caddy precisam de grant até `tag:caddy-vps`
  para o push; a ACL é colada à mão no console.
- Máquina nova no Proxmox recebe a atualização ao entrar num dos grupos; se
  precisar de cuidado antes ou depois do apt, ganha um gancho.
- O binário do runner e as imagens dos jobs continuam com versão exata, fora
  deste playbook (`ansible/docs/forgejo-runner.md`).
- A VM do runner ganha o QEMU guest agent, para o backup do Proxmox congelar
  o disco antes da cópia. O canal host → guest (`qm guest exec`) é novo em
  relação ao ADR 0027, que só previa SSH com salto e o console, mas não
  amplia o acesso: o root do host já controla a VM. O guest não ganha nada
  em troca.
