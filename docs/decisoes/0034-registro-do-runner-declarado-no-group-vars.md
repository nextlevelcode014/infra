# 0034. Os registros do runner ficam declarados no group_vars, não em `-e`

- **Status:** Aceita
- **Data:** 2026-12-03

## Contexto

O role `forgejo_runner` começa com `forgejo_runner_ativar: false`, e a
ativação do registro do `infra` vinha só por `-e` (`forgejo_runner_ativar`,
`forgejo_runner_uuid`, `forgejo_runner_imagem`). Reaplicar o
`forgejo-runner.yml` sem esses três **parava e desabilitava** o runner. Isso
virou armadilha quando o playbook passou a ser reaplicado por outros motivos:
o guest agent e a segurança automática do ADR 0033. O UUID e a imagem
tinham que ser copiados do `/etc/forgejo-runner/runner.yml` da VM a cada
vez, e a imagem em produção não aparecia em lugar nenhum do repo.

O registro do `lab` funcionava de outro jeito: UUID e token no vault, e
`forgejo_runner_lab_ativar` ligado pela presença de qualquer um dos dois. O
UUID, que não é segredo, ficava ilegível no vault, e o lab ligava sem que
nada no repo dissesse isso.

## Decisão

Os dois registros seguem o mesmo padrão em
`ansible/inventory/group_vars/forgejo_runners/vars.yml`: ativação explícita
(`forgejo_runner_ativar`, `forgejo_runner_lab_ativar`), UUID
(`forgejo_runner_uuid`, `forgejo_runner_lab_uuid`) e a imagem comum
(`forgejo_runner_imagem`, `imagem@sha256:digest`). UUID e digest são
públicos; no vault ficam só os tokens (`vault_forgejo_runner_token`,
`vault_forgejo_runner_lab_token`). Ligar, desligar ou trocar a imagem é um
PR. Os `-e forgejo_runner_ativar=false` e `-e forgejo_runner_lab_ativar=false`
continuam servindo para desligar uma vez, sem mudar o repo.

Continua valendo o ADR 0027: provisionamento e registro são operações
separadas (o registro é feito no painel do Forgejo, e o token entra no vault à
parte), e a VM não recebe nada além do que recebia.

## Alternativas descartadas

- **Manter o `-e`:** o ato explícito não deixava rastro, e um esquecimento
  derrubava o CI sem aviso. O PR é tão explícito quanto o `-e` e fica no
  histórico.
- **UUID e imagem no vault, como o lab fazia:** nenhum dos dois é segredo.
  No vault, a imagem em produção e o registro ligado ficariam ilegíveis para
  quem revisa o PR que os troca.
- **Ativação do lab pela presença das variáveis no vault:** um token
  esquecido no vault mantinha o lab ligado sem nada no repo dizer isso.
- **Ler os valores da VM em cada execução:** o repo deixaria de ser a fonte
  do estado desejado (`AGENTS.md`, "Preferência de configuração").

## Consequências

- O role mantém `false` como padrão nos dois, mas o `group_vars` declara
  `true`. Numa VM nova ou reconstruída, o primeiro `forgejo-runner.yml` leva
  `-e forgejo_runner_ativar=false -e forgejo_runner_lab_ativar=false`, para
  o runner não aceitar job antes da conferência de rede do ADR 0027 e para o
  preparo não exigir o token do lab; a primeira aplicação sem eles é depois
  dessa conferência.
- Um comprometimento da VM revoga os dois registros: os dois tokens moram
  nela. O PR da reconstrução troca os dois UUIDs, ou desliga o lab.
- Trocar a imagem do CI é um PR que muda o digest; o pull anônimo dele deve
  funcionar antes do merge.
- O `vault_forgejo_runner_lab_uuid` sai do `vault.yml.example`; no vault
  real, é variável morta até ser apagada.
- O `proxmox-atualizar.yml` não depende disto: ele religa o runner pelo
  `enabled`, que este estado mantém.
