# 0052. Segredos de máquina no SOPS com age, versionados e cifrados

- **Status:** Aceita, complementada pela 0056
- **Data:** 2026-12-11
- **Fonte:** #194 (comentário 3366), que substituiu o plano original do issue

## Contexto

Os segredos do Ansible moram no `vault.yml`, cifrado pelo Ansible Vault e
fora do git. Isso tem três custos (#194):

- **Não sincroniza.** Cada máquina de operação precisa da própria cópia,
  mantida à mão, mais a cópia fora da infra.
- **Todo comando pede a senha do vault**, mesmo os que não usam segredo,
  porque o Ansible carrega o `group_vars/all/` inteiro.
- **Senha em arquivo.** Automatizar pede o `vault_password_file` em disco.

O plano original do #194 era ler cada segredo do Vaultwarden na hora do uso,
pelo lookup `community.general.bitwarden`. Ele esbarrava no dia ruim: o
Vaultwarden roda num LXC que o próprio Ansible configura e restaura, então o
restore dele precisaria dos segredos guardados nele. E o `bw` logado deixa o
cofre inteiro cifrado em disco, o que pedia separar o Bitwarden pessoal do
de projetos antes de começar.

## Decisão

Segredo de **máquina** (o que o Ansible, o OpenTofu ou um processo lê) vai
para o **SOPS com age**. Segredo de **gente** (o que se digita) fica no
Vaultwarden.

- Um arquivo `ansible/inventory/group_vars/all.sops.yaml` **no
  git**, com cada valor cifrado e os nomes legíveis. As variáveis mantêm o
  nome que tinham no vault (`vault_*`), e o `vars.yml` e os roles não mudam.
  Ele fica ao lado da pasta `group_vars/all/`, não dentro: o
  `host_group_vars` lê todo `.yaml` de dentro dela e, sem o plugin do SOPS,
  entregaria o texto `ENC[…]` como valor, em silêncio. Com o arquivo fora,
  só o plugin do SOPS o lê, e na falta dele a variável fica indefinida e o
  comando falha.
- O `.sops.yaml` da raiz lista as chaves age, e qualquer uma abre: uma por
  máquina de operação e uma de **backup**, que não mora em máquina nenhuma,
  só com as cópias de `fora-da-infra.md`. As chaves são pós-quânticas
  (ML-KEM-768 + X25519), o padrão do `age-keygen` 1.4; o `sops` 3.13 as
  aceita.
- O Ansible lê pelo **vars plugin** `community.sops.sops`, que já vem no
  pacote `ansible`. No `vars_plugins_enabled` ele vem depois do
  `host_group_vars`, então ganha do `vault.yml` quando a mesma variável está
  nos dois: dá para copiar um segredo, conferir com `--check --diff` e só
  então apagá-lo do vault. Com `register_values_as_secrets`, os valores saem
  mascarados (`$REDACTED$`) como os do vault; sem a opção, o plugin os
  deixaria em texto puro no `debug` e nas mensagens de erro.
- O `verificar.py` recusa um `*.sops.yaml` com valor fora da cifra, na
  conferência de privacidade, que roda no hook do Claude Code e em todo
  perfil, CI inclusive.
- A migração é **por serviço**, com o `mover-para-sops.py`, que copia do
  vault para o SOPS sem mostrar o valor. O piloto é o
  `vault_searxng_secret_key`. O `vault.yml` encolhe até acabar, e com ele a
  senha do vault.

Regra para o que vier: **segredo novo do Ansible vai direto para o SOPS**.
Nome de variável no arquivo SOPS segue a regra do repo público: nada de
nome da tailnet nem IP Tailscale no nome (o valor pode, cifrado).

## Alternativas descartadas

- **Lookup do Vaultwarden (`community.general.bitwarden`), o plano original
  do #194:** resolve a sincronia e a senha a cada comando, mas cria uma
  dependência circular no restore do próprio Vaultwarden, e cada lookup abre
  um processo `bw`, lento com muitas variáveis em muitos hosts.
- **Lookup do SOPS por variável (`community.sops.sops`):** só decifra quando
  uma task usa a variável, mas abre um `sops` por variável e obriga a
  reescrever cada linha do `vars.yml`. O ganho dele (CI sem chave) o vars
  plugin já tem: o `verificar.py` roda com `ansible.cfg` vazio e inventário
  `localhost,`, sem carregar o `group_vars`.
- **`vault.yml` no git, como está:** cifrado, mas o Ansible Vault cifra o
  arquivo inteiro. O diff do PR não diz qual segredo mudou, e a chave é uma
  senha, que se digita ou fica em arquivo do mesmo jeito.
- **OpenBao/HashiCorp Vault ou Infisical:** um servidor a mais para manter,
  com o mesmo problema do dia ruim do Vaultwarden.
- **Arquivo por serviço:** o diff fica igualmente claro com os nomes
  legíveis, e um arquivo só é um `sops` a menos para lembrar. Separar vira
  motivo se algum dia um serviço precisar de outro grupo de chaves.

## Consequências

- O `vault.yml` deixa de precisar de cópia por máquina à medida que encolhe.
  Os segredos vão com o clone, e o histórico de cada um fica no git.
- **No dia ruim**, basta um clone (qualquer um) e uma das chaves:
  nenhum serviço precisa estar no ar.
- **Toda máquina de operação precisa de `sops`, `age` e uma chave.** Sem a
  chave, todo comando Ansible para (`Failed to get the data key`), não só os
  que usam segredo, do mesmo jeito que o vault faz hoje.
- A chave privada é um arquivo em disco, em `~/.config/sops/age/`, fora do
  `~/Work` que o Nextcloud sincroniza. Protegê-la com
  `age-plugin-yubikey` fica para depois.
- **Qualquer processo deste usuário decifra os segredos sem ninguém digitar
  nada**: uma sessão de agente, em qualquer repo, ou uma dependência
  comprometida. Com o vault, o agente só decifrava com a senha que eu
  entregava por arquivo temporário, a cada sessão. A regra passa a ser
  escrita (`AGENTS.md`, `docs/segredos.md`): o agente não roda comando que
  mostra valor (`sops`, `sops -d`, `--extract`); o mascaramento cobre o
  Ansible, não o `sops`. A trava técnica disso (chave com senha ou YubiKey,
  ou uma regra de permissão) fica para o #195.
- O repo público mostra **quais** segredos existem e **quando** mudaram.
  Uma chave vazada abre também as versões antigas do arquivo no histórico:
  a resposta é trocar os segredos, não só a lista de chaves.
- Enquanto a migração não acaba, os dois convivem: o `--ask-vault-pass`
  continua em todo comando.
- Fica para depois, no #194: levar a passphrase do state do OpenTofu
  (`~/.config/opentofu/infra-state`) para o SOPS, por um
  `key_provider "external"` que chama `sops -d`.
