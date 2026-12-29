# AdGuard no Raspberry Pi

`playbooks/adguard.yml` sobe o AdGuard no Pi com o DNS publicado nos IPs do
próprio host e a interface web atrás do Caddy:

| O quê | Onde |
|---|---|
| DNS para a LAN (roteador) | `lan_ip:53` (hoje `192.168.18.99`), TCP/UDP |
| DNS para a tailnet | `ts_ip:53`, TCP/UDP |
| Interface web | `https://adguard.lab.nextlevelcode.pro` (Caddy → `ts_ip:8084`, rota em `caddy_lab_pi_routes`) |
| Dados | `/mnt/secure/appdata/adguard` (`adguard_data_dir`): `conf/` e `work/` |

O DNS escuta nos dois IPs e nunca em `0.0.0.0`: o `systemd-resolved` do host
ocupa `127.0.0.53`. O DHCP do AdGuard fica desligado: quem distribui IP é o
roteador.

## Por onde a consulta sai

```
 clientes ─► AdGuard (filtro e cache)
               │
               ├─ normal ──► dnscrypt-proxy ─► relay ─► resolvedor
               │                          vê o IP,    lê a consulta,
               │                          não a lê    não vê o IP
               │
               └─ reserva, em 3 s ──► Unbound ─► servidores autoritativos
                                      em texto puro
```

Os três ficam no mesmo compose, numa rede com IP fixo, e só o AdGuard publica
porta (ADR 0076 e 0077). Os resolvedores e os relays estão em
`roles/adguard/templates/dnscrypt-proxy.toml.j2` ("Trocar um relay", abaixo).

O dnscrypt-proxy não troca sozinho um relay que morreu: ele sorteia outro só
ao renovar o certificado, de hora em hora, ou ao subir. Por isso o healthcheck
o encerra na terceira falha seguida, e o Docker o sobe de novo. **Não use
`fragments_blocked`:** com relay, o programa passa a ignorar o resolvedor.

O AdGuard aponta para eles por `roles/adguard_dns/defaults/main.yml`, aplicado
pelo Ansible no deploy e no restore:

| Variável | Padrão |
|---|---|
| `adguard_dns_upstreams` | o dnscrypt-proxy (`10.53.53.3`) |
| `adguard_dns_fallback` | o Unbound (`10.53.53.4`) |
| `adguard_dns_bootstrap` | o Unbound; sem uso com upstream por IP, mas o AdGuard exige um |
| `adguard_dns_mode` | `load_balance`, indiferente com um upstream só |
| `adguard_dns_upstream_timeout` | `1.5s` |

O AdGuard tenta um upstream comum duas vezes antes do fallback, então 1,5 s dá
3 s até a reserva, abaixo dos 5 s em que a glibc desiste.

O role mescla somente `dns.upstream_dns`, `dns.fallback_dns`,
`dns.bootstrap_dns`, `dns.upstream_mode` e `dns.upstream_timeout` no `AdGuardHome.yaml`. Preserva usuários, filtros, regras
e as demais opções, mas a serialização pode mudar a formatação do YAML.
Se houver diferença, para o container, relê o arquivo após a parada, grava
sem exibir conteúdo no diff e religa se ele estava rodando. Sem diferença,
não reinicia. `--check --diff` só informa a necessidade de mudança.
`upstream_dns_file` precisa estar vazio: o role recusa uma fonte externa
que teria precedência sobre a lista declarada. Decisão: ADR 0022, 0067
e 0076.

## Antes de aplicar

- **ACL** (`tailscale/policy.hujson`), já na política: membros e `tag:vps`
  → `tag:pi` em `udp:53` e `tcp:53`, e `tag:caddy` → `tag:pi:8084`. Sem isso,
  o DNS da tailnet não responde e a interface não abre pelo Caddy.
- **Reserva fixa do Pi no roteador.** O Pi pega IP por DHCP, e o DNS da LAN
  depende de o `lan_ip` não mudar (passo 6 da instalação).

## Instalação

1. **Testar no pi-lab** (sem config, o AdGuard sobe no assistente de
   instalação e não responde DNS; o teste são os containers, as portas e a
   rota anônima):

   ```bash
   ansible-playbook playbooks/adguard.yml --limit pi_staging
   ssh root@10.50.0.203 'docker logs adguardhome 2>&1 | tail -3; ss -lun | grep ":53 "'
   ```

   Confira: os logs mostram o assistente (`starting the initial setup`) e a
   53/udp escuta em `10.50.0.203`. O deploy já esperou uma rota anônima
   responder. Para ver por qual relay cada resolvedor saiu, e se a reserva
   resolve:

   ```bash
   ssh root@10.50.0.203 'docker logs adguard-dnscrypt 2>&1 | grep -E "Anonymizing|rtt"; docker exec adguard-dnscrypt nslookup -type=a example.com 10.53.53.4'
   ```

   Confira: pelo menos um resolvedor com `OK (DNSCrypt)`, e o `nslookup`
   devolve endereços.

2. **Dados.** Com backup a trazer, restaure antes de aplicar
   (`docs/adguard-restore.md`): o AdGuard já sobe com a config, e o passo 4
   não se aplica.

3. **Aplicar no Pi.** Primeiro o monitor na VPS: sem ele, o Uptime Kuma recusa
   o aviso das rotas anônimas.

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml
   ansible-playbook playbooks/adguard.yml --limit rpi --check --diff
   ansible-playbook playbooks/adguard.yml --limit rpi
   ```

   Confira, de um computador da tailnet (com a config já no lugar):

   ```bash
   dig +short @<ts_ip> nextlevelcode.pro
   dig +short @<ts_ip> doubleclick.net
   ```

   O primeiro devolve o IP; o segundo, `0.0.0.0` (bloqueado). E, para o aviso:

   ```bash
   ssh ubuntu@nextlevelcode 'sudo systemctl start adguard-rotas.service && systemctl status adguard-rotas.service --no-pager | tail -3'
   ```

   Termina em `Deactivated successfully`, e o monitor *AdGuard (rotas
   anônimas)* fica verde.

4. **Assistente, só em instância nova.** Sem config, o AdGuard serve o
   assistente na porta 3000 do container, que o compose não publica. Abra
   por um túnel SSH até o IP do container. É manual porque o assistente cria
   o usuário admin, e a senha não deve passar pelo repo.

   ```bash
   ssh ubuntu@nextlevelcode.<tailnet>.ts.net \
     "docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' adguardhome"
   ssh -L 3000:<ip-do-container>:3000 ubuntu@nextlevelcode.<tailnet>.ts.net
   ```

   Em `http://localhost:3000`: interface web na porta **80** e DNS na **53**,
   as duas em todas as interfaces (é a rede do container; quem limita aos
   IPs do host é o compose). Crie o admin e guarde a senha no Vaultwarden.
   Depois do assistente, reaplique os valores declarados:

   ```bash
   ansible-playbook playbooks/adguard.yml --limit rpi
   ```

   O assistente inicial continua manual porque cria a credencial de admin.
   Upstreams, bootstrap e modo passam a ser gerenciados pelo Ansible.

   Confira: os dois `dig` do passo 3 respondem como lá.

5. **Caddy** (o do Proxmox e o reserva do Pi leem a mesma rota):

   ```bash
   ansible-playbook playbooks/caddy.yml
   ansible-playbook playbooks/caddy-pi.yml
   ```

   Confira: `https://adguard.lab.nextlevelcode.pro` abre o login do AdGuard, e
   o Query Log mostra as consultas de um dispositivo da tailnet.

6. **Roteador OpenWrt.** É à mão porque o Ansible não gerencia o roteador.

   Reserva fixa para o Pi, com o MAC dele
   (`ssh ubuntu@nextlevelcode cat /sys/class/net/eth0/address`), e o AdGuard
   como DNS da LAN (opção 6 do DHCP), para cada dispositivo consultar o
   AdGuard direto e aparecer com o próprio IP no Query Log. No roteador:

   ```bash
   uci add dhcp host
   uci set dhcp.@host[-1].name='nextlevelcode'
   uci set dhcp.@host[-1].mac='<MAC do Pi>'
   uci set dhcp.@host[-1].ip='192.168.18.99'
   uci add_list dhcp.lan.dhcp_option='6,192.168.18.99'
   uci commit dhcp
   /etc/init.d/dnsmasq restart
   ```

   Confira num dispositivo da LAN, depois de renovar o DHCP: o DNS dele é
   `192.168.18.99`, e `doubleclick.net` resolve para `0.0.0.0`.

7. **Nameservers da tailnet no console do Tailscale** (DNS → Nameservers):
   AdGuard (`ts_ip` do Pi) e Cloudflare como reserva global, conforme o
   paliativo registrado na issue #66. O DNS da tailnet não está na
   `policy.hujson`, por isso este passo ainda é manual.

   Os LXCs com `tag:caddy` e `tag:proxmox-lxc` não têm acesso à porta 53 do
   Pi pela ACL atual; dependem da reserva. A autonomia do DNS dos LXCs é
   tratada na #66. A reserva pública não oferece os filtros locais do AdGuard.

   Confira num dispositivo da tailnet:

   ```bash
   tailscale dns status
   dig +short @<ts_ip> doubleclick.net
   ```

   O status deve mostrar AdGuard e Cloudflare; a consulta direta ao Pi deve
   devolver `0.0.0.0` se a regra de bloqueio estiver ativa.

8. **Primeiro backup:**

   ```bash
   ssh -t ubuntu@nextlevelcode sudo borgmatic -c /etc/borgmatic/adguard.yaml --verbosity 1 --stats
   ```

   Confira: o monitor *Backup AdGuard* fica verde no Uptime Kuma.

## Backup

Prefixo `adguard-*`, no borgmatic do Pi (`/etc/borgmatic/adguard.yaml`,
`docs/backup.md`). Leva `conf/` e `work/`, **sem** o `querylog.json` (o log
de todas as consultas DNS da casa: centenas de MB e o dado mais sensível).
**Não para o AdGuard**: parar o DNS derruba a rede da casa, a config é um
arquivo pequeno, e o `stats.db`, se sair inconsistente, só perde
estatística. Monitor *Backup AdGuard*. Restore: `docs/adguard-restore.md`.

## Operação

### Conferir DNS após aplicar ou restaurar

```bash
dig @192.168.18.99 nextlevelcode.pro +short
ssh ubuntu@nextlevelcode 'docker logs --since 5m adguardhome 2>&1 | tail -30'
```

Confira: a consulta responde e não há falhas contínuas de resolução. Um
upstream que falha pode gerar `exchange failed` antes de o fallback
atender; isso isoladamente não indica indisponibilidade se o fallback atende (depois
de 3 s). Não publique
logs brutos: podem conter nomes consultados.

Para conferir só as opções gerenciadas, sem expor usuários ou outras opções:

```bash
ssh ubuntu@nextlevelcode sudo cat /mnt/secure/appdata/adguard/conf/AdGuardHome.yaml | \
  awk '/^[[:space:]]+(upstream_dns|fallback_dns|bootstrap_dns|upstream_mode|upstream_timeout):/ {mostrar=1; print; next} mostrar && /^[[:space:]]+- / {print; next} {mostrar=0}'
```

Confira: `10.53.53.3` no `upstream_dns`, `10.53.53.4` no `fallback_dns` e no
bootstrap, modo `load_balance` e `upstream_timeout: 1.5s`.
Reaplique o playbook: as tasks DNS não devem mudar nem parar o container.

### Atualizar

Versão exata em `adguard_image` (projeto `0.x`, e ele migra o
`AdGuardHome.yaml` ao subir): o `pi-atualizar.yml` não muda essa imagem.
Para subir, leia as notas da versão e troque a variável num PR. Depois do
merge, confira que o monitor *Backup AdGuard* está verde (o archive é a
volta se a migração do yaml der errado) e reaplique só no Pi:

```bash
ansible-playbook playbooks/adguard.yml --limit rpi
```

Sem o `--limit rpi`, o playbook roda também no pi-lab. O DNS da casa cai por
alguns segundos enquanto o container é recriado. Confira:
`ssh ubuntu@nextlevelcode docker inspect -f '{{.Config.Image}}' adguardhome`
mostra a tag nova, e `dig +short @<lan_ip> doubleclick.net` devolve
`0.0.0.0`.

**dnscrypt-proxy.** A versão e os dois SHA-256 ficam em
`roles/adguard/files/dnscrypt/Dockerfile`. Leia as notas da versão, baixe os
dois tarballs e os `.minisig`, e confira a assinatura antes de copiar o hash:

```bash
v=<versão>; for a in arm64 x86_64; do f=dnscrypt-proxy-linux_$a-$v.tar.gz; curl -fsSLO https://github.com/DNSCrypt/dnscrypt-proxy/releases/download/$v/$f -O https://github.com/DNSCrypt/dnscrypt-proxy/releases/download/$v/$f.minisig; minisign -Vm $f -P RWTk1xXqcTODeYttYMCMLo0YJHaFEHn7a3akqHlb/7QvIQXHVPxKbjB5 && sha256sum $f; done
```

É à mão porque a conferência da assinatura é o que dá valor ao hash.

**Unbound.** O pacote é o do Debian na data da imagem base. Suba a data em
`adguard_unbound_imagem_base` para levar as correções de segurança: o
`pi-atualizar.yml` não atualiza imagem construída aqui.

Depois do merge, reaplique o `adguard.yml` no pi-lab e no Pi. A imagem antiga
fica no host, e serve de volta: apague com `docker image rm` quando não
precisar dela.

### Rota anônima fora do ar

O monitor *AdGuard (rotas anônimas)* caiu: o DNS funciona, mas mais devagar e
em texto puro. O dnscrypt-proxy já está se reiniciando sozinho atrás de outro
relay. Veja o que ele acha:

```bash
ssh ubuntu@nextlevelcode 'docker ps --filter name=adguard-; docker logs --since 10m adguard-dnscrypt 2>&1 | grep -E "Anonymizing|rtt|TIMEOUT|live servers"'
```

Se os mesmos relays falham sempre, troque-os (abaixo). Se a mensagem do monitor é da reserva, veja
`docker logs adguard-unbound`.

### Trocar um relay

Um relay pode responder ao certificado e perder parte das consultas: o DNS
funciona, mas algumas levam 1,5 s a mais, e outras vão para a reserva. O
healthcheck e o monitor não veem isso, porque só contam falhas seguidas. Para
conferir, meça 100 nomes fora do cache, de um computador da tailnet. Leva meio
minuto:

```bash
for i in $(seq 100); do dig +tries=1 +time=8 @<ts_ip> "t$RANDOM$i.example.com" | awk '/Query time/{print $4}'; done | awk '$1>1500{n++} END{print NR" respondidas, "n+0" acima de 1500 ms"}'
```

Mais de 3 acima de 1500 ms, ou menos de 97 respondidas, pede a troca. Um
resultado bom vale só para os relays em uso, que mudam a cada hora e a cada
partida.

1. Veja quais estão em uso. São os três últimos:

   ```bash
   ssh ubuntu@nextlevelcode 'docker logs adguard-dnscrypt 2>&1 | grep Anonymizing | tail -3'
   ```

2. Meça esses pares e os candidatos na VM do lab, com a parte `pares` do
   [ensaio](https://forge.nextlevelcode.pro/nextlevelcode/lab/src/branch/main/experimentos/dns-anonimo/README.md)
   (a lista `PARES` do `ensaio.py`). O candidato sai da
   [lista](https://github.com/DNSCrypt/dnscrypt-resolvers), e o operador dele
   não pode ser o do resolvedor. Só entra par com até 3 perdidas em 80 (ADR
   0077).
3. Troque no `dnscrypt-proxy.toml.j2` e aplique. Só o dnscrypt-proxy é
   recriado, e a reserva atende enquanto isso:

   ```bash
   ansible-playbook playbooks/adguard.yml --limit rpi
   ```

   Confira: a medição do começo, de novo.

### Voltar ao DoH direto

Sem reverter o PR, para uma falha longa dos relays. Vale até a próxima
aplicação sem o `-e`:

```bash
ansible-playbook playbooks/adguard.yml --limit rpi -e adguard_esperar_rota=false -e '{"adguard_dns_upstreams": ["https://unfiltered.joindns4.eu/dns-query"], "adguard_dns_fallback": ["10.53.53.4"], "adguard_dns_bootstrap": ["86.54.11.100", "86.54.11.200"]}'
```

Para deixar as rotas anônimas de vez, reverta o PR, aplique o `adguard.yml` e
só depois o `uptime-kuma.yml`. O aviso não sai sozinho do Pi:

```bash
ssh ubuntu@nextlevelcode 'sudo systemctl disable --now adguard-rotas.timer && sudo rm /etc/systemd/system/adguard-rotas.{service,timer} /usr/local/bin/adguard-rotas && sudo systemctl daemon-reload'
```

### Roteador novo ou faixa da LAN nova

O AdGuard escuta no `lan_ip`, lido dos fatos. Se esse IP muda, o DNS da LAN
para até reaplicar o playbook. A tailnet também perde o AdGuard: o container
publica a 53 nos dois IPs, e num restart ou reboot não sobe se um deles
sumir. Até reaplicar, a tailnet segue pela reserva pública da tailnet.

1. **No roteador novo**, a reserva fixa do Pi (MAC de
   `cat /sys/class/net/eth0/address`) com um IP da faixa nova, e o nome
   `nextlevelcode` para ela. Reinicie a rede do Pi ou o Pi para ele pegar o IP.

   Confira: `ssh ubuntu@nextlevelcode.<tailnet>.ts.net ip -4 addr show eth0`
   mostra o IP reservado.

2. **Reaplicar o AdGuard**, que lê o IP novo dos fatos:

   ```bash
   ansible-playbook playbooks/adguard.yml --limit rpi
   ```

   Confira: `dig +short @<IP novo> doubleclick.net` devolve `0.0.0.0`.

3. **DNS da LAN** no roteador novo: o IP novo do Pi como servidor DNS
   entregue pelo DHCP (opção 6; no OpenWrt, os comandos do passo 6 da
   instalação com o IP novo). Confira num dispositivo da LAN, depois de
   renovar o DHCP, que o DNS dele é o IP novo.

4. Atualize o valor de hoje do `lan_ip` neste doc (a tabela do começo e o
   passo 6 da instalação).

Os passos no roteador são à mão: cada roteador tem a sua interface, e este
repo não gerencia nenhum.

## Limitações

- **Pi fora, LAN sem DNS.** Com a opção 6, os dispositivos da LAN só conhecem
  o AdGuard. Para ter fallback, em vez da opção 6 deixe o dnsmasq do OpenWrt
  como DNS dos clientes e o AdGuard como servidor dele
  (`uci add_list dhcp.@dnsmasq[0].server='192.168.18.99'` mais um público
  como segundo). O custo é o AdGuard passar a ver só o IP do roteador nas
  consultas.
- **Configuração parcialmente declarada.** Upstreams, bootstrap e modo vivem
  no código. Listas, regras e usuários ainda dependem do backup do
  `AdGuardHome.yaml`; esta mudança não automatiza o assistente inicial.
