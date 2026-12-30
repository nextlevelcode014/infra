# Caddy

Três Caddys, todos do role `caddy`: binário custom com o plugin DNS-01 da
Cloudflare, Caddyfile do host e um drop-in do systemd.

| Caddy | Playbook | Atende | Token no SOPS |
|---|---|---|---|
| Proxmox (`caddy-lxc`) | `playbooks/caddy.yml` | `*.lab` | `vault_caddy_cloudflare_token` |
| VPS (`hetzner`) | `playbooks/caddy-vps.yml` | domínios públicos e `*.lab` que moram na VPS | `vault_caddy_vps_cloudflare_token` |
| Pi (reserva) | `playbooks/caddy-pi.yml` | `*.lab` quando o Proxmox cai (`docs/pi-recuperacao.md`) | `vault_caddy_pi_cloudflare_token` |

O token fica em `/etc/caddy/cf-token.env` (`root:caddy`, `0640`) e só é usado
para emitir e renovar certificado (DNS-01). Um token por Caddy: dá para
revogar um sem derrubar os outros, e a auditoria da Cloudflare mostra qual
deles agiu.

O drop-in troca o `ExecStart` do pacote, que usa `--environ` e imprimiria o
token no journal a cada start, e põe `Restart=on-failure`: no boot o Caddy do
Pi pode subir antes de o IP Tailscale existir.

## Antes de aplicar

Token na Cloudflare com escopo **Zone:DNS:Edit** na zona `nextlevelcode.pro`,
no SOPS com o nome da tabela (`inventory/group_vars/all.sops.yaml`,
[`docs/segredos.md`](../../docs/segredos.md)).

## Log de acesso

O Caddy da VPS grava log de acesso no bloco dos domínios públicos, e o do
Proxmox, no `*.lab` (abaixo). O do Pi não grava. O da VPS
vai ao journal, junto do log do serviço, em JSON. O site fica fora, de
propósito ([ADR 0073](../../docs/decisoes/0073-site-estatico-no-caddy-da-vps.md)), e o Matrix também, com as chamadas ([ADR 0078](../../docs/decisoes/0078-servidor-matrix-proprio-com-tuwunel.md) e [0082](../../docs/decisoes/0082-chamadas-do-matrix-pelo-livekit-na-vps.md)). A query string sai trocada
por `?REDACTED` e os cabeçalhos são apagados; o `User-Agent` fica no campo
`user_agent`. O log padrão, onde sai o de erro, leva o mesmo filtro
([ADR 0036](../../docs/decisoes/0036-log-de-acesso-do-caddy-sem-query-string-nem-cabecalhos.md)).

Confira depois de aplicar. O `forge` tem tráfego constante (o runner
consulta o Forgejo a cada poucos segundos), então a requisição de teste leva
um `User-Agent` próprio, que o filtro não apaga, para ser achada no meio das
outras:

```bash
curl -s -o /dev/null -A conferir-log-caddy "https://forge.nextlevelcode.pro/?segredo=1"
ssh hetzner@hetzner 'sudo journalctl -u caddy --since "-2 min" -o cat | grep conferir-log-caddy'
```

Deve aparecer uma linha com `"uri":"/?REDACTED"`, `status`, `duration`,
`remote_ip` e `"user_agent":"conferir-log-caddy"`, sem `segredo` e sem
`headers`.

O log de erro não se provoca sob demanda. Confira que nada desde a aplicação
saiu com cabeçalhos ou com query string, trocando a hora pela da aplicação:

```bash
ssh hetzner@hetzner 'sudo journalctl -u caddy --since "<hora da aplicação>" -o cat | grep -v "\"logger\":\"admin.api\"" | grep -c -e "\"headers\":" -e "\"uri\":\"[^\"]*?[^R]"'
```

Deve dar `0`. O `admin.api` fica de fora porque registra o próprio reload, um
`POST /load` de `127.0.0.1` com cabeçalhos do cliente local, sem segredo.

### No Proxmox

O `*.lab` leva o mesmo filtro com uma diferença: do caminho fica só o
primeiro trecho, porque os links de compartilhamento do Immich e do
Nextcloud levam o segredo no caminho
([ADR 0060](../../docs/decisoes/0060-log-do-caddy-do-proxmox-so-com-o-comeco-do-caminho.md)).
Confira depois de aplicar, com uma chave inventada:

```bash
curl -s -o /dev/null -A conferir-log-caddy "https://immich.lab.nextlevelcode.pro/share/segredo?key=segredo"
ssh root@proxmox 'pct exec 200 -- journalctl -u caddy --since "-2 min" -o cat' | grep conferir-log-caddy
```

Deve aparecer uma linha com `"uri":"/share"`, `status`, `duration` e
`"user_agent":"conferir-log-caddy"`, sem `segredo` e sem `headers`.

## Operação

### Trocar o token da Cloudflare

Faça isto em um Caddy de cada vez. Se o token vazou (em log, terminal ou
transcript), faça nos três: apagar o log não adianta, só a revogação inutiliza
o token. Os passos na Cloudflare são manuais porque criar token pede login no
painel, e a API exigiria um token com poder de criar tokens, mais perigoso que
o que se está trocando.

1. **Criar o token novo** em https://dash.cloudflare.com/profile/api-tokens →
   *Create Token* → *Edit zone DNS*, zona `nextlevelcode.pro`. Dê um nome que
   diga o host (`caddy-pi`, `caddy-vps`, `caddy-proxmox`).

   Confira: o token aparece na lista com o nome e o escopo certos.

2. **Pôr no SOPS**, na variável do host (tabela acima):

   ```bash
   sops inventory/group_vars/all.sops.yaml
   ```

3. **Aplicar** o playbook do host (o do Pi com `--limit rpi`):

   ```bash
   ansible-playbook playbooks/caddy-pi.yml --limit rpi
   ```

   Confira, com o token lido do próprio host (assim ele não passa pelo seu
   terminal nem pelo histórico do shell):

   ```bash
   ssh ubuntu@nextlevelcode 'sudo sh -c ". /etc/caddy/cf-token.env; curl -s -H \"Authorization: Bearer \$CLOUDFLARE_API_TOKEN\" \"https://api.cloudflare.com/client/v4/zones?name=nextlevelcode.pro\"" | grep -o "\"success\":[a-z]*"'
   ```

   Deve aparecer `"success":true`. É a mesma consulta que o Caddy faz para
   achar a zona. Não use o `/user/tokens/verify`: token de conta (prefixo
   `cfat_`) responde `Invalid API Token` ali mesmo estando bom. Na VPS é
   `ssh hetzner@hetzner`; no Proxmox, `ssh root@<ip do caddy-lxc>`.

4. **Revogar o token antigo** no mesmo painel (*Roll* ou *Delete*).

   Confira: só o token novo aparece com aquele nome.

Caddy fora do ar (o do Proxmox enquanto o notebook está desligado): revogue o
antigo já, deixe o SOPS com o novo e aplique quando o host voltar. Até lá
ele não renova certificado, e nada mais depende do token.

Confira que o token não aparece mais no log depois de um restart:

```bash
ssh ubuntu@nextlevelcode 'sudo journalctl -u caddy --since "-10 min" | grep -c CLOUDFLARE_API_TOKEN'
```

Deve dar `0`. Entradas mais antigas continuam lá com o token revogado, que
já não abre nada.
