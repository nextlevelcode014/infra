# AGENTS.md

Infra da NextLevelCode em duas partes, cada uma com o seu `AGENTS.md`:

- `terraform/`: **cria** máquinas (LXCs do Proxmox, VPS da Hetzner).
- `ansible/`: **configura** o que roda dentro delas.

Leia o `AGENTS.md` da parte em que vai mexer. Os comandos rodam **de dentro
do diretório**: o `ansible.cfg` e o inventário usam caminhos relativos
(`../terraform` é o state que vira o grupo `lxc`), e o Terraform tem dois
root modules (`terraform/` e `terraform/hetzner/`).

**O repo é público.** Segredo do Ansible vai no
`ansible/inventory/group_vars/all.sops.yaml`, cifrado com SOPS
([`docs/segredos.md`](docs/segredos.md), ADR 0052); os mapas do Mailserver
vão no `ansible/vars/mailserver.sops.yaml` (ADR 0053). Os do Terraform vão no `terraform.tfvars`, fora do git.
Valor de segredo nunca entra em texto puro, nem no chat: quem grava é o
`sops`. A chave age abre o SOPS sem pedir senha,
então o agente não roda `sops`, `sops -d` nem `--extract`, que mostram o
valor. A regra `deny` do `.claude/settings.json` e o hook
`agente-nao-decifra.py` do plugin `nextlevelcode` (claude-config, que também
o liga no Codex) barram essas chamadas e a leitura da chave (ADR 0056 e
0059); sem o plugin, e para o que o hook não reconhece, vale a regra.
Nome da tailnet e IP Tailscale
também não aparecem em texto puro: no código entram por variável, e nos docs por placeholder
(`<tailnet>.ts.net`, `<ts_ip>`, `<proxmox_host>`). IP da LAN pode aparecer.
Os únicos aceitos são os placeholders e os endereços genéricos do Tailscale
(`100.64.0.0/10`, `100.127.255.255`, `100.100.100.100`). No Claude Code e
no Codex, o hook do projeto (`.claude/hooks/grep-de-vazamento.sh`, que o
`.codex/hooks.json` também chama) recusa `git commit` e `git push` com valor
real, usando a mesma regra da CI. O Codex só roda hook que você confiou: uma
vez por máquina, e de novo quando o `.codex/hooks.json` mudar, abra uma
sessão nova do Codex no infra, rode `/hooks` e confie no
`grep-de-vazamento`. Não dá para roteirizar: a confiança é dada na
interface do Codex. Fora desses dois, ou sem a confiança, confira antes de
commitar, com `python3 verificar.py privacidade HEAD`, e antes do push, com
`python3 verificar.py privacidade origin/main HEAD`, que lê também as mensagens.

**Opsec é o estilo do que se publica aqui** (ADR 0065). Além do segredo,
só entra o que serve a quem lê. O porquê técnico fica (ADR, comentário,
armadilha: o mecanismo e a correção); sai a narrativa (o que aconteceu,
quando, com qual host). Fica de fora, mesmo sem segredo: incidente e
vazamento, inclusive o que foi exposto e se ainda vale; inventário e
especificação além do que o código declara; a cadeia de hospedagem e
publicação; a defesa de um host específico e as falhas dela; e motivo ou
plano pessoal. A evidência do PR (`docs/fluxo-de-mudanca.md`) entra na forma
genérica: classe do risco, o que não foi comprovado, versões. O detalhe que
serviria a um atacante, e a pendência que é uma falha de defesa, vão para
uma issue no `ops`, que é privado. O PR pode citá-la. Vale para
o texto novo; o que já existe é limpo por PR, e num ADR aceito a limpeza
tira só a narrativa, sem mudar a decisão.

Mudança que toca as duas partes (container novo e a config dele) vai num PR
só.

**Decisões ficam em `docs/decisoes/`** (ADR). Antes de desfazer algo que
parece estranho, procure lá. Decisão nova que não é óbvia pelo código (o que
se descartou, uma regra para o que vier depois) leva um ADR no mesmo PR; ADR
aceito não se reescreve, é substituído (`docs/decisoes/README.md`).

## Preferência de configuração

Priorize arquivos versionados e aplicação pelo Ansible para gerenciar a infra.
Interfaces gráficas ficam para exceções documentadas. Uma API pode ser o
mecanismo de aplicação, mas os valores desejados devem estar no código;
segredos continuam fora do Git.

## Documentação e revisão

- Os critérios para usar `grill-me`, `engineering:debug` e
  `engineering:code-review` estão em
  [Uso das skills](docs/fluxo-de-mudanca.md#uso-das-skills). Carregue apenas
  a skill pertinente; as instruções do projeto continuam sendo a referência.
- Siga o [fluxo de mudança e contrato de evidências](docs/fluxo-de-mudanca.md):
  classifique as verificações pelo efeito, identifique o código testado e
  registre resultados e limites no PR. O merge é manual, feito pelo responsável.
- Depois do commit e antes do push, se a mudança não for só documental,
  rode `git fetch origin`, salve `git diff origin/main...HEAD` num
  arquivo temporário e chame o agente `revisor-infra` (`.claude/agents/`;
  no Codex e no OpenCode, os ponteiros em `.codex/agents/` e
  `.opencode/agents/`) com o caminho, os SHAs e a intenção da mudança. Antes do commit o diff
  sai vazio, porque a mudança ainda não está no `HEAD`. Ele só aconselha:
  decida cada achado e registre no PR o achado e o que foi feito com ele.
  Só documental é quando todo arquivo alterado é `.md` fora de `.claude/`,
  de `.opencode/` e dos `files/` e `templates/` dos roles, e nenhum é `AGENTS.md` ou
  `CLAUDE.md`: esses Markdown são instrução para um agente (o Claude Code,
  ou o investigador, que recebe o `prompt.md`) e mudam o que ele faz.
- Mantenha nos guias as regras e os procedimentos reutilizáveis. Registre
  contexto da mudança, escolhas e resultados de testes no PR. Use ADRs
  para decisões duradouras.
- Antes de editar, explique a proposta e como vai verificá-la. Durante o
  trabalho, sinalize escolhas e mudanças de rumo relevantes. Na entrega,
  indique o que foi verificado e o que ainda depende de ação.
