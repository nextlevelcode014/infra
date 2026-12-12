# 0039. Os plugins do Grafana vêm só da imagem

- **Status:** Aceita, complementada pela 0057
- **Data:** 2026-12-04

## Contexto

Medindo o consumo da observabilidade (#158) logo depois da recriação do LXC,
o Grafana tinha 633 MiB de RAM e 423 MB no volume, contra 82 MiB e 3 MB do
Prometheus. O volume não guardava dado nenhum: eram 421 MB de plugins.

O Grafana 13 tem um instalador de fundo (`plugin.backgroundinstaller`) que, a
cada subida, pede ao grafana.com uma lista fixa no código de 19 plugins:
fontes de dados (CloudWatch, MySQL, MSSQL, Tempo…) e apps de *drilldown*.
Para as fontes de dados que já vêm na imagem, ele baixa a versão mais nova e
ela passa a valer sobre a da imagem: o Prometheus registrado como 13.2.7
virou 13.3.2, o Loki 13.2.5 virou 13.2.6. O `GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES=false`
não cobre isso: ele só desliga o aviso de versão nova.

Toda fonte de dados com backend roda num processo próprio, usada ou não:
eram 14 processos de 22 a 38 MiB, dos quais a stack usa dois.

## Decisão

- **Sem pré-instalação** (`GF_PLUGINS_PREINSTALL_DISABLED`). O que roda é o
  que a tag da imagem traz, como em todo o repo (ADR 0005), e a recriação
  não depende do grafana.com.
- **Sem instalar plugin pela interface** (`GF_PLUGINS_PLUGIN_ADMIN_ENABLED`).
  Plugin novo entra pelo código ou não entra.
- **Fontes de dados que a stack não usa ficam desligadas**
  (`GF_PLUGINS_DISABLE_PLUGINS`), pela lista
  `observabilidade_grafana_plugins_desligados`. Fica no ar só o que os
  painéis e as regras usam: Prometheus e Loki, mais as internas do Grafana.
- **O role apaga o conteúdo do `plugins/` do volume.** Com as duas opções
  acima, nada legítimo chega ali; o que houver vale sobre a imagem e sai.

## Alternativas descartadas

- **Só desligar a pré-instalação:** param os downloads, mas as fontes de
  dados que vêm na imagem (Elasticsearch, InfluxDB, Jaeger…) continuam
  subindo um processo cada.
- **Fixar a versão de cada plugin no `preinstall`:** mantém a tag fixa, mas
  segue baixando do grafana.com a cada recriação e acrescenta uma lista de
  versões para manter, sem ganho para o que a stack usa.
- **Manter os apps de drilldown** (Logs, Metrics, Traces, Profiles): são
  telas de exploração por cima do Explore, que continua. Nenhum painel nem
  regra depende deles.

## Consequências

- Atualizar o Prometheus e o Loki do Grafana é trocar a tag da imagem.
- Fonte de dados nova: tirar o nome de `observabilidade_grafana_plugins_desligados`.
  Plugin que não vem na imagem pede um ADR novo: o caminho natural seria
  `preinstall_sync` com versão fixa.
- O Grafana ainda baixa do grafana.com, a cada 10 dias, a chave pública que
  confere a assinatura dos plugins (`public_key_retrieval_disabled`). Com
  todo plugin vindo da imagem ela quase não tem uso, mas desligá-la ficou
  fora desta decisão (#162).
