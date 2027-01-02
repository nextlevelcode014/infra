# Matrix (Tuwunel) no LXC do Proxmox

`playbooks/tuwunel.yml` sobe o [Tuwunel](https://github.com/matrix-construct/tuwunel),
o servidor Matrix de `nextlevelcode.pro`, no LXC `matrix` (VMID 207,
`10.50.0.207`). `playbooks/livekit.yml` sobe na VPS o LiveKit, das chamadas. As
escolhas estão nos ADRs
[0078](../../docs/decisoes/0078-servidor-matrix-proprio-com-tuwunel.md),
[0082](../../docs/decisoes/0082-chamadas-do-matrix-pelo-livekit-na-vps.md) e
[0086](../../docs/decisoes/0086-matrix-num-lxc-em-casa-atras-da-vps.md).

| O quê | Onde |
|---|---|
| IDs | `@usuario:nextlevelcode.pro` |
| API | `https://matrix.nextlevelcode.pro` (Caddy da VPS → `<ts_ip>:8008` do LXC, pela tailnet), sem Anubis |
| Descoberta | `https://nextlevelcode.pro/.well-known/matrix/client`, servida pelo Caddy da VPS |
| Chamadas | `https://matrix-rtc.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:7880`), com a mídia direto nas portas `7882/udp` e `7881/tcp` da VPS |
| Dados | `/opt/tuwunel/data` no LXC: o banco (RocksDB) e a mídia |

```text
             ┌─1. "onde fica nextlevelcode.pro?"──► VPS: site (.well-known)
aplicativo ──┼─2. mensagens ──► VPS: Caddy ──tailnet──► LXC: Tuwunel
             └─3. chamada ────► VPS: LiveKit ──aviso de quem entra e sai──┘
```

Cadastro fechado e federação desligada: só existem as contas criadas por
comando, e elas só conversam entre si. O playbook confere as duas coisas no
servidor que está no ar.

**Sem banco em `/opt/tuwunel/data`, o playbook prepara tudo e não sobe nada.**
Assim uma máquina refeita espera o restore, em vez de virar um servidor vazio.

## Instalação

Os comandos rodam da raiz do repo, no host. Não há DNS a criar: o curinga
`*.nextlevelcode.pro` já aponta para a VPS. Os logs vão para a caixa de troca do
agente, com a hora no nome.

1. **Criar o LXC.** Se ele já existiu e sumiu do Proxmox e do state, tire antes o
   bloco do 207 do `terraform/imports.tf` e devolva-o no passo 11. O `init`
   registra o módulo na pasta; sem ele, o plano para com `Module not installed`:

   ```bash
   log=~/.local/share/sbx-agente/matrix-plan-$(date +%H%M).log; (cd terraform && tofu init -no-color && tofu plan -no-color -out=/tmp/matrix.plan) > "$log" 2>&1; grep -E '^Plan:|will be|must be' "$log"
   ```

   Confira: `2 to add, 0 to change, 0 to destroy`, só o `module.matrix` e o
   `ansible_host.matrix`. Depois:

   ```bash
   (cd terraform && tofu apply /tmp/matrix.plan && rm /tmp/matrix.plan)
   ```

   O `matrix.plan` fica no `/tmp` de propósito: ele guarda dados do ambiente e
   não vai para a caixa de troca.
2. **Configurar a base.** Se o LXC já existiu, remova antes o nó `matrix-lxc`
   antigo em **Machines**: com ele lá, o novo entra como `matrix-lxc-1`. Confira
   também, em
   [Settings → Keys](https://login.tailscale.com/admin/settings/keys), que a auth
   key `vault_tailscale_authkey` ainda vale. Vencida, o playbook para com
   `invalid key`: gere outra (`vars/segredos.example.yml` diz as opções),
   troque-a no SOPS e repita. É manual porque a chave nasce no console. Se o
   Tailscale SSH pedir, reautentique antes com `ssh root@<proxmox_host> true`:

   ```bash
   log=~/.local/share/sbx-agente/matrix-lxc-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/lxc.yml --limit proxmox,matrix -e '{"lxc_flags_alvos":["matrix"]}') > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e **Machines** mostra `matrix-lxc`.
3. **Colar a ACL e pôr a tag.** Cole o `tailscale/policy.hujson` no console
   ([`tailscale/README.md`](../tailscale/README.md)); o save só passa se os testes
   passarem. Depois, em **Machines**, no `matrix-lxc`, *Edit ACL tags*: acrescente
   `tag:matrix` à `tag:proxmox-lxc`, que já vem da auth key. É manual porque usa a
   sua sessão de administrador. Sem a tag, a VPS não alcança o servidor.
4. **Gravar o IP Tailscale do LXC no SOPS,** como
   `vault_matrix_lxc_tailscale_ip`. A VPS não resolve nomes da tailnet. O IP é o
   que aparece em **Machines**, e quem grava no SOPS é você:

   ```bash
   sops ansible/inventory/group_vars/all.sops.yaml
   ```

   Confira que aparece `1`:

   ```bash
   grep -c '^vault_matrix_lxc_tailscale_ip: ENC' ansible/inventory/group_vars/all.sops.yaml
   ```
5. **Gravar o segredo das chamadas,** no mesmo arquivo, como
   `vault_tuwunel_livekit_segredo`, se ele ainda não existir. Gere com:

   ```bash
   openssl rand -hex 32
   ```

   Os dois valores são versionados cifrados: leve a mudança ao git por PR.
6. **Subir o servidor vazio.** Só na primeira vez da vida: para trazer dados que
   existem, tire o `-e` e siga o [`tuwunel-restore.md`](tuwunel-restore.md).

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel.yml -e tuwunel_banco_novo=true) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`. Daqui em diante, aplique sem o `-e`.
7. **Subir as chamadas:** a seção "Ligar as chamadas".
8. **Abrir a rota no Caddy.** O conteúdo do Caddyfile não aparece no
   diff; confira no primeiro comando `failed=0` e só ele como mudança:

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-check-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml --check --diff) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: o primeiro mostra `{"m.homeserver"…`, o segundo começa com
   `{"versions"`, e o terceiro é `OK`:

   ```bash
   curl -s https://nextlevelcode.pro/.well-known/matrix/client; echo; curl -s https://matrix.nextlevelcode.pro/_matrix/client/versions | head -c 80; echo; curl -s https://matrix-rtc.nextlevelcode.pro; echo
   ```
9. **Criar a sua conta,** com a seção abaixo. A primeira vira administradora,
   então comece pela sua. Depois entre pelo celular, no Element X: escolha outro
   servidor, digite `nextlevelcode.pro` e entre com o usuário e a senha gerada.
   Troque a senha e guarde a chave de recuperação no cofre. Sem a chave, um
   aparelho novo não lê as conversas cifradas antigas. É manual porque a cifra
   nasce no aparelho.
10. **Ligar os monitores, a métrica do disco e o primeiro backup:**

    ```bash
    log=~/.local/share/sbx-agente/matrix-kuma-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/uptime-kuma.yml) > "$log" 2>&1; tail -5 "$log"
    ```

    ```bash
    log=~/.local/share/sbx-agente/matrix-node-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/node-exporter.yml --limit matrix) > "$log" 2>&1; tail -5 "$log"
    ```

    ```bash
    log=~/.local/share/sbx-agente/matrix-obs-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/observabilidade.yml) > "$log" 2>&1; tail -5 "$log"
    ```

    ```bash
    log=~/.local/share/sbx-agente/tuwunel-borg-$(date +%H%M).log; ssh -J root@<proxmox_host> root@10.50.0.207 'borgmatic -c /etc/borgmatic/tuwunel.yaml --verbosity 1 --stats' 2>&1 | sed 's#/api/push/[^? ]*#/api/push/***#' > "$log"; tail -5 "$log"
    ```

    O `sed` tira do log o token do monitor. Confira: `failed=0` nos três
    primeiros; no último, sem `ERROR`; os monitores *Matrix*, *Matrix (chamadas)*
    e *Backup Matrix* verdes; e o `matrix` no painel *Hosts*.
11. **Trazer o LXC para o `imports.tf`,** num PR
    ([`terraform/AGENTS.md`](../../terraform/AGENTS.md), "Como adicionar um
    container").

## Ligar as chamadas

O LiveKit recebe o áudio e o vídeo de cada pessoa e repassa às outras. O
Tuwunel dá a permissão de entrar, só a quem está na sala.

```text
             ┌─1. "posso entrar?"──► Tuwunel ──► permissão
aplicativo ──┼─2. sinalização ─────► Caddy ────► LiveKit
             └─3. áudio e vídeo ───────────────► LiveKit (7882/udp ou 7881/tcp)
```

1. **Abrir as portas no firewall da Hetzner.** Se já estiverem abertas, o plano
   mostra `No changes.` Se não, `0 to add, 1 to change, 0 to destroy`, só no
   `hcloud_firewall.vps`:

   ```bash
   (cd terraform/hetzner && tofu plan) | grep -E 'will be|must be|Plan:|No changes'
   ```

   ```bash
   (cd terraform/hetzner && tofu apply)
   ```
2. **Subir o LiveKit,** com o Tuwunel já no ar:

   ```bash
   log=~/.local/share/sbx-agente/livekit-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/livekit.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`. A última task só passa se a VPS alcança o Tuwunel pela
   tailnet; se ela falhar, veja a ACL e a tag (passo 3 da "Instalação").
3. **Conferir a porta de mídia,** depois da rota no Caddy e de fora da tailnet. O
   teste é da TCP, porque a UDP não responde a quem não está numa chamada:

   ```bash
   nc -zv -w 5 matrix-rtc.nextlevelcode.pro 7881
   ```
4. **Fazer uma chamada** entre duas contas, no Element X 26.11 ou no Element
   Desktop 1.12.34, ou mais novos, com um dos aparelhos no 4G. É manual porque
   pede dois aparelhos com microfone. Confira: os dois se ouvem e se veem. Com a
   chamada aberta, este comando conta os pacotes de 5 s: centenas ou mais é a
   mídia por UDP; zero é a reserva por TCP, com qualidade pior.

   ```bash
   ssh hetzner@hetzner 'sudo timeout 5 tcpdump -ni any "udp port 7882" 2>/dev/null | wc -l'
   ```

**Trocar o segredo:** repita o passo 5 da "Instalação" e aplique o `tuwunel.yml` e
o `livekit.yml`. A chamada em andamento cai.

| Sintoma | Causa provável |
|---|---|
| O aplicativo diz que o servidor não tem chamadas (`MISSING_MATRIX_RTC_TRANSPORT`) | Versão antiga, no aparelho que mostra o erro ou no do outro lado: Element X anterior ao 26.11 ou Element Desktop anterior ao 1.12.34. Confira os dois. Ou o aplicativo está aberto desde antes de ligar as chamadas e ainda guarda a resposta antiga, por até um dia: encerre-o de verdade (no desktop, pela bandeja) e abra de novo |
| A chamada não começa, erro `502` | O Tuwunel não alcança `https://matrix-rtc.nextlevelcode.pro`: Caddy sem a rota, ou LiveKit parado |
| A chamada abre, mas sem som nem imagem | Portas `7882/udp` e `7881/tcp` fechadas (passo 1) |
| Quem sai da sala continua na chamada | O aviso do LiveKit não chega ao Tuwunel: reaplique o `livekit.yml`, que confere isso |
| O aplicativo não conecta, erro `502` | O LXC ou o Tuwunel parado, ou a tailnet entre a VPS e o LXC |

## Convidar alguém

1. Crie a conta (seção abaixo) e passe a senha por um canal seguro.
2. A pessoa instala o Element X pela loja, escolhe outro servidor, digita
   `nextlevelcode.pro` e entra. Não precisa de VPN.
3. Ela troca a senha e guarda a chave de recuperação.

## Criar conta

É manual para a senha não passar pelo Ansible. O Tuwunel precisa parar por
alguns segundos, porque só um processo abre o banco por vez. Troque `<usuario>`
(minúsculas, sem o `@`). A senha aparece na tela: **não grave esta saída num
log**.

```bash
ssh -J root@<proxmox_host> root@10.50.0.207 'c="docker compose -f /opt/tuwunel/compose.yml"; $c stop tuwunel; $c run --rm -T tuwunel --maintenance --execute "users create-user <usuario>" --execute "server shutdown" 2>&1 | grep -iE "password|error"; $c start tuwunel'
```

Confira: `Created user with user_id: @<usuario>:nextlevelcode.pro and password: …`.
Troque a senha no aplicativo depois de entrar.

A conta administradora também faz isso sem parar nada, na sala *Admin* que
aparece para ela: `!admin users create-user <usuario>`. A senha fica escrita
nessa sala, que não é cifrada.

**Senha perdida:** o mesmo comando, com `users reset-password <usuario>`. Ele
encerra as sessões da conta.

## Criar uma sala sem cifra

Para uma sala de avisos, em que quem entra depois precisa ler o que já foi escrito. O
servidor cifra toda sala nova (ADR 0081), e a cifra de uma sala não se desliga. A
exceção é aberta com o servidor no ar, e o `tuwunel.toml` continua com `"all"`: assim
ela não depende de um PR para acabar, e qualquer reinício a desfaz.

Uma sala assim fica legível no servidor e dentro do archive do backup. Use só para
aviso. Até o passo 4, ninguém cria outra sala: ela também pode nascer sem cifra.

É manual porque o comando é dado na sala *Admin*, pela conta administradora.

1. **Criar o arquivo da exceção,** no LXC:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.207 'f=/opt/tuwunel/data/sem-cifra.toml; printf "[global.encryption]\nenabled_by_default_for_room_type = \"none\"\n" > $f && chmod 644 $f && cat $f'
   ```

   Confira: aparecem as duas linhas, com `"none"`.
2. **Abrir a exceção,** na sala *Admin*:

   ```text
   !admin server reload-config /var/lib/tuwunel/sem-cifra.toml
   ```

   Confira: `Successfully reconfigured.`
3. **Criar a sala,** sem ligar a cifra no aplicativo. Confira, nas configurações dela,
   que a cifra está desligada.
4. **Fechar a exceção,** na sala *Admin*, com o mesmo comando sem o caminho:

   ```text
   !admin server reload-config
   ```

   Confira: `Successfully reconfigured.`
5. **Apagar o arquivo:**

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.207 'rm /opt/tuwunel/data/sem-cifra.toml'
   ```
6. **Provar que o padrão voltou:** crie uma sala de teste sem pedir cifra. Confira: ela
   nasce cifrada. Alguns aplicativos pedem a cifra por conta própria, e aí o teste não
   prova nada: use um que não peça.

## Backup

Prefixo `tuwunel-*` no borgmatic do LXC, às 03:30 ([`backup.md`](backup.md)),
monitor *Backup Matrix*. O Tuwunel para durante a cópia, para o banco e a mídia
saírem do mesmo instante. O archive leva as contas e as salas. Mensagem de sala
cifrada continua cifrada nele; toda sala nova nasce cifrada, menos a *Admin*
(ADR 0081) e as de "Criar uma sala sem cifra". Restore:
[`tuwunel-restore.md`](tuwunel-restore.md).

## Operação

**Mudar a configuração.** Edite `roles/tuwunel/templates/tuwunel.toml.j2` e
reaplique: o container é recriado quando o arquivo muda. Opção com nome errado
impede a subida, e o motivo está em `docker logs tuwunel`, no LXC.

**Atualizar o LiveKit.** Leia as [notas da versão](https://github.com/livekit/livekit/releases),
troque `livekit_image` em `roles/livekit/defaults/main.yml`, com o digest, e
aplique o `livekit.yml`. Ele não guarda dados: voltar é desfazer a troca.

**Atualizar o Tuwunel.** Leia as [notas da versão](https://github.com/matrix-construct/tuwunel/releases),
faça um backup (passo 10 da "Instalação") e pegue o digest:

```bash
docker buildx imagetools inspect ghcr.io/matrix-construct/tuwunel:v<versão> | grep -m1 Digest
```

Troque `tuwunel_image` em `inventory/group_vars/all/vars.yml` e aplique o
`tuwunel.yml`. O banco migra ao subir. Para voltar à versão anterior:

1. Desfaça a troca do `tuwunel_image` e aplique o `tuwunel.yml`. A conferência pode
   falhar aqui, com a versão antiga sobre o banco já migrado: siga mesmo assim.
2. Restaure o archive de antes da atualização, pelo nome
   ([`tuwunel-restore.md`](tuwunel-restore.md)).

**Aumentar o disco.** O aviso *Disco enchendo* cobre este LXC. Troque o
`disk_size` do `matrix` em `terraform/containers.tf` por um valor maior e
aplique. O plano tem que mostrar `0 to add, 1 to change, 0 to destroy`: diminuir
recria o container. Antes, confira a folga do thin pool, coluna `Data%`:

```bash
ssh root@<proxmox_host> lvs
```

**Ligar a federação** é decisão nova (ADR 0078), não só trocar o `enable`.

## Limitações

- **Os avisos do Uptime Kuma e do investigador ficam no matrix.org** (ADR 0046
  e 0047): eles precisam chegar quando a casa ou a VPS cai, e este servidor cai com as
  duas.
- **Casa sem energia ou internet é Matrix fora do ar.** O aplicativo mostra o que já
  baixou.
- **Chamada em rede muito fechada:** quem só tem a porta 443 liberada não
  consegue áudio nem vídeo. Pediria um servidor TURN na 443, que é do Caddy.
- **Chamada só em aplicativo com MatrixRTC,** como o Element X. O formato antigo
  de chamada não funciona.
- **A notificação do celular passa por fora:** o servidor avisa o serviço de
  push do aplicativo, que fica sabendo que chegou algo, não o texto da sala
  cifrada.
- **Outra conta deste domínio num servidor novo não recupera esta:** trocar o
  `tuwunel_server_name` é começar do zero.
