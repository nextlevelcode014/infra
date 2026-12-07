# Observabilidade no LXC

`playbooks/observabilidade.yml` sobe Prometheus, Loki, Grafana e o ntfy dos
avisos no LXC `observabilidade` (VMID 205). `playbooks/alloy-vps.yml` põe na VPS o Alloy,
que envia o journal do Caddy ao Loki, e `playbooks/alloy-pi.yml` põe no Pi o
que envia o kernel e o systemd. O primeiro alvo é o Caddy da VPS, no
caminho do Forgejo ([plano](../../docs/planos/observabilidade.md), etapa 5).

| O quê | Onde |
|---|---|
| Interface | `https://grafana.lab.nextlevelcode.pro` (Caddy → `observabilidade-lxc:3000`), usuário `admin` |
| Logs | Loki atrás da `loki-entrada` em `<ts_ip do LXC>:3100`, só na tailnet e só para o envio; o Alloy da VPS (tenant `vps`) e o do Pi (tenant `pi`) enviam para lá |
| Métricas | Prometheus no `127.0.0.1:9090` do LXC; coleta os alvos de `observabilidade_alvos`: os dois Caddys (`:2020`), o Anubis do forge (pelo Caddy da VPS), o Forgejo (`forgejo-lxc:3000`, com token) e o `node_exporter` do Proxmox, do Pi e da VPS (`:9100`) |
| Dados | volumes `observabilidade_*` do Docker, em `/opt/observabilidade` |
| Painéis | *Infra → Caddy da VPS*, *Caminho do forge*, *Hosts* e *Caddy do Proxmox*, versionados em `roles/observabilidade/files/grafana/paineis/` |
| Alertas | *Infra → infra* no Grafana, versionadas em `roles/observabilidade/files/grafana/provisioning/alerting/` |
| Avisos | `https://ntfy.lab.nextlevelcode.pro`, tópico `avisos`, usuário `leitor` (Caddy → `observabilidade-lxc:2586`) |
| Relatórios | sala cifrada do `matrix.org`, pelo `entrega-matrix` (ver "Entrega pelo Matrix") |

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
(o relatório pelo Matrix, numa sala cifrada).

## Antes de aplicar

- **No vault** (`vault.yml.example`): `vault_observabilidade_grafana_senha`,
  `vault_observabilidade_tailscale_ip`, `vault_observabilidade_ntfy_leitor_senha`,
  `vault_observabilidade_ntfy_grafana_token`, `vault_vps_tailscale_ip` e
  `vault_pi_tailscale_ip`, pelos quais a entrada do Loki reconhece a VPS e
  o Pi, e `vault_forgejo_metricas_token`,
  que o Prometheus manda ao `/metrics` do Forgejo (`openssl rand -hex 32`).
  E os `vault_observabilidade_matrix_*` da entrega pelo Matrix: usuário,
  sala, senha e chave do armazém, com a de recuperação vazia no começo (ver
  "Ligar a entrega pelo Matrix"). Sem eles a aplicação falha por variável
  indefinida.
  O IP do LXC só existe depois do passo 2 da instalação.
- **Na ACL** (`tailscale/policy.hujson`): a tag `tag:observabilidade` e os
  grants VPS e Pi → `tcp:3100`, Caddy do Proxmox → `tcp:2586` (ntfy) e, da
  observabilidade, para os alvos de métricas: Caddy da VPS e do Proxmox
  `tcp:2020`, Forgejo `tcp:3000` e Proxmox, Pi e VPS `tcp:9100`. O Grafana usa o grant já existente do Caddy
  do Proxmox para a `tcp:3000` dos LXCs.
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
   Caddy continua mandando o `grafana.lab` para o antigo. Tire também a
   chave SSH antiga, para o salto não esbarrar no aviso de chave trocada:
   `ssh-keygen -R 10.50.0.205`.

   ```bash
   ansible-playbook playbooks/lxc.yml --ask-vault-pass --limit proxmox,observabilidade \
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

5. **Vault:** o IP Tailscale do LXC, o da VPS (é por ele que a entrada do
   Loki a reconhece, ADR 0041), a senha do Grafana, a senha do `leitor` do
   ntfy e o token com que o Grafana publica nele.

   ```bash
   ssh root@proxmox 'pct exec 205 -- tailscale ip -4'
   ssh hetzner@hetzner 'tailscale ip -4'                 # vault_vps_tailscale_ip
   ssh ubuntu@nextlevelcode 'tailscale ip -4'            # vault_pi_tailscale_ip
   openssl rand -base64 32                                # senha do Grafana
   openssl rand -hex 16                                   # senha do leitor
   printf 'tk_%s\n' "$(openssl rand -hex 15 | cut -c1-29)"  # token do Grafana no ntfy
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

   Guarde também a senha do `leitor` no gerenciador de senhas: é ela que
   entra no app do celular (passo 12).

   Confira: `ansible -m debug -a var=observabilidade_tailscale_ip localhost --ask-vault-pass`
   mostra o mesmo IP do LXC, `-a var=vps_tailscale_ip`, o da VPS, e
   `-a var=pi_tailscale_ip`, o do Pi.

6. **A stack:**

   ```bash
   ansible-playbook playbooks/observabilidade.yml --ask-vault-pass
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker ps --format "{{.Names}} {{.Status}}"'`
   mostra os cinco containers `Up`. No Grafana, *Alerting → Alert rules*
   lista as cinco regras da pasta *Infra*. Até o passo 8 é normal as duas
   *Fonte sem logs* dispararem: os Alloys ainda não enviam a este Loki. Até o
   passo 7, a *Alvo sem coleta* também, para os alvos que ainda não abriram
   as métricas.

7. **Métricas dos alvos:** o Anubis publica as métricas para o Caddy da
   VPS (antes dele), os dois Caddys abrem a `:2020`, o Forgejo liga o
   `/metrics` com o token, e o `node_exporter` sobe nos três hosts.

   ```bash
   for p in anubis caddy-vps caddy forgejo node-exporter; do
     ansible-playbook playbooks/$p.yml --ask-vault-pass --check --diff
     ansible-playbook playbooks/$p.yml --ask-vault-pass
   done
   ```

   O `forgejo.yml` recria o container do Forgejo: alguns segundos fora.

   Confira, do LXC, que cada alvo responde `200` (o Forgejo, só com o token)
   e que o forge público não entrega as métricas:

   ```bash
   ssh root@proxmox 'pct exec 205 -- sh -c "for u in hetzner.<tailnet>.ts.net:2020/metrics hetzner.<tailnet>.ts.net:2020/anubis/forgejo/metrics caddy-lxc.<tailnet>.ts.net:2020/metrics proxmox.<tailnet>.ts.net:9100/metrics nextlevelcode.<tailnet>.ts.net:9100/metrics hetzner.<tailnet>.ts.net:9100/metrics; do curl -s -o /dev/null -w \"%{http_code} \$u\n\" http://\$u; done"'
   ssh root@proxmox 'pct exec 205 -- sh -c "curl -s -o /dev/null -w \"%{http_code} forgejo\n\" -H \"Authorization: Bearer \$(cat /opt/observabilidade/tokens/forgejo)\" http://forgejo-lxc.<tailnet>.ts.net:3000/metrics"'
   curl -s -o /dev/null -w "%{http_code}\n" https://forge.nextlevelcode.pro/metrics   # 404
   ```

   De fora da tailnet nenhuma dessas portas responde.

8. **Alloy na VPS e no Pi:**

   ```bash
   for p in alloy-vps alloy-pi; do
     ansible-playbook playbooks/$p.yml --ask-vault-pass --check --diff
     ansible-playbook playbooks/$p.yml --ask-vault-pass
   done
   ```

   O `alloy-pi.yml` exige o volume cifrado do Pi aberto: o data-root do
   Docker fica nele.

   Confira: `ssh hetzner@hetzner 'sudo docker logs --since 5m alloy-alloy-1 2>&1 | grep -c level=error'`
   dá `0`, e o mesmo no Pi, com `ssh ubuntu@nextlevelcode`. Procure o nível,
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
   ansible-playbook playbooks/caddy.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/caddy.yml --ask-vault-pass
   ```

   Confira: `https://grafana.lab.nextlevelcode.pro` abre o login, e
   `curl -s https://ntfy.lab.nextlevelcode.pro/v1/health` dá `{"healthy":true}`.

10. **Monitores no Uptime Kuma:** o do `reboot_watch` do LXC (o `lxc.yml` já
    instalou o timer que avisa) e os de `grafana.lab` e `ntfy.lab`, que
    avisam por e-mail quando a observabilidade inteira cai:

    ```bash
    ansible-playbook playbooks/uptime-kuma.yml --ask-vault-pass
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
    - em *Alerting → Alert rules*, as cinco regras em *Normal*.

12. **Assinar os avisos no celular**, à mão: no app do ntfy (Android),
    *Settings → Manage users → Add user* com o servidor
    `https://ntfy.lab.nextlevelcode.pro`, o usuário `leitor` e a senha do
    vault. Depois, *+ → Subscribe to topic* → `avisos`, *Use another server*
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
(ADR 0047). O investigador ainda não entrou: por enquanto, só o `enviar`
abaixo posta na sala. A porta da entrega fica só na rede `investigacao` do
compose, interna; ninguém de fora do LXC chega a ela.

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
uma vez só, para o vault, que só você edita.

1. **Conta do bot** em `https://app.element.io`, com *Create account* no
   `matrix.org`, **outra** que não a do Kuma (`@<bot>:matrix.org`). Guarde a
   senha no gerenciador de senhas e aceite os termos (sem eles, o login da
   entrega devolve `M_CONSENT_NOT_GIVEN`). Ainda logado como o bot, em
   *Settings → Encryption*, ligue a **recuperação** e guarde a chave que o
   Element mostra: é ela que vai ao vault no passo 5. O Element cria as
   chaves de cross-signing do bot no cadastro, então a chave sai dele, não
   do preparar (visto em 07/12/2026). Depois, *Sign out*: a entrega cria a
   sessão dela.

2. **Sala**, criada pela **sua** conta no Element: *+ → New room*, nome
   `Relatórios da infra`, *Private room (invite only)*, com *Enable
   end-to-end encryption* **ligado** (o padrão). Convide o bot. Em *Room
   settings → Advanced*, copie o *Internal room ID* (começa com `!`).

   Confira: em *Room settings → Security & Privacy*, *Encrypted* aparece
   ligado e *Who can read history?* não é *Anyone*.

3. **Vault:** o usuário e a senha do bot, a sala e a chave do armazém; a de
   recuperação fica vazia até o passo 5.

   ```bash
   openssl rand -hex 32        # vault_observabilidade_matrix_chave_picle
   ansible-vault edit inventory/group_vars/all/vault.yml
   ```

   `vault_observabilidade_matrix_usuario` (`"@<bot>:matrix.org"`) e
   `vault_observabilidade_matrix_sala` **entre aspas**: o `@` e o `!` do
   começo têm sentido no YAML. `vault_observabilidade_matrix_chave_recuperacao: ""`.

4. **Aplicar.** Constrói a imagem no LXC (alguns minutos na primeira vez:
   baixa a imagem do Go e os módulos), grava os segredos e o preparar, e
   deixa a entrega fora do `up`; o último aviso da aplicação diz isso.

   ```bash
   ansible-playbook playbooks/observabilidade.yml --ask-vault-pass --check --diff
   ansible-playbook playbooks/observabilidade.yml --ask-vault-pass
   ```

   Confira: `ssh root@proxmox 'pct exec 205 -- docker image ls entrega-matrix'`
   lista uma imagem, de uns 18 MB.

5. **Chave de recuperação** no vault: a do Element, do passo 1, em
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
   ansible-playbook playbooks/observabilidade.yml --ask-vault-pass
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
| `M_FORBIDDEN` ou `M_USER_DEACTIVATED` no login | senha errada no vault ou conta suspensa: confira entrando no Element com o bot |
| `M_CONSENT_NOT_GIVEN` no login | entre no Element com o bot e aceite os termos novos |
| `o bot não tem chaves de cross-signing` | a conta não tem chaves: rode o preparar do passo 5 |
| `assinar o aparelho com a chave de recuperação` | a chave do vault não é a do bot: confira a cópia do gerenciador de senhas |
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
ligue a recuperação de novo; a chave nova vai ao vault (passo 5). A
identidade do bot muda, e o Element avisa na sala até você aceitar a nova.

## Backup

Nenhum (ADR 0037). A configuração volta do Git e do vault; perder o LXC
perde o histórico de métricas e logs. Recriar é a instalação acima, a partir
do passo 1, com as notas de recriação dos passos 2, 3, 4 e 8. O IP Tailscale
muda: o passo 5 só troca o `vault_observabilidade_tailscale_ip`, e as senhas
e o token continuam valendo (o app do celular não precisa de login de novo).
Ensaiado em 04/12/2026: ~15 min do destroy ao alerta de teste no celular
(`docs/planos/observabilidade.md`, etapa 5).

No passo 1, `-replace` força a recriação de um LXC que ainda existe:

```bash
terraform plan -replace=module.observabilidade.proxmox_virtual_environment_container.this \
  -target=module.observabilidade -target=ansible_host.observabilidade -out=recriar.tfplan
terraform apply recriar.tfplan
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

### Exercício de degradação

Confere que uma lentidão com o serviço no ar chega como alerta e se
diagnostica no Grafana. Feito em 04/12/2026: 1,5 s de atraso no Forgejo,
alerta *Latência alta* ~11 min depois, Kuma verde o tempo todo. Repetido
em 06/12/2026 com o painel *Caminho do forge*, que pôs o atraso do lado
do Forgejo sem consulta à mão (#170). Os dois estão no
`docs/planos/observabilidade.md`, etapa 5. Deixa o Forgejo de produção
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
   ler* no topo do painel diz como comparar as três linhas. Em 06/12/2026,
   o `/api/healthz` pelo caminho inteiro e a coleta direta do Forgejo
   subiram os dois 1,5 s, e a ida e volta até a VPS ficou parada: o atraso
   estava do lado do Forgejo, fora o Anubis e a VPS.

   Para detalhar, o painel *Caddy da VPS* e o Explore. Consultas úteis:

   - p95 por host, no Loki (as métricas do Caddy não têm o rótulo `host`):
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

### Trocar a senha do `leitor` ou o token do ntfy

Troque no vault e reaplique o `observabilidade.yml`. O hash da senha nova é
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

### Mudar um painel

Edição pela interface não é salva. Exporte o JSON (*Share → Export*), troque o
arquivo em `roles/observabilidade/files/grafana/paineis/` e reaplique o
`observabilidade.yml`. Painel apagado do Git continua no LXC: apague também
`/opt/observabilidade/grafana/paineis/<arquivo>.json` e reaplique.

### Acrescentar uma fonte de logs

Cada fonte escreve só no seu tenant, que a `loki-entrada` escolhe pelo IP
Tailscale de origem (ADR 0041). Uma fonte nova (um host com Alloy) pede:

1. o IP Tailscale do host no vault (`vault_<host>_tailscale_ip`) e exposto
   no `group_vars/all/vars.yml`, como o `vps_tailscale_ip`;
2. uma entrada `{tenant: <host>, ip: ...}` em `observabilidade_loki_fontes`
   (`roles/observabilidade/defaults/main.yml`). Ela gera a rota da
   `loki-entrada` e a fonte de dados `loki-<host>` no Grafana;
3. um grant `tag:<host>` → `tag:observabilidade` `tcp:3100` no
   `tailscale/policy.hujson`, com o teste correspondente;
4. as unidades em `alloy_unidades` do host (o kernel, que não tem unidade,
   em `alloy_kernel_servico`), e o Alloy aplicado lá;
5. as regras e os painéis da fonte apontando para `loki-<host>`, nunca
   para o tenant de outra: é isso que impede um `servico` forjado noutro
   tenant de calar a *Fonte sem logs* dela. Cada fonte tem a sua regra,
   `Fonte sem logs (<host>)`, com um `servico` que escreva bem mais de uma
   vez em 15 min (ADR 0043).

Confira: no Explore, a fonte de dados *Loki (<host>)* mostra as linhas do
host, e a *Loki (vps)* não mostra nenhuma delas.

## Limitações

- O Alloy do Pi roda no Docker, que só sobe com o `secure-unlock`. Depois de
  um reboot, a *Fonte sem logs (pi)* dispara até o volume abrir; aí o Alloy
  lê do journal o que ficou para trás. As linhas do começo do boot, com o
  relógio atrasado até o NTP sincronizar, não vão ao Loki: ele as recusaria
  por velhas (`alloy_descartar_mais_velho_que`). Continuam no journal do Pi.
- O Alloy não é coletado pelo Prometheus. Se ele parar, os logs só param de
  chegar, sem `up` a `0`. Quem avisa é a regra *Fonte sem logs* do host,
  depois de 15 min sem linha nenhuma.
- O `node_exporter` do Proxmox mede o host inteiro: os LXCs entram somados.
  O consumo de cada container não é coletado, nem o uso do thin pool do
  Proxmox, onde ficam os discos dos LXCs.
- O `/metrics` do Forgejo não tem latência de requisição, só contagens. O
  painel *Caminho do forge* separa os trechos por comparação: o
  `/api/healthz` pelo caminho inteiro (log do Caddy da VPS), a coleta do
  Forgejo direto do LXC e a ida e volta até a VPS.
- O Prometheus guarda o rótulo `host` do Caddy do Proxmox só para os sites
  de `observabilidade_caddy_proxmox_hosts` (ADR 0044). Site novo feito à mão
  no Caddyfile e esquecido na lista some do painel sem erro, e o 404 de um
  nome inexistente não chega ao Prometheus.
- O p95 por site mede até a conexão fechar. Fora o ntfy e o Jellyfin, que
  ficam à parte, sites com WebSocket ou streaming (Nextcloud, Immich,
  Vaultwarden, Grafana, Dozzle) podem ficar altos sem lentidão: confira o
  p95 de um dia inteiro antes de usar um deles como linha de base (#170).
- O ntfy cai junto com o LXC. Com a observabilidade fora, o aviso vem só
  pelo e-mail do Uptime Kuma (monitores *Grafana* e *ntfy*).
- A identidade de uma fonte é o IP Tailscale do host. Os containers da VPS
  (Anubis, Uptime Kuma, mailserver) saem pela tailnet com o IP dela e
  escrevem no tenant `vps` com qualquer rótulo (ADR 0041). O mesmo vale para
  os containers do Pi no tenant `pi`: um deles comprometido poderia escrever
  `servico="systemd-pi"`, calar a *Fonte sem logs (pi)* e pôr linhas falsas
  de kernel na cronologia de um travamento (#61).
- Os logs de antes do ADR 0041 ficaram no tenant padrão (`fake`), que
  nenhuma fonte de dados lê, até a retenção apagá-los.
