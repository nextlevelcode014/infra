# Decisões (ADR)

Cada arquivo aqui é um **ADR** (*Architecture Decision Record*): uma decisão
que mudou como o infra funciona, com o porquê. O código mostra *o que* foi
feito; o ADR guarda *por que*, e o que foi descartado, para que daqui a seis
meses a pergunta "isso foi de propósito?" tenha resposta.

## Quando escrever

Escreva um ADR quando a decisão:

- seria estranha para quem lê o código sem contexto ("por que não tem timer?");
- descartou uma alternativa óbvia;
- vira regra para o que vier depois (padrão de role, onde fica segredo).

Não precisa de ADR para o que o código já explica sozinho, nem para correção
de bug. Na dúvida, um ADR curto custa menos que esquecer.

## Como

1. Copie o modelo abaixo para `NNNN-<decisao-em-kebab-case>.md`, com o
   próximo número livre. O nome diz a decisão, não o assunto:
   `0003-atualizacao-do-pi-sob-demanda.md`, não `0003-atualizacoes.md`.
2. Preencha e acrescente uma linha no índice.
3. Vai no mesmo PR da mudança que ele explica.

**ADR aceito não se reescreve.** Mudou de ideia? Escreva um ADR novo e, no
antigo, troque só o status para `Substituída por NNNN`. O histórico de por que
se mudou de ideia vale tanto quanto a decisão. A exceção é a limpeza de
opsec ([0065](0065-opsec-no-que-se-publica.md)): ela tira de um ADR aceito só
a narrativa, sem mudar a decisão.

Decisão antiga registrada depois do fato leva a data em que foi tomada e a
fonte (PR, commit ou comentário de onde o motivo foi tirado).

## Índice

| ADR | Decisão | Status |
|---|---|---|
| [0001](0001-registrar-decisoes-em-adr.md) | Registrar decisões em ADR | Aceita |
| [0002](0002-terraform-cria-ansible-configura.md) | Terraform cria a máquina, Ansible configura | Aceita |
| [0003](0003-atualizacao-do-pi-sob-demanda.md) | Atualização do Pi sob demanda, só imagem | Aceita |
| [0004](0004-standby-com-imagens-ja-baixadas.md) | Standby com as imagens já baixadas | Aceita |
| [0005](0005-imagem-com-tag-fixa-em-variavel.md) | Imagem com tag fixa, em variável | Aceita, com as exceções da 0010 e da 0013 |
| [0006](0006-role-compose-stack-compartilhado.md) | Um role compartilhado para o ciclo do compose | Aceita |
| [0007](0007-immich-e-nextcloud-num-borg-offsite-proprio.md) | Immich e Nextcloud fazem backup num Borg offsite próprio | Substituída por 0008 |
| [0008](0008-immich-e-nextcloud-no-borgbase-pago.md) | Immich e Nextcloud fazem backup no BorgBase, no plano pago | Aceita, com a exceção da 0016 |
| [0009](0009-lxcs-numa-bridge-propria-do-proxmox-com-nat.md) | LXCs numa bridge própria do Proxmox, com NAT | Aceita |
| [0010](0010-latest-so-sem-tag-de-major-e-com-volta-barata.md) | `latest` só sem tag de major e com volta barata | Aceita, com as exceções da 0011 e da 0012 |
| [0011](0011-gluetun-no-latest-pela-lista-de-servidores.md) | gluetun no `latest`, pela lista de servidores | Aceita, complementada pela 0088 |
| [0012](0012-stack-arr-no-latest-com-o-backup-como-volta.md) | Stack Arr no `latest`, com o backup como volta | Aceita |
| [0013](0013-nextcloud-aio-no-latest-ele-se-atualiza.md) | Nextcloud AIO no `latest`: ele se atualiza sozinho | Aceita |
| [0014](0014-backup-do-immich-leva-os-thumbs.md) | O backup do Immich leva os thumbs, não os vídeos re-encodados | Substituída por 0015 |
| [0015](0015-backup-do-immich-leva-os-videos-re-encodados.md) | O backup do Immich leva também os vídeos re-encodados | Aceita |
| [0016](0016-immich-num-repositorio-borg-proprio.md) | O Immich faz backup num repositório Borg próprio | Aceita |
| [0017](0017-timer-no-proxmox-repoe-a-acl-do-lab.md) | Um timer no Proxmox repõe a ACL do lab depois de cada destroy | Aceita |
| [0018](0018-notebook-volta-pelo-nextcloud-sem-chave-privada-em-disco.md) | O notebook volta pelo Nextcloud, sem chave privada em disco | Aceita |
| [0019](0019-state-do-terraform-no-hcp-terraform.md) | O state do Terraform mora no HCP Terraform, com execução local | Substituída por 0050 |
| [0020](0020-pastas-pessoais-moram-no-nextcloud-com-link-na-casa.md) | As pastas pessoais moram no Nextcloud, com link no lugar de sempre | Aceita |
| [0021](0021-lab-numa-bridge-propria-que-so-sai-para-a-internet.md) | O lab mora numa bridge própria, que só sai para a internet | Aceita, complementada pela 0068, substituída em parte pela 0069 (o script de firewall) |
| [0022](0022-dns-do-adguard-declarado-com-provedores-independentes.md) | DNS do AdGuard declarado, com provedores independentes | Aceita, substituída em parte pela 0067 (provedores, modo e bootstrap) |
| [0023](0023-dns-publico-dos-lxcs-independente-do-pi.md) | DNS público dos LXCs independente do Pi | Aceita |
| [0024](0024-contrato-de-evidencias-compartilhado-com-o-lab.md) | Contrato de evidências compartilhado com o lab | Aceita |
| [0025](0025-permissoes-do-forgejo-aplicadas-por-playbook-local.md) | Permissões do Forgejo aplicadas por playbook local | Aceita |
| [0026](0026-bread-of-life-com-https-no-caddy.md) | Bread of Life usa HTTPS no Caddy do Proxmox | Proposta |
| [0027](0027-runner-do-forgejo-em-vm-com-rede-propria.md) | Runner do Forgejo em VM e bridge próprias | Aceita, complementada pela 0058 e pela 0063 |
| [0028](0028-isolar-o-acesso-dos-clientes-de-correio-na-tailnet.md) | Só o SMTP entre servidores é público no piloto de correio | Proposta |
| [0029](0029-separar-caixas-pessoal-e-de-trabalho.md) | Caixas pessoal e de trabalho separadas no domínio principal | Proposta |
| [0030](0030-trocar-o-mx-em-lote-depois-da-autenticacao.md) | Autenticação antes do corte e troca dos MX em lote | Proposta |
| [0031](0031-retirar-o-proton-do-spf-ao-encerrar-a-transicao.md) | O SPF passa a autorizar só a VPS ao encerrar a transição | Proposta |
| [0032](0032-config-do-claude-code-deste-repo-fica-no-repo.md) | A config do Claude Code específica do infra fica versionada no repo | Aceita |
| [0033](0033-proxmox-e-convidados-atualizados-por-um-playbook-generico.md) | Proxmox e convidados atualizados por um playbook genérico, com segurança automática | Aceita |
| [0034](0034-registro-do-runner-declarado-no-group-vars.md) | Os registros do runner ficam declarados no group_vars, não em `-e` | Aceita |
| [0035](0035-cloud-init-do-runner-so-no-primeiro-boot.md) | O cloud-init da VM do runner só roda no primeiro boot | Aceita |
| [0036](0036-log-de-acesso-do-caddy-sem-query-string-nem-cabecalhos.md) | O log de acesso do Caddy sai sem query string nem cabeçalhos | Aceita, complementada pela 0060 |
| [0037](0037-observabilidade-com-o-que-o-ensaio-fixou.md) | A observabilidade leva ao infra o que o ensaio fixou | Aceita |
| [0038](0038-alertas-da-observabilidade-pelo-ntfy-do-proprio-lxc.md) | Os alertas da observabilidade avisam pelo ntfy do próprio LXC | Aceita, complementada pela 0043 e pela 0047 |
| [0039](0039-plugins-do-grafana-so-pela-imagem.md) | Os plugins do Grafana vêm só da imagem | Aceita, complementada pela 0057 |
| [0040](0040-loki-so-recebe-envio-de-fora.md) | De fora do LXC, o Loki só recebe o envio de logs | Aceita, complementada pela 0041 |
| [0041](0041-cada-fonte-de-logs-no-seu-tenant.md) | Cada fonte de logs escreve no seu tenant, escolhido pelo IP de origem | Aceita |
| [0042](0042-metricas-dos-hosts-e-servicos-so-pela-tailnet.md) | Métricas dos hosts e dos serviços, só pela tailnet | Aceita, complementada pela 0086 (o LXC do Matrix) |
| [0043](0043-uma-regra-fonte-sem-logs-por-fonte.md) | Cada fonte de logs tem a sua regra *Fonte sem logs* | Aceita, complementada pela 0049 |
| [0044](0044-host-do-caddy-do-proxmox-so-com-sites-conhecidos.md) | O rótulo `host` do Caddy do Proxmox guarda só os sites conhecidos | Aceita |
| [0045](0045-kuma-avisa-uma-vez-por-grupo-de-host.md) | O Uptime Kuma avisa uma vez por grupo de host, pelo Mailserver da VPS | Aceita, complementada pela 0046 |
| [0046](0046-kuma-avisa-tambem-pelo-matrix-sem-cifra.md) | O Uptime Kuma avisa também pelo Matrix, numa sala sem cifra no matrix.org | Aceita |
| [0047](0047-relatorio-do-investigador-pelo-matrix-com-cifra.md) | O relatório do investigador vai pelo Matrix, numa sala cifrada, por um container de entrega em Go | Aceita |
| [0048](0048-investigador-sem-saida-direta.md) | O investigador roda sem saída direta: só o MCP por dentro e a API da Anthropic por um proxy com lista | Aceita, complementada pela 0049 e pela 0071 |
| [0049](0049-log-de-container-pelo-driver-journald.md) | Log de container vai ao Loki pelo driver journald, escolhido pelo nome | Aceita, complementada pela 0070 |
| [0050](0050-state-local-cifrado-no-opentofu-refeito-por-import.md) | O state é local e cifrado pelo OpenTofu, e se refaz por import | Aceita |
| [0051](0051-go-da-entrega-matrix-conferido-fora-da-ci.md) | O Go da entrega-matrix é conferido no Podman, fora da CI, com `--go` | Aceita |
| [0052](0052-segredos-de-maquina-no-sops-com-age.md) | Segredos de máquina no SOPS com age, versionados e cifrados | Aceita, complementada pela 0056 |
| [0053](0053-mapas-do-mailserver-em-sops-proprio-como-texto.md) | Os mapas do Mailserver vão num SOPS próprio, cada um como texto, e o Ansible Vault sai | Aceita |
| [0054](0054-relatorios-dmarc-numa-conta-propria.md) | Os relatórios DMARC vão para uma conta própria, e o DMARC dos três domínios vem do código | Aceita |
| [0055](0055-passphrase-do-state-num-sops-proprio-no-terraform.md) | A passphrase do state vai num SOPS próprio do terraform/, lida pelo key provider external | Aceita |
| [0056](0056-agente-barrado-de-decifrar-o-sops-por-regra-e-hook.md) | O agente é barrado de decifrar o SOPS por regra `deny` e hook, sem trancar a chave | Aceita, complementada pela 0058, substituída em parte pela 0059 (lugar do hook e das regressões) |
| [0057](0057-grafana-confere-plugins-so-com-a-chave-embutida.md) | O Grafana confere os plugins só com a chave embutida no binário | Aceita |
| [0058](0058-agente-trabalha-no-infra-num-sandbox-sbx-pela-conta-agent.md) | O agente trabalha no infra num sandbox sbx, pela conta `agent`, sem modo clone | Aceita, substituída em parte pela 0063 (`claude-config` e regras de envio no Anubis) |
| [0059](0059-trava-do-sops-mora-no-plugin-do-claude-config.md) | A trava do sops mora no plugin do claude-config e vale no Codex | Aceita |
| [0060](0060-log-do-caddy-do-proxmox-so-com-o-comeco-do-caminho.md) | O log do Caddy do Proxmox guarda só o começo do caminho e vai num tenant próprio | Aceita |
| [0061](0061-alloy-no-host-do-proxmox-pelo-pacote.md) | O Alloy do host do Proxmox vem do .deb oficial, sem Docker | Aceita |
| [0062](0062-daemon-json-do-docker-com-um-dono-so.md) | O daemon.json do Docker tem um dono só e é declarado inteiro | Aceita |
| [0063](0063-agent-escreve-no-claude-config-por-branch-e-pr.md) | O `agent` escreve no `claude-config` por branch e PR, e o git autenticado passa no Anubis para qualquer repo | Aceita |
| [0064](0064-tailscale-sem-snat-nos-lxcs.md) | Tailscale sem SNAT nos LXCs | Aceita |
| [0065](0065-opsec-no-que-se-publica.md) | Opsec é o estilo do que se publica: só entra o que serve a quem lê | Aceita |
| [0066](0066-todo-site-lab-tem-monitor-do-servico.md) | Todo site `*.lab` tem monitor do serviço | Proposta |
| [0067](0067-adguard-usa-dns4eu-com-cloudflare-de-fallback.md) | O AdGuard consulta o DNS4EU e só recorre à Cloudflare quando ele falha | Aceita, substituída em parte pela 0076 (provedores, fallback, bootstrap e timeout) |
| [0068](0068-ninguem-de-fora-abre-conexao-com-os-lxcs-pela-bridge.md) | Ninguém de fora abre conexão com os LXCs pela bridge | Aceita |
| [0069](0069-isolamento-do-lab-numa-tabela-propria-do-nftables.md) | O isolamento do lab mora numa tabela própria do nftables | Aceita |
| [0070](0070-log-dos-containers-do-pi-fica-no-pi.md) | O log dos containers do Pi fica no Pi, com limite | Aceita |
| [0071](0071-runbook-por-alerta-e-postmortem-no-ops.md) | Todo alerta tem um runbook, que o investigador também recebe, e o postmortem fica no `ops` | Aceita |
| [0072](0072-slos-pelas-requisicoes-reais-dos-caddys.md) | Os SLOs saem das requisições reais dos Caddys, com alerta por ritmo de gasto | Aceita, substituída em parte pela 0079 (como o Forgejo é medido) |
| [0073](0073-site-estatico-no-caddy-da-vps.md) | O site é arquivo estático no Caddy da VPS, sem CDN, Anubis ou log de acesso | Aceita |
| [0074](0074-audio-que-se-baixa-de-novo-fica-fora-do-backup.md) | Áudio que se baixa de novo fica fora do backup, e os livros próprios têm limite | Aceita |
| [0075](0075-hermes-sem-rede-de-saida-e-com-proxy-para-a-internet.md) | O Hermes não tem rede de saída: só um proxy, que alcança a internet e recusa LAN e tailnet | Aceita |
| [0076](0076-dns-do-adguard-sai-por-relays-anonimos.md) | O DNS do AdGuard sai por relays anônimos, com um Unbound local de reserva | Aceita, substituída em parte pela 0077 (número de relays por resolvedor) |
| [0077](0077-so-entra-relay-de-dns-medido.md) | Só entra relay de DNS medido com o seu resolvedor | Aceita |
| [0078](0078-servidor-matrix-proprio-com-tuwunel.md) | Servidor Matrix próprio com Tuwunel, fechado e sem federação | Aceita, substituída em parte pela 0086 (onde o servidor roda) |
| [0079](0079-forgejo-medido-num-servidor-interno-do-caddy.md) | O Forgejo é medido num servidor interno do Caddy da VPS | Aceita |
| [0080](0080-tarefas-num-repo-privado-com-token-do-hermes-restrito.md) | As tarefas ficam no repo `tarefas`, e o token do Hermes só alcança esse repo privado | Aceita |
| [0081](0081-hermes-no-matrix-com-as-travas-no-repo.md) | O Hermes conversa pelo Matrix, com as travas e a skill das tarefas no repo | Aceita |
| [0082](0082-chamadas-do-matrix-pelo-livekit-na-vps.md) | As chamadas do Matrix passam por um LiveKit na VPS, com o acesso dado pelo Tuwunel | Aceita, substituída em parte pela 0086 (o compose compartilhado) |
| [0083](0083-opencode-cli-do-hermes-no-role.md) | O OpenCode CLI do Hermes é instalado pelo role, fora da imagem e do backup | Aceita |
| [0084](0084-skynet-perfil-do-hermes-para-salas.md) | Em sala com outras pessoas fica o Skynet, um perfil do Hermes sem memória e só com a web | Aceita, substituída em parte pela 0085 (onde fica o `SOUL.md`) e pela 0087 (as fotos e a ferramenta delas) |
| [0085](0085-soul-do-skynet-nos-dados-do-hermes.md) | O `SOUL.md` do Skynet fica nos dados do Hermes, não no repo | Aceita, substituída em parte pela 0087 (a ferramenta das fotos) |
| [0086](0086-matrix-num-lxc-em-casa-atras-da-vps.md) | O servidor Matrix mora num LXC do Proxmox, e a VPS só repassa | Aceita |
| [0087](0087-skynet-le-fotos-pelo-chatgpt.md) | O ChatGPT descreve as fotos para o Skynet, e o modelo gratuito responde | Aceita |
| [0088](0088-gluetun-e-exit-node-pela-mullvad.md) | O gluetun e o exit node saem pela Mullvad, sem port forwarding | Aceita |

## Modelo

```markdown
# NNNN. <Decisão, como frase afirmativa>

- **Status:** Aceita
- **Data:** AAAA-MM-DD
- **Fonte:** <PR/commit, só em decisão registrada depois do fato>

## Contexto

O problema e as forças em jogo, sem a solução ainda.

## Decisão

O que foi decidido, em uma ou duas frases diretas.

## Alternativas descartadas

- **<Alternativa>:** por que não.

## Consequências

O que fica mais fácil, o que fica mais difícil e o que passa a ser regra.
```
