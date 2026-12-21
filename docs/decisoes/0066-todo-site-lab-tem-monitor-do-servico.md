# 0066. Todo site `*.lab` tem monitor do serviço

- **Status:** Proposta
- **Data:** 2026-12-21

## Contexto

O Uptime Kuma recebe os monitores do `inventory/group_vars/vps/monitors.yml`,
e um serviço novo só ganha monitor se alguém acrescentar a linha. O push do
`reboot_watch` de cada host fala do host (reboot pendente, apt quebrado) e
continua verde com o serviço parado. Um site do Caddy sem monitor pode cair
sem que ninguém seja avisado, e nada no fluxo do PR acusava a falta.

## Decisão

Todo site `*.lab` dos Caddys tem um monitor do serviço no `monitors.yml`. O
`roles/uptime_kuma/tests/test_cobertura.py`, que o `verificar.py` roda em
toda mudança do `ansible/`, compara os sites dos templates e das variáveis
do Caddy com os hosts das URLs dos monitores e recusa o site sem monitor.
Site que não dá para monitorar entra na lista de exceções do teste, com o
motivo; hoje só o próprio Uptime Kuma.

Site que o Caddy restringe por IP deixa a VPS ler só a rota do monitor (um
health), em vez de o monitor ir direto ao backend: assim ele passa pelo DNS e
pelo Caddy, como os aparelhos.

## Alternativas descartadas

- **Só a regra no guia:** era o que existia, e depende de lembrar.
- **Monitor direto no backend (porta do serviço pelo IP Tailscale):** pede
  um grant novo na ACL e não vê o Caddy nem o DNS, que também quebram.
- **Gerar os monitores a partir das rotas do Caddy:** cada serviço tem o
  seu caminho de health e as suas exceções (`/ping` dos *arr, retries do
  Nextcloud); a lista explícita com um teste de cobertura é mais simples.

## Consequências

Um site novo no Caddy sem a linha no `monitors.yml` falha o `verificar.py`
e a CI. Monitor a mais no grupo de um host com aviso por grupo (ADR 0045)
faz a queda isolada de um serviço virar o aviso do grupo, com o filho
citado no corpo. O parser do teste entende os matchers `host` dos templates
e as listas de rotas; uma forma nova de declarar site faz o teste falhar até
ser ensinada a ele.
