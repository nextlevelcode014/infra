# 0056. O agente é barrado de decifrar o SOPS por regra `deny` e hook, sem trancar a chave

- **Status:** Aceita, complementada pela 0058, substituída em parte pela 0059 (lugar do hook e das regressões)
- **Data:** 2026-12-12
- **Fonte:** #195

## Contexto

A chave age em `~/.config/sops/age/keys.txt` não tem senha: qualquer
processo do usuário decifra os três `*.sops.yaml` sem pedir nada, uma
sessão de agente inclusive (ADR 0052, "Consequências"). O Ansible mascara os
valores (`register_values_as_secrets`); o `sops` não. Até aqui, a proteção
era só a regra escrita no `AGENTS.md` e no `docs/segredos.md`.

O agente também decifra de forma legítima, e precisa continuar: o
`ansible-playbook` (pelo vars plugin `community.sops.sops`) e o `tofu`
(pelo `terraform/chave-do-state.sh`, ADR 0055) chamam o `sops` por baixo.
Toda opção que tranca a chave tranca esses dois junto.

## Decisão

Duas camadas no `.claude/` do repo (ADR 0032), só para o Claude Code:

- **Regra `deny`** no `.claude/settings.json`: `sops` (pelo nome e por
  `/usr/bin/sops`), `age -d`/`--decrypt`, e as ferramentas Read e Edit na
  pasta `~/.config/sops/`. A Read cobre também o Grep e o Glob.
- **Hook PreToolUse** `.claude/hooks/agente-nao-decifra.py`, que lê o
  comando com `shlex` e recusa: qualquer chamada do `sops` ou do
  `terraform/chave-do-state.sh` em posição de comando (caminho completo;
  depois de `;`, `|`, quebra de linha ou palavra do shell como `do` e
  `then`; atrás de `env`, `sudo`, `timeout`, `xargs`, `find -exec`,
  `watch`, `source`…; dentro de `bash -c`, `eval`, `$(…)`, crase, alias do
  git, `ansible -a`, heredoc que não seja para `cat`, `tee`, `git` ou `gt`,
  ou texto mandado a um shell pelo pipe); o `sops` como argv de one-liner
  (`["sops", …]`, `system("sops …")`); `age -d`; e todo comando que cite a
  chave (`.config/sops`, `sops/age`, `SOPS_AGE_*`), menos a mensagem do
  `git commit`/`tag` e o corpo do `gt pr`/`issue`. O que o shell não
  executa continua livre: buscar o nome (`grep -rn 'sops -d' docs/`), aspas
  simples, mensagem de commit e heredoc de texto, como o corpo do
  `gt pr create -F -`.

Nenhum uso do `sops` fica com o agente, nem `--encrypt` ou `updatekeys`:
gravar, ver e recifrar segredo são passos do usuário (`docs/segredos.md`).
As regressões do hook estão no `.claude/hooks/agente-nao-decifra_teste.py`,
e o `verificar.py` as roda quando algo em `.claude/hooks/` muda, na CI
inclusive. Uma falha do próprio hook libera o comando, como no
`grep-de-vazamento.sh`; a regra `deny` continua valendo nesse caso.

É uma trava contra **engano**, não contra um agente hostil. Esse é o risco
que se aceita aqui, em troca de o agente continuar rodando Ansible e
OpenTofu sem ninguém digitar nada.

## Alternativas descartadas

- **Só a regra `deny`:** casa pelo prefixo do comando. Passam `bash -c "sops
  -d …"`, `env sops`, `xargs sops`, `cat` na chave e o argv de um one-liner.
- **Senha na chave age (`age -p`, com `SOPS_AGE_KEY_CMD`):** barra qualquer
  processo, mas todo comando Ansible e OpenTofu volta a pedir a senha, que
  era um dos problemas do vault (ADR 0052), e o agente, sem TTY, deixa de
  rodá-los.
- **`age-plugin-yubikey`:** barra também o roubo do arquivo da chave, mas é
  dependência e hardware novos, um toque por decifração, e a mesma perda
  para o agente. Continua sendo o caminho se a ameaça passar a ser uma
  dependência comprometida, não um engano.
- **Sandbox do Claude Code com `denyRead` na pasta da chave:** o kernel
  barraria até o `python -c`, mas todo `ansible-playbook` e `tofu` passaria
  a pedir `dangerouslyDisableSandbox`, aprovado a cada comando, e a sandbox
  muda rede e escrita de todo Bash do repo.

## Consequências

- O agente continua rodando `ansible-playbook`, `ansible-inventory` e `tofu`,
  que decifram por baixo: o `debug` e o `ansible-inventory --host` saem com
  `$REDACTED$` (conferido com um arquivo falso no #195).
- **O que continua passando**, e por isso a regra escrita fica:
  - o Ansible gravando o valor num arquivo que depois se lê
    (`ansible localhost -m copy -a 'content={{ vault_x }} dest=…'` e
    `cat`): conferido, sai o valor em claro;
  - o Ansible rodando outros módulos com o valor (`-m shell -a 'echo
    {{ vault_x }}'`, `-m template`);
  - código que monta o nome do binário ou o caminho da chave em tempo de
    execução (`python -c` com `"so" + "ps"`), ou um script gravado em
    arquivo e depois rodado (`cat > x.sh <<'EOF'` e `bash x.sh`);
  - executores de string que o hook não abre: `git -c core.pager=…`,
    `git rebase -x`, `git bisect run`, `git submodule foreach`, `trap`, um
    `textconv` do git que chame o `sops`, e os wrappers que ele não separa
    das opções (`bwrap`, `systemd-run`…), onde só barra o binário pelo nome;
  - outros agentes (Codex) e sessões do Claude Code em outros repos: a
    trava é do `.claude/` deste repo. Levá-la ao `claude-config` e ao
    `~/.codex/rules` é outra mudança, noutro repo;
  - um processo comprometido do usuário, que lê a chave direto.
- **Falsos positivos aceitos**, todos com saída pela ferramenta Grep ou por
  arquivo com `-F`: busca que cite a chave (`grep -rn SOPS_AGE_`), o
  `age-keygen -y` na chave (que só imprime a pública: é passo do usuário),
  `bash -n terraform/chave-do-state.sh`, e ler os metadados `sops:` de um
  arquivo cifrado por `jq`/`python` com a palavra entre aspas.
- Sessão do Claude Code aberta antes do merge só carrega a trava depois de
  reiniciada: o hook e a regra são lidos do `.claude/settings.json`.
- Caso novo de bloqueio ou de liberação entra na tabela das regressões,
  no mesmo PR que muda o hook.
