# 0067. O AdGuard consulta o DNS4EU e só recorre à Cloudflare quando ele falha

- **Status:** Aceita, substituída em parte pela 0076 (provedores, fallback, bootstrap e timeout)
- **Data:** 2026-12-21
- **Aceite:** 2026-12-21, provedores, fallback, timeout e bootstrap escolhidos pelo responsável na #70.

## Contexto

O [0022](0022-dns-do-adguard-declarado-com-provedores-independentes.md)
declarou Quad9 e Mullvad como upstreams DoH do AdGuard em modo `parallel`,
com bootstrap Quad9 e Cloudflare. A Mullvad encerrou o DNS público
criptografado, e o Quad9 mostrou falhas de conectividade recorrentes. Com um
provedor encerrado e o outro instável, a redundância que o 0022 buscava
deixou de existir.

Em `parallel`, cada consulta vai a todos os upstreams e a primeira resposta
atende. Com dois provedores de latência muito diferente, o mais rápido
responde quase sempre, e os dois recebem todas as consultas: o dobro de
exposição, com um só provedor útil.

O [0023](0023-dns-publico-dos-lxcs-independente-do-pi.md) já escolheu
DNS4EU Unfiltered e Cloudflare para o DNS público dos LXCs.

## Decisão

O AdGuard tem um upstream só, o DNS4EU Unfiltered
(`https://unfiltered.joindns4.eu/dns-query`). A Cloudflare
(`https://cloudflare-dns.com/dns-query`) fica no `fallback_dns`, que o
AdGuard só usa quando o upstream não responde. O modo passa a `load_balance`,
o padrão do AdGuard, indiferente com um upstream só, e o `upstream_timeout`
passa a 3 s. O bootstrap passa a ser
DNS4EU (`86.54.11.100`, `86.54.11.200`) e Cloudflare (`1.1.1.1`, `1.0.0.1`),
e o Quad9 sai do AdGuard. Onde ele ainda está (Uptime Kuma e runner) é a
#253.

Os dois provedores são as variantes sem filtro: quem filtra é o próprio
AdGuard. O role `adguard_dns` passa a gerenciar também o `fallback_dns` e o
`upstream_timeout`. O
resto do 0022 continua valendo (o mecanismo de mesclar as chaves gerenciadas
no YAML, a parada só com diferença e o restore que reaplica o DNS).

## Alternativas descartadas

- **DNS4EU e Cloudflare em `parallel`:** a Cloudflare responderia quase tudo
  e os dois provedores veriam todas as consultas.
- **DNS4EU e Cloudflare em `load_balance`:** cada consulta vai a um provedor
  só, mas o sorteio pesa pela velocidade, e a Cloudflare ficaria com a maior
  parte do tráfego.
- **DNS4EU e AdGuard DNS Non-filtering:** evitaria a Cloudflare, mas a
  latência do AdGuard DNS ainda está em avaliação (#71).
- **Operadores sem fins lucrativos (Digitale Gesellschaft, Applied
  Privacy):** dão mais privacidade, mas são operadores pequenos, sem anycast
  global, com latência e disponibilidade menores para o DNS de toda a rede.
- **Fallback com o `upstream_timeout` padrão (10 s):** o fallback só entra
  depois que o upstream estoura esse prazo, e os clientes desistem antes (a
  glibc espera 5 s por tentativa). Numa queda silenciosa do DNS4EU, a rede
  ficaria sem DNS com a Cloudflare no ar.
- **Manter o Quad9 no bootstrap:** deixa no caminho o provedor que já falhou,
  justamente na etapa de que os upstreams dependem.

## Consequências

Um único provedor recebe o tráfego normal, e a Cloudflare só vê consultas
durante uma falha do DNS4EU. Em troca, a latência das consultas sem cache é a
do DNS4EU, mais alta que a da Cloudflare; o cache do AdGuard e a conexão DoH
reaproveitada atenuam. Numa queda do DNS4EU, cada consulta sem cache espera
até 3 s antes de o fallback atender. Uma resposta legítima mais lenta que
isso também vai à Cloudflare.

A infra passa a usar o mesmo par de provedores públicos nos LXCs (DoT do
resolved) e no AdGuard (DoH), com o DNS4EU preferido nos dois.

O DNS4EU aplica bloqueios por ordem judicial também na variante sem filtro,
e os termos dele preveem uso pessoal. Se isso mudar, trocar o provedor é
trocar os defaults do role `adguard_dns`, o drop-in dos LXCs e o
`dns_servers` do Terraform (`terraform/local.tf`).

## Referências

- [DNS4EU: endpoints e variantes](https://joindns4.eu/for-public)
- [Cloudflare: DNS over HTTPS](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/)
- [AdGuard Home: `upstream_mode` substitui `all_servers` e `fastest_addr` (v0.107.44)](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v0.107.44)
- [Mullvad: encerramento do DNS público](https://mullvad.net/en/blog/shutting-down-our-public-encrypted-dns-servers-and-sponsoring-quad9-instead)
