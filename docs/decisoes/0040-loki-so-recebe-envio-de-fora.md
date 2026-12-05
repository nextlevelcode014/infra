# 0040. De fora do LXC, o Loki só recebe o envio de logs

- **Status:** Aceita, complementada pela 0041
- **Data:** 2026-12-05

## Contexto

O Loki da observabilidade roda sem autenticação, e o ADR 0037 deixou a porta
dele no IP Tailscale do LXC, com a ACL decidindo quem chega. Quem chega, porém,
usa a API inteira: envio, consulta, `/config` e exclusão de logs, que o
compactor habilita com `delete_request_store`.

Com uma fonte só, a VPS, o efeito era pequeno. Na segunda fonte (Pi, Forgejo,
Proxmox), a VPS, que é a máquina exposta à internet, passaria a ler e apagar
os logs das outras. Os containers da VPS (Anubis, Uptime Kuma, mailserver)
também, porque saem pela tailnet com o IP dela. O 0037 previa a correção
antes da segunda fonte (#157).

## Decisão

- **Um Caddy na frente do Loki, no mesmo compose** (`loki-entrada`), é o
  único publicado no IP Tailscale, na mesma porta `3100`. Ele repassa só
  `POST /loki/api/v1/push` e responde `403` ao resto.
- **O caminho é reescrito antes do repasse.** O matcher do Caddy compara o
  caminho normalizado, sem diferenciar maiúsculas e com `//` e `..`
  resolvidos, mas o proxy repassaria o original. A reescrita manda ao Loki
  exatamente `/loki/api/v1/push`, sem query string.
- **O Loki não publica porta.** O Grafana e o Prometheus falam com ele pela
  rede do compose.

A ACL, os testes dela e a URL do Alloy não mudam: a porta de fora continua
sendo a `3100`.

## Alternativas descartadas

- **`auth_enabled: true` no Loki:** liga a separação por tenant
  (`X-Scope-OrgID`), não autenticação. Quem manda o cabeçalho certo continua
  com a API inteira.
- **Autenticação básica no proxy, com senha no Alloy:** protege contra quem
  não tem a senha, mas a senha mora na VPS, que é justamente a fonte que não
  deve ler os outros. Sem limitar os caminhos, ela continuaria lendo e
  apagando. Fica como acréscimo possível, não como substituta.
- **Restringir pela ACL:** a ACL só conhece origem, destino e porta. Envio e
  consulta usam a mesma porta.
- **nginx ou o próprio Alloy como proxy:** o Caddy já é a ferramenta da
  infra, com a configuração validada pela mesma imagem que serve.

## Consequências

- Fonte nova de logs continua ganhando só um grant para a `tag:observabilidade:3100`,
  sem poder ler o que as outras enviaram.
- O Loki fica alcançável por inteiro só pela rede do compose: consulta e
  exclusão à mão passam pelo Grafana ou por um container dessa rede, como
  o guia já faz com o Prometheus em "Medir".
- A entrada é um ponto a mais no caminho dos logs. Se ela parar, os logs
  param de chegar como no Alloy parado, e quem avisa é a regra *Fonte sem
  logs*.
- Quem chega à `3100` ainda pode enviar logs com qualquer rótulo, inclusive
  em nome de outra fonte. Isso só se resolve com uma identidade por fonte.
