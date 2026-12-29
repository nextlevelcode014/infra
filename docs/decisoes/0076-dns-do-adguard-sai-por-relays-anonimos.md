# 0076. O DNS do AdGuard sai por relays anônimos, com um Unbound local de reserva

- **Status:** Aceita, substituída em parte pela 0077 (número de relays por resolvedor)
- **Data:** 2026-12-29
- **Aceite:** 2026-12-29, desenho escolhido pelo responsável na #255, depois do ensaio no `lab`.

## Contexto

Com DoH direto ([0067](0067-adguard-usa-dns4eu-com-cloudflare-de-fallback.md)),
o resolvedor público vê quem pergunta e o que pergunta. O DNSCrypt anonimizado
separa as duas informações: o relay vê o IP de quem pergunta e não lê a
consulta; o resolvedor lê a consulta e só vê o IP do relay.

O ensaio também mostrou que o AdGuard tenta um upstream DoH mais de uma vez
antes do fallback. Com 3 s de `upstream_timeout`, a reserva só responde depois
de 9 s quando o upstream fica mudo, e o 0067 contava com 3 s.

## Decisão

O único upstream do AdGuard é um dnscrypt-proxy no mesmo compose, sem porta
publicada:

- **Três resolvedores, com dois relays cada,** sempre de operadores diferentes
  do resolvedor. Só entram os que declaram não guardar log, não filtrar e
  validar DNSSEC.
- **Nenhum caminho sem relay:** `skip_incompatible` ligado e
  `direct_cert_fallback` desligado. O padrão dos dois consulta o resolvedor
  direto quando o relay não serve.
- **A reserva é um Unbound recursivo** no mesmo compose, no `fallback_dns`. Ele
  também é o bootstrap das listas de resolvedores e relays, que são assinadas.
- **O healthcheck encerra o dnscrypt-proxy na terceira falha seguida,** e o
  Docker o sobe de novo. O programa só troca de relay ao renovar o
  certificado, de hora em hora, ou ao subir.
- **O `upstream_timeout` é 1,5 s.** O AdGuard tenta um upstream comum duas
  vezes, então a reserva entra em 3 s.
- **Um monitor próprio avisa quando a reserva está em uso.** O monitor do DNS
  não vê a diferença: com a reserva, ele segue verde.
- **O binário é o do release oficial,** numa imagem construída no host. O
  Dockerfile guarda o SHA-256 do arquivo conferido com a chave minisign do
  projeto.

O resto do 0022 e do 0067 continua valendo: o mecanismo que mescla as chaves
no YAML, o restore que reaplica o DNS e o filtro só no AdGuard.

## Alternativas descartadas

- **Continuar no DoH direto:** um provedor só vê o IP e todas as consultas.
- **Unbound recursivo como caminho normal:** tira o resolvedor público, mas
  entrega todas as consultas em texto puro à rede de saída.
- **DoH de um provedor público como reserva:** a consulta iria cifrada, mas
  com o IP e a pergunta juntos no mesmo provedor.
- **Sem reserva:** nenhuma consulta sairia sem anonimização, mas uma falha dos
  relays deixaria a rede sem DNS.
- **Oblivious DoH:** a mesma separação, com menos relays e resolvedores
  disponíveis.
- **Imagem de container da comunidade:** mais um terceiro no caminho do DNS,
  para um binário que já vem assinado.
- **Um container que reinicia os `unhealthy`:** precisaria do socket do Docker,
  que equivale a root no host.

## Consequências

- Relay e resolvedor só ficam separados se os operadores não combinarem.
  Trocar um par exige conferir quem opera os dois lados.
- São operadores pequenos. A redundância vem de três rotas, não de anycast.
- Na falha de todas as rotas, a consulta sai em texto puro até o reinício
  achar outra. O monitor avisa.
- O deploy espera uma rota anônima responder. Sem nenhuma, ele falha antes de
  mudar os upstreams.
- Atualizar o dnscrypt-proxy e o Unbound é por PR, porque as imagens são
  construídas aqui.

## Referências

- [dnscrypt-proxy: Anonymized DNS](https://github.com/DNSCrypt/dnscrypt-proxy/wiki/Anonymized-DNS)
- [Listas de resolvedores e relays](https://github.com/DNSCrypt/dnscrypt-resolvers)
- [Ensaio no lab](https://forge.nextlevelcode.pro/nextlevelcode/lab/src/branch/main/experimentos/dns-anonimo/README.md)
