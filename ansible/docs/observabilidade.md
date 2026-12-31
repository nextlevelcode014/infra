# Observabilidade no LXC

`playbooks/observabilidade.yml` sobe Prometheus, Loki, Grafana, o ntfy dos
avisos e o investigador de incidentes no LXC `observabilidade` (VMID 205). `playbooks/alloy-vps.yml` põe na VPS o Alloy,
que envia o journal do Caddy e o log do Uptime Kuma ao Loki, `playbooks/alloy-pi.yml` põe no Pi o
que envia o kernel e o systemd, `playbooks/alloy-caddy.yml` põe no LXC do Caddy do Proxmox o que envia o journal do Caddy, e `playbooks/alloy-proxmox.yml` põe no host do Proxmox o que envia o kernel e o systemd. O primeiro alvo é o Caddy da VPS, no
caminho do Forgejo ([plano](../../docs/planos/observabilidade.md), etapa 5).

| O quê | Onde |
|---|---|
| Interface | `https://grafana.lab.nextlevelcode.pro` (Caddy → `observabilidade-lxc:3000`), usuário `admin` |
| Logs | Loki atrás da `loki-entrada` em `<ts_ip do LXC>:3100`, só na tailnet e só para o envio; o Alloy da VPS (tenant `vps`: `caddy-vps` e `uptime-kuma`), o do Pi (tenant `pi`), o do LXC do Caddy do Proxmox (tenant `caddy-proxmox`) e o do host do Proxmox (tenant `proxmox`) enviam para lá |
| Métricas | Prometheus no `127.0.0.1:9090` do LXC; coleta os alvos de `observabilidade_alvos`: os dois Caddys (`:2020`), o Anubis do forge (pelo Caddy da VPS), o Forgejo (`forgejo-lxc:3000`, com token) e o `node_exporter` do Proxmox, do Pi, da VPS e do LXC do Matrix (`:9100`) |
| Dados | volumes `observabilidade_*` do Docker, em `/opt/observabilidade` |
| Painéis | *Infra → Caddy da VPS*, *Caminho do forge*, *Hosts*, *Caddy do Proxmox* e *SLOs*, versionados em `roles/observabilidade/files/grafana/paineis/` |
| Alertas | *Infra → infra* no Grafana, versionadas em `roles/observabilidade/files/grafana/provisioning/alerting/` |
| Runbooks | um por tipo de alerta, em [`roles/observabilidade/files/investigador/runbooks/`](../roles/observabilidade/files/investigador/runbooks/); o link vai no aviso |
| Avisos | `https://ntfy.lab.nextlevelcode.pro`, tópico `avisos`, usuário `leitor` (Caddy → `observabilidade-lxc:2586`) |
| Relatórios | sala cifrada do `matrix.org`, pelo `entrega-matrix` (ver "Entrega pelo Matrix") |
| Investigação | `investigador`, com o MCP do Grafana e a saída só para a API da Anthropic (ver "Investigador") |

As decisões estão nos ADRs
[0036](../../docs/decisoes/0036-log-de-acesso-do-caddy-sem-query-string-nem-cabecalhos.md)
(o que o log do Caddy leva) e
[0037](../../docs/decisoes/0037-observabilidade-com-o-que-o-ensaio-fixou.md)
(coleta, rótulos, `up` e backup) e
[0038](../../docs/decisoes/0038-alertas-da-observabilidade-pelo-ntfy-do-proprio-lxc.md)
(regras de alerta e o ntfy),
[0040](../../docs/decisoes/0040-loki-so-recebe-envio-de-fora.md)
(o Loki só recebe o envio de fora),
[0041](../../docs/decisoes/0041-cada-fonte-de-logs-no-seu-tenant.md)
(cada fonte de logs no seu tenant) e
[0042](../../docs/decisoes/0042-metricas-dos-hosts-e-servicos-so-pela-tailnet.md)
(`node_exporter` e as métricas do Forgejo e do Anubis) e
[0047](../../docs/decisoes/0047-relatorio-do-investigador-pelo-matrix-com-cifra.md)
(o relatório pelo Matrix, numa sala cifrada) e
[0048](../../docs/decisoes/0048-investigador-sem-saida-direta.md)
(o investigador, as redes dele e a saída pelo proxy) e
[0049](../../docs/decisoes/0049-log-de-container-pelo-driver-journald.md)
(log de container pelo driver `journald` e regra que não vai ao
investigador) e
[0060](../../docs/decisoes/0060-log-do-caddy-do-proxmox-so-com-o-comeco-do-caminho.md)
(o log do Caddy do Proxmox, no tenant dele) e
[0061](../../docs/decisoes/0061-alloy-no-host-do-proxmox-pelo-pacote.md)
(o Alloy do host do Proxmox, pelo pacote) e
[0071](../../docs/decisoes/0071-runbook-por-alerta-e-postmortem-no-ops.md)
(um runbook por alerta, e o postmortem no `ops`),
[0072](../../docs/decisoes/0072-slos-pelas-requisicoes-reais-dos-caddys.md)
(os SLOs e os alertas por ritmo de gasto) e
[0079](../../docs/decisoes/0079-forgejo-medido-num-servidor-interno-do-caddy.md)
(o Forgejo medido à parte no Caddy da VPS).

## Antes de aplicar

- **No SOPS** (`inventory/group_vars/all.sops.yaml`,
  [`docs/segredos.md`](../../docs/segredos.md)): `vault_observabilidade_tailscale_ip`,
  `vault_vps_tailscale_ip`, `vault_pi_tailscale_ip`,
  `vault_caddy_proxmox_tailscale_ip` e `vault_proxmox_tailscale_ip`, pelos
  quais a entrada do Loki reconhece a VPS, o Pi, o LXC do Caddy e o host do
  Proxmox,
  `vault_forgejo_metricas_token`, que o Prometheus manda ao `/metrics` do
  Forgejo (`openssl rand -hex 32`), `vault_observabilidade_grafana_senha`,
  `vault_observabilidade_ntfy_leitor_senha`,
  `vault_observabilidade_ntfy_grafana_token` e os
  `vault_observabilidade_matrix_*` da entrega pelo Matrix: usuário,
  sala, senha e chave do armazém, com a de recuperação vazia no começo (ver
  "Ligar a entrega pelo Matrix"). Sem eles a aplicação falha por variável
  indefinida. O `vault_observabilidade_claude_token` é opcional: sem ele o
  investigador fica fora do `up` (ver "Ligar o investigador").
  O IP do LXC só existe depois do passo 2 da instalação.
- **Na ACL** (`tailscale/policy.hujson`): a tag `tag:observabilidade` e os
  grants VPS, Pi, Caddy do Proxmox e host do Proxmox → `tcp:3100`, Caddy do Proxmox → `tcp:2586` (ntfy) e, da
  observabilidade, para os alvos de métricas: Caddy da VPS e do Proxmox
  `tcp:2020`, Forgejo `tcp:3000` e Proxmox, Pi, VPS e Matrix `tcp:9100`. O Grafana usa o grant já existente do Caddy
  do Proxmox para a `tcp:3000` dos LXCs.
- **DNS:** nada. O curinga `*.lab` já aponta para o Caddy do Proxmox.

## Instalação

Os comandos rodam de dentro de `ansible/`, menos o primeiro.

1. **Criar o LXC**, de dentro de `terraform/`:

   ```bash
   tofu apply -target=module.observabilidade -target=ansible_host.observabilidade
   ```

   Confira: `ssh root@proxmox 'pct status 205'` mostra `status: running`.

2. **Base do LXC:** flags, Tailscale, DNS e Docker. Se for recriação,
   apague antes o nó antigo `observabilidade-lxc` no console (*Machines* →
   nó → *Remove*): senão o novo entra como `observabilidade-lxc-1`, e o
   Caddy continua mandando o `grafana.lab` para o antigo. Tire também a
   chave SSH antiga, para o salto não esbarrar no aviso de chave trocada:
   `ssh-keygen -R 10.50.0.205`.

   ```bash
   ansible-playbook playbooks/lxc.yml --limit proxmox,observabilidade \
     -e '{"lxc_flags_alvos":["observabilidade"]}'
   ```

   Confira: o nó `observabilidade-lxc` aparece em `tailscale status`.

3. **Colar a ACL**, à mão, como em `tailscale/README.md`. Vem antes das
   tags: o console só oferece tag que já está em `tagOwners`.

   Confira: o save completa, o que quer dizer que os `tests` passaram.

   Na recriação, pule: a ACL não mudou.

4. **Tags no console**, à mão: *Machines* → `observabilidade-lxc` → *Edit
   ACL tags* → `tag:proxmox-lxc` e `tag:observabilidade`. Manual porque as
   tags da tailnet não são do Ansible (`tailscale/README.md`). A
   `tag:proxmox-lxc` costuma já vir da chave de autenticação; aí só falta a
   outra.

   Confira: as duas tags aparecem na linha do nó.

5. **SOPS:** o IP Tailscale do LXC e o da VPS (é por ele que a entrada do
   Loki a reconhece, ADR 0041), a senha do Grafana, a senha do `leitor` do
   ntfy e o token com que o Grafana publica nele.

   ```bash
   ssh root@proxmox 'pct exec 205 -- tailscale ip -4'
   ssh hetzner@hetzner 'tailscale ip -4'                 # vault_vps_tailscale_ip
   ssh ubuntu@nextlevelcode 'tailscale ip -4'            # vault_pi_tailscale_ip
   ssh root@proxmox 'pct exec 200 -- tailscale ip -4'    # vault_caddy_proxmox_tailscale_ip
   openssl rand -base64 32                                # senha do Grafana
   openssl rand -hex 16                                   # senha do leitor
   printf 'tk_%s\n' "$(openssl rand -hex 15 | cut -c1-29)"  # token do Grafana no ntfy
   sops inventory/group_vars/all.sops.yaml
   ```

   Guarde também a senha do `leitor` no gerenciador de senhas: é ela que
   entra no app do celular (passo 12).

   Confira que os quatro batem com o host (o valor sai mascarado, por isso a
   comparação em vez de um `debug`):

   ```bash
   ansible localhost -m assert -e "ip=$(ssh root@proxmox 'pct exec 205 -- tailscale ip -4')" -a "that='observabilidade_tailscale_ip == ip'"
   ansible localhost -m assert -e "ip=$(ssh hetzner@hetzner 'tailscale ip -4')" -a "that='vps_tailscale_ip == ip'"
   ansible localhost -m assert -e "ip=$(ssh ubuntu@nextlevelcode 'tailscale ip -4')" -a "that='pi_tailscale_ip == ip'"
   ansible localhost -m assert -e "ip=$(ssh root@proxmox 'pct exec 200 -- tailscale ip -4')" -a "that='caddy_proxmox_tailscale_ip == ip'"
   ```

6. **A stack:**

   ```bash
   ansible-playbook playbooks/observabilidade.yml
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker ps --format "{{.Names}} {{.Status}}"'`
   mostra os cinco containers `Up`. No Grafana, *Alerting → Alert rules*
   lista as regras da pasta *Infra*. Até o passo 8 é normal as
   *Fonte sem logs* dispararem: os Alloys ainda não enviam a este Loki. Até o
   passo 7, a *Alvo sem coleta* também, para os alvos que ainda não abriram
   as métricas.

7. **Métricas dos alvos:** o Anubis publica as métricas para o Caddy da
   VPS (antes dele), os dois Caddys abrem a `:2020`, o Forgejo liga o
   `/metrics` com o token, e o `node_exporter` sobe nos hosts do playbook dele.

   ```bash
   for p in anubis caddy-vps caddy forgejo node-exporter; do
     ansible-playbook playbooks/$p.yml --check --diff
     ansible-playbook playbooks/$p.yml
   done
   ```

   O `forgejo.yml` recria o container do Forgejo: alguns segundos fora.

   Confira, do LXC, que cada alvo responde `200` (o Forgejo, só com o token)
   e que o forge público não entrega as métricas:

   ```bash
   ssh root@proxmox 'pct exec 205 -- sh -c "for u in hetzner.<tailnet>.ts.net:2020/metrics hetzner.<tailnet>.ts.net:2020/anubis/forgejo/metrics caddy-lxc.<tailnet>.ts.net:2020/metrics proxmox.<tailnet>.ts.net:9100/metrics nextlevelcode.<tailnet>.ts.net:9100/metrics hetzner.<tailnet>.ts.net:9100/metrics matrix-lxc.<tailnet>.ts.net:9100/metrics; do curl -s -o /dev/null -w \"%{http_code} \$u\n\" http://\$u; done"'
   ssh root@proxmox 'pct exec 205 -- sh -c "curl -s -o /dev/null -w \"%{http_code} forgejo\n\" -H \"Authorization: Bearer \$(cat /opt/observabilidade/tokens/forgejo)\" http://forgejo-lxc.<tailnet>.ts.net:3000/metrics"'
   curl -s -o /dev/null -w "%{http_code}\n" https://forge.nextlevelcode.pro/metrics   # 404
   ```

   De fora da tailnet nenhuma dessas portas responde.

8. **Alloy na VPS e no Pi:**

   ```bash
   for p in alloy-vps alloy-pi; do
     ansible-playbook playbooks/$p.yml --check --diff
     ansible-playbook playbooks/$p.yml
   done
   ```

   O `alloy-pi.yml` exige o volume cifrado do Pi aberto: o data-root do
   Docker fica nele.

   O do LXC do Caddy vem depois do `caddy.yml` (passo 7), que põe o filtro
   no log: antes, faça a conferência de [`caddy.md`](caddy.md), "No Proxmox".
   Na primeira vez, o playbook encurta sozinho a leitura inicial para 1 min.
   As 12 h do padrão levariam ao Loki as linhas de erro de antes do filtro,
   com o caminho inteiro e os cabeçalhos (ADR 0060):

   ```bash
   ansible-playbook playbooks/alloy-caddy.yml --check --diff
   ansible-playbook playbooks/alloy-caddy.yml
   ```

   Confira, antes de seguir, que `{servico="caddy-proxmox"}` já mostra linhas
   no Explore, fonte *Loki (caddy-proxmox)*: daí em diante o Alloy continua do
   ponto em que parou, e não volta as 12 h. Aí a segunda execução repõe o
   padrão:

   ```bash
   ansible-playbook playbooks/alloy-caddy.yml
   ```

   O do host do Proxmox vem do `.deb` e roda no systemd (ADR 0061):

   ```bash
   ansible-playbook playbooks/alloy-proxmox.yml --check --diff
   ansible-playbook playbooks/alloy-proxmox.yml
   ssh root@proxmox 'systemctl is-active alloy; id -nG alloy; journalctl -u alloy --since -5min -o cat | grep -c level=error'
   ```

   Confira: `active`, os grupos `alloy systemd-journal` (sem `adm`) e `0`. Na
   primeira vez, o `--check` só mostra o download do pacote: sem ele
   instalado, não há o que comparar no resto.

   Confira também, no Explore, fonte *Loki (proxmox)*, que
   `{servico="systemd-proxmox"}` mostra linhas. O comando acima não basta:
   com a ACL por colar, o serviço fica `active` e o erro só aparece no log
   quando as tentativas de envio se esgotam.

   Confira, nos outros três: `ssh hetzner@hetzner 'sudo docker logs --since 5m alloy-alloy-1 2>&1 | grep -c level=error'`
   dá `0`, e o mesmo no Pi, com `ssh ubuntu@nextlevelcode`, e no LXC do Caddy,
   com `ssh root@proxmox 'pct exec 200 -- docker logs --since 5m alloy-alloy-1 2>&1' | grep -c level=error`. Procure o nível,
   e não a palavra: todo restart do Alloy escreve `node exited without
   error` em `level=info`.

   Confira também que, da VPS, a entrada do Loki recusa o que não é envio
   (ADR 0040). Cada linha dá `403`:

   ```bash
   ssh hetzner@hetzner 'for u in /loki/api/v1/query_range /config /metrics; do
     curl -s -o /dev/null -w "%{http_code} $u\n" "http://<ts_ip do LXC>:3100$u"; done
     curl -s -o /dev/null -w "%{http_code} delete\n" -X POST \
       "http://<ts_ip do LXC>:3100/loki/api/v1/delete?query=%7Bservico%3D%22x%22%7D"'
   ```

   E que uma origem fora de `observabilidade_loki_fontes` não envia
   (ADR 0041). O próprio LXC não está na lista, e a linha dá `403`:

   ```bash
   ssh root@proxmox 'pct exec 205 -- curl -s -o /dev/null -w "%{http_code}\n" -X POST http://<ts_ip do LXC>:3100/loki/api/v1/push'
   ```

   Na recriação, rode este passo logo depois do 6: até aqui o Alloy envia
   ao IP do LXC apagado e, esgotadas as tentativas, descarta o lote
   (`dropping data`). Os logs desse intervalo não voltam.

9. **Rotas do Grafana e do ntfy no Caddy do Proxmox:**

   ```bash
   ansible-playbook playbooks/caddy.yml --check --diff
   ansible-playbook playbooks/caddy.yml
   ```

   Confira: `https://grafana.lab.nextlevelcode.pro` abre o login, e
   `curl -s https://ntfy.lab.nextlevelcode.pro/v1/health` dá `{"healthy":true}`.

10. **Monitores no Uptime Kuma:** o do `reboot_watch` do LXC (o `lxc.yml` já
    instalou o timer que avisa) e os de `grafana.lab` e `ntfy.lab`, que
    avisam por e-mail quando a observabilidade inteira cai:

    ```bash
    ansible-playbook playbooks/uptime-kuma.yml
    ```

    Confira: os monitores *Grafana* e *ntfy* aparecem verdes no grupo
    Proxmox. O *Atualizações LXC Observabilidade* fica verde depois do próximo
    push (de hora em hora). Para não esperar:
    `ssh root@proxmox 'pct exec 205 -- systemctl start reboot-watch.service'`.

11. **Ponta a ponta**, no Grafana, painel *Caddy da VPS*:

    - *Coleta (up)* em `1`;
    - uma requisição de teste aparece no Explore, na fonte de dados
      *Loki (vps)*:

      ```bash
      curl -s -o /dev/null -A conferir-observabilidade "https://forge.nextlevelcode.pro/?segredo=1"
      ```

      com a consulta `{servico="caddy-vps"} |= "conferir-observabilidade"`.
      A linha tem `"uri":"/?REDACTED"` e não tem `segredo`;
    - no Explore, a fonte de dados *Loki (pi)* mostra
      `{servico="systemd-pi"}`, e a *Loki (vps)* não mostra nada com
      `{servico=~".+-pi"}`;
    - em *Alerting → Alert rules*, todas as regras em *Normal*.

12. **Assinar os avisos no celular**, à mão: no app do ntfy (Android),
    *Settings → Manage users → Add user* com o servidor
    `https://ntfy.lab.nextlevelcode.pro`, o usuário `leitor` e a senha do
    SOPS (`sops -d --extract '["vault_observabilidade_ntfy_leitor_senha"]' inventory/group_vars/all.sops.yaml`). Depois, *+ → Subscribe to topic* → `avisos`, *Use another server*
    com o mesmo endereço e *Instant delivery* ligado. Manual porque o login
    fica no app, fora do alcance do Ansible.

    Confira: no Grafana, *Alerting → Contact points → ntfy → Test*. O aviso
    de teste chega no celular.

13. **Um alerta de verdade**, de ponta a ponta: pare o Alloy por mais de
    15 min (a janela da regra *Fonte sem logs (vps)*) e volte com ele.

    ```bash
    ssh hetzner@hetzner 'sudo docker stop alloy-alloy-1'
    # 16 min depois, o aviso "Fonte sem logs (vps)" chega no celular
    ssh hetzner@hetzner 'sudo docker start alloy-alloy-1'
    ```

    Confira: o aviso de resolvido chega alguns minutos depois. O Alloy
    retoma do ponto em que parou no journal, então os logs do intervalo
    também chegam ao Loki.

## Entrega pelo Matrix

O `entrega-matrix` posta o relatório do investigador numa sala cifrada do
`matrix.org`, com conta de bot própria, separada da sala e do bot do Kuma
(ADR 0047). Quem posta é o investigador (ver "Investigador") e o `enviar`
abaixo. A porta da entrega fica só na rede `investigacao` do compose,
interna, com o investigador e o MCP; ninguém de fora do LXC chega a ela.

A cada partida, a entrega faz login com a senha, reaproveitando o aparelho
guardado no volume `observabilidade_entrega-matrix-dados`, e assina o
aparelho com a chave de recuperação se ele ainda não estiver assinado. Só
posta cifrado e suspende a entrega (`503` no `/saude`, com o motivo) com a
sala sem cifra, pública ou com histórico aberto, ou com o bot fora dela. A
chave de cada mensagem vai só para aparelho assinado pelo próprio dono:
celular ou navegador que você não verificou na sua conta não lê o
relatório.

### Ligar a entrega pelo Matrix

Uma vez, na ordem. Os passos 1, 2, 5 e 7 são manuais: a conta do
`matrix.org` pede navegador e aceite de termos, e a chave de recuperação sai
uma vez só, para o SOPS, que só você edita.

1. **Conta do bot** em `https://app.element.io`, com *Create account* no
   `matrix.org`, **outra** que não a do Kuma (`@<bot>:matrix.org`). Guarde a
   senha no gerenciador de senhas e aceite os termos (sem eles, o login da
   entrega devolve `M_CONSENT_NOT_GIVEN`). Ainda logado como o bot, em
   *Settings → Encryption*, ligue a **recuperação** e guarde a chave que o
   Element mostra: é ela que vai ao SOPS no passo 5. O Element cria as
   chaves de cross-signing do bot no cadastro, então a chave sai dele, não
   do preparar (visto em 07/12/2026). Depois, *Sign out*: a entrega cria a
   sessão dela.

2. **Sala**, criada pela **sua** conta no Element: *+ → New room*, nome
   `Relatórios da infra`, *Private room (invite only)*, com *Enable
   end-to-end encryption* **ligado** (o padrão). Convide o bot. Em *Room
   settings → Advanced*, copie o *Internal room ID* (começa com `!`).

   Confira: em *Room settings → Security & Privacy*, *Encrypted* aparece
   ligado e *Who can read history?* não é *Anyone*.

3. **SOPS:** o usuário e a senha do bot, a sala e a chave do armazém; a de
   recuperação fica vazia até o passo 5.

   ```bash
   openssl rand -hex 32        # vault_observabilidade_matrix_chave_picle
   sops inventory/group_vars/all.sops.yaml
   ```

   `vault_observabilidade_matrix_usuario` (`"@<bot>:matrix.org"`) e
   `vault_observabilidade_matrix_sala` **entre aspas**: o `@` e o `!` do
   começo têm sentido no YAML. `vault_observabilidade_matrix_chave_recuperacao: ""`.

4. **Aplicar.** Constrói a imagem no LXC (alguns minutos na primeira vez:
   baixa a imagem do Go e os módulos), grava os segredos e o preparar, e
   deixa a entrega fora do `up`; o último aviso da aplicação diz isso.

   ```bash
   ansible-playbook playbooks/observabilidade.yml --check --diff
   ansible-playbook playbooks/observabilidade.yml
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker image ls entrega-matrix'`
   lista uma imagem, de uns 18 MB.

5. **Chave de recuperação** no SOPS: a do Element, do passo 1, em
   `vault_observabilidade_matrix_chave_recuperacao`, entre aspas (grupos de
   quatro letras e números). Se ela não foi guardada, entre no Element como
   o bot, confirme a sessão com *redefinir a identidade* (o `matrix.org`
   pode pedir aprovação no navegador), ligue a recuperação, guarde a chave
   e saia. Apague também, em *Settings → Sessions*, as sessões que não são
   a da entrega.

   O preparar é para a conta **sem** chaves de cross-signing (criada fora
   do Element): ele as cria, imprime a chave e sai da conta. Roda fora do
   compose, com o log do Docker desligado, para a chave não passar pelo
   journal nem pelo Loki. Numa conta com chaves, ele recusa e sai da conta
   sem mudar nada.

   ```bash
   ssh -t root@proxmox 'pct exec 205 -- /opt/observabilidade/entrega-matrix-preparar.sh'
   ```

6. **Aplicar de novo.** A entrega sobe, aceita o convite da sala, assina o
   próprio aparelho com a chave e passa na conferência do fim do role, que
   espera o `/saude` responder `pronta`.

   ```bash
   ansible-playbook playbooks/observabilidade.yml
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml exec entrega-matrix /entrega-matrix saude'`
   devolve `{"estado":"pronta"}`.

7. **Mensagem de teste**, lida no Element:

   ```bash
   echo '**Teste** da entrega pelo Matrix' | ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml exec -T entrega-matrix /entrega-matrix enviar'
   ```

   Devolve `{"evento":"$..."}`, e a mensagem chega à sala, legível no
   celular e no navegador. Confira a cifra: na mensagem, *⋯ → View source*
   mostra o evento original como `m.room.encrypted`. O Element fixa a
   identidade do bot nessa primeira mensagem; a entrega não faz a
   verificação por emoji.

### Se a entrega falhar

O motivo está no `/saude` (passo 6) e no log, que não leva o texto dos
relatórios:

```bash
ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml logs --since 1h entrega-matrix'
```

| Sintoma | O que fazer |
|---|---|
| `M_FORBIDDEN` ou `M_USER_DEACTIVATED` no login | senha errada no SOPS ou conta suspensa: confira entrando no Element com o bot |
| `M_CONSENT_NOT_GIVEN` no login | entre no Element com o bot e aceite os termos novos |
| `o bot não tem chaves de cross-signing` | a conta não tem chaves: rode o preparar do passo 5 |
| `assinar o aparelho com a chave de recuperação` | a chave do SOPS não é a do bot: confira a cópia do gerenciador de senhas |
| `sem acesso à sala (convite pendente?)` | convide o bot de novo; a entrega aceita o convite na sincronização seguinte |
| `sala pública` ou `histórico da sala legível por qualquer um` | volte a sala para *Private* e o histórico para *Members only* |
| mensagem chega como *Unable to decrypt* num aparelho | o aparelho não está verificado na sua conta: verifique-o por outro aparelho seu |
| `login e armazém de chaves` logo depois de trocar `vault_observabilidade_matrix_chave_picle` | o armazém foi cifrado com a chave antiga: apague o volume (abaixo) e reaplique |
| `relatório grande demais` (`413`) | o relatório cifrado passa do limite de um evento no Matrix: encurte-o no investigador |

**Volume do armazém perdido** (LXC recriado, volume apagado): nada a fazer.
A entrega faz login com um aparelho novo e o assina com a chave de
recuperação; o Element continua confiando, porque a identidade do bot é a
mesma. O aparelho antigo fica na conta do bot: apague-o entrando no Element
com o bot (*Settings → Sessions*). Para apagar de propósito (a troca da
chave do armazém):

```bash
ssh root@proxmox 'pct exec 205 -- sh -c "cd /opt/observabilidade && docker compose rm -sf entrega-matrix && docker volume rm observabilidade_entrega-matrix-dados"'
```

**Chave de recuperação perdida:** a entrega não assina aparelho novo. Entre
no Element com o bot, confirme a sessão com *redefinir a identidade* e
ligue a recuperação de novo; a chave nova vai ao SOPS (passo 5). A
identidade do bot muda, e o Element avisa na sala até você aceitar a nova.

## Investigador

Cada alerta vai também, por uma rota irmã da do aviso, ao `investigador`
(ADR 0048): ele confere o HMAC do webhook, junta os alertas de 30 min num
incidente, checa as fontes pelo MCP sem gastar nada e, se houver
autorização, roda um `claude -p` só com as ferramentas do MCP. O relatório
vai à sala cifrada, pela `entrega-matrix`. O aviso do ntfy não passa por
ele: chega com o investigador parado. Regra com o rótulo `investigar: nao`
só avisa (ADR 0049): as duas do Uptime Kuma, cuja causa o aviso já diz, e a
*Disco enchendo*, porque ele não vê o que ocupa o disco. O runbook do alerta entra no prompt, lido da imagem (ADR 0071), e o
relatório diz qual foi na linha `Runbook:`.

A lógica dele (assinatura, junção, duplicados, autorização e cada
resultado) tem teste local, sem modelo, que o `verificar.py` roda; depois
de mexer no `investigador.py`, de dentro de `ansible/`:

```bash
python3 roles/observabilidade/tests/test_investigador.py -v
```

| O quê | Onde |
|---|---|
| Investigador | container `investigador`, imagem construída no LXC; estado, relatórios e transcrições no volume `observabilidade_investigador-dados` |
| MCP | container `mcp` (`mcp-grafana`), conta de serviço `mcp-leitura` (Viewer) no Grafana, criada e conferida pelo role |
| Saída | container `saida` (Smokescreen): o único caminho do investigador para fora, só para `observabilidade_saida_dominios` |
| Redes | `grafana-api` (Grafana, MCP, investigador), `investigacao` (investigador, MCP, entrega) e `saida-interna` (investigador, saída), todas internas |
| Segredos | o HMAC e o token do MCP nascem em `/opt/observabilidade/segredos`; o do Grafana para o MCP, em `mcp-segredos/`; o do Claude vem do SOPS |

Os comandos dentro do investigador repetem um prefixo longo; nesta seção ele
vai como `inv`:

```bash
inv() { ssh root@proxmox "pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml exec -T investigador python /app/investigador.py $*"; }
```

### Ligar o investigador

Uma vez, na ordem. O passo 1 é manual: o `claude setup-token` abre o login
da sua assinatura no navegador, e o token sai dele, uma vez só, para o
SOPS, que só você edita.

1. **Token do Claude da produção**, na sua estação, **outro** que não o do
   lab (o lab tem o seu; revogar um não derruba o outro):

   ```bash
   claude setup-token
   ```

   Faça o login no navegador que ele abrir. Ele imprime um token que começa
   com `sk-ant-oat01-`, válido por um ano: anote a data de hoje junto dele
   no gerenciador de senhas, para a troca.

2. **SOPS:**

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

   `vault_observabilidade_claude_token: "sk-ant-oat01-..."`.

3. **Aplicar.** Constrói as imagens do investigador e da saída no LXC
   (baixa o Claude Code de `downloads.claude.ai` e o Smokescreen do GitHub,
   cada um conferido pelo SHA-256 do Dockerfile), cria a conta de serviço do
   MCP e o token dela e sobe os três.

   ```bash
   ansible-playbook playbooks/observabilidade.yml --check --diff
   ansible-playbook playbooks/observabilidade.yml
   ```

   Confira: a aplicação termina com *Conferir o investigador* ok. Ela roda
   `saude`, `conferir-saida` e `conferir-fontes` dentro do container, sem
   chamar o modelo:

   ```bash
   inv conferir-saida
   inv conferir-fontes
   ```

   O primeiro devolve `"ok": true`, a API da Anthropic com `HTTP 4xx` pelo
   proxy, `example.com` com `407` e a conexão direta sem saída. O segundo,
   `"ok": true` com `prometheus`, `loki-vps`, `loki-pi`, `loki-proxmox` e
   `loki-caddy-proxmox` em `ok`.

4. **Autorizar.** O investigador nasce com zero autorizações: alerta sem
   autorização vira o relatório `nao_autorizado`, sem gastar nada. Cada
   autorização é uma investigação (US$ 0,43 a 0,95 no lab, teto de US$ 1,50).

   ```bash
   inv autorizar 3
   inv estado
   ```

   Confira: `estado` mostra `autorizações: 3`. `autorizar 0` revoga. O
   número define o saldo, não soma. A investigação que falha com custo zero e sem
   nenhuma consulta do modelo devolve a dela; com custo desconhecido, não.

### Testes de saída

O critério da etapa 3 do plano: um incidente conhecido dá um relatório
verificável; evento duplicado, credencial inválida e fonte ausente dão
resultados distinguíveis; e o aviso chega com o investigador parado. Os
casos 2 a 4 usam o `alerta-teste`, que assina como o Grafana. Alertas a
menos de 30 min um do outro caem no mesmo incidente, então eles rodam com a
junção em 1 min, e a aplicação normal do fim a devolve:

```bash
ansible-playbook playbooks/observabilidade.yml -e observabilidade_investigador_juncao_s=60
```

1. **Aviso com o investigador parado, e incidente conhecido.** Comece o
   [exercício de degradação](#exercício-de-degradação), com `inv
   autorizar 1`. Antes do passo 3 dele, pare o investigador:

   ```bash
   ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml stop investigador'
   ```

   Confira: o aviso *Latência alta* chega ao ntfy (~11 min). Suba o
   investigador:

   ```bash
   ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml start investigador'
   ```

   O Grafana tenta de novo a cada 2 min enquanto o alerta dispara, e o
   relatório chega à sala alguns minutos depois. Confira: `concluida`, com o
   Forgejo e o minuto da virada, e cada afirmação com a consulta que a
   sustenta. Rode a consulta no Explore e veja o mesmo número. Remova o
   atraso (passo 5 do exercício).

2. **Evento duplicado** (sem gastar autorização: `inv autorizar 0` antes):

   ```bash
   inv alerta-teste Duplicado 0d0d
   inv alerta-teste Duplicado 0d0d
   ```

   Confira: o segundo devolve `"duplicados": 1`, e `estado` mostra um
   incidente com `reenvios=1`. Um só relatório na sala. O `alerta-teste`
   usa a hora cheia como início: rode os dois dentro da mesma hora. Pelo
   mesmo motivo, para repetir qualquer teste na mesma hora, troque a
   impressão (`0c0c` → `0c0d`): a mesma vira duplicado, sem incidente, e o
   `alerta-teste` avisa.

3. **Fonte ausente.** Espere 1 min.

   ```bash
   inv alerta-teste DatasourceNoData 0f0f
   ```

   Confira: `fonte_ausente`, motivo `só alertas de fonte`, sem gastar
   autorização. Uma fonte fora (Loki parado) daria `parcial`, com a fonte no
   motivo. Vem antes das credenciais porque a checagem das fontes roda
   antes de tudo: com o token do MCP errado, este teste daria
   `mcp_credencial`.

4. **Credencial inválida.** Espere 1 min. Troque o token do Claude por um
   errado e autorize uma:

   ```bash
   ssh root@proxmox 'pct exec 205 -- sh -c "printf invalido > /opt/observabilidade/investigador-segredos/claude-token"'
   inv autorizar 1
   inv alerta-teste Credencial 0c0c
   ```

   Confira: o relatório chega com `falhou` e `claude_credencial`, em
   segundos. A próxima aplicação devolve o token certo.

   Agora o do MCP. Espere 1 min, troque o token que o investigador manda
   ao MCP e autorize uma, que esta falha não deve gastar:

   ```bash
   ssh root@proxmox 'pct exec 205 -- sh -c "printf invalido > /opt/observabilidade/investigador-segredos/mcp-token"'
   inv autorizar 1
   inv alerta-teste CredencialMcp 0e0e
   ```

   Confira: o relatório chega com `falhou` e `mcp_credencial`, e `estado`
   ainda mostra `autorizações: 1`: a checagem das fontes parou antes de
   gastar. O passo 5 acerta o saldo.

5. **Voltar ao normal:** a aplicação sem o `-e` devolve a junção de 30 min e
   os tokens; depois, `inv autorizar` com o saldo que quiser deixar.

   ```bash
   ansible-playbook playbooks/observabilidade.yml
   ```

### Se o investigador falhar

O resultado de cada incidente está no `estado` e na primeira linha do
relatório; o log não leva o texto do relatório nem do alerta. A transcrição
inteira de cada investigação fica em `/dados/transcricoes/<n>.jsonl`, no
volume.

```bash
inv estado
ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml logs --since 1h investigador saida mcp'
```

| Resultado ou sintoma | O que fazer |
|---|---|
| `nao_autorizado` | saldo zero: `inv autorizar N` |
| `falhou`, `claude_credencial` | token do Claude vencido ou revogado: "Trocar ou revogar o token do Claude" |
| `falhou`, `claude_api` | a API do modelo não respondeu, ou respondeu com erro; o texto está no relatório. Se repetir, veja `logs saida` e o estado da API |
| `falhou`, `mcp_credencial` | o MCP recusou o token do investigador: reaplique, que o role grava de novo os dois lados |
| `fonte_ausente`, `nenhuma fonte respondeu` | o MCP responde, mas nenhuma consulta passa; o detalhe está em `fontes`, no `estado`. Token do Grafana revogado: reaplique, que o role testa e refaz |
| `falhou`, `erro_interno (...)` | exceção não prevista no investigador, com o tipo entre parênteses: `logs investigador` e a transcrição |
| `falhou`, `mcp_indisponivel` | o MCP não responde: `logs mcp` |
| `conferir-fontes` com `401` em toda fonte, e `grafana_user=""` no `logs mcp` | o MCP subiu sem o token do Grafana: ele só lê o arquivo ao subir, e uma aplicação interrompida entre gravar o token e reiniciá-lo o deixa assim. `ssh root@proxmox 'pct exec 205 -- docker compose -f /opt/observabilidade/compose.yml restart mcp'`; se o 401 continuar, o token foi revogado: reaplique |
| `falhou`, `claude_sem_resultado` | o CLI não chegou a responder: veja no log do `saida` se ele recusou um domínio (`decision_reason`), e o `conferir-saida` |
| `tempo_esgotado` ou `teto_custo` | a investigação passou de 10 min ou de US$ 1,50; o relatório traz o que ela tinha |
| `interrompida` | o investigador reiniciou no meio; não roda de novo sozinho |
| `webhook recusado` no log | assinatura errada, sem cabeçalho ou com horário fora de 5 min: confira o `INVESTIGADOR_HMAC` do `grafana.env` contra `segredos/investigador-hmac` |
| `entrega=falhou` no `estado` | a entrega recusou ou ficou fora por 15 min: "Se a entrega falhar" |
| o `saida` recusa um domínio que o CLI passou a usar | confira o domínio no log e, se for da Anthropic, acrescente em `observabilidade_saida_dominios` |

### Trocar ou revogar o token do Claude

O token do `setup-token` vale um ano e gasta a sua assinatura. Troque antes
de vencer, e revogue o antigo; revogue também se o LXC for comprometido ou
recriado sem você saber por quê. Manual porque só a conta, no navegador,
revoga.

1. **Token novo:** os passos 1 a 3 de "Ligar o investigador".
2. **Revogar o antigo:** em claude.ai, nas configurações da conta
   (*Account*), seção *Where you're logged in*, o token aparece como
   **Claude Code token**, com a data e a hora em que o `setup-token` foi
   autorizado. É essa linha, e não a "Claude Code" (o login da estação):
   menu **⋯ → Log out**. Confira a data contra a que você anotou: a do
   token novo fica.

Confira, só ao revogar sem trocar: uma investigação autorizada sai
`falhou` com `claude_credencial` (teste de saída 4, sem o `printf`).

### Trocar a versão do Claude Code

O hash do `Dockerfile` do investigador é o do `manifest.json` da versão,
depois de conferir a assinatura dele. Na estação, num diretório vazio:

```bash
V=2.1.332  # a versão nova
R=https://downloads.claude.ai/claude-code-releases/$V
curl -fsSLO "$R/manifest.json" && curl -fsSLO "$R/manifest.json.sig"
export GNUPGHOME=$(mktemp -d)  # chaveiro só desta conferência
curl -fsSL https://downloads.claude.ai/keys/claude-code.asc | gpg --import
gpg --fingerprint security@anthropic.com
gpg --verify manifest.json.sig manifest.json
python3 -c 'import json; print(json.load(open("manifest.json"))["platforms"]["linux-x64"]["checksum"])'
rm -rf "$GNUPGHOME"; unset GNUPGHOME  # volta ao seu chaveiro
```

Confira: a impressão digital é
`31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE` e o `gpg` diz
`Good signature`. Ponha a versão na URL e o hash no `--checksum` de
`roles/observabilidade/files/investigador/Dockerfile`. A aplicação
reconstrói a imagem; repita depois os testes de saída 1 e 4.

### Trocar a versão do Smokescreen

O release não tem assinatura, só o `SHA256SUMS` (ADR 0048). Na estação:

```bash
V=v1.0.1  # a versão nova
gh release download $V -R stripe/smokescreen -p SHA256SUMS -O - | grep linux_amd64
```

Ponha a versão em todos os lugares do
`roles/observabilidade/files/saida/Dockerfile` (a URL e o diretório que o
`tar` extrai) e o hash no `--checksum`. Leia o changelog antes: a
linha v2 muda o formato do ACL. Depois de aplicar, `inv conferir-saida`.
O Hermes usa o mesmo Dockerfile, com ACL própria
(`roles/hermes/templates/saida-acl.yml.j2`): reaplique também
`playbooks/hermes.yml`, que confere a saída dele.

## Backup

Nenhum (ADR 0037). A configuração volta do Git e do SOPS; perder o LXC
perde o histórico de métricas e logs. Recriar é a instalação acima, a partir
do passo 1, com as notas de recriação dos passos 2, 3, 4 e 8. O IP Tailscale
muda: o passo 5 só troca o `vault_observabilidade_tailscale_ip`, e as senhas
e o token continuam valendo (o app do celular não precisa de login de novo).
Do destroy ao alerta de teste, a recriação leva uns 15 min.

No passo 1, `-replace` força a recriação de um LXC que ainda existe:

```bash
tofu plan -replace=module.observabilidade.proxmox_virtual_environment_container.this \
  -target=module.observabilidade -target=ansible_host.observabilidade -out=recriar.tfplan
tofu apply recriar.tfplan
```

Confira no plan: `1 to add, 0 to change, 1 to destroy`, só o container.

## Operação

### Medir

O plano pede medir antes de fixar retenção e tamanho: uma leitura com 24 h
e outra com uma semana, contadas da última mudança que altera o consumo.

O retrato do momento:

```bash
ssh root@proxmox 'pct exec 205 -- docker stats --no-stream'
ssh root@proxmox 'pct exec 205 -- du -sh /var/lib/docker/volumes/observabilidade_*'
ssh root@proxmox 'pct exec 205 -- df -h /'
ssh root@proxmox 'pct exec 205 -- docker system df'
```

A janela inteira vem do Prometheus, que coleta a si mesmo, o Loki e o
Grafana. A consulta vai pela API dentro do container, sem login no Grafana.
Salve o bloco num arquivo (`medir.sh`), ajuste `j` (`24h` ou `7d`) e rode
`ssh root@proxmox 'pct exec 205 -- sh -s' < medir.sh`:

```sh
j=24h
q() {
  echo "# $1"
  { docker exec observabilidade-prometheus-1 wget -qO- \
      "http://127.0.0.1:9090/api/v1/query?query=$(echo "$1" | sed 's/ /%20/g')"
    echo; } |
    tr '{' '\n' | sed -n 's/.*"job":"\([^"]*\)"},"value":\[[^,]*,"\([^"]*\)".*/  \1 \2/p'
}
q "sum by(job)(rate(process_cpu_seconds_total[$j]))"
q "max by(job)(max_over_time(process_resident_memory_bytes[$j]))"
q "sum by(job)(rate(loki_distributor_bytes_received_total[$j]))"
q "sum by(job)(rate(prometheus_tsdb_head_samples_appended_total[$j]))"
q "max by(job)(prometheus_tsdb_head_series)"
q "max by(job)(prometheus_tsdb_storage_blocks_bytes)"
q "max by(job)(prometheus_tsdb_wal_storage_size_bytes)"
```

Como ler, na ordem:

- **CPU:** média na janela, em fração de um núcleo (`0.016` = 1,6 %).
- **RSS máximo:** pico na janela, em bytes. Só do processo principal, sem
  os `gpx_` do Grafana, e conta as páginas do binário mapeado: sai acima
  do `docker stats` (Grafana ~370 MB contra ~190 MiB). Serve para ver
  pico; a RAM de referência é a do `docker stats`.
- **Ingestão do Loki:** bytes por segundo, antes da compressão. Vezes
  86 400 dá o volume bruto por dia.
- **Amostras e séries do Prometheus:** amostras por segundo e séries
  ativas. Uma amostra ocupou 0,86 byte no bloco compactado, índice
  incluído, na leitura de 06/12/2026 (#158): amostras/s × 86 400 × 0,9 dá
  o crescimento diário. O valor real sai do `meta.json` de cada bloco
  (tamanho do diretório dividido por `numSamples`).
- **Blocos e WAL:** o disco do Prometheus (e o WAL do Loki). Os blocos
  ficam em zero nas primeiras horas e o WAL cresce até a compactação, de
  2 em 2 h; por isso o `du` de um momento só não mede crescimento. Compare
  os blocos entre a leitura de 24 h e a de uma semana.

A escrita em disco do `docker stats` (`BLOCK I/O`) acumula desde que o
container subiu; `docker ps` dá há quanto tempo foi.

No volume do Grafana, o `plugins/` fica vazio e o Grafana tem um processo
`gpx_` por fonte de dados ligada (só Prometheus e Loki), porque os plugins
vêm só da imagem (ADR 0039). Se o volume crescer por ali ou aparecerem
mais processos, a configuração não está valendo:

```bash
ssh root@proxmox 'pct exec 205 -- docker top observabilidade-grafana-1 -o pid,rss,args' | grep gpx_
```

Se faltar um dos dois, veja se a assinatura foi recusada. O Grafana confere
os plugins só com a chave embutida no binário (ADR 0057), e uma tag nova
traz os plugins e a chave dela:

```bash
ssh root@proxmox 'pct exec 205 -- docker logs observabilidade-grafana-1 2>&1' | grep -i 'plugin signature is invalid'
```

A linha só sai quando o Grafana sobe. Se ela citar o Prometheus ou o Loki,
volte `observabilidade_grafana_image` para a tag anterior e reaplique o
playbook. Religar a busca não resolve na hora: a chave é baixada depois que
os plugins já carregaram.

### Exercício de degradação

Confere que uma lentidão com o serviço no ar chega como alerta e se
diagnostica no Grafana: com um atraso fixo no Forgejo, o alerta *Latência
alta* chega uns 11 min depois, enquanto o Kuma segue verde. Deixa o Forgejo de produção
lento enquanto dura: combine antes. O melhor formato é às cegas: quem
aplica não conta o quê; quem diagnostica usa só o Grafana.

1. **Carregar o netem no host.** Um LXC sem privilégio não carrega módulo
   do kernel; o `modprobe` não persiste no reboot.

   ```bash
   ssh root@proxmox 'modprobe sch_netem'
   ```

2. **Agendar a remoção antes de injetar**, para o atraso sair sozinho se a
   sessão cair no meio:

   ```bash
   ssh root@proxmox 'pct exec 201 -- systemd-run --unit=exercicio-degradacao-fim --on-active=25min /sbin/tc qdisc del dev tailscale0 root'
   ```

   Confira: `systemctl list-timers exercicio-degradacao-fim.timer` no LXC
   mostra o horário da remoção.

3. **Injetar:** 1,5 s em toda resposta que sai do Forgejo pela tailnet.

   ```bash
   ssh root@proxmox 'pct exec 201 -- tc qdisc add dev tailscale0 root netem delay 1500ms'
   ```

   Confira: em ~3 min o p95 do painel passa de 1 s; o monitor *Forgejo* do
   Kuma segue verde, com o ping ~1,5 s maior. O aviso *Latência alta* chega
   ~11 min depois (10 min do `for` e a avaliação).

4. **Diagnosticar**, começando pelo *Trechos do caminho*, no painel
   *Caminho do forge*: ele separa o trecho sem consulta à mão, e o *Como
   ler* no topo do painel diz como comparar as três linhas. Se o
   `/api/healthz` pelo caminho inteiro e a coleta direta do Forgejo sobem
   juntos e a ida e volta até a VPS fica parada, o atraso está do lado do
   Forgejo, fora o Anubis e a VPS.

   Para detalhar, o painel *Caddy da VPS* e o Explore. Consultas úteis:

   - p95 por host, no Loki (as métricas do Caddy da VPS só separam o forge):
     `quantile_over_time(0.95, {servico="caddy-vps"} | json | logger="http.log.access.log0" | unwrap duration | __error__="" [5m]) by (request_host)`;
   - mediana por caminho, no Loki:
     `quantile_over_time(0.5, {servico="caddy-vps"} | json | logger="http.log.access.log0" | unwrap duration [10m]) by (request_uri)`;
   - a taxa de `4xx` e `5xx` comparada com a de antes, e não a lista do
     painel de erros: `4xx` de robô aparece sempre.

   Um caminho trivial (`/api/healthz`) tão lento quanto o resto quer dizer
   atraso somado abaixo do Caddy, não rota pesada nem carga.

5. **Remover**, sem esperar o timer:

   ```bash
   ssh root@proxmox 'pct exec 201 -- sh -c "tc qdisc del dev tailscale0 root; systemctl stop exercicio-degradacao-fim.timer"'
   ```

   Confira: `tc qdisc show dev tailscale0` no LXC volta a `mq`, e o aviso de
   resolvido chega quando o p95 de 5 min cai abaixo de 1 s, mais o
   `group_interval`.

### Trocar a senha do Grafana

O Grafana só lê a senha do ambiente quando cria o banco. Trocar no SOPS e
reaplicar não muda a senha que vale. Troque nos dois lugares:

1. **No SOPS**, com a senha nova (`openssl rand -base64 32`):

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

2. **No Grafana**, digitando a mesma senha quando o terminal pedir. Assim
   ela não fica no histórico do shell, mas aparece por um instante como
   argumento do `grafana cli`, dentro do container:

   ```bash
   ssh -t root@proxmox 'pct exec 205 -- bash -c "read -rsp \"Senha nova: \" s; echo; docker compose -f /opt/observabilidade/compose.yml exec -T grafana grafana cli admin reset-admin-password \"\$s\""'
   ```

   Confira: o login em `grafana.lab` aceita a senha nova.

### Trocar a senha do `leitor` ou o token do ntfy

Troque no SOPS e reaplique o `observabilidade.yml`. O hash da senha nova é
gerado na aplicação (o nome do arquivo em `/opt/observabilidade/ntfy-hashes/`
leva um resumo da senha), e o ntfy e o Grafana reiniciam com a configuração
nova. Depois, troque a senha no app do celular.

### Mudar uma regra de alerta

Como os painéis: edição pela interface não é salva. Mude
`roles/observabilidade/files/grafana/provisioning/alerting/regras.yml` e
reaplique o `observabilidade.yml`. Teste a consulta antes no Explore. Tirar
a regra do arquivo não a apaga do Grafana, que a guarda no banco: para
apagar, acrescente o `uid` dela numa lista `deleteRules` no fim do
`regras.yml` e reaplique.

Regra nova leva `runbook_url` para um arquivo de
`roles/observabilidade/files/investigador/runbooks/`, com as seções *O que
significa*, *Confirmar*, *Causas conhecidas* e *Ação*. O teste do
investigador recusa regra sem runbook e runbook sem regra. Mudar um runbook
reconstrói a imagem do investigador na aplicação seguinte. Runbook apagado do
Git continua no LXC e na imagem: apague também
`/opt/observabilidade/investigador/runbooks/<arquivo>.md` e reaplique.

Depois de uma queda real, o [postmortem](../../docs/postmortem.md).

### Acrescentar um SLO

Serve para um serviço com métricas próprias num Caddy que o Prometheus já
coleta. Um site do Caddy do Proxmox tem, pelo rótulo `host` (ADR 0044). Um da
VPS precisa de um servidor interno próprio, como o do forge (ADR 0079).

1. **Medir a linha de base** no Explore, fonte *Prometheus*, com o seletor do
   serviço. A fração sem erro e a fração rápida, em 30 dias:

   ```promql
   1 - sum(increase(caddy_http_request_duration_seconds_count{SELETOR, code=~"5.."}[30d])) / sum(increase(caddy_http_request_duration_seconds_count{SELETOR}[30d]))
   sum(increase(caddy_http_request_duration_seconds_bucket{SELETOR, code!="101", le="0.5"}[30d])) / sum(increase(caddy_http_request_duration_seconds_count{SELETOR, code!="101"}[30d]))
   ```

   A primeira vazia quer dizer nenhum 5xx. Escolha uma meta abaixo do que ele
   já entrega, com folga para as atualizações.
2. **Acrescentar o item** em `observabilidade_slos`
   (`roles/observabilidade/defaults/main.yml`) e o limite dele no runbook
   `queima-do-slo.md`. Painel e alertas não mudam.
3. **Conferir**, de dentro de `ansible/`:
   `PROMTOOL=docker python3 roles/observabilidade/tests/test_slos.py` (ou
   `podman`). Sem o `PROMTOOL`, a conta não é conferida.
4. Reaplicar o `observabilidade.yml`. O painel *SLOs* mostra o serviço em
   uns 3 min. Ao subir a stack com regra nova, ou depois de mais de 5 min
   fora, pode chegar um `DatasourceNoData` dos SLOs, que se resolve sozinho:
   o Grafana avaliou antes de o Prometheus gravar as séries.

### Ensaiar o alerta do SLO

Confere o caminho do gasto rápido até o ntfy. Deixa o Vaultwarden fora por uns
7 min: os aplicativos seguem com o cofre em cache, mas não sincronizam. O
Uptime Kuma também avisa, e o investigador gasta uma autorização.

1. Agendar a volta antes de parar, para ele subir mesmo se a sessão cair:

   ```bash
   ssh root@proxmox 'pct exec 202 -- systemd-run --unit=ensaio-slo-fim --on-active=12min /usr/bin/docker start vaultwarden'
   ```

2. Parar:

   ```bash
   ssh root@proxmox 'pct exec 202 -- docker stop vaultwarden'
   ```

   Confira: em 5 a 8 min chega *SLO queimando rápido*, do `vaultwarden`, e o
   painel *SLOs* mostra a queima acima de 14,4.
3. Subir, sem esperar o timer:

   ```bash
   ssh root@proxmox 'pct exec 202 -- sh -c "docker start vaultwarden; systemctl stop ensaio-slo-fim.timer"'
   ```

   Confira: `docker ps` no LXC mostra o container `Up`, e o aviso de resolvido
   chega em até uns 12 min.

### Mudar um painel

Edição pela interface não é salva. Exporte o JSON (*Share → Export*), troque o
arquivo em `roles/observabilidade/files/grafana/paineis/` e reaplique o
`observabilidade.yml`. Painel apagado do Git continua no LXC: apague também
`/opt/observabilidade/grafana/paineis/<arquivo>.json` e reaplique.

### Acrescentar uma fonte de logs

Cada fonte escreve só no seu tenant, que a `loki-entrada` escolhe pelo IP
Tailscale de origem (ADR 0041). Uma fonte nova (um host com Alloy) pede:

1. o IP Tailscale do host no SOPS (`vault_<host>_tailscale_ip`) e exposto
   no `group_vars/all/vars.yml`, como o `vps_tailscale_ip`;
2. uma entrada `{tenant: <host>, ip: ..., descricao: ...}` em
   `observabilidade_loki_fontes` (`roles/observabilidade/defaults/main.yml`).
   Ela gera a rota da `loki-entrada`, a fonte de dados `loki-<host>` no
   Grafana e a entrada da fonte na checagem do investigador; a `descricao`
   (o que a fonte traz, como "kernel e systemd do Pi") é o que o prompt diz
   dela;
3. um grant `tag:<host>` → `tag:observabilidade` `tcp:3100` no
   `tailscale/policy.hujson`, com o teste correspondente;
4. as unidades em `alloy_unidades` do host (o kernel, que não tem unidade,
   em `alloy_kernel_servico`), e o Alloy aplicado lá. Host sem Docker usa o
   `tasks_from: pacote` do role (`playbooks/alloy-proxmox.yml`);
5. as regras e os painéis da fonte apontando para `loki-<host>`, nunca
   para o tenant de outra: é isso que impede um `servico` forjado noutro
   tenant de calar a *Fonte sem logs* dela. Cada fonte tem a sua regra,
   `Fonte sem logs (<host>)`, com um `servico` que escreva bem mais de uma
   vez em 15 min (ADR 0043).

Confira: no Explore, a fonte de dados *Loki (<host>)* mostra as linhas do
host, e a *Loki (vps)* não mostra nenhuma delas.

### Se o Alloy levar 403

`status=403` com `dropping data` no log do Alloy quer dizer que a
`loki-entrada` não achou a origem em `observabilidade_loki_fontes`. Se uma
fonte só leva `403`, o IP dela no SOPS está errado (os playbooks do Alloy
conferem isso antes de instalar). Se **todas** levam, a entrada está vendo
outra origem. Compare as conexões abertas com a lista, sem imprimir os IPs
dela:

```bash
ssh root@proxmox 'pct exec 205 -- sh -s' <<'EOF'
lista=$(sed -n 's/.*remote_ip //p' /opt/observabilidade/loki-entrada.Caddyfile)
docker exec observabilidade-loki-entrada-1 netstat -tn \
  | awk '$4 ~ /:3100$/ {print $5}' | sed 's/^::ffff://; s/:[0-9]*$//' | sort | uniq -c \
  | while read n ip; do
      if echo "$lista" | grep -qxF "$ip"; then echo "$n de uma fonte da lista"
      else echo "$n de $ip: FORA da lista"; fi
    done
EOF
```

Confira: só "de uma fonte da lista". Com `172.x` fora da lista, o SNAT do
Tailscale voltou no LXC: `docs/tailscale-sem-snat.md`.

### Tirar o Alloy do host do Proxmox

Reverter o código não desinstala o pacote. Com a entrada já fora de
`observabilidade_loki_fontes`, o Alloy seguiria no ar levando `403`:

```bash
ssh root@proxmox 'apt-get purge -y alloy && rm -rf /etc/systemd/system/alloy.service.d /var/lib/alloy && systemctl daemon-reload'
```

Confira: `ssh root@proxmox 'systemctl status alloy'` diz que a unidade não
existe. A regra *Fonte sem logs (proxmox)* sai pela lista `deleteRules` (ver
"Mudar uma regra de alerta").

### Acrescentar um container de um host que já envia

Container não entra pelo socket do Docker (ADR 0049). No compose dele:

```yaml
    logging:
      driver: journald
      options:
        tag: <container>
```

e, no `alloy_containers` do host, `{container: <container>, servico:
<servico>}`. O `container` é o nome do container (o `container_name` do
compose), não o do serviço. Antes, confira no `docker logs` que o
container não escreve segredo: o journal é do host, e o filtro do Alloy só
protege o Loki. Depois, nesta ordem:

1. o Alloy do host. Com o container ainda no `json-file`, a regra nova não
   casa nada;
2. o playbook do serviço, que recria o container no `journald`. Na ordem
   inversa, o Alloy antigo descarta as linhas do começo do container e
   guarda o cursor depois delas, e o novo não as lê mais;
3. no Explore, fonte *Loki (<host>)*, `{servico="<servico>"}` com as linhas
   do começo;
4. a regra *Fonte sem logs* do container, por último, para não disparar
   antes da primeira linha: uid `infra-logs-<host>-<servico>` e título
   `Fonte sem logs (<host>: <servico>)`. A janela sai de uma medição:
   container quieto, como o Uptime Kuma, não escreve em 15 min.

## Limitações

- O Alloy do Pi roda no Docker, que só sobe com o `secure-unlock`. Depois de
  um reboot, a *Fonte sem logs (pi)* dispara até o volume abrir; aí o Alloy
  lê do journal o que ficou para trás. As linhas do começo do boot, com o
  relógio atrasado até o NTP sincronizar, não vão ao Loki: ele as recusaria
  por velhas (`alloy_descartar_mais_velho_que`). Continuam no journal do Pi.
- O Alloy não é coletado pelo Prometheus. Se ele parar, os logs só param de
  chegar, sem `up` a `0`. Quem avisa é a regra *Fonte sem logs* do host,
  depois de 15 min sem linha nenhuma.
- O Uptime Kuma quase não loga quando está tudo bem: a *Fonte sem logs
  (vps: uptime-kuma)* olha 26 h, pelo começo do Kuma que o backup das 03:00
  provoca. Um driver quebrado só aparece no dia seguinte. A *Aviso do Kuma
  falhou* se resolve 5 min depois da última falha, consertado ou não.
- A *Fonte sem logs (caddy-proxmox)* vive dos monitores do Uptime Kuma, que
  passam por esse Caddy a cada minuto. Com o Kuma ou a VPS fora, ela dispara
  sem defeito no Caddy. O log dele traz só o primeiro trecho do caminho
  (ADR 0060).
- O journal do host do Proxmox serve para degradação, não para travamento: o
  Loki roda nele e cai junto.
- O `node_exporter` do Proxmox mede o host inteiro: os LXCs entram somados.
  O consumo de cada container não é coletado, nem o uso do thin pool do
  Proxmox, onde ficam os discos dos LXCs. A exceção é o LXC do Matrix, pelo
  disco (ADR 0086): a CPU e a memória que ele mostra não servem de medida.
- O SLO do Forgejo e a *Latência alta* só veem as requisições dele. Os outros
  sites do Caddy da VPS entram na *Taxa de erros 5xx alta*, somados, e a
  lentidão deles não avisa (ADR 0079). Queda do Proxmox ou da VPS vira falta de dado
  nos SLOs, e não erro contado (ADR 0072).
- O `/metrics` do Forgejo não tem latência de requisição, só contagens. O
  painel *Caminho do forge* separa os trechos por comparação: o
  `/api/healthz` pelo caminho inteiro (log do Caddy da VPS), a coleta do
  Forgejo direto do LXC e a ida e volta até a VPS.
- O Prometheus guarda o rótulo `host` do Caddy do Proxmox só para os sites
  de `observabilidade_caddy_proxmox_hosts` (ADR 0044). Site novo feito à mão
  no Caddyfile e esquecido na lista some do painel sem erro, e o 404 de um
  nome inexistente não chega ao Prometheus.
- O p95 por site mede até a conexão fechar. Fora o ntfy, o Jellyfin e o Audiobookshelf, que
  ficam à parte, sites com WebSocket ou streaming (Nextcloud, Immich,
  Vaultwarden, Grafana, Dozzle) podem ficar altos sem lentidão: confira o
  p95 de um dia inteiro antes de usar um deles como linha de base (#170).
- O ntfy cai junto com o LXC. Com a observabilidade fora, o aviso vem só
  pelo e-mail do Uptime Kuma (monitores *Grafana* e *ntfy*).
- A identidade de uma fonte é o IP Tailscale do host: todo container que
  sai pela tailnet de um host escreve no tenant dele, com o rótulo que
  mandar (ADR 0041).
- Os logs de antes do ADR 0041 ficaram no tenant padrão (`fake`), que
  nenhuma fonte de dados lê, até a retenção apagá-los.
- O `--max-budget-usd` do investigador é conferido pelo CLI entre turnos: uma
  investigação pode passar um pouco do teto.
- O conteúdo dos logs na janela vai ao provedor do modelo, pelo
  investigador, depois do filtro de segredo do Alloy (lab#29).
- O filtro `ambiente="producao"` do MCP esconde valores, não a existência
  deles: a dica de resultado vazio diz que a métrica tem séries (lab#28).
- Alerta que dispara e resolve com o investigador parado não é investigado:
  a rota dele não manda resolvido, e o Grafana desiste quando o alerta sai.
