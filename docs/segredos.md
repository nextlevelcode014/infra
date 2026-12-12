# Segredos de máquina: SOPS com age

O que o Ansible lê para configurar os serviços (senhas, tokens, chaves) está
migrando do `vault.yml`, que fica fora do git, para o
`ansible/inventory/group_vars/all.sops.yaml`, que fica **no git e
cifrado** (ADR 0052). O Vaultwarden continua para o que se digita: senha de
gente não entra aqui.

```
git (público)                              cada máquina
 ├─ .sops.yaml           chaves públicas    ~/.config/sops/age/keys.txt
 └─ all.sops.yaml        nomes legíveis,     (a chave privada dela)
                         valores ENC[…]            │
                                │                  │
                                └──► sops -d ◄─────┘
                                       │
                          vars plugin community.sops.sops
                                       │
                                  ansible-playbook
```

- **Os nomes ficam legíveis**, os valores não: o diff do PR mostra *qual*
  segredo mudou, nunca o valor. Nome de variável não pode ter o nome da
  tailnet nem um IP Tailscale.
- **As variáveis têm o mesmo nome que tinham no vault** (`vault_*`). O
  `vars.yml` e os `defaults` dos roles não mudam.
- **O SOPS ganha do vault.** Com a mesma variável nos dois, vale a do SOPS (a
  ordem de `vars_plugins_enabled` no `ansible.cfg`). É isso que deixa
  migrar um segredo e conferir antes de apagá-lo do vault.
- **Todo comando Ansible decifra o arquivo**, como faz hoje com o vault: sem
  uma das chaves a execução para com `Failed to get the data key`. A CI não
  é afetada: o `verificar.py` roda o `--syntax-check` com um `ansible.cfg`
  vazio e o inventário `localhost,`, sem o `group_vars`.
- **O arquivo fica em `group_vars/all.sops.yaml`, fora da pasta `all/`.** O
  plugin do SOPS acha o arquivo com o nome do grupo; o `host_group_vars`, que
  lê tudo que é `.yaml` dentro de `all/`, não. Assim, numa máquina sem a
  coleção `community.sops`, a variável fica indefinida e o comando falha, em
  vez de o Ansible usar o texto `ENC[…]` como senha.
- **Os valores saem mascarados** (`$REDACTED$`) no `debug`, no `-v` e nas
  mensagens de erro, como os do vault (`register_values_as_secrets` no
  `ansible.cfg`). A máscara troca **qualquer trecho** igual a uma string do
  arquivo, sem tamanho mínimo, nomes de chave inclusive. Um valor curto e
  comum (`admin`, um nome de caixa de e-mail) apaga essa palavra de toda a
  saída e deixa o `--diff` ilegível. O que não é segredo (usuário, nome de
  caixa) fica fora do SOPS. O nome da tailnet e os IPs Tailscale ficam,
  para não aparecerem no repo: por isso um `UNREACHABLE`, o `-vvv` do SSH e
  o `--diff` de arquivo que os contém mostram `$REDACTED$` no lugar do host.
  Só a saída muda; conexão, template e comparação usam o valor real. Para
  conferir um deles, compare com `assert` em vez de imprimir.
- **Agente não decifra.** A chave age abre o arquivo sem pedir nada, para
  qualquer processo deste usuário. Os comandos que mostram valor (`sops`,
  `sops -d`, `--extract`) são só seus; o agente usa o
  `mover-para-sops.py`, o Ansible (que mascara) e o `grep` dos nomes.
- **A trava do `verificar.py`** recusa um `*.sops.yaml` com valor em texto
  puro, inclusive linha ou comentário acrescentados à mão. Ela roda junto
  com a conferência de privacidade, em todo perfil: no hook do Claude Code,
  antes de cada commit e push, e na CI.

Enquanto o `vault.yml` existir, a senha do vault continua sendo pedida
(`--ask-vault-pass`). Ela some quando o último segredo sair de lá.

**Mapa com chaves legíveis não vai ao SOPS como está.** A máscara pega as
chaves de mapa também: os mapas do Mailserver (`vault_mailserver_*`)
esconderiam palavras como `contas`, `aliases` e os nomes das caixas em toda
a saída. Antes de mover, a estrutura (que não é segredo) sai do mapa, e só
os valores secretos vão ao SOPS, como variáveis simples.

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
sops -d ansible/inventory/group_vars/all.sops.yaml > /dev/null && echo abre
```

### Conferir a cópia da chave de backup

Passo manual: o cofre offline pede a senha mestra. Salve a chave de backup
em `/tmp/backup.txt` e compare a pública dela com a linha logo abaixo do comentário
`# backup` no `.sops.yaml` (não com qualquer uma da lista):

```bash
[ "$(age-keygen -y /tmp/backup.txt)" = "$(awk '/^ +# backup/ {getline; print $2}' .sops.yaml)" ] && echo confere; shred -u /tmp/backup.txt
```

## Mover um segredo do vault

Passo manual: o `ansible-vault` pede a senha do vault. Um serviço por vez,
de dentro de `ansible/`.

**Exceção:** um playbook que roda com `-i localhost,` não passa pelo
`group_vars`, então o vars plugin não lê o SOPS. Ele carrega o
`all.sops.yaml` por conta própria, com `community.sops.load_vars` e
`register_values_as_secrets`, como o `playbooks/forgejo-repositorios.yml`.

1. Copie as variáveis do serviço. O script não mostra valor nenhum:

   ```bash
   ./mover-para-sops.py vault_<nome> [vault_<outro> ...]
   ```

   Confira: cada variável sai como `copiada` e depois `conferida`. O script
   decifra o arquivo SOPS na memória e compara com o vault, sem mostrar
   valor; um `DIFERENTE` para tudo, e nada sai do vault. Para comparar de
   novo sem copiar: `./mover-para-sops.py --conferir vault_<nome> ...`.

2. Rode o playbook do serviço em `--check --diff`. Como o SOPS ganha do
   vault, ele já usa o valor copiado:

   ```bash
   ansible-playbook playbooks/<serviço>.yml --ask-vault-pass --limit <host> --check --diff
   ```

   Confira: `changed=0` no host. Um diff no arquivo que usa o segredo quer
   dizer que a cópia saiu diferente: pare e confira antes de aplicar.

3. Apague as variáveis do `vault.yml` (`ansible-vault edit
   inventory/group_vars/all/vault.yml`) e atualize a cópia dele fora da
   infra ([`fora-da-infra.md`](fora-da-infra.md), "Quando refazer").

4. No guia do serviço (`ansible/docs/<serviço>.md`), troque "vault" por
   SOPS onde ele fala da variável. Com o SOPS ganhando do vault, quem
   seguir o guia antigo e editar o `vault.yml` muda um valor que ninguém lê.

5. No `vault.yml.example`, troque a variável pela nota
   `# Mora no all.sops.yaml (ADR 0052): vault_<nome>.`, mantendo o
   comentário que diz o que ela é e como gerar.

6. Commit do `all.sops.yaml`, do guia e do `vault.yml.example`, no fluxo de
   sempre (branch, PR). Antes do push, de dentro do clone:

   ```bash
   python3 verificar.py privacidade origin/main HEAD
   ```

   Confira: sai sem mensagem. Fora do Claude Code não há hook, e a CI só
   roda depois do push, com o arquivo já publicado.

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
sops updatekeys -y ansible/inventory/group_vars/all.sops.yaml
```

Confira: `grep -c 'recipient: age1pq1' ansible/inventory/group_vars/all.sops.yaml` dá o número de chaves da lista.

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
