# 0041. Cada fonte de logs escreve no seu tenant, escolhido pelo IP de origem

- **Status:** Aceita
- **Data:** 2026-12-05

## Contexto

Com o ADR 0040, a `3100` do LXC de observabilidade aceita de fora só
`POST /loki/api/v1/push`. O proxy confere método e caminho, mas não o corpo,
e é no corpo que vão os rótulos: quem chegava à `3100` escrevia com o
`servico` que quisesse (#168).

Com uma segunda fonte, quem tomasse a VPS poderia pôr linhas falsas no
stream de outra fonte, o que pesa mais quando o investigador automático lê
esses logs. Também poderia manter quieta a regra *Fonte sem logs* de uma
fonte que caiu, enviando com o `servico` dela.

Antes de decidir, conferiu-se que o Docker do LXC entrega ao Caddy o IP
Tailscale real da origem: o par da conexão do Alloy, visto de dentro da
`loki-entrada`, é o IP da VPS.

## Decisão

- **Loki multi-tenant** (`auth_enabled: true`), um tenant por fonte.
- **Quem escolhe o tenant é a `loki-entrada`, pelo IP de origem.** Cada
  entrada de `observabilidade_loki_fontes` (`tenant`, `ip`) vira uma rota que
  só aceita o envio daquele IP e grava o `X-Scope-OrgID`, substituindo o que
  a fonte tiver mandado. IP fora da lista leva `403`, mesmo com o grant na
  ACL. Na tailnet, o IP de origem é amarrado à chave do WireGuard do nó, e
  quem não tem a chave não o usa.
- **Uma fonte de dados no Grafana por tenant** (`loki-<tenant>`). As regras e
  os painéis de uma fonte leem só o tenant dela, e um `servico` forjado
  noutro tenant não chega a eles.
- **Os logs de antes ficam no tenant padrão (`fake`)**, sem fonte de dados
  que os leia, até a retenção apagá-los. O histórico já era descartável
  (ADR 0037).

## Alternativas descartadas

- **Credencial por Alloy, traduzida em tenant pelo proxy:** separaria até os
  containers de um mesmo host, mas põe um segredo em cada fonte para
  distinguir o que a chave do nó na tailnet já distingue. Volta se um host
  precisar separar os próprios containers.
- **Aceitar o risco:** com uma fonte só ele era hipotético, mas a próxima
  fonte o tornaria real, e o custo de resolver agora era pequeno.
- **Consulta multi-tenant numa fonte de dados só** (`vps|pi`, com
  `multi_tenant_queries_enabled`): cada regra teria de filtrar pelo rótulo
  `__tenant_id__` para não misturar tenants, e um filtro esquecido refaria o
  problema. Uma fonte de dados por tenant torna o certo o caminho padrão.
- **Ler `vps|fake` por um tempo** para não perder o histórico de antes:
  deixaria um passo de limpeza para lembrar, por cerca de um dia de logs.

## Consequências

- Fonte nova de logs pede o IP Tailscale dela no vault, uma entrada em
  `observabilidade_loki_fontes`, o grant na ACL e regras e painéis na
  fonte de dados `loki-<tenant>` (`ansible/docs/observabilidade.md`,
  "Acrescentar uma fonte de logs").
- A identidade é o host. Os containers da VPS escrevem no tenant `vps`
  com qualquer rótulo.
- Consulta direta ao Loki, de dentro da rede do compose, precisa do
  cabeçalho `X-Scope-OrgID`. Sem ele, o Loki responde `401`.
- Um IP Tailscale trocado (nó recriado) faz a fonte levar `403` até o vault
  ser atualizado. O Alloy só reenvia em `429` e `5xx`: as linhas desse
  intervalo se perdem, e a *Fonte sem logs* avisa. Por isso o
  `alloy-vps.yml` confere o IP da VPS contra o vault antes de aplicar, e
  reinstalar a VPS (`ansible/docs/vps.md`) inclui atualizar o vault.
