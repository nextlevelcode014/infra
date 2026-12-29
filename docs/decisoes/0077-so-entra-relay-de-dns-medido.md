# 0077. Só entra relay de DNS medido com o seu resolvedor

- **Status:** Aceita
- **Data:** 2026-12-29
- **Aceite:** no merge do PR que a traz.

## Contexto

O [0076](0076-dns-do-adguard-sai-por-relays-anonimos.md) pede dois relays para
cada um dos três resolvedores. Um relay pode responder ao certificado, aparecer
como rota viva e ainda perder parte das consultas. Cada perda custa 1,5 s ou
manda a consulta à reserva, em texto puro, e o healthcheck não percebe, porque
só conta falhas seguidas. O dnscrypt-proxy sorteia o relay sem olhar a perda:
um ruim entre dois é usado em metade das partidas.

## Decisão

- Um par relay–resolvedor só entra depois de medido sozinho, com 80 consultas a
  nomes fora do cache, e com no máximo 3 perdidas ou acima de 1,5 s.
- Um resolvedor pode ficar com um relay só. O mínimo passa a ser do conjunto: a
  queda de qualquer operador de relay deixa pelo menos uma rota.

O resto do 0076 continua valendo.

## Alternativas descartadas

- **Manter o segundo relay mesmo com perda:** ele não é reserva do primeiro, os
  dois são sorteados por igual.
- **Healthcheck que mede a taxa de perda:** pediria muito mais consultas por
  hora, e o reinício só sortearia de novo entre os mesmos relays.

## Consequências

- Trocar um relay exige uma medição antes (`ansible/docs/adguard.md`, "Trocar
  um relay").
- A medição é uma foto: um relay bom pode piorar, e o guia tem o teste para
  conferir em uso.
