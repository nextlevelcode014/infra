# Matrix (Tuwunel) na VPS

`playbooks/tuwunel.yml` sobe o [Tuwunel](https://github.com/matrix-construct/tuwunel),
o servidor Matrix de `nextlevelcode.pro`. As escolhas estão no
[ADR 0078](../../docs/decisoes/0078-servidor-matrix-proprio-com-tuwunel.md).

| O quê | Onde |
|---|---|
| IDs | `@usuario:nextlevelcode.pro` |
| API | `https://matrix.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:8008`), sem Anubis |
| Descoberta | `https://nextlevelcode.pro/.well-known/matrix/client`, servida pelo Caddy |
| Chamadas | `https://matrix-rtc.nextlevelcode.pro` (Caddy da VPS → `127.0.0.1:7880`), com a mídia direto nas portas `7882/udp` e `7881/tcp` |
| Dados | `/opt/tuwunel/data`: o banco (RocksDB) e a mídia |

```text
aplicativo ──1. "onde fica nextlevelcode.pro?"──► site (.well-known)
     └───────2. matrix.nextlevelcode.pro ──► Caddy ──► Tuwunel
```

Cadastro fechado e federação desligada: só existem as contas criadas por
comando, e elas só conversam entre si. O playbook confere as duas coisas no
servidor que está no ar.

## Instalação

Os comandos rodam da raiz do repo, no host. Não há DNS a criar: o curinga
`*.nextlevelcode.pro` já aponta para a VPS. Antes, faça os passos 1 a 3 de
"Ligar as chamadas": sem o segredo, o playbook falha.

1. **Subir o servidor:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/tuwunel.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`.
2. **Abrir a rota no Caddy.** O conteúdo do Caddyfile não aparece no
   diff; confira no primeiro comando `failed=0` e só ele como mudança:

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-check-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml --check --diff) > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-caddy-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/caddy-vps.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: o primeiro mostra `{"m.homeserver"…` e o segundo começa com
   `{"versions"`:

   ```bash
   curl -s https://nextlevelcode.pro/.well-known/matrix/client; echo; curl -s https://matrix.nextlevelcode.pro/_matrix/client/versions | head -c 80; echo
   ```

3. **Criar a sua conta,** com a seção abaixo. A primeira vira administradora,
   então comece pela sua.
4. **Entrar pelo celular,** no Element X: escolha outro servidor, digite
   `nextlevelcode.pro` e entre com o usuário e a senha gerada. Depois troque a
   senha e guarde a chave de recuperação no cofre. Sem a chave, um aparelho
   novo não lê as conversas cifradas antigas. É manual porque a cifra nasce no
   aparelho.
5. **Criar os monitores:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-kuma-$(date +%H%M).log; (cd ansible && ansible-playbook playbooks/uptime-kuma.yml) > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `failed=0`, e o monitor *Matrix* verde.
6. **Fazer o primeiro backup:**

   ```bash
   log=~/.local/share/sbx-agente/tuwunel-borg-$(date +%H%M).log; ssh hetzner@hetzner 'sudo borgmatic -c /etc/borgmatic/tuwunel.yaml --verbosity 1 --stats' 2>&1 | sed 's#/api/push/[^? ]*#/api/push/***#' > "$log"; tail -5 "$log"
   ```

   O `sed` tira do log o token do monitor. Confira: sem `ERROR`, e o monitor
   *Backup Matrix* verde. O restore procura archives feitos por `hetzner`:
   confira que `ssh hetzner@hetzner hostname` mostra esse nome.

## Ligar as chamadas

O LiveKit recebe o áudio e o vídeo de cada pessoa e repassa às outras. O
Tuwunel dá a permissão de entrar, só a quem está na sala
([ADR 0082](../../docs/decisoes/0082-chamadas-do-matrix-pelo-livekit-na-vps.md)).

```text
             ┌─1. "posso entrar?"──► Tuwunel ──► permissão
aplicativo ──┼─2. sinalização ─────► Caddy ────► LiveKit
             └─3. áudio e vídeo ───────────────► LiveKit (7882/udp ou 7881/tcp)
```

1. **Gerar o segredo** e copiá-lo. É manual porque quem grava no SOPS é você:

   ```bash
   openssl rand -hex 32
   ```

2. **Gravar no SOPS,** como `vault_tuwunel_livekit_segredo`:

   ```bash
   sops ansible/inventory/group_vars/all.sops.yaml
   ```

   Confira que aparece `1`:

   ```bash
   grep -c '^vault_tuwunel_livekit_segredo: ENC' ansible/inventory/group_vars/all.sops.yaml
   ```

   O arquivo cifrado é versionado: leve a mudança ao git por PR.

3. **Abrir as portas no firewall da Hetzner.** O plano tem que mostrar
   `0 to add, 1 to change, 0 to destroy`, só no `hcloud_firewall.vps`:

   ```bash
   (cd terraform/hetzner && tofu plan) | grep -E 'will be|must be|Plan:'
   ```

   ```bash
   (cd terraform/hetzner && tofu apply)
   ```

4. **Aplicar o Tuwunel, o Caddy e o monitor:** os passos 1, 2 e 5 da
   "Instalação". O Tuwunel reinicia uma vez. Confira que a resposta é `OK`:

   ```bash
   curl -s https://matrix-rtc.nextlevelcode.pro; echo
   ```

5. **Conferir a porta de mídia,** de fora da tailnet. O teste é da TCP, porque
   a UDP não responde a quem não está numa chamada:

   ```bash
   nc -zv -w 5 matrix-rtc.nextlevelcode.pro 7881
   ```

6. **Fazer uma chamada** entre duas contas, no Element X 26.11 ou no Element
   Desktop 1.12.34, ou mais novos, com um dos aparelhos no 4G. É manual porque
   pede dois aparelhos com microfone. Confira: os dois se ouvem e se veem. Com a
   chamada aberta, este comando conta os pacotes de 5 s: centenas ou mais é a
   mídia por UDP; zero é a reserva por TCP, com qualidade pior.

   ```bash
   ssh hetzner@hetzner 'sudo timeout 5 tcpdump -ni any "udp port 7882" 2>/dev/null | wc -l'
   ```

**Trocar o segredo:** repita os passos 1 e 2 e o passo 1 da "Instalação". A
chamada em andamento cai.

| Sintoma | Causa provável |
|---|---|
| O aplicativo diz que o servidor não tem chamadas (`MISSING_MATRIX_RTC_TRANSPORT`) | Versão antiga, no aparelho que mostra o erro ou no do outro lado: Element X anterior ao 26.11 ou Element Desktop anterior ao 1.12.34. Confira os dois. Ou o aplicativo está aberto desde antes de ligar as chamadas e ainda guarda a resposta antiga, por até um dia: encerre-o de verdade (no desktop, pela bandeja) e abra de novo |
| A chamada não começa, erro `502` | O Tuwunel não alcança `https://matrix-rtc.nextlevelcode.pro`: Caddy sem a rota, ou LiveKit parado |
| A chamada abre, mas sem som nem imagem | Portas `7882/udp` e `7881/tcp` fechadas (passo 3) |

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
ssh hetzner@hetzner 'c="sudo docker compose -f /opt/tuwunel/compose.yml"; $c stop tuwunel; $c run --rm -T tuwunel --maintenance --execute "users create-user <usuario>" --execute "server shutdown" 2>&1 | grep -iE "password|error"; $c start tuwunel'
```

Confira: `Created user with user_id: @<usuario>:nextlevelcode.pro and password: …`.
Troque a senha no aplicativo depois de entrar.

A conta administradora também faz isso sem parar nada, na sala *Admin* que
aparece para ela: `!admin users create-user <usuario>`. A senha fica escrita
nessa sala, que não é cifrada.

**Senha perdida:** o mesmo comando, com `users reset-password <usuario>`. Ele
encerra as sessões da conta.

## Backup

Prefixo `tuwunel-*` no borgmatic da VPS, às 03:00 ([`backup.md`](backup.md)),
monitor *Backup Matrix*. O Tuwunel para durante a cópia, para o banco e a mídia
saírem do mesmo instante. O archive leva as contas e as salas. Mensagem de sala
cifrada continua cifrada nele; toda sala nova nasce cifrada, menos a *Admin*
(ADR 0081). Restore: [`tuwunel-restore.md`](tuwunel-restore.md).

## Operação

**Mudar a configuração.** Edite `roles/tuwunel/templates/tuwunel.toml.j2` e
reaplique: o container é recriado quando o arquivo muda. Opção com nome errado
impede a subida, e o motivo está em `sudo docker logs tuwunel`.

**Atualizar o LiveKit.** Leia as [notas da versão](https://github.com/livekit/livekit/releases),
troque `tuwunel_livekit_image` em `roles/tuwunel/defaults/main.yml`, com o
digest, e repita o passo 1. Ele não guarda dados: voltar é desfazer a troca.

**Atualizar o Tuwunel.** Leia as [notas da versão](https://github.com/matrix-construct/tuwunel/releases),
faça um backup (passo 6) e pegue o digest:

```bash
docker buildx imagetools inspect ghcr.io/matrix-construct/tuwunel:v<versão> | grep -m1 Digest
```

Troque `tuwunel_image` em `inventory/group_vars/all/vars.yml` e repita o passo
1. O banco migra ao subir. Para voltar à versão anterior:

1. Desfaça a troca do `tuwunel_image` e repita o passo 1. A conferência pode
   falhar aqui, com a versão antiga sobre o banco já migrado: siga mesmo assim.
2. Restaure o archive de antes da atualização, pelo nome
   ([`tuwunel-restore.md`](tuwunel-restore.md)).

**Ligar a federação** é decisão nova (ADR 0078), não só trocar o `enable`.

## Limitações

- **Os avisos do Uptime Kuma e do investigador ficam no matrix.org** (ADR 0046
  e 0047): eles precisam chegar quando a VPS cai, e este servidor cai com ela.
- **Chamada em rede muito fechada:** quem só tem a porta 443 liberada não
  consegue áudio nem vídeo. Pediria um servidor TURN na 443, que é do Caddy.
- **Chamada só em aplicativo com MatrixRTC,** como o Element X. O formato antigo
  de chamada não funciona.
- **A notificação do celular passa por fora:** o servidor avisa o serviço de
  push do aplicativo, que fica sabendo que chegou algo, não o texto da sala
  cifrada.
- **Outra conta deste domínio num servidor novo não recupera esta:** trocar o
  `tuwunel_server_name` é começar do zero.
