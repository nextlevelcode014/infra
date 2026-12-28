# Site público na VPS

`playbooks/site-publico.yml` gera o site (repo `nextlevelcode.pro`, Astro) no
computador e o publica na VPS. Quem o serve é o Caddy da VPS, como arquivo
estático ([ADR 0073](../../docs/decisoes/0073-site-estatico-no-caddy-da-vps.md)).

```
 computador                                  VPS
 commit ─► bun run build ─► dist ──envio──►  releases/<commit>/
                                                    ▲
                                  atual (link) ─────┘ ◄── Caddy ◄── visitante
```

| O quê | Onde |
|---|---|
| Endereço | `https://nextlevelcode.pro` e `https://www.nextlevelcode.pro`, sem redirecionar |
| Versões | `/srv/site/releases/<commit>`: a que está no ar e as duas anteriores |
| No ar | `/srv/site/atual`, um link para uma das versões |
| Bloco do Caddy | `roles/caddy/templates/Caddyfile.vps.j2`, "O site" |

O site é gerado do commit, e não da pasta aberta: rascunho e mudança sem PR
não vão ao ar. O playbook recusa publicar se alguma página citar o nome da
tailnet ou um IP Tailscale.

## Antes de aplicar

- `bun` e `git` no computador, e o clone do site em
  `~/Work/dev/nextlevelcode.pro` (outro caminho:
  `-e site_publico_repo=<caminho>`).
- O token da Cloudflare da VPS, que o Caddy já usa ([`caddy.md`](caddy.md)).

## Instalação

A ordem evita queda: o certificado sai por DNS-01, então a VPS fica pronta e
testada antes de o DNS mudar.

1. **Publicar a primeira versão:**

   ```bash
   log=~/.local/share/sbx-agente/site-$(date +%H%M).log; ansible-playbook playbooks/site-publico.yml > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: `ssh hetzner@hetzner readlink /srv/site/atual` mostra
   `releases/` e o hash da `main` do site.

2. **Pôr o bloco no Caddy.** Veja antes o que muda:

   ```bash
   log=~/.local/share/sbx-agente/caddy-vps-check-$(date +%H%M).log; ansible-playbook playbooks/caddy-vps.yml --check --diff > "$log" 2>&1; tail -5 "$log"
   ```

   ```bash
   log=~/.local/share/sbx-agente/caddy-vps-$(date +%H%M).log; ansible-playbook playbooks/caddy-vps.yml > "$log" 2>&1; tail -5 "$log"
   ```

   Confira que `https://forge.nextlevelcode.pro` continua respondendo.

3. **Testar na VPS antes do DNS.** O `--resolve` manda o nome para o IP da
   VPS só neste comando, e o `curl` confere o certificado:

   ```bash
   ip=$(dig +short forge.nextlevelcode.pro); for h in nextlevelcode.pro www.nextlevelcode.pro; do curl -sSI --resolve "$h:443:$ip" "https://$h/" | grep -iE '^(HTTP|server)'; done
   ```

   Confira: `HTTP/2 200` e `server: Caddy` nos dois. Erro de certificado no
   primeiro minuto é a emissão em andamento; se continuar, veja
   `sudo journalctl -u caddy` na VPS.

4. **Trocar o DNS** no painel da Cloudflare, zona `nextlevelcode.pro`, tudo em
   *DNS only*. É manual porque os registros desta zona fora do correio não
   estão no código:

   | Nome | O que fazer |
   |---|---|
   | `@` (apex) | um A com o IP público da VPS, no lugar do A, AAAA ou CNAME que houver |
   | `www` | apague o registro próprio, se houver: o curinga `*` já aponta para a VPS |

   Antes, anote tipo, valor e estado do proxy do que vai mudar. MX e TXT do
   apex são do correio: não mexa.

   Confira, passado o TTL do registro antigo:

   ```bash
   for h in nextlevelcode.pro www.nextlevelcode.pro forge.nextlevelcode.pro; do echo "$h $(dig +short @1.1.1.1 $h | tr '\n' ' ')"; done
   ```

   Os três mostram o mesmo IP. Para voltar, reponha os registros anotados.

5. **Criar o monitor** (*Site*, no grupo público):

   ```bash
   log=~/.local/share/sbx-agente/kuma-$(date +%H%M).log; ansible-playbook playbooks/uptime-kuma.yml > "$log" 2>&1; tail -5 "$log"
   ```

   Confira: o monitor *Site* fica verde no Uptime Kuma.

## Operação

### Publicar

Depois do merge no repo do site:

```bash
log=~/.local/share/sbx-agente/site-$(date +%H%M).log; ansible-playbook playbooks/site-publico.yml > "$log" 2>&1; tail -5 "$log"
```

Rodar de novo sem commit novo não muda nada. O `--check` diz se há versão nova
para enviar, mas não a gera.

### Voltar atrás

As versões guardadas, da mais nova para a mais velha:

```bash
ssh hetzner@hetzner 'command ls -t /srv/site/releases'
```

```bash
ansible-playbook playbooks/site-publico.yml -e site_publico_versao=<hash>
```

Use o hash inteiro. Se a versão ainda está na VPS, só o link muda, e o Forgejo
nem precisa estar no ar. Se não, ela é gerada de novo. A
próxima publicação sem o `-e` volta para a `main`.

## Backup

Não tem: o site inteiro sai do repo, que está no backup do Forgejo.

## Limitações

- A política de conteúdo (`Content-Security-Policy`) só deixa carregar do
  próprio domínio. Página que precise de recurso de fora fica sem ele, e o
  console do navegador diz por quê.
- Sem log de acesso, não há contagem de visitas.
