# 0072. Os SLOs saem das requisições reais dos Caddys, com alerta por ritmo de gasto

- **Status:** Aceita, substituída em parte pela 0079 (como o Forgejo é medido)
- **Data:** 2026-12-23

## Contexto

Uptime e latência eram só observados. Os alertas *Latência alta* e *Taxa de
erros 5xx alta* (ADR 0038) têm limite fixo: dizem que algo está ruim agora,
mas não quanto de falha é aceitável nem quanto já foi gasto (#233).

## Decisão

- **SLO para o que trava o trabalho quando para:** Forgejo e Vaultwarden. Os
  demais seguem só com monitor. Uma meta que não muda nenhuma decisão ao
  estourar só gera aviso para ignorar.
- **O indicador vem das requisições que já passam pelos Caddys.** Na
  disponibilidade, a fração sem 5xx; na latência, a fração até um limite, sem
  as conexões WebSocket. O monitor do Uptime Kuma passa pelo mesmo caminho a
  cada minuto e garante um mínimo de tráfego no Vaultwarden.
- **Metas em 30 dias: 99,5 % sem erro e 99 % rápidas** (1 s no Forgejo, 0,5 s
  no Vaultwarden), escolhidas depois de medir a linha de base. 99,9 % deixa
  43 min por mês, menos do que as atualizações gastam.
- **Dois alertas, pelo ritmo do gasto,** cada um com uma janela longa e uma
  curta: 14,4x em 1 h e 5 min, e 6x em 6 h e 30 min. Os de limite fixo
  continuam, porque olham o caminho inteiro sem depender de meta.
- **O Forgejo é medido no Caddy da VPS inteiro,** sem separar por site.
- **As regras são geradas de `observabilidade_slos`,** um item por serviço.

## Alternativas descartadas

- **`per_host` no Caddy da VPS:** separaria o Forgejo, mas o site é um
  curinga público, e o Caddy cria um histograma para cada nome que chegar sob
  ele. O filtro do ADR 0044 protege o disco do Prometheus, não a memória do
  Caddy, que qualquer um na internet faria crescer.
- **Trocar o curinga pelos nomes exatos:** limita o rótulo, mas muda a emissão
  dos certificados do caminho público por um ganho pequeno, porque quase todo
  o tráfego desse Caddy é do Forgejo.
- **Blackbox Exporter:** mais um serviço para manter, e o Uptime Kuma já faz
  a sonda.
- **Sloth ou Pyrra,** que geram estas regras: valem com muitos serviços. Para
  dois, um template curto basta, sem ferramenta nova.

## Consequências

- A página de status e o Uptime Kuma entram na conta do Forgejo. Se outro
  site público ganhar tráfego, esta decisão precisa ser revista.
- Queda do Proxmox ou da VPS vira falta de dado, e não erro contado. Quem
  avisa é a *Alvo sem coleta* e o Uptime Kuma.
- O backup para os dois serviços por alguns minutos, toda noite, e isso conta
  no orçamento: é tempo fora para quem usa. Uma parada do Forgejo acima de uns
  4 min avisa. Se isso virar rotina, encurta-se a parada, em vez de esconder
  a janela.
- Com uma requisição por minuto, cinco falhas em uma hora já avisam no
  Vaultwarden.
- A retenção do Prometheus (30 dias) é a janela do SLO: diminuí-la encurta a
  conta sem erro nenhum.
