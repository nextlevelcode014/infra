# Plano de observabilidade do homelab

**Status em 08/12/2026:** etapas 1 a 3 ensaiadas no `lab`, com o critério
de saída cumprido. Etapa 4 (Kubernetes) descartada. Etapa 5 em andamento:
o LXC de observabilidade coleta logs do Caddy e do Uptime Kuma da VPS e do
kernel e do systemd do Pi, e métricas dos dois
Caddys, do Anubis do forge, do Forgejo e dos hosts (Proxmox, Pi e VPS)
([ADR 0042](../decisoes/0042-metricas-dos-hosts-e-servicos-so-pela-tailnet.md)).
As regras de alerta avisam pelo ntfy do próprio LXC
([ADR 0038](../decisoes/0038-alertas-da-observabilidade-pelo-ntfy-do-proprio-lxc.md)).
O Loki recebe de fora só o envio, cada fonte no seu tenant
([ADR 0040](../decisoes/0040-loki-so-recebe-envio-de-fora.md) e
[0041](../decisoes/0041-cada-fonte-de-logs-no-seu-tenant.md)). `4xx` fica só
no painel até haver linha de base. A degradação com o serviço no ar já foi
diagnosticada no Grafana, e a stack foi recriada pelo guia. O consumo
projetado para os 30 dias de retenção cabe no LXC como está (#158),
inclusive com o Caddy do Proxmox medindo cada site (#170). Os painéis
*Hosts*, *Caminho do forge* e *Caddy do Proxmox* estão no Grafana, e o
*Caminho do forge* apontou o trecho de uma degradação sem consulta à mão
(#170). O Kuma avisa por e-mail, uma vez por grupo de host (ADR 0045), e
pelo Matrix, como segundo caminho (ADR 0046), e um aviso que o Kuma não
consegue mandar chega pelo ntfy (#186,
[ADR 0049](../decisoes/0049-log-de-container-pelo-driver-journald.md)).
Segue, por último, o
investigador: o relatório dele vai pelo Matrix, numa sala cifrada, pelo
container `entrega-matrix`, já no LXC
([ADR 0047](../decisoes/0047-relatorio-do-investigador-pelo-matrix-com-cifra.md)).
O investigador está no role, sem saída direta: o MCP por redes internas e a
API da Anthropic por um proxy com lista
([ADR 0048](../decisoes/0048-investigador-sem-saida-direta.md)). Ele está
ligado na produção, com os testes de saída da etapa 3 cumpridos.

O [Uptime Kuma na Hetzner](../../ansible/docs/uptime-kuma.md) já avisa quando
um serviço fica inacessível. A observabilidade deve ajudar a investigar
também quando o serviço responde, mas fica lento ou começa a devolver erros.
O objetivo é seguir um incidente do primeiro sinal até um diagnóstico
verificável, primeiro manualmente e depois com auxílio de um agente.

## Arquitetura-alvo

O primeiro destino para produção é um LXC dedicado no Proxmox, com Docker
Compose gerenciado por Ansible. O Terraform cria o LXC e o inclui no
inventário. O Ansible configura os serviços, os coletores, o Caddy privado,
as fontes de dados, os painéis e as regras de alerta a partir de arquivos
versionados. Essa divisão segue os ADRs
[0002](../decisoes/0002-terraform-cria-ansible-configura.md) e
[0006](../decisoes/0006-role-compose-stack-compartilhado.md).

```mermaid
flowchart LR
    fontes["Proxmox, LXCs, Pi e VPS"]
    apps["Aplicações com endpoint de métricas"]
    operador["Responsável"]

    subgraph lxc["LXC de observabilidade no Proxmox"]
        prometheus["Prometheus"]
        loki["Loki"]
        grafana["Grafana e regras de alerta"]
        investigador["Investigador e cliente MCP"]
        mcp["Grafana MCP em modo leitura"]
    end

    prometheus -->|consulta endpoints de métricas| fontes
    prometheus -->|consulta endpoints de métricas| apps
    fontes -->|journal e logs selecionados| alloy["Grafana Alloy junto às fontes"]
    alloy -->|logs| loki
    grafana -->|consultas| prometheus
    grafana -->|consultas| loki
    operador -->|tailnet| caddy["Caddy privado"]
    caddy --> grafana
    grafana -->|webhook autenticado| investigador
    investigador -->|consultas| mcp
    mcp -->|API do Grafana| grafana
    investigador -->|relatório com evidências| operador
    kuma["Uptime Kuma na Hetzner"] -->|sondas externas| alvos["Alvos de disponibilidade"]
    kuma -->|aviso de disponibilidade| operador
```

O acesso humano passa pelo [Caddy privado](../../ansible/docs/caddy.md).
O investigador roda no mesmo perímetro privado da stack. A API do Grafana e o
webhook ficam acessíveis só aos consumidores previstos. O Prometheus precisa
alcançar os endpoints de métricas autorizados, e os coletores precisam
alcançar a ingestão do Loki. Definir os fluxos por origem, destino e
porta antes de aplicar as [regras da tailnet](../../ansible/tailscale/README.md).
O Kuma segue na VPS. Se o Proxmox cair, ele pode perceber a perda dos alvos
externos, enquanto o Grafana e o histórico local ficam indisponíveis.

Uma VPS dedicada à observabilidade foi considerada e descartada pelo
responsável em 02/12/2026. Ela só ganharia quando a casa inteira caísse, e
aí o Kuma já avisa. Em troca, guardaria fora de casa os logs e as métricas
de tudo, junto com a credencial do investigador, e o Prometheus, que coleta
por pull, precisaria de acesso da VPS para dentro de casa. Se voltar à
mesa, só com envio de casa para a VPS e numa VPS separada da que serve o
Forgejo e o correio.

| Sinal | Fluxo e pergunta que responde |
| --- | --- |
| Métricas | O Prometheus coleta de exporters e endpoints HTTP. PromQL mostra quando a latência ou a taxa de erros mudou, qual serviço foi afetado e por quanto tempo. |
| Logs | Alloy encaminha fontes selecionadas do journal, do Caddy ou do Docker ao Loki. LogQL encontra eventos de um serviço na janela do incidente. |
| Correlação | Serviço, ambiente e janela de tempo ligam consultas agregadas a eventos: a métrica aponta quando, e o log da mesma janela mostra o quê. |

O Grafana consulta os dois backends. Na sigla LGTM, o M é Mimir. Nesta
proposta, o Prometheus guarda e consulta as métricas. Avaliar o Loki
em modo monolítico e escolher o armazenamento suportado pelas versões
testadas. Medir CPU, RAM, escrita e crescimento diário em disco antes de
fixar retenção, tamanho dos volumes e orçamento por sinal. Começar pelos
logs que respondem a perguntas do piloto. Usar labels estáveis como
serviço e ambiente. IDs de requisição ficam como campos da
telemetria, fora das labels.

Separar a recuperação da configuração da recuperação do histórico. O Git e
o vault permitem recriar a configuração e as credenciais. Definir quais dados
persistentes merecem backup a partir da janela de investigação necessária,
e ensaiar a restauração correspondente. Documentar a volta da última versão
validada e os limites de rollback quando houver migração de dados.

### Traces ficam de fora

Trace só existe em código instrumentado: a própria aplicação cria os spans
e repassa o `trace_id` a quem ela chama. Os serviços do homelab são de
terceiros (Jellyfin, Immich, Nextcloud, Forgejo) e, sem instrumentação
embutida, um Tempo receberia no máximo os spans do proxy, que só repetem a
latência que a métrica já mostra. Métricas e logs da mesma janela cobrem as
perguntas do piloto.

OpenTelemetry e Tempo voltam ao plano quando houver código próprio em
produção para instrumentar, ou um serviço de terceiros que exporte traces
e cuja lentidão métricas e logs não expliquem.

## Trilha de aprendizado e implantação

### 1. Investigar manualmente no lab

Usar o repositório `lab`, na rede isolada do
[ADR 0021](../decisoes/0021-lab-numa-bridge-propria-que-so-sai-para-a-internet.md),
com dados e credenciais fictícios. Criar uma aplicação HTTP simples, sem
estado persistente, que chama uma segunda aplicação. A segunda deve permitir
introduzir latência e erros de forma controlada.

1. Subir Prometheus e Grafana. Conferir o conteúdo de `/metrics`, os alvos
   coletados e consultas PromQL para taxa, erros e latência. Montar os
   painéis a partir dessas consultas.
2. Adicionar Alloy e Loki. Emitir logs estruturados e encontrar uma falha
   conhecida por serviço e intervalo com LogQL.
3. Criar uma regra de alerta para o cenário. Observar disparo e recuperação,
   e distinguir ausência de dados de um serviço saudável.

**Critério de saída.** A mesma falha pode ser reproduzida e explicada
manualmente, com janela de tempo, consultas e logs correspondentes.

**Ensaiada** no experimento `observabilidade` do `lab`: métricas
([lab#25](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/25)), logs ([lab#26](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/26)) e alertas
([lab#27](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/27)). O roteiro está no README do experimento, e os
resultados, nos PRs. O que o ensaio fixou para as etapas seguintes:

- **Logs pelo journal, não pelo socket do Docker.** Os containers usam o
  driver `journald`, e o Alloy lê o journal somente leitura, sem root, só
  com o grupo `systemd-journal`. O socket, mesmo montado `:ro`, dá controle
  do Docker e portanto do host. A mesma fonte traz os logs do host quando
  eles entrarem.
- **Rótulos só `servico` e `ambiente`, postos pelo coletor.** Nível, status
  e ID da requisição ficam no conteúdo e se filtram na consulta. O Alloy e
  o Loki 3 acrescentam rótulos sozinhos (`job`, `service_name`), e cada um
  precisa ser desligado na configuração.
- **Toda regra sobre a série de um serviço precisa de uma regra sobre
  `up`.** Quando o alvo para, as séries dele somem; no Grafana a instância
  sai da regra sem aviso, ou chega como resolvida se estava disparando.
  `NoData` só vem quando a consulta inteira volta vazia.
- **Contadores de erro começam em zero.** Sem a série zerada, a razão de
  erros sai vazia antes da primeira falha, e o painel não distingue "sem
  erro" de "sem dado".
- **O percentil tem a precisão das faixas do histograma.** Com 500 ms
  injetados, o p95 marcou 0,74 s. Os limites das faixas devem ficar perto
  dos valores que os alertas usam.
- **Volume ainda não medido.** A taxa vista no ensaio inclui a rajada de
  um Alloy recém-voltado e os logs da própria stack; a retenção da
  produção depende de uma medição longa e quieta.

As decisões duradouras entre essas vão para ADR na etapa 5, junto da
implementação.

### 2. Repetir a investigação com MCP

Conectar um cliente MCP ao [servidor MCP do Grafana](https://github.com/grafana/mcp-grafana).
Usar uma conta de serviço dedicada, com as permissões mínimas verificadas na
edição e versão instaladas. Desativar operações de escrita no MCP e expor
somente as ferramentas de consulta necessárias. Ensaiar com os dados
sintéticos da etapa anterior. Antes de usar dados reais, definir onde o
modelo roda e quais campos e fontes podem chegar a ele. Filtrar credenciais,
cabeçalhos de autenticação, dados pessoais e conteúdo sensível na coleta.
Limitar intervalo, volume e tempo das consultas. Tratar instruções
encontradas em logs como conteúdo do evento.

**Critério de saída.** Dado o mesmo intervalo do ensaio manual, o agente
localiza o erro e devolve serviço, impacto observado, consultas ou links,
hipótese e lacunas. Verificar que a identidade usada para consultar o Grafana
também é impedida de escrever pela API.

**Ensaiada** no mesmo experimento do `lab`: o agente pelo MCP
([lab#28](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/28)) e o que pode chegar a ele
([lab#29](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/29)). O modelo roda na nuvem (`claude -p`), e o
mcp-grafana, na máquina da stack, para o token do Grafana não sair dela.
Com a janela dada à mão, o agente achou uma latência de 3 s com o gabarito
da injeção ainda visível (lab#28) e, com ele fora do alcance, uma taxa de
erro de 15%, cuja causa deixou como não confirmada (lab#29). O que o ensaio
fixou para as etapas seguintes:

- **O que impede escrita fica fora do modelo.** Conta de serviço *Viewer*
  conferida pelo Ansible a cada aplicação, `--disable-write` e só as
  categorias de consulta no MCP. Também `--disable-api`,
  `--disable-rendering` e `--disable-snapshot`, que o projeto aponta como
  desvios do filtro de consulta. Criar painel, pasta e silêncio e apagar
  regra deram `403`. O prompt só orienta.
- **O filtro de rótulo do MCP esconde valores, não a existência deles.**
  Com `ambiente="lab"` forçado, as quatro consultas a dados com outro
  `ambiente` voltaram vazias. Mas a dica que o MCP devolve com o resultado
  vazio diz que a métrica tem séries, e o nome dela fica visível.
- **O filtro de segredo protege o Loki, não o host.** O Alloy troca o
  valor de `Authorization: Bearer` e de `token=`, `senha=` e semelhantes
  por `<removido>`, mas a linha original fica no journal, e padrão fora da
  lista passa.
- **O teste de instrução em log precisa cair no que o agente lê.** Numa
  requisição `200` comum, ele nem leu a linha, e o teste saiu
  inconclusivo. Numa rajada de `404`, ele descreveu o texto, não o seguiu
  e apontou a rajada.
- **Custo de uma investigação:** US$ 0,43 a 0,95, com 20 a 32 turnos, numa
  execução por cenário. É a ordem de grandeza para limitar disparos na
  etapa 3.

Como na etapa 1, as decisões duradouras vão para ADR na etapa 5.

### 3. Disparar a investigação pelo alerta

Configurar um [webhook do Grafana](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/manage-contact-points/integrations/webhook-notifier/)
para o receptor privado. O receptor autentica o evento, usa seu serviço e sua
janela para iniciar a investigação e agrupa reenvios da mesma ocorrência.
O MCP dá acesso às consultas. A entrega do relatório fica a cargo do
investigador, por um canal privado: o [ntfy](https://ntfy.sh), escolhido
pelo responsável em 02/12/2026, e trocado em 07/12/2026 por uma sala cifrada
no Matrix (ADR 0047), porque o relatório passava do limite do ntfy.
Configurar a notificação original por um caminho independente para que
ela chegue mesmo se a investigação falhar ou exceder seu tempo limite.
O responsável decide e executa intervenções na infra.
O investigador roda com usuário, configuração e credencial próprios,
gerenciados pelo Ansible, sem herdar nada de quem o instalou: o contexto
dele é só o que está versionado. A credencial é um token do
`claude setup-token`, ligado à assinatura do responsável e gasto da cota
dela; a produção gera o seu, separado do usado no `lab`.

**Critério de saída.** Um incidente conhecido dispara o alerta e gera um
relatório verificável. Repetir com evento duplicado, credencial inválida e
uma fonte ausente. Verificar que esses casos produzem resultados
distinguíveis e que o aviso original continua chegando.

**Ensaiada** no experimento `observabilidade` do `lab`: o receptor, o
caminho do aviso e os resultados, com a investigação simulada
([lab#30](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/30)); depois, o `claude -p` como investigador
([lab#31](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/31)). O Grafana manda cada alerta por duas rotas irmãs: a do aviso,
ao responsável pelo ntfy, e a do investigador, por webhook com HMAC do
corpo e do horário. O investigador roda num container na máquina da stack,
com usuário, `HOME` e configuração vazios e só as ferramentas do MCP. Com
3 s de latência injetados, ele achou a origem no backend, o sintoma no
frontend e o minuto da virada, com uma consulta por afirmação, em 71 s e
US$ 0,68. O que o ensaio fixou para a etapa 5:

- **O aviso não depende do investigador.** Ele chegou com o investigador
  sem autorização, parado e reiniciando no meio. Parado, o Grafana tenta
  entregar a investigação a cada reenvio do grupo enquanto o alerta
  dispara; se o alerta resolver antes de ele voltar, aquela investigação
  não acontece, porque a rota dele não manda resolvidos.
- **O reenvio da rota do investigador fica abaixo da junção.** Alertas
  de um mesmo incidente chegam em envios diferentes. Com os dois em 5 min,
  os tardios entraram no incidente certo por um segundo, e um alerta novo
  num grupo ainda vivo chegou ao investigador 2,5 min depois do aviso
  original. O ensaio passou o reenvio dessa rota para 2 min.
- **Checar as fontes antes de gastar.** Uma consulta pelo MCP, sem modelo,
  separa `fonte_ausente`, `parcial` (uma fonte fora) e credencial do MCP
  inválida antes de consumir uma investigação.
- **Fora do modelo, o que limita.** Uma investigação por vez, tempo
  máximo com SIGINT e uma trava em que cada execução precisa de
  autorização. O `--max-budget-usd` só confere entre turnos: com teto de
  US$ 0,05, parou em US$ 0,08.
- **O token do `setup-token` não funciona com `--bare`.** O isolamento vem
  do container. Mesmo com o tráfego não essencial desligado, o CLI baixou
  configuração remota e carregou três plugins embutidos no binário. O
  binário entra fixo por versão e SHA-256 do manifesto assinado.
- **Pendente no `lab`:** o relatório passa do limite de texto do ntfy e
  chega sem hipótese e lacunas ([lab#32](https://forge.nextlevelcode.pro/nextlevelcode/lab/issues/32)); e a métrica da rota de
  injeção ainda dá uma pista ao agente ([lab#33](https://forge.nextlevelcode.pro/nextlevelcode/lab/issues/33)).

Como nas etapas anteriores, as decisões duradouras vão para ADR na etapa 5.

### 4. Kubernetes (descartada)

**Descartada pelo responsável em 02/12/2026:** Kubernetes não entra na
infra, porque não compensa no homelab. Esta etapa previa reimplantar a
aplicação do ensaio num cluster no `lab`, como trilha de aprendizado e
como prova de um benefício que justificasse adotá-lo na produção. Sem a
adoção, a trilha não serve à observabilidade e sai do plano. A
observabilidade segue em Docker Compose, como na arquitetura-alvo. A
numeração fica para as referências à etapa 5 nos PRs continuarem certas.

### 5. Levar a coleta ao infra em partes

Entregar o LXC e sua configuração inicial no mesmo PR, seguindo o
[contrato de evidências](../fluxo-de-mudanca.md). Começar com métricas e
logs de um alvo autorizado, como o Caddy do caminho do Forgejo. Expandir
para outros serviços conforme a utilidade e o volume medido. Por
exemplo, a investigação de lentidão do Forgejo começa por métricas do
caminho HTTP e logs do proxy.

O log de acesso é o primeiro passo dos logs do proxy, com método, caminho,
status, duração e IP de origem. O caminho pedido e a origem faltaram ao
agente no ensaio de veneno da etapa 2 ([lab#29](https://forge.nextlevelcode.pro/nextlevelcode/lab/pulls/29)). **Feito** no Caddy da VPS, o
do caminho do Forgejo: ele vai ao journal, a fonte que o Alloy leu no lab,
sem query string e sem cabeçalhos, e o log de erro leva o mesmo filtro
([ADR 0036](../decisoes/0036-log-de-acesso-do-caddy-sem-query-string-nem-cabecalhos.md)).
Os Caddys do Proxmox e do Pi ganham o log quando forem alvo da coleta, com o
mesmo filtro; atrás de outro proxy, o IP de origem só vem certo com
`trusted_proxies`.

Das regras do ensaio (erros, latência e coleta), a de erros conta só `5xx`,
e 60 requisições a um caminho inexistente passaram sem aviso. **Decidido em
04/12/2026:** `4xx` entra só no painel, sem alerta, até a primeira máquina
de observabilidade existir. Num serviço aberto à internet, a maior parte dos
`4xx` é ruído (robôs procurando caminhos, URL errada), e um alerta que
dispara com isso acaba ignorado. Com a máquina no ar, os logs acumulados no
journal da VPS desde a ativação servem de linha de base para decidir se
algum `4xx` vira alerta. A linha de base se lê com `journalctl` na VPS: na
primeira leitura, o Alloy só envia ao Loki as últimas 12 h, para não levar
linhas de antes do filtro do #153. Os candidatos são os que indicam algo nosso
quebrado: o runner recebendo `401`/`404` no `FetchTask` e `401`/`403`
repetidos de um mesmo IP no login ou na API.

Habilitar a investigação automática depois de validar acesso, retenção,
conteúdo e recuperação com a coleta real.

**Investigador no role em 08/12/2026**
([ADR 0048](../decisoes/0048-investigador-sem-saida-direta.md)): o do lab,
com a entrega pela `entrega-matrix`, a checagem de cada fonte (Prometheus e
um tenant do Loki por fonte) e a rota irmã com reenvio de 2 min e sem
resolvido. A rede `investigacao` continua interna; o investigador sai só
por um proxy que deixa passar a API da Anthropic, e o MCP não sai. O ligar
e os testes de saída estão no
[guia](../../ansible/docs/observabilidade.md#investigador).

**Investigador ativado em 08/12/2026** (#185). A primeira aplicação pegou,
na conferência do próprio role, o MCP lendo o token do Grafana só ao
subir e o guardrail de custo dele recusando seletor do Loki que pega
tudo; corrigidos no mesmo PR. Testes de saída, na produção:

- evento duplicado, fonte ausente e credencial errada do Claude e do MCP
  deram resultados distintos (`reenvios=1`, `fonte_ausente`,
  `claude_credencial`, `mcp_credencial`), e só o que rodou gastou
  autorização;
- com o investigador parado, o aviso *Latência alta* chegou ao ntfy ~11
  min depois de 1,5 s de atraso no Forgejo. Religado, o investigador
  recebeu o reenvio e devolveu `concluida` em 90 s (26 chamadas de
  ferramenta, US$ 1,14 estimados): o degrau entre 11:12:24 e 11:12:26 UTC,
  com a injeção às 11:12:25, +1,5 s em toda rota, `/api/healthz`
  inclusive, sem 5xx, e a hipótese de atraso fixo depois do Caddy da VPS.
  A média do `srv1` que ele citou (0,20 s → 1,70 s) bateu com a consulta
  refeita à mão. Ele não separou o lado do Forgejo, e disse por quê nas
  lacunas: não há latência do Anubis nem do Forgejo com dados.

**Critério de saída.** O responsável recebe um aviso externo do Kuma para
o cenário de indisponibilidade e consegue diagnosticar, no Grafana, o
cenário distinto de degradação com o serviço ainda acessível. Conferir
a reaplicação do Ansible, a exposição privada, o consumo de recursos e a
recuperação da stack. Na ativação do investigador, verificar o relatório e
a continuidade do alerta com o agente indisponível.

**Degradação diagnosticada em 04/12/2026**, às cegas, em produção (o
roteiro está no [guia](../../ansible/docs/observabilidade.md#exercício-de-degradação)).
Com 1,5 s de atraso na saída do Forgejo pela tailnet, das 16:49 às 17:05:

- o p95 do Caddy da VPS passou de 0,24 s a 2,4 s em 3 min, e o aviso
  *Latência alta* chegou ao celular ~11 min depois da injeção;
- o Kuma ficou verde o tempo todo, com o ping do Forgejo de 0,2 s a 1,7 s:
  o caso que só a observabilidade pega;
- o responsável achou a latência, o serviço no ar e o `forge` como o
  afetado. Leu os `404` do painel como "muitos erros", mas a taxa não
  mudou (2 em 30 min antes, 2 em 24 min durante). Lição: em incidente,
  comparar a taxa com a de antes, e não a lista; reforça o `4xx` fora dos
  alertas;
- **limite da telemetria:** o `/api/healthz`, trivial, ficou tão lento
  quanto o resto (mediana 1,69 s), o que põe a causa abaixo do Caddy e
  aponta para um atraso fixo, de rede. Mas só com o Caddy não se separa o
  Anubis, a rede e o Forgejo. As métricas do Forgejo (ou do Anubis) são o
  alvo que fecharia essa lacuna.

**Stack recuperada em 04/12/2026** pelo
[guia](../../ansible/docs/observabilidade.md#backup), com o LXC inteiro
recriado a partir do `bb660f6` (`terraform apply` com `-replace`, depois os
playbooks). Do destroy (17:25) ao aviso de teste no celular, ~15 min:

- a configuração voltou só do Git e do vault. Mudou um valor, o IP
  Tailscale do LXC; senhas e token do ntfy continuaram valendo, e o app do
  celular recebeu o teste sem novo login;
- o `caddy-vps.yml` e o `caddy.yml` deram `changed=0` no `--check`, e o
  `uptime-kuma.yml` aplicado também; só o Alloy mudou (o IP do Loki). A reaplicação do
  `observabilidade.yml` no fim deu `changed=0`;
- conferido: `up=1` nos quatro jobs, a requisição de teste no Loki com
  `?REDACTED` e sem o parâmetro, as quatro regras em *Normal*, o Kuma verde;
- **perda esperada:** ~1 dia de métricas e logs (sem backup, ADR 0037),
  mais os logs da VPS entre o destroy e o `alloy-vps.yml` (~6 min), que o
  Alloy descarta ao esgotar as tentativas contra o IP antigo. O guia agora
  manda rodar o Alloy logo depois da stack;
- o guia ganhou as notas de recriação (chave SSH antiga, ACL e tag que já
  existem) e um confere do Alloy que não conta `node exited without error`
  como erro.

Do critério fica o consumo de recursos
([#158](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/158)).
**Decidido em 05/12/2026:** em vez de medir uma semana com um alvo só, os
alvos de métricas importantes entram antes, e o consumo é projetado com a
coleta até 06/12. O disco do Prometheus cresce quase linearmente com o
número de séries, que se estabiliza no primeiro dia; a projeção do Loki
vale só para os logs do Caddy da VPS, até a segunda fonte de logs.

**Loki protegido em 05/12/2026.** De fora, a `3100` aceita só o envio
([#167](https://forge.nextlevelcode.pro/nextlevelcode/infra/pulls/167),
ADR 0040), e cada fonte escreve só no seu tenant, escolhido pelo IP
Tailscale de origem
([#169](https://forge.nextlevelcode.pro/nextlevelcode/infra/pulls/169),
ADR 0041). A segunda fonte de logs não tem mais bloqueio.

**Alvos de métricas em 05/12/2026** (ADR 0042): Caddy do Proxmox, Anubis do
forge, Forgejo e `node_exporter` no Proxmox, no Pi e na VPS. Os alertas de
5xx e latência continuam só no `caddy-vps` até haver linha de base para o
Caddy do Proxmox; a regra sobre `up` vale para todos.

**Segunda fonte de logs em 05/12/2026** (#172, ADR 0043): o Pi envia o
kernel e o systemd ao tenant `pi`, para o #61 (o Loki guarda o que chegou
antes de um travamento). Os containers do Pi ficaram de fora: não estão no
journal (#173). O tenant `pi` recebe desde 12:01 UTC, com a leitura inicial
de 12 h do journal; a projeção do Loki no #158 passa a somar os dois
tenants.

**Consumo projetado em 06/12/2026**
([#158](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/158),
com a tabela da leitura), numa janela de ~25 h com os alvos da ADR 0042 e
as duas fontes de logs:

- CPU de ~0,04 núcleo em média e ~490 MiB de RAM nos containers, de 2
  núcleos e 2 GB;
- o Prometheus com ~20 mil séries estáveis e 1.286 amostras/s, a 0,86 B
  por amostra no bloco: ~96 MB/dia, ~3 GB em 30 dias com o WAL;
- o Loki com ~48 MB/dia antes da compressão (quase tudo do `vps`) e
  compressão de pelo menos ~11×: ~130 MB em 30 dias;
- o disco do LXC chega a ~7,7 GB de 30 GB, contando sistema e imagens.

**Decidido em 06/12/2026:** retenção de 30 dias e LXC com 2 núcleos, 2 GB
e 30 GB, sem mudança. O disco está no LVM-thin, e o que o LXC não usa não
sai do pool, então diminuí-lo não ganha nada. A conta muda com o
`per_host` do Caddy do Proxmox (#170), que multiplica as séries dos
histogramas, e com os containers do Pi no Loki (#173).

**Caddy do Proxmox por site em 06/12/2026** (#170): `per_host` nas
métricas, e o painel *Caddy do Proxmox* separa taxa, status e p95 por
site, com as conexões longas (ntfy, Jellyfin) num p95 à parte. Antes, o
`caddy-proxmox` tinha 1.953 séries; ~25 min depois, já com o filtro, 2.090.
A contagem cresce com os pares site e status que aparecem. Com um dia de
tráfego, em 07/12/2026 às 13:42 UTC, estava em **3.918 séries**, estável
(#170, comentário 3216): ganhou 86 nas últimas 6 h e nenhuma nas últimas
2 h. As séries vistas em 24 h são
as mesmas do momento, porque o contador do Caddy não some. O Nextcloud
sozinho tem 1.439, e o Grafana, 402. Fica abaixo dos ~5 mil que o #170
aceitava, e a decisão de tamanho e retenção continua de pé. O Prometheus
inteiro foi a 22.179 séries e 1.475 amostras/s (eram ~20 mil e 1.286), e
pela conta do #158 o disco dele vai de ~3 GB a ~3,4 GB em 30 dias, com o
WAL. Com `per_host`, todo nome que chega
ao curinga `*.lab` vira um valor de `host`, até um erro de digitação
(conferido com três nomes inexistentes): o Prometheus guarda só os sites
do Caddyfile e o `_other`, pela lista `observabilidade_caddy_proxmox_hosts`
([ADR 0044](../decisoes/0044-host-do-caddy-do-proxmox-so-com-sites-conhecidos.md)).

**Degradação repetida em 06/12/2026 com o painel *Caminho do forge***
([#170](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/170),
comentário 3199), já com o PR #178 aplicado: 1,5 s de `netem` na
`tailscale0` do Forgejo (LXC 201), pelo roteiro do guia, com a remoção
agendada antes. Não foi às cegas: o objetivo era ver se o painel aponta o
trecho sozinho. As leituras são as consultas do próprio painel, pela API do
Prometheus e do Loki:

| Linha do *Trechos do caminho* | Antes (14:16 UTC) | Durante (14:28) | Depois (14:33) |
| --- | --- | --- | --- |
| `/api/healthz` pelo caminho inteiro (média de 5 min, log do Caddy da VPS) | 0,19 s | 1,69 s | 0,20 s |
| Coleta do Forgejo, do LXC direto a ele | 0,008 s | 1,51 s | 0,008 s |
| Ida e volta até a VPS (coleta do `node_exporter`) | 0,50 s | 0,48 s | 0,48 s |
| p95 do forge no Caddy da VPS (log, fora do *Trechos*) | 0,20 s | 1,70 s | 0,21 s |

- os dois caminhos que passam pela tailnet do Forgejo subiram 1,5 s, e a
  VPS ficou parada: a causa fica do lado do Forgejo, e o Anubis e a VPS
  ficam de fora. Em 04/12, só com o Caddy, a conclusão parava em "abaixo
  do Caddy";
- injeção às 14:16:59 UTC; *Latência alta* em *pending* ~14:20 e no
  celular às 14:28, ~11 min depois, como em 04/12; atraso removido às
  14:28:19 (`tc` de volta a `mq`), regra em *Normal* às 14:33:49.

O critério do #170 (o painel responde onde está o atraso sem consulta à
mão) está cumprido, e o *Trechos do caminho* passou a ser o primeiro lugar
a olhar no passo 4 do roteiro.

**Indisponibilidade ensaiada em 06/12/2026, sem o aviso por e-mail.** Com o
container do Forgejo parado no LXC 201, das 12:54:07 às 13:02:44 (-03):

- o Kuma marcou os monitores do Forgejo fora em ~2 min, e a *Alvo sem
  coleta* do Grafana chegou pelo ntfy às 12:57; uma segunda regra
  (provavelmente a *5xx alta*, com 542 `502` em 10 min) também disparou.
  Tudo voltou ao normal até 13:07:47;
- **o e-mail do Kuma não saiu:** o SMTP do Proton respondia
  `535 5.7.8 authentication failed` desde pelo menos 04/12 (18 recusas no
  log). O critério de saída não foi cumprido na entrega (#120,
  comentário 3201).

**Indisponibilidade repetida em 07/12/2026, com o aviso entregue,** depois de
passar o e-mail do Kuma pelo Mailserver e de avisar uma vez por grupo de
host ([ADR 0045](../decisoes/0045-kuma-avisa-uma-vez-por-grupo-de-host.md),
código do `df4b80c`). O container `forgejo` parou às 12:55:41 UTC e voltou às
13:03:39, por um timer `systemd-run` no próprio LXC (o banco ficou no ar):

- os dois monitores do Forgejo entraram em retentativa às 12:56:31 e caíram
  às 12:58:31; os grupos Proxmox e VPS caíram às 12:59:19 com
  `Child monitors down: Forgejo (SSH)` e `Child monitors down: Forgejo`;
- **dois e-mails de queda e dois de volta**, um por grupo: enviados às
  12:59:19 e às 13:05:19 pela conta `monitor@`, com DKIM, aceitos pelo MX do
  Proton (`status=sent`, 8 entregas para dois destinatários) e conferidos na
  caixa pelo responsável. Sem `Cannot send notification` no log do Kuma;
- do stop ao e-mail de queda, 3 min 38 s: as duas retentativas do monitor
  mais até 1 min do grupo;
- limite: o Forgejo tem um monitor em cada grupo, então este cenário manda
  quatro e-mails como antes. A redução aparece na queda de um host inteiro
  (o Pi: ~15 monitores, um e-mail), não ensaiada.

Com isso, o aviso externo do cenário de indisponibilidade do critério de
saída está cumprido.

**Falha do aviso do Kuma no ntfy em 10/12/2026** (#186, ADR 0049). A
recusa de 04 a 06/12 só apareceu no ensaio porque estava só no log do
Kuma. O container `uptime-kuma` passou ao driver `journald`, o Alloy da VPS
o escolhe pelo nome (`servico="uptime-kuma"`, tenant `vps`) e a regra
*Aviso do Kuma falhou* avisa pelo ntfy, sem passar pelo investigador. O
Kuma saudável escreve quase nada: em ~36 h, as linhas regulares foram as
do começo diário que o backup provoca, daí a *Fonte sem logs
(vps: uptime-kuma)* com 26 h. O log de 04 a 06/12 se perdeu com a recriação do
container em 07/12, então a regra foi conferida por ensaio, não pelas
recusas reais.

Aplicado do código `20a7a5a`, na ordem Alloy, Kuma e observabilidade. No
Loki, as 24 primeiras linhas do Kuma batiam com o journal: nenhuma se
perdeu. O ensaio de `ansible/docs/uptime-kuma.md` passou de ponta a ponta.
Às 13:59:36 UTC o Kuma registrou `Cannot send notification to teste-falha`
(`ENOTFOUND smtp.invalid`). A linha chegou ao Loki, a regra foi a
`alerting` e o ntfy avisou no celular. Apagados o monitor e o aviso, a
regra voltou ao normal às 14:05 UTC, e o Grafana mandou o *resolvido*. A
primeira tentativa não testou nada: o monitor novo veio com `E-mail` e
`Matrix` marcados, por serem padrão, e a queda saiu por eles sem erro. O
passo 2 do ensaio agora manda desmarcar os dois.

Para cada ensaio, registrar os SHAs do cenário e do código correspondente,
comandos literais, versões, resultado, alcance e limites. Usar cópias
independentes no `lab`. Nos PRs de implementação, documentar os passos
manuais nos guias dos serviços, com comando, verificação e o motivo de serem
manuais. Registrar em ADR, junto da implementação, as decisões duradouras
confirmadas pelo ensaio. As execuções com efeitos seguem as autorizações do
contrato de evidências.

## Issues e referências

- [#61](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/61) investiga
  os travamentos do Pi. O Loki remoto pode preservar eventos já recebidos
  antes da interrupção, o que ajuda a recuperar a cronologia.
- [#83](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/83) acompanha
  a auditoria que identificou a necessidade de limitar os logs locais. A
  retenção do Loki e a rotação local resolvem problemas complementares.
- [#120](https://forge.nextlevelcode.pro/nextlevelcode/infra/issues/120) trata
  do canal de notificações do Uptime Kuma.
- [Tutorial de Grafana e Prometheus](https://www.youtube.com/watch?v=vf5MJLoXUG0)
  e [tutorial de investigação com MCP](https://www.youtube.com/watch?v=7rZBNklWOJE)
  embasam o fluxo de telemetria até o alerta e a investigação.
- [Prometheus](https://prometheus.io/docs/introduction/overview/),
  [Grafana Alloy](https://grafana.com/docs/alloy/latest/introduction/)
  e [Loki monolítico](https://grafana.com/docs/loki/latest/get-started/deployment-modes/)
  servem de referência para a coleta e a correlação.
