# 0042. Métricas dos hosts e dos serviços, só pela tailnet

- **Status:** Aceita, complementada pela 0086 (o LXC do Matrix)
- **Data:** 2026-12-05

## Contexto

Até aqui o Prometheus da observabilidade coletava um alvo só, o Caddy da
VPS. No exercício de degradação (plano, etapa 5), a latência apareceu no
Caddy, mas não deu para separar a rede, o Anubis e o Forgejo. A medição do
consumo (#158) também pedia a stack perto do tamanho que vai ter, e não com
um alvo.

Entram quatro alvos: o Forgejo, o Anubis do forge, o Caddy do Proxmox e os
hosts (Proxmox, Pi e VPS). Cada um tinha um jeito diferente de chegar às
métricas sem abri-las para quem não deve.

## Decisão

- **Hosts pelo `node_exporter` do apt**, com o pacote da distro e sem os
  *Recommends*. Ele escuta **só no IP Tailscale** do host. Um drop-in do
  systemd com `Restart=always` cobre o boot em que o serviço sobe antes do
  `tailscaled` atribuir o IP. No Proxmox, a LAN, a `vmbr1` dos LXCs e a
  `vmbr2` do lab não alcançam a porta. O Pi entra só o de produção: o pi-lab
  é LXC e mediria o Proxmox. As interfaces de container (`veth`, `tap`,
  `fwbr`…) ficam de fora da coleta de rede, porque só multiplicam séries.
- **Forgejo pelo `/metrics` nativo, com token** (`vault_forgejo_metricas_token`).
  O Prometheus lê o token de um arquivo só dele. O Caddy público responde
  `404` em `forge…/metrics`: o token protege, mas a internet nem chega lá.
- **Anubis pelo Caddy da VPS.** A porta de métricas do Anubis também serve o
  pprof. Ela é publicada só em `127.0.0.1` do host, e a porta de métricas do
  Caddy (`2020`, só tailnet) repassa apenas `/anubis/<instância>/metrics`.
  O Anubis do FMD não muda.
- **Caddy do Proxmox como o da VPS:** diretiva `metrics` e um site `:2020`
  que corta quem não vem da tailnet.
- **Alvos do mesmo `job` dividem um `scrape_config`**, com o `servico` por
  alvo. O rótulo `job` das séries que já existiam (`caddy`) não muda.
- **Os alertas de 5xx e latência continuam só no `caddy-vps`.** O Caddy do
  Proxmox passa conexões longas (assinatura do ntfy, streaming do Jellyfin)
  que puxariam o p95. Limiar para ele só com linha de base. A regra sobre
  `up` vale para todos os alvos desde já.

## Alternativas descartadas

- **`node_exporter` em container:** precisaria de `pid: host`, da raiz do
  host montada e de rede do host. É mais privilégio para o mesmo resultado,
  e o pacote da distro já recebe as correções de segurança pelo
  `unattended-upgrades`.
- **`node_exporter` em todas as interfaces, com firewall:** o Proxmox não
  tem firewall de host, e o Pi expõe a LAN. Escutar só no IP Tailscale não
  depende de regra nenhuma.
- **`ip_nonlocal_bind` no host,** como no LXC da observabilidade: mudaria
  o comportamento de bind de tudo no Proxmox, no Pi e na VPS para resolver
  um serviço só.
- **Publicar o `:9090` do Anubis no IP Tailscale:** abriria o pprof para a
  tailnet.
- **Métricas por LXC (`prometheus-pve-exporter` ou cAdvisor):** mais uma
  dependência e muitas séries. O consumo total dos LXCs já aparece no
  `node_exporter` do Proxmox. Volta se faltar o consumo de um container
  específico numa investigação.

## Consequências

- Host novo com `node_exporter`: entra no `hosts` do
  `playbooks/node-exporter.yml`, num item `job: node` de
  `observabilidade_alvos` e num grant `tag:observabilidade` → `tcp:9100`.
- A *Alvo sem coleta* passa a cobrir sete alvos. Um IP Tailscale trocado ou
  uma ACL esquecida aparece como `up=0`.
- O `node_exporter` vem da versão da distro (Debian 13 e Ubuntu 26.04
  diferem) e se atualiza com o apt, fora do ADR 0005, que trata de imagens.
- A imagem do Forgejo grava as `FORGEJO__*` no `app.ini` persistente. Tirar
  as linhas do compose não desliga o `/metrics`: a volta é
  `FORGEJO__metrics__ENABLED=false`.
- A porta de métricas dos Caddys tem o server nomeado `metricas`. As regras
  e o painel filtram `server!="metricas"`, para a coleta (a do Anubis passa
  por um `reverse_proxy` de lá) não contar como tráfego do serviço.
- Painéis dos alvos novos ficam para depois. Até lá, as consultas vão pelo
  Explore.
