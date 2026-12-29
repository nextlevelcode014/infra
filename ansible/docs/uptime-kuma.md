# Uptime Kuma na VPS

`playbooks/uptime-kuma.yml` instala o Uptime Kuma e o AutoKuma na VPS da
Hetzner (`hetzner` na tailnet). Ele roda fora de casa de propósito: se o Pi, o
Proxmox ou a internet de casa caírem, o monitor continua de pé e avisa.

| O quê | Onde |
|---|---|
| Interface | `https://uptime.lab.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:3001`), só da tailnet |
| Status page pública | `https://status.nextlevelcode.pro` (ver "Status page pública") |
| Dados | `/opt/uptime-kuma/data` (SQLite: monitores, avisos, histórico, status page) |
| Monitores e avisos | **AutoKuma**, a partir de `inventory/group_vars/vps/monitors.yml` |
| E-mail | conta `monitor@nextlevelcode.pro` no [Mailserver](mailserver.md) da própria VPS, pela rede Docker `mailserver_envio` |
| Matrix | conta de bot e sala privada sem cifra no `matrix.org`, o segundo caminho (ver "Aviso pelo Matrix") |
| Log | `sudo docker logs uptime-kuma` na VPS, e no Loki da observabilidade como `{servico="uptime-kuma"}` (driver `journald`, ADR 0049); o do AutoKuma fica só no `docker logs` |
| Imagens | `uptime_kuma_image` (major, `:2`) e `uptime_kuma_autokuma_image` (versão exata) |
| Docker | instalado pelo `geerlingguy.docker`, **sem** o usuário `hetzner` no grupo `docker` (use `sudo docker`) |

Ele é servido pelo Caddy **da VPS**, não pelo do Proxmox: se o Proxmox cai, o
monitor continua acessível. O nome `uptime.lab` tem um registro A próprio na
Cloudflare, apontando para o IP Tailscale da VPS; o curinga `*.lab` continua
no Caddy do Proxmox. O Caddy da VPS só aceita conexões da tailnet nesse site.

## Antes de aplicar

1. **Registro na Cloudflare** (zona `nextlevelcode.pro`): tipo `A`, nome
   `uptime.lab`, valor: o IP Tailscale da VPS (`tailscale ip -4` nela),
   **DNS only** (nuvem cinza). Manual porque o DNS público não é gerido por
   este repo.

   Confira: `dig +short @1.1.1.1 uptime.lab.nextlevelcode.pro` devolve esse
   IP, e `jellyfin.lab` continua devolvendo o IP do Caddy do Proxmox.

2. **ACL do Tailscale** (`tailscale/policy.hujson`, colada no console):

   | De | Para | Portas | Para quê |
   |---|---|---|---|
   | seus dispositivos | VPS (`hetzner`) | `tcp:443` | abrir o Uptime Kuma |
   | VPS (`hetzner`) | `tag:caddy` | `tcp:443` | monitorar os `*.lab` |
   | VPS (`hetzner`) | Pi | `udp:53`, `tcp:53` | monitorar o DNS do AdGuard |
   | VPS (`hetzner`) | Pi, Proxmox | `icmp` | os monitores de ping |
   | VPS (`hetzner`) | `forgejo-lxc` | `tcp:2222` | o SSH do Forgejo |

   Monitor novo de ping ou porta para outro host precisa da regra
   correspondente; os HTTP pelos `*.lab` já passam pela regra do `tag:caddy`.

3. **Segredos**, no SOPS (`sops inventory/group_vars/all.sops.yaml`,
   [`docs/segredos.md`](../../docs/segredos.md)), menos o hash da conta no
   Mailserver, que mora nos mapas dele (`sops vars/mailserver.sops.yaml`):

   | Chave | Onde | O quê |
   |---|---|---|
   | `vault_caddy_vps_cloudflare_token` | SOPS | token da Cloudflare do Caddy da VPS (separado do do Proxmox); numa VPS que já tinha Caddy: `ssh hetzner@hetzner sudo grep CLOUDFLARE_API_TOKEN /etc/caddy/cf-token.env` |
   | `vault_uptime_kuma_password` | SOPS | a senha do admin que você cria no passo 3 da instalação; o usuário é o `uptime_kuma_admin_username`, nos defaults do role |
   | `vault_uptime_kuma_mailserver_smtp_password` | SOPS | a senha da conta `monitor@nextlevelcode.pro` no Mailserver, em texto |
   | `contas.monitor`, no texto de `vault_mailserver_principal` | `vars/mailserver.sops.yaml` | o hash dessa mesma senha (`openssl passwd -6`) |
   | `vault_uptime_kuma_smtp_to` | SOPS | quem recebe |
   | `vault_uptime_kuma_matrix_token` | SOPS | o token do bot no Matrix (passo 5) |
   | `vault_uptime_kuma_matrix_sala` | SOPS | o *Internal room ID* da sala de avisos (passo 5) |

4. **Mailserver** na VPS, com a conta `monitor` ([guia](mailserver.md)), para
   o e-mail sair. O Uptime Kuma sobe sem ele: os dois roles criam a rede
   Docker `mailserver_envio`. Sem o Mailserver, o e-mail não sai, e o aviso
   chega só pelo Matrix.

5. **Conta do bot, sala e token no Matrix:** os passos 1 a 4 de "Ligar o
   aviso pelo Matrix". Numa VPS reconstruída com os segredos de antes, a conta,
   a sala e o token continuam valendo: pule.

## Instalação

1. **Caddy da VPS.** Numa VPS cujo Caddy foi instalado à mão, a primeira
   aplicação: tira o binário custom do caminho do `apt` (`dpkg-divert`; um
   `apt upgrade` o trocaria pelo oficial, sem o plugin da Cloudflare), sobe o
   Caddy para a última versão e o **reinicia** (o `forge.nextlevelcode.pro`
   pisca alguns segundos), e passa o `cf-token.env` de `644` para
   `640 root:caddy`.

   ```bash
   ansible-playbook playbooks/caddy-vps.yml --check --diff
   ansible-playbook playbooks/caddy-vps.yml
   ```

   Confira: `curl -s -o /dev/null -w '%{http_code}\n' https://forge.nextlevelcode.pro`
   responde como antes.

2. **Uptime Kuma.** Na primeira vez instala o Docker na VPS:

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --check --diff
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Os erros "No package matching 'docker-ce'" no `--check` são esperados (o
   repositório do Docker só é adicionado na execução real) e aparecem como
   `...ignoring`.

   Confira:

   ```bash
   ssh hetzner@hetzner 'sudo docker ps --filter name=uptime-kuma; id -nG'
   curl -s -o /dev/null -w '%{http_code}\n' https://uptime.lab.nextlevelcode.pro/
   ```

   O `id -nG` não deve listar `docker`.

3. **Primeiro acesso** em `https://uptime.lab.nextlevelcode.pro`: escolha
   **SQLite** e crie o admin com o usuário `uptime_kuma_admin_username` e a
   senha do SOPS (`vault_uptime_kuma_password`). É
   manual porque o Uptime Kuma não aceita esse usuário por variável de
   ambiente; o AutoKuma entra com ele.

4. **AutoKuma**, que cria os avisos (e-mail e Matrix) e os monitores a
   partir de arquivos que o Ansible gera. Agora que o admin existe:

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Confira na interface: os grupos (Raspberry Pi, Proxmox, VPS), os
   monitores da lista e os avisos **E-mail** e **Matrix** ligados nos grupos
   de host e nos monitores de *Backups* e *Atualizações* (ver "Aviso por
   e-mail"). Em *Settings → Notifications*, clique em *Test* em cada um: o
   e-mail e a mensagem na sala têm que chegar (no formato **● AVISO**, porque
   o teste não traz o estado). Se você criou um aviso à mão antes, apague-o:
   ficaria duplicado.

5. **Primeiro backup:**

   ```bash
   ssh -t hetzner@hetzner 'cd ~ && sudo borgmatic -c /etc/borgmatic/uptime-kuma.yaml --verbosity 1 --stats'
   ```

   Confira: o monitor *Backup Uptime Kuma* fica verde.

## Trocar o e-mail do Proton pelo Mailserver

Para uma instalação que ainda envia pelo Proton, uma vez só. Rode de
`ansible/`.

1. Gere uma senha para `monitor@nextlevelcode.pro` **sem `{`** (o AutoKuma lê
   cada valor como template; o role a protege, mas não custa evitar), guarde-a
   no gerenciador e gere o hash. É manual porque passa pelo gerenciador e
   pelo editor do `sops`.

   ```bash
   openssl passwd -6
   sops vars/mailserver.sops.yaml
   sops inventory/group_vars/all.sops.yaml
   ```

   Nos mapas do Mailserver, o hash em `contas.monitor`, dentro do texto de
   `vault_mailserver_principal` (com prefixo `$6$`); no `all.sops.yaml`, a
   senha em `vault_uptime_kuma_mailserver_smtp_password`.
   As variáveis do Proton ficam até o passo 4.

2. **Mailserver:** cria a conta e a rede `mailserver_envio`. O container é
   recriado (a rede nova), e o SMTP e o IMAP piscam alguns segundos.

   ```bash
   ansible-playbook playbooks/mailserver.yml --limit hetzner --check --diff
   ansible-playbook playbooks/mailserver.yml --limit hetzner
   ssh hetzner@hetzner 'sudo docker compose -f /opt/mailserver/compose.yml exec -T mailserver doveadm user monitor@nextlevelcode.pro; sudo docker network inspect mailserver_envio --format "{{range .Containers}}{{.Name}} {{end}}"'
   ```

   Confira: o `doveadm` devolve a conta, e a rede lista o `mailserver-mailserver-1`.

3. **Uptime Kuma:** o container entra na rede e é recriado; o AutoKuma troca
   o SMTP e move o aviso para os grupos de host.

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --check --diff
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Confira os avisos ligados (o banco, só leitura):

   ```bash
   ssh hetzner@hetzner "sudo python3 -c \"import sqlite3; c=sqlite3.connect('file:/opt/uptime-kuma/data/kuma.db?mode=ro', uri=True); [print(*r) for r in c.execute('select m.name, m.type from monitor m join monitor_notification mn on mn.monitor_id = m.id order by m.parent, m.name')]\""
   ```

   Saem os três grupos de host (`group`) e os `push` de backup e
   atualizações, nenhum `http`, `ping`, `dns` ou `port`. Depois de 2 min,
   confira que o AutoKuma não ficou regravando os mesmos monitores:

   ```bash
   ssh hetzner@hetzner 'sudo docker logs --since 1m autokuma 2>&1 | grep -ci updat'
   ```

   Tem que dar `0`.

4. **Teste:** em *Settings → Notifications → E-mail → Test*. Tem que chegar,
   no formato **● AVISO**. É manual porque o botão só existe na interface.
   Com o e-mail chegando, apague as variáveis do Proton
   (`vault_uptime_kuma_smtp_username` e `vault_uptime_kuma_smtp_password`),
   se ainda existirem.

Não há volta ao Proton: o token dele já era recusado (`535`). Problema
depois daqui se corrige para a frente. Um `git revert` sozinho deixaria o
aviso nos grupos **e** nos filhos (o template antigo omite a lista do grupo,
e o AutoKuma mantém o que o arquivo não diz).

## Ligar o aviso pelo Matrix

Uma vez só, para ligar o segundo caminho (#120). O e-mail continua: o
Matrix fica fora da VPS e da casa, então um não cala junto com o outro. Os
passos 1 a 3 são manuais: a conta e a sala passam pelo navegador (CAPTCHA,
termos de uso, e-mail de confirmação), e o token sai da senha do bot, que
mora no gerenciador. Rode de `ansible/`.

1. **Conta do bot** no `matrix.org`: em <https://app.element.io>, *Create
   account*, servidor `matrix.org`. Use um e-mail que você leia (é a
   recuperação da conta) e guarde a senha no gerenciador. A conta só posta
   na sala de avisos.

   Confira: o login com ela no Element funciona e os termos de uso estão
   aceitos (sem eles, o login do passo 3 devolve `M_CONSENT_NOT_GIVEN`).
   Depois, *Sign out*: o token do Kuma vem de uma sessão própria, no passo 3.

2. **Sala**, criada pela **sua** conta no Element: *+ → New room*, nome
   `Avisos da infra`, *Private room (invite only)* e **desligue *Enable
   end-to-end encryption*** antes de criar, porque depois não dá para
   desligar. O Kuma não é um cliente Matrix completo: posta em texto, sem
   cifra, e por isso a mensagem leva o mínimo (ver "Aviso pelo Matrix").
   Convide o bot (`@<bot>:matrix.org`) e quem deve receber os avisos. A
   conversa do dia ruim fica numa sala cifrada à parte; esta só recebe avisos.

   Em *Room settings → Advanced*, copie o *Internal room ID*: começa com
   `!`, e em sala nova (versão 12) pode não ter o `:matrix.org` no fim.

   Confira: em *Room settings → Security & Privacy*, *Encrypted* aparece
   desligado. O role confere de novo a cada aplicação.

3. **Token do bot**, por login com senha. Cria uma sessão só para o Kuma, e
   o token dela não expira (o login não pede *refresh token*):

   ```bash
   read -rp 'Usuário do bot (sem @ nem :matrix.org): ' BOT; read -rsp 'Senha do bot: ' SENHA; echo
   BOT="$BOT" SENHA="$SENHA" python3 -c 'import json, os; print(json.dumps({"type": "m.login.password", "identifier": {"type": "m.id.user", "user": os.environ["BOT"]}, "password": os.environ["SENHA"], "initial_device_display_name": "uptime-kuma"}))' \
     | curl -s -X POST -H 'Content-Type: application/json' --data @- https://matrix-client.matrix.org/_matrix/client/v3/login
   unset SENHA
   ```

   A resposta traz `user_id`, `access_token` e `device_id`. Só o
   `access_token` vai ao SOPS.

   Confira:

   ```bash
   read -rsp 'Token: ' TOKEN; echo
   curl -s -H "Authorization: Bearer $TOKEN" https://matrix-client.matrix.org/_matrix/client/v3/account/whoami
   unset TOKEN
   ```

   Devolve o `user_id` do bot e o mesmo `device_id`.

4. **SOPS:**

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

   No editor, o token em `vault_uptime_kuma_matrix_token` e o *Internal room
   ID* em `vault_uptime_kuma_matrix_sala`, **entre aspas**: o `!` no começo é
   sintaxe de tag no YAML.

5. **Aplicar.** O AutoKuma cria o aviso **Matrix** onde o **E-mail** já
   está. Por último, com o Kuma já no ar, o role aceita o convite da sala
   com o token do bot (nas próximas aplicações, só confere na lista de
   salas do bot que ele continua lá) e recusa sala com cifra ligada.

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml --check --diff
   ansible-playbook playbooks/uptime-kuma.yml
   ```

   Confira os avisos ligados (o banco, só leitura):

   ```bash
   ssh hetzner@hetzner "sudo python3 -c \"import sqlite3; c=sqlite3.connect('file:/opt/uptime-kuma/data/kuma.db?mode=ro', uri=True); [print(*r) for r in c.execute('select n.name, m.name, m.type from monitor m join monitor_notification mn on mn.monitor_id = m.id join notification n on n.id = mn.notification_id order by n.name, m.parent, m.name')]\""
   ```

   As duas listas, *E-mail* e *Matrix*, são iguais: os três grupos de host
   e os `push` de backup e atualizações. Depois de 2 min, o AutoKuma não
   pode ter ficado regravando o aviso novo:

   ```bash
   ssh hetzner@hetzner 'sudo docker logs --since 1m autokuma 2>&1 | grep -ci updat'
   ```

   Tem que dar `0`.

6. **Teste:** em *Settings → Notifications → Matrix → Test*. Na sala chega
   uma mensagem **● AVISO** do bot. É manual porque o botão só existe na
   interface.

7. **Exercício de queda**, o último item do #120: pare o Forgejo, que tem
   um monitor no grupo Proxmox e outro no VPS, e confira os dois caminhos.
   O forge fica fora uns 5 min: escolha a hora.

   ```bash
   ssh root@10.50.0.201 docker stop forgejo
   ```

   Espere o **▼ FORA DO AR** de *Proxmox* e de *VPS* na sala e no e-mail
   (cerca de 2 min depois do `stop`: 1 tentativa + 2 retentativas, e o
   grupo leva até 1 min a mais). Então:

   ```bash
   ssh root@10.50.0.201 docker start forgejo
   ```

   Confira: quatro mensagens na sala (dois **▼ FORA DO AR** com `Child
   monitors down` e dois **▲ NO AR**) e os mesmos quatro e-mails. Registre
   os horários no #120, como no exercício de 06/12.

Volta: tirar o aviso do Matrix é reverter o PR e reaplicar o `uptime-kuma.yml`
(o arquivo `matrix.json` some, e o AutoKuma apaga o aviso). A conta e a sala
ficam no `matrix.org`; para desligar de vez o token, encerre a sessão
`uptime-kuma` (ver "Aviso pelo Matrix").

## Backup

Prefixo `uptime-kuma-*` no borgmatic da VPS, às 03:00 (`docs/backup.md`):
`/opt/uptime-kuma/data` inteiro. O Uptime Kuma e o AutoKuma **param** por
alguns segundos enquanto o Borg copia o SQLite e voltam com
`up -d --wait` (o AutoKuma só depois do healthcheck do Uptime Kuma; sozinho
ele ficava sem conexão). Monitor *Backup Uptime Kuma*, que o próprio Uptime
Kuma recebe. Restore: "Restore", no fim.

## Operação

### O que monitorar

A lista fica em `inventory/group_vars/vps/monitors.yml`. Cada item vira um
arquivo `.json` em `/opt/uptime-kuma/autokuma/monitors`, e o AutoKuma cria ou
atualiza o monitor. Para acrescentar um serviço:

```yaml
- {id: meu-servico, group: pi, type: http, name: Meu serviço, url: "https://meu-servico.lab.nextlevelcode.pro"}
```

e reaplicar `playbooks/uptime-kuma.yml`. Item que sai da lista tem o monitor
**apagado**. O `id` não pode repetir o de um grupo nem o de um aviso (`email`,
`matrix`): os arquivos dividem o diretório, um substitui o outro, e sem o aviso
o AutoKuma apaga os monitores que o citam. O teste abaixo recusa a repetição.
Monitor apagado perde o histórico e sai da status page.

Todo site `*.lab` dos Caddys precisa de um monitor do serviço: o
do `reboot_watch` é do host e fica verde com o serviço parado. O
`roles/uptime_kuma/tests/test_cobertura.py`, que o `verificar.py` roda,
recusa o site sem monitor; a exceção (o próprio Uptime Kuma) fica no teste,
com o motivo. Site que o Caddy restringe por IP precisa deixar a VPS ler a
rota do monitor, como o `/health` do Bread of Life. Os tipos usados são `http`, `dns`, `ping` e `port` (campos em
<https://autokuma.bigboot.dev/dev/entity-types/>).

- O container resolve por **DNS público** (DNS4EU e Cloudflare), não pelo
  MagicDNS: assim o monitor do Funnel vê o que a internet vê. Por isso ping e
  porta usam o IP Tailscale; os `*.lab` são públicos e resolvem normalmente.
- Sonarr, Radarr e Prowlarr usam `/ping`: a raiz redireciona para
  `http://…/login` (eles não sabem que estão atrás de HTTPS), na porta 80,
  que a VPS não alcança.
- Todo monitor tem `max_retries: 2` (`uptime_kuma_monitor_defaults`): um
  container parado alguns segundos pelo backup não vira e-mail.
- **Não edite pela interface os monitores do AutoKuma:** a próxima
  sincronização desfaz a mudança. Monitor criado à mão fica, e o AutoKuma não
  mexe nele.

### Aviso por e-mail

O e-mail sai pelo Mailserver da própria VPS, como `monitor@nextlevelcode.pro`.
A 587 do host só existe para a tailnet (`tailscale serve`), e um container da
VPS não a alcança. Por isso o Mailserver entra na rede Docker
`mailserver_envio` com o apelido `cliente-piloto.nextlevelcode.pro`, e o
Uptime Kuma entra nela também: usa o mesmo nome dos clientes, e o
certificado vale.

Onde o aviso fica depende do grupo (`aviso_por_grupo` em
`group_vars/vps/monitors.yml`, [ADR 0045](../../docs/decisoes/0045-kuma-avisa-uma-vez-por-grupo-de-host.md)):

| Grupo | Aviso | Uma queda manda |
|---|---|---|
| Raspberry Pi, Proxmox, VPS | no grupo | um e-mail **FORA DO AR** com os filhos fora no *Detalhe* (`Child monitors down: Jellyfin, Sonarr`) e um **NO AR** quando todos voltam |
| Backups, Atualizações | em cada monitor | um e-mail por monitor que cai, e outro quando volta |

Com o grupo de host já fora, um segundo serviço que cai nele **não** manda
e-mail: o grupo continua fora. Olhe o painel antes de dar a queda por
entendida. O grupo leva até 1 min (o intervalo dele) depois das retentativas
do filho.

Mailserver fora, e-mail fora: o Uptime Kuma tenta, falha e registra
`Cannot send notification to E-mail` no log. O aviso chega só pelo Matrix
(ver "Aviso pelo Matrix"), e o Grafana avisa a falha pelo ntfy (ver "Aviso
que falhou").

O Kuma registra sucesso quando o Mailserver **aceita** o e-mail. Se a
entrega ao destinatário falhar depois, o aviso de falha (bounce) fica na
caixa `monitor@`, que ninguém lê. Sentiu falta de um aviso, olhe lá:

```bash
ssh hetzner@hetzner 'sudo docker compose -f /opt/mailserver/compose.yml exec -T mailserver doveadm mailbox status -u monitor@nextlevelcode.pro messages INBOX'
```

Caixa sem novidade não prova a entrega: a mensagem pode estar adiada na fila,
que só gera bounce quando expira. Veja a fila em
[TLS no envio](mailserver.md#tls-no-envio-mta-sts).

### Aviso pelo Matrix

O segundo caminho, ligado nos mesmos monitores que o e-mail: o Kuma faz um
`PUT` na API do `matrix.org` com o token do bot, para a sala `Avisos da
infra`. Não depende do Mailserver nem de nada em casa.

A sala não tem cifra, então o `matrix.org` lê cada mensagem
([ADR 0046](../../docs/decisoes/0046-kuma-avisa-tambem-pelo-matrix-sem-cifra.md)). Por isso o
modelo (`files/matrix-body.txt`) leva só o estado, o nome do grupo ou
monitor e a hora, e, nos grupos de host, os filhos fora (`Child monitors
down: Forgejo`). Sem endereço, IP ou detalhe de erro: esses ficam no e-mail
e no painel. Quem está na sala e quando cada mensagem saiu o `matrix.org` vê
de qualquer jeito, com ou sem cifra.

| Falha | O que acontece |
|---|---|
| `matrix.org` fora | o Kuma registra `Cannot send notification to Matrix` no log, e o Grafana avisa pelo ntfy; o e-mail segue |
| token revogado ou bot fora da sala | o mesmo no log e no ntfy, e a próxima aplicação do `uptime-kuma.yml` falha na tarefa que confere a sala |
| alguém liga a cifra da sala | a próxima aplicação falha; a cifra não desliga, então crie outra sala (passo 2 de "Ligar o aviso pelo Matrix") e troque o ID no SOPS |

A conferência da sala é a última tarefa do role: com ela falhando, o Kuma,
os monitores, o e-mail e o backup já foram aplicados, e só a aplicação sai
com erro. Para aplicar uma mudança de monitor sem passar por ela (o
`matrix.org` fora, o token perdido), tire o Matrix da lista só nessa
aplicação. O AutoKuma então **apaga** o aviso Matrix, e a próxima aplicação
normal o recria:

```bash
ansible-playbook playbooks/uptime-kuma.yml -e '{"uptime_kuma_avisos": ["email"]}'
```

**Trocar o token:** repita os passos 3 e 4 de "Ligar o aviso pelo Matrix" e
reaplique. Depois encerre a sessão antiga, com o token **antigo**:

```bash
read -rsp 'Token antigo: ' TOKEN; echo
curl -s -X POST -H "Authorization: Bearer $TOKEN" https://matrix-client.matrix.org/_matrix/client/v3/logout
unset TOKEN
```

Devolve `{}`. Também dá para encerrar pela conta do bot em
<https://account.matrix.org>, nas sessões, a de nome `uptime-kuma`.

### Aviso que falhou

Um aviso que o Kuma não consegue mandar vira linha no log dele, e o log vai ao
Loki da observabilidade. A regra *Aviso do Kuma falhou* do Grafana avisa pelo
ntfy do LXC, um caminho que não depende do e-mail nem do Matrix (#186,
[ADR 0049](../../docs/decisoes/0049-log-de-container-pelo-driver-journald.md)).
O aviso diz qual canal falhou (`E-mail`, `Matrix`). O motivo está na linha
seguinte do log:

```bash
ssh hetzner@hetzner 'sudo docker logs --since 1h uptime-kuma 2>&1 | grep -A3 "Cannot send"'
```

- O **Testar** da interface não dispara a regra: o erro dele aparece na tela
  e vai ao log sem o `Cannot send notification`.
- A regra se resolve 5 min depois da última falha, consertado ou não. O
  *resolvido* no ntfy quer dizer "nenhuma falha nova", não "voltou".
- Não vai ao investigador: a linha já diz o canal e o motivo.
- A *Fonte sem logs (vps: uptime-kuma)* avisa se o log do Kuma parar de chegar ao
  Loki por 26 h. O sinal de vida é o começo do Kuma que o backup das 03:00
  provoca: mudar o horário ou a frequência do backup pede conferir a regra.

#### Ensaiar

Manual, pela interface: o ensaio é um aviso quebrado de propósito, que não
deve existir no `monitors.yml`. O AutoKuma não mexe no que foi criado à mão.
O e-mail e o Matrix reais não são tocados, e o aviso de teste aponta para
um host que não existe, então nenhum login falho chega ao Mailserver.

1. Em `https://uptime.lab.nextlevelcode.pro`, *Configurações →
   Notificações → Configurar Notificação*: *Tipo de Notificação* SMTP,
   *Apelido* `teste-falha`, host `smtp.invalid` (o `.invalid` nunca
   resolve, RFC 6761), porta `587`, de e para qualquer endereço.
   **Desmarque** *Padrão habilitado* e *Aplicar em todos os monitores
   existentes*. Salve sem testar.
2. *Adicionar novo monitor*: *Tipo de Monitor* HTTP(s), *Apelido*
   `teste-aviso-falha`, URL `http://127.0.0.1:9` (porta fechada dentro do
   container), tentativas `0`, sem grupo. Nas notificações, **desmarque**
   `E-mail` e `Matrix`, que vêm marcadas por serem padrão, e marque só
   `teste-falha`. Salve. Só a primeira queda avisa: errou a marcação, apague
   o monitor e crie outro. Editar não refaz o aviso, porque a queda seguinte
   não muda o estado.
3. O monitor cai na primeira checagem, e o Kuma tenta o aviso. Confira o
   log:

   ```bash
   ssh hetzner@hetzner 'sudo docker logs --since 5m uptime-kuma 2>&1 | grep -A1 "Cannot send notification to teste-falha"'
   ```

   Sai `Cannot send notification to teste-falha` e, na linha seguinte, o
   erro (`getaddrinfo ENOTFOUND smtp.invalid`).
4. Em até ~2 min (avaliação de 1 min mais a junção de 30 s), o ntfy mostra
   *Aviso do Kuma falhou* com `teste-falha` no texto. No Explore do Grafana,
   fonte *Loki (vps)*, `{servico="uptime-kuma"} |= "teste-falha"` mostra as
   linhas.
5. Apague o monitor `teste-aviso-falha` e depois a notificação
   `teste-falha`. ~5 min depois, o ntfy mostra o *resolvido*.

### Atualizações dos hosts: reboot pendente e apt

O role `reboot_watch` (dependência do `vps_host`, do `pi_host` e do
`proxmox_host`; nos LXCs de produção, pelo `lxc.yml`) põe em cada host um
timer de hora em hora que empurra um monitor push do grupo
*Atualizações*:

| Situação no host | Monitor |
|---|---|
| tudo certo | up |
| `/var/run/reboot-required` com mais de 3 dias (`reboot_watch_grace_days`) | down, com os pacotes que pediram o reboot |
| Debian (host do Proxmox): kernel em `/boot` mais novo que o que roda, instalado há mais de 3 dias | down, com os dois kernels |
| `apt-daily-upgrade.service` (quem roda o unattended-upgrades) em `failed` | down, com o motivo |
| um repositório do apt falhando no `apt-get update` | down, com a URL que falhou |
| host fora ou timer parado | down quando passa 2 h sem push |

Os 3 dias evitam e-mail a cada kernel novo: o aviso só sai quando o reboot já
ficou esquecido. O reboot apaga o `/var/run/reboot-required` (tmpfs), e o
próximo push já volta a up.

Repositório quebrado não derruba o `apt-daily`: ele termina com sucesso, os
outros repositórios seguem atualizando e o pacote daquele fica sem correção,
calado. Por isso o script roda o seu próprio `apt-get update --error-on=any`,
que sai com erro se qualquer repositório falhar. Enquanto tudo responde, roda
no máximo a cada 20 h (`reboot_watch_apt_interval_hours`; o resultado fica em
`/var/lib/reboot-watch`). Depois de uma falha, roda de hora em hora, e o
monitor volta a up na primeira hora depois do conserto. Uma falha só vale
depois de repetir 2 min depois (DNS ou espelho fora de sincronia passam
nesse tempo); com o apt ocupado por outro processo, fica o resultado
anterior.

O token sai da senha do Borg + `reboot-<host>`, como o do backup
(`reboot_watch_push_token` em `group_vars/all`). Host novo: uma linha em
`uptime_kuma_reboot_watch` (`group_vars/vps/monitors.yml`), com o
`inventory_hostname` dele. Nos LXCs o monitor só olha o apt: o kernel é o do
Proxmox, e o script não confere reboot dentro do container. O Debian não cria
o `/var/run/reboot-required`; lá a idade do kernel novo conta do ctime do
`vmlinuz` (a hora da instalação). A VM do runner não tem monitor: a rede
isolada não alcança o Uptime Kuma (ADR 0027).

Confira depois de aplicar, no host (o `start` também serve para não esperar a
hora cheia):

```bash
systemctl list-timers reboot-watch.timer   # próxima execução marcada
sudo systemctl start reboot-watch.service && systemctl status reboot-watch.service --no-pager
```

O status tem que terminar em `Deactivated successfully` (o `curl` falha a
unit se o Uptime Kuma recusar o push), e o monitor fica verde.

### Rotas anônimas do DNS

O monitor *AdGuard (rotas anônimas)*, do grupo do Pi, é um push do role
`adguard` a cada 5 minutos. Ele cai quando o DNS passou a sair pela reserva,
quando a reserva não responde ou depois de 15 minutos sem push. O que fazer:
[`adguard.md`](adguard.md), "Rota anônima fora do ar". Monitor push novo, em
que o próprio host avisa: uma linha em `uptime_kuma_monitores_push`
(`group_vars/vps/monitors.yml`), com o token no `push_token`.

### Status page pública

`https://status.nextlevelcode.pro` mostra a status page de slug `infra` para
a internet. O Caddy da VPS só deixa passar os caminhos da página (lista em
`Caddyfile.vps.j2`); login, painel e `/socket.io` dão 404, e o painel
completo continua só em `uptime.lab`, pela tailnet. O DNS já está coberto
pelo curinga `*.nextlevelcode.pro`, que aponta para o IP público da VPS.

1. **Criar a página** em `https://uptime.lab.nextlevelcode.pro` (*Status
   Pages → New Status Page*), slug `infra`, e adicionar os monitores. É
   manual porque o AutoKuma 2.0.0 só cria status page, não atualiza, e
   referencia os monitores pelo id numérico. A página fica no `kuma.db`, que
   vai para o Borg. Monitor novo no `monitors.yml` **não** entra na página
   sozinho: adicione-o aqui também. Trocar o slug pede trocar
   `caddy_vps_status_page_slug` em `inventory/group_vars/vps/vars.yml`.

2. **Aplicar o Caddy da VPS:**

   ```bash
   ansible-playbook playbooks/caddy-vps.yml --check --diff
   ansible-playbook playbooks/caddy-vps.yml
   ```

   Confira (de qualquer lugar; o nome resolve para o IP público):

   ```bash
   for p in / /status/infra /api/status-page/infra /api/status-page/heartbeat/infra /dashboard /socket.io/ /metrics /api/badge/1/status; do
     printf '%-36s %s\n' "$p" "$(curl -s -o /dev/null -w '%{http_code}' https://status.nextlevelcode.pro$p)"
   done
   ```

   `/` dá `302`; os três da página, `200`; os quatro últimos, `404`.

### Atualizar

O Uptime Kuma usa a tag de major (`:2`): o `vps-atualizar.yml` traz a versão
nova dentro da 2.x e registra o digest de antes e de depois
(`docs/vps.md`, "Atualizar"). O AutoKuma tem versão exata: sobe trocando
`uptime_kuma_autokuma_image` e reaplicando o `uptime-kuma.yml`, depois de ler
as notas da versão (ele lê o banco do Uptime Kuma).

## Restore

Não há role de restore. À mão, com a stack parada: `borg extract` do archive
`uptime-kuma-*` mais recente para `/opt/uptime-kuma/data` e subir de novo
(`sudo docker compose -f /opt/uptime-kuma/compose.yml up -d --wait`).
