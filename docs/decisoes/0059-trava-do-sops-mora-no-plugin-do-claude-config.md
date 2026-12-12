# 0059. A trava do sops mora no plugin do claude-config e vale no Codex

- **Status:** Aceita
- **Data:** 2026-12-12
- **Fonte:** claude-config #64

## Contexto

O ADR 0056 pôs a trava que barra o agente de decifrar o SOPS no `.claude/`
deste repo: uma regra `deny` e o hook `agente-nao-decifra.py`. Ficaram de
fora, como o próprio 0056 registra, as sessões do Claude Code abertas em
outros repos, que leem a mesma chave e os arquivos daqui por caminho
absoluto, e o Codex, que não lê o `.claude/`. A chave é da máquina, não do
repo: a regra deixou de ser específica do infra, e o ADR 0032 manda para o
`claude-config` o que não é.

Duas restrições pesaram:

- plugin do Claude Code não declara permissão: regra `deny` só vem dos
  `settings.json`, e o global não é versionado (cada máquina o reescreve);
- o `~/.codex/hooks.json` também tem a entrada do herdr, que o gerencia: não
  pode virar link para um arquivo do repo.

## Decisão

- **O hook e as regressões dele mudam para o plugin `nextlevelcode`**
  (`plugin/hooks/` do claude-config), registrados no Bash e nas ferramentas
  de arquivo (Read, Edit, Write, MultiEdit, NotebookEdit, Grep). O hook passou
  a olhar o caminho dessas ferramentas, no papel da `deny` de
  `Read(~/.config/sops/**)` que o plugin não pode declarar, e o conteúdo
  `AGE-SECRET-KEY` em comando e padrão de busca.
- **O Codex chama o mesmo script**, pela entrada que o `instalar.sh` do
  claude-config acrescenta no `~/.codex/hooks.json` (o resto do arquivo fica),
  e ganha regras de prefixo em `codex/rules/sops.rules`, ligadas em
  `~/.codex/rules/`. Confiar no hook pelo `/hooks` do Codex é passo manual,
  uma vez por máquina e de novo quando o comando mudar; vale para esse hook
  global e para o do `.codex/hooks.json` daqui (`AGENTS.md`).
- **Aqui fica a regra `deny`** do `.claude/settings.json`, como camada a
  mais no Claude Code. O `verificar.py` deixa de rodar as regressões, que
  agora rodam no claude-config, e passa a conferir que a `deny` continua no
  `settings.json` quando ele ou o próprio `verificar.py` mudam.
- **O `.codex/` deste repo entra no git** com dois ponteiros, sem cópias: o
  `hooks.json` chama o `.claude/hooks/grep-de-vazamento.sh`, e o
  `agents/revisor-infra.toml` manda o Codex ler o
  `.claude/agents/revisor-infra.md`. A importação automática que havia ali
  (novembro) copiava os dois e já tinha divergido.

## Alternativas descartadas

- **Manter uma cópia do hook aqui e outra no plugin:** as duas rodariam em
  toda sessão no infra, e caso novo de bloqueio teria de entrar nas duas
  tabelas de regressão. Uma acabaria atrás da outra.
- **Regra `deny` global, gravada pelo `instalar.sh` no `~/.claude/settings.json`:**
  o arquivo é da máquina (o claude-config não o versiona de propósito), e o
  hook já cobre o que a `deny` cobria, com mais casos.
- **Plugin do Codex para o hook:** a documentação do formato não diz onde
  ficam os hooks nem como achar a raiz do plugin. A entrada no `hooks.json`
  faz o mesmo com o que está documentado.

## Consequências

- A trava vale em toda sessão do Claude Code e do Codex nesta máquina, em
  qualquer repo, desde que o plugin esteja ativo e o `instalar.sh` tenha
  rodado (o `./instalar.sh status` confere os dois).
- Sem o plugin, sobra aqui só a `deny`, que casa pelo prefixo: `bash -c`,
  `env sops` e afins passam. O infra passa a depender do claude-config para
  a trava, como já dependia para o `proteger-branch-default`.
- As regressões não rodam mais na CI do infra; rodam à mão no claude-config
  (`python3 plugin/hooks/agente-nao-decifra_teste.py`), que não tem CI.
- O resto das consequências do 0056 continua: trava contra engano, não
  contra agente hostil.
