# Segredos de máquina: SOPS com age

O que o Ansible lê para configurar os serviços (senhas, tokens, chaves) fica
**no git e cifrado** com SOPS: no
`ansible/inventory/group_vars/all.sops.yaml` (ADR 0052) e, os mapas de
contas do Mailserver, no `ansible/vars/mailserver.sops.yaml` (ADR 0053). A
passphrase do state do OpenTofu mora no `terraform/state.sops.yaml`, lida
pelo `terraform/chave-do-state.sh` (`terraform/AGENTS.md`, "Estado"). O
Ansible Vault saiu de vez. O Vaultwarden continua para o que se digita:
senha de gente não entra aqui.

```
git (público)                              cada máquina
 ├─ .sops.yaml           chaves públicas    ~/.config/sops/age/keys.txt
 ├─ all.sops.yaml        nomes legíveis,     (a chave privada dela)
 ├─ mailserver.sops.yaml valores ENC[…]            │
 └─ state.sops.yaml             │                  │
                                └──► sops -d ◄─────┘
                                       │
                   ┌───────────────────┴──────────────────┐
     vars plugin community.sops.sops         chave-do-state.sh
     (e o segredos.yml do Mailserver)       (key_provider external)
                   │                                       │
            ansible-playbook                             tofu
```

- **Os nomes ficam legíveis**, os valores não: o diff do PR mostra *qual*
  segredo mudou, nunca o valor. Nome de variável não pode ter o nome da
  tailnet nem um IP Tailscale.
- **As variáveis guardam o prefixo da época do Ansible Vault** (`vault_*`),
  e o `vars.yml` e os `defaults` dos roles as expõem sem o prefixo
  (`docs/padrao-de-role.md`). Segredo novo segue o mesmo padrão.
- **Todo comando Ansible decifra o `all.sops.yaml`**, sem pedir senha: sem
  uma das chaves a execução para com `Failed to get the data key`. A CI não
  é afetada: o `verificar.py` roda o `--syntax-check` com um `ansible.cfg`
  vazio e o inventário `localhost,`, sem o `group_vars`.
- **O arquivo fica em `group_vars/all.sops.yaml`, fora da pasta `all/`.** O
  plugin do SOPS acha o arquivo com o nome do grupo; o `host_group_vars`, que
  lê tudo que é `.yaml` dentro de `all/`, não. Assim, numa máquina sem a
  coleção `community.sops`, a variável fica indefinida e o comando falha, em
  vez de o Ansible usar o texto `ENC[…]` como senha.
- **Os valores saem mascarados** (`$REDACTED$`) no `debug`, no `-v` e nas
  mensagens de erro (`register_values_as_secrets` no `ansible.cfg`). A máscara troca **qualquer trecho** igual a uma string do
  arquivo, sem tamanho mínimo, nomes de chave inclusive. Um valor curto e
  comum (`admin`, um nome de caixa de e-mail) apaga essa palavra de toda a
  saída e deixa o `--diff` ilegível. O que não é segredo (usuário, nome de
  caixa) fica fora do SOPS; os nomes das caixas do Mailserver, que são
  privados, ficam num arquivo à parte, sem máscara (abaixo). O nome da tailnet e os IPs Tailscale ficam,
  para não aparecerem no repo: por isso um `UNREACHABLE`, o `-vvv` do SSH e
  o `--diff` de arquivo que os contém mostram `$REDACTED$` no lugar do host.
  Só a saída muda; conexão, template e comparação usam o valor real. Para
  conferir um deles, compare com `assert` em vez de imprimir.
- **Agente não decifra.** A chave age abre o arquivo sem pedir nada, para
  qualquer processo deste usuário. Os comandos que mostram valor (`sops`,
  `sops -d`, `--extract`) são só seus; o agente usa o Ansible (que mascara)
  e o `grep` dos nomes. A regra `deny` do `.claude/settings.json` e o hook
  `agente-nao-decifra.py`, que mora no plugin `nextlevelcode` do
  claude-config e vale no Claude Code e no Codex, em qualquer repo, barram
  o `sops`, o `chave-do-state.sh`, o `age -d` e a leitura da chave (ADR 0056
  e 0059). É trava contra engano: o
  Ansible gravando um valor em arquivo, ou código que monta o nome do
  `sops` na hora, passam, e uma ferramenta que não chame o hook não tem a
  trava.
- **A trava do `verificar.py`** recusa um `*.sops.yaml` com valor em texto
  puro, inclusive linha ou comentário acrescentados à mão. Ela roda junto
  com a conferência de privacidade, em todo perfil: no hook do Claude Code,
  antes de cada commit e push, e na CI.

## Os mapas do Mailserver

Contas, aliases e hashes das caixas ficam no `ansible/vars/mailserver.sops.yaml`
(ADR 0053), por dois motivos:

- **O SOPS cifra valores, nunca chaves.** Nos mapas do Mailserver as chaves
  são os nomes das caixas (`contas: {<caixa>: <hash>}`), que são privados.
  Por isso cada mapa (`vault_mailserver_principal`, `vault_mailserver_contas`,
  `vault_mailserver_contas_adocao`) é **um texto YAML num valor só**, e o
  arquivo cifrado mostra só os três nomes.
- **Sem máscara.** Nomes curtos de caixa apagariam palavras comuns de toda a
  saída. O arquivo fica fora do `group_vars`, então o vars plugin não o lê:
  só os três playbooks do Mailserver, pelo `roles/mailserver/tasks/segredos.yml`,
  com `load_vars` sem `register_values_as_secrets`, que devolve os mapas com
  `from_yaml`. Toda task que usa esses valores leva `no_log`.

Para mudar uma conta ou um alias:

```bash
openssl passwd -6
sops ansible/vars/mailserver.sops.yaml
```

O `openssl` pede a senha e imprime o hash (`$6$…`). No editor, cada mapa é
um bloco de texto (`|`) com o mesmo YAML de sempre: acrescente a caixa e o
hash dentro dele, mantendo a indentação. Confira com o `--check --diff` do
`playbooks/mailserver.yml` (`ansible/docs/mailserver.md`): ele valida nomes,
destinos dos aliases e formato dos hashes antes de tocar na VPS.

## As chaves

Chaves age pós-quânticas (`age1pq1…`, o padrão do `age-keygen` desde
a versão 1.4). **Qualquer uma abre tudo.** As públicas estão no
[`.sops.yaml`](../.sops.yaml), com o nome de cada uma:

| Chave | Privada em |
|---|---|
| uma por máquina de operação | `~/.config/sops/age/keys.txt` da máquina |
| backup | em máquina nenhuma: só no cofre offline de [`fora-da-infra.md`](fora-da-infra.md) |

Para saber qual pública é de qual máquina, compare com `age-keygen -y
~/.config/sops/age/keys.txt` rodado nela.

As das máquinas não precisam de cópia: perder uma máquina é tirar a pública
dela do `.sops.yaml` (abaixo). A de backup segue a regra de
[`fora-da-infra.md`](fora-da-infra.md): duas cópias fora da infra, e
nenhuma no Vaultwarden, que é infra.

### Preparar uma máquina

Passo manual: a chave privada é gerada e guardada por você; ela não passa
pelo agente nem pelo git.

1. Pacotes:

   ```bash
   sudo pacman -S --needed sops age
   ```

2. A chave. Numa máquina que já está no `.sops.yaml`, ela já existe. Numa
   máquina nova, há dois caminhos:
   - **Rápido (dia ruim):** salve a chave de backup do cofre offline como a
     chave da máquina:

     ```bash
     install -d -m 700 ~/.config/sops/age
     install -m 600 /tmp/backup.txt ~/.config/sops/age/keys.txt && shred -u /tmp/backup.txt
     ```

     É provisório: a chave de backup não deve morar numa máquina. Assim que
     der, faça o caminho definitivo, que substitui este `keys.txt`.

   - **Definitivo:** gere uma chave própria e acrescente a pública no
     `.sops.yaml` ("Trocar quem abre", abaixo), a partir de uma máquina que
     já abre:

     ```bash
     install -d -m 700 ~/.config/sops/age
     age-keygen -o ~/.config/sops/age/keys.txt
     age-keygen -y ~/.config/sops/age/keys.txt
     ```

     Se o `keys.txt` é a de backup (caminho rápido), o `age-keygen -o` não
     o sobrescreve. Gere a nova noutro arquivo, acrescente a pública e rode
     o `updatekeys`, que ainda abre com a de backup, e só então troque:

     ```bash
     age-keygen -o ~/.config/sops/age/nova.txt
     age-keygen -y ~/.config/sops/age/nova.txt
     # .sops.yaml + sops updatekeys ("Trocar quem abre")
     shred -u ~/.config/sops/age/keys.txt && mv ~/.config/sops/age/nova.txt ~/.config/sops/age/keys.txt
     ```

     O último comando imprime só a pública (`age1pq1…`), que é a que vai
     para o `.sops.yaml`.

Confira, de dentro do clone:

```bash
for f in ansible/inventory/group_vars/all.sops.yaml ansible/vars/mailserver.sops.yaml terraform/state.sops.yaml; do sops -d "$f" > /dev/null && echo "abre: $f"; done
```

### Conferir a cópia da chave de backup

Passo manual: o cofre offline pede a senha mestra. Salve a chave de backup
em `/tmp/backup.txt` e compare a pública dela com a linha logo abaixo do comentário
`# backup` no `.sops.yaml` (não com qualquer uma da lista):

```bash
[ "$(age-keygen -y /tmp/backup.txt)" = "$(awk '/^ +# backup/ {getline; print $2}' .sops.yaml)" ] && echo confere; shred -u /tmp/backup.txt
```

## Acrescentar um segredo

Passo manual: o valor é seu e entra pelo editor do `sops`, nunca pelo chat
ou por argumento de comando. De dentro de `ansible/`.

1. Grave a variável com o prefixo `vault_` (`vault_<serviço>_<segredo>`):

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

2. Exponha-a no role sem o prefixo, como manda o
   [padrão de role](../ansible/docs/padrao-de-role.md):
   `<serviço>_<segredo>: "{{ vault_<serviço>_<segredo> }}"`.

3. Rode o playbook do serviço em `--check --diff`:

   ```bash
   ansible-playbook playbooks/<serviço>.yml --limit <host> --check --diff
   ```

   Confira: o diff mostra o arquivo que usa o segredo, com o valor como
   `$REDACTED$`.

4. Registre a variável no
   [catálogo](../ansible/vars/segredos.example.yml), com o que ela é e como
   gerar. Nada lê o catálogo: ele é o que diz, numa máquina nova ou num
   segredo trocado, de onde vem cada valor.

5. Commit do `all.sops.yaml`, do role e do catálogo, no fluxo de sempre (branch, PR).
   Antes do push, de dentro do clone:

   ```bash
   python3 verificar.py privacidade origin/main HEAD
   ```

   Confira: sai sem mensagem. Fora do Claude Code e do Codex (com o hook
   confiado, `AGENTS.md`) não há hook, e a CI só roda depois do push, com o
   arquivo já publicado.

**Exceção:** um playbook que roda com `-i localhost,` não passa pelo
`group_vars`, então o vars plugin não lê o SOPS. Ele carrega o
`all.sops.yaml` por conta própria, com `community.sops.load_vars` e
`register_values_as_secrets`, como o `playbooks/forgejo-repositorios.yml`.

## Ver ou mudar um segredo

```bash
sops ansible/inventory/group_vars/all.sops.yaml
```

Abre o arquivo decifrado no `$EDITOR` e cifra de novo ao salvar. Para ler
uma variável só (imprime o valor na tela, por isso é só seu, nunca do
agente):

```bash
sops -d --extract '["vault_<nome>"]' ansible/inventory/group_vars/all.sops.yaml
```

## Trocar quem abre

Máquina nova, máquina perdida ou chave trocada: edite a lista do
`.sops.yaml` e recifre cada arquivo, a partir de uma máquina que já abre:

```bash
for f in ansible/inventory/group_vars/all.sops.yaml ansible/vars/mailserver.sops.yaml terraform/state.sops.yaml; do sops updatekeys -y "$f"; done
```

Confira: `grep -c 'recipient: age1pq1' <arquivo>` dá, nos três, o número de chaves da lista.

**Chave perdida ou vazada não se resolve só com o `updatekeys`.** O
histórico do git guarda as versões antigas do arquivo, que a chave antiga
continua abrindo. Se a chave pode estar com outra pessoa, troque os
**segredos** que estavam no arquivo (tokens, senhas), não só a lista.

## No dia ruim

Para o Ansible ter os segredos basta **um clone do repo e uma das
chaves**. Nenhum serviço precisa estar no ar: nem o Vaultwarden, nem o
Forgejo (qualquer clone local serve, e o Nextcloud devolve o `~/Work`).
Sem máquina de operação nenhuma, vale a chave de backup do cofre offline
("Preparar uma máquina", caminho rápido).
