# DNS dos LXCs

`playbooks/lxc-dns.yml` configura DNS público independente do Raspberry Pi e
MagicDNS local. Não instala pacotes nem modifica o painel do Tailscale. O role
`lxc_dns` também entra pelo `common`, inclusive no pi-lab. Decisão: ADR 0023.

| Consulta | Caminho |
|---|---|
| Pública | stub local → DNS4EU Unfiltered ou Cloudflare em eth0, TLS obrigatório |
| FQDN da tailnet e nome curto | stub → MagicDNS local global, só nos LXCs com Tailscale |
| Docker sem DNS explícito | listener da ponte Docker → resolved → mesma seleção |

`roles/lxc_dns/defaults/main.yml` declara IP + SNI oficial, nesta preferência:
`86.54.11.100#unfiltered.joindns4.eu` e `1.1.1.1#one.one.one.one`.
O resolved mantém o servidor atual até detectar erro; não garante prioridade
estrita, paralelismo entre provedores ou retorno automático ao primeiro.

O drop-in de `eth0.network` declara `~.` e TLS obrigatório. O drop-in global
do resolved declara `100.100.100.100`, sem TLS, e o domínio privado como busca
e roteamento. O domínio mais específico vence `~.`. O nome real vem do SOPS.
Não há configuração nossa em tailscale0, timer ou script de reconciliação.
Na migração, depois de preparar o MagicDNS global, o role limpa com
`resolvectl revert tailscale0` o DNS/domínio transitório que a integração
anterior deixou nessa interface. O resolved persiste esse estado em `/run`;
reiniciar o daemon não basta para removê-lo. Reaplicações sem resíduo não
executam essa limpeza.

O Proxmox continua gerando IP e gateway em `/etc/systemd/network/eth0.network`.
O Ansible acrescenta `eth0.network.d/60-lxc-dns.conf`; não substitui o arquivo
base. `/etc/.pve-ignore.resolv.conf` protege o link para o stub do resolved.
O `resolv.conf` gerado em `/run` nunca é editado diretamente.

O bootstrap do Terraform usa os mesmos IPs, por DNS comum/53, antes do Ansible.
Ambos respondem a consultas UDP/53 e DoT autenticado. Não usar IP de serviço exclusivamente
DoT/DoH como nameserver comum do Terraform.

O par DNS4EU e Cloudflare está em cinco lugares. Para trocar de provedor, mude
todos:

- `roles/lxc_dns/defaults/main.yml` (LXCs);
- `roles/adguard_dns/defaults/main.yml` (AdGuard);
- `terraform/local.tf` (bootstrap dos LXCs);
- `vars/rede-runner.yml` (runner: [passos](forgejo-runner.md#atualizar-os-resolvedores-do-runner));
- `roles/uptime_kuma/templates/compose.yml.j2` (Uptime Kuma).

## Antes de aplicar

- Ubuntu LXC com resolved instalado, networkd **já ativo** e arquivo
  `/etc/systemd/network/<interface>.network` existente; o role recusa outro
  gerenciador de rede. `lxc_dns_interface` é `eth0` por padrão.
- TCP/853 liberado para pelo menos um dos dois provedores, certificados CA e
  relógio corretos. O relógio do LXC é o do host Proxmox.
- SSH pela bridge ou console do Proxmox disponível: não depender de MagicDNS
  para reparar DNS. Use a configuração SSH com salto já descrita em `proxmox.md`.
- Janela autorizada para recarregar a rede, reiniciar resolved e eventualmente
  Docker. Mudar estes arquivos não autoriza aplicar em produção.
- Sem mudança de topologia: a separação pressupõe que eth0 mantenha o escopo
  `~.`. Se a interface/configuração desaparecer, o escopo global pode voltar a
  receber consultas sem correspondência. Falha de provedores não remove `~.`.

O listener usa `docker0.ipv4.address`, ou `172.17.0.1` antes do Docker existir.
Troque o `lxc_dns_docker_address` no `group_vars/lxc` se usar outra ponte. Ele não ocupa a porta LAN
usada pelo AdGuard no pi-lab. O `daemon.json` é declarado inteiro
([`docker-daemon.md`](docker-daemon.md)): opção que o host tenha a mais para
o playbook em vez de se perder; DNS explícito nos composes mantém sua política.

## Testes locais

De dentro de `ansible/`, sem inventário real nem SOPS:

```bash
python3 -m unittest discover -s roles/lxc_dns/tests -p 'test_*.py' -v
python3 roles/lxc_dns/tests/integracao.py
python3 roles/lxc_dns/tests/integracao.py --rede-real --magicdns-real
python3 roles/lxc_dns/tests/provedores.py
```

Confira: os testes terminam com código zero e listam os cenários aprovados.
O primeiro testa restauração de arquivos, links quebrados, modos e ausências,
além da rejeição de manifestos inválidos. Com `systemctl` disponível, também
testa o rollback de habilitação permanente para `enabled-runtime` usando
`systemctl --root` numa árvore temporária. Não executa serviços no host.

`integracao.py` usa namespaces de usuário, montagem, PID e rede: `/etc`,
`/run`, `/proc`, `/sys` e D-Bus são próprios do teste. Requer ferramentas já
instaladas: `unshare` com subuids/subgids, `newuidmap`, `newgidmap`, iproute2,
D-Bus, systemd, OpenSSL, dig, Python, Jinja2 e PyYAML. Não instala nada.

Sem flags, usa provedores e MagicDNS fictícios e uma CA de teste confiada só no
namespace. Renderiza os templates reais, executa networkd e resolved reais,
verifica libc/getent, o listener da ponte, FQDN e nome curto, falha imediata e
handshake sem resposta em cada provedor, recuperação, falha simultânea,
reinícios dos dois daemons, limpeza de tailscale0 e DNS público sem MagicDNS.

`--rede-real` encaminha bytes TLS por sockets Unix para DNS4EU e Cloudflare
reais; o resolved de teste valida o certificado/SNI real. A falha é injetada
somente no transporte do teste. `--magicdns-real` usa o tailscaled **já ativo**
na máquina e o peer `caddy-lxc`, sem alterar preferências ou reiniciar o daemon.
O domínio e IP reais ficam só no diretório privado `/tmp/lxc-dns-integracao-*`,
fora do Git. Não publique esses logs. A indisponibilidade do MagicDNS nesse
ensaio é simulada no encaminhamento, nunca parando o Tailscale real.

Os artefatos e logs ficam no diretório temporário informado. O teste não altera
o host nem reutiliza a auth key. É manual porque precisa de namespaces locais
e, com as flags, de conectividade externa e Tailscale já autenticado.

`provedores.py` mede três consultas A de `example.com` por UDP e três por DoT
para cada provedor. A medição DoT inclui uma conexão nova e autenticação TLS;
não representa a latência de uma conexão persistente ou cache aquecido.
Para repetir a sondagem somente de leitura numa máquina, sem copiar arquivos:

```bash
ssh root@<ip-do-lxc> python3 - < roles/lxc_dns/tests/provedores.py
ssh root@<proxmox_host> python3 - < roles/lxc_dns/tests/provedores.py
ssh ubuntu@<host-do-pi> python3 - < roles/lxc_dns/tests/provedores.py
```

Confira: `sucessos: 3`, sem erros, nos quatro resultados. Isso mede conexões
diretas, não altera nem prova o failover do resolvedor configurado nesses hosts.

Para repetir a matriz com os binários do systemd de um LXC sem instalar
pacotes, copie apenas arquivos de leitura dele para um diretório
descartável (o exemplo é o systemd 259):

```bash
mkdir -p /tmp/lxc-dns-systemd259
ssh root@<ip-do-lxc> 'tar -h -C / -cf - usr/lib/systemd/systemd-resolved usr/lib/systemd/systemd-networkd usr/lib/x86_64-linux-gnu/systemd/libsystemd-shared-259.so usr/lib/x86_64-linux-gnu/libcrypt.so.1 usr/bin/resolvectl usr/bin/networkctl' | tar -xf - -C /tmp/lxc-dns-systemd259
LXC_DNS_SYSTEMD_ROOT=/tmp/lxc-dns-systemd259 LD_LIBRARY_PATH=/tmp/lxc-dns-systemd259/usr/lib/x86_64-linux-gnu:/tmp/lxc-dns-systemd259/usr/lib/x86_64-linux-gnu/systemd python3 roles/lxc_dns/tests/integracao.py --rede-real --magicdns-real
```

Confira: a matriz termina com código zero. São os binários em namespaces
locais, com bibliotecas compatíveis do host, não uma inicialização completa
do LXC. É manual porque escolhe uma máquina fonte e usa os acessos dela;
nada é instalado ou iniciado lá.

## Aplicação autorizada e conferência

1. **Guardar o estado anterior uma única vez por mudança e por host.**

   ```bash
   scp roles/lxc_dns/files/estado.py root@<ip-do-lxc>:/root/lxc-dns-estado.py
   ssh root@<ip-do-lxc> 'python3 /root/lxc-dns-estado.py salvar /root/antes-lxc-dns-refatoracao'
   ssh root@<ip-do-lxc> 'test -s /root/antes-lxc-dns-refatoracao/estado.json && stat -c "%a %U" /root/antes-lxc-dns-refatoracao'
   ```

   Confira: snapshot existe e diretório é `700 root`. O utilitário recusa
   sobrescrever snapshots. Guarda arquivos, links, ausências, permissões,
   accept-dns, estados das units e se Docker estava ativo. Não publique o JSON:
   pode conter o domínio privado e outras opções do Docker.
   É manual porque escolher a referência de rollback e interromper serviços
   exige uma janela autorizada, não uma execução implícita do role.

2. **Começar pelo staging sem Tailscale.**

   ```bash
   ansible-playbook playbooks/lxc-dns.yml --limit pi_staging --check --diff
   ansible-playbook playbooks/lxc-dns.yml --limit pi_staging
   ssh root@10.50.0.203 'readlink -f /etc/resolv.conf; resolvectl status eth0; getent ahostsv4 example.com'
   ```

   Confira: link para o stub, DNS4EU e Cloudflare em eth0, `~.` e `+DNSOverTLS`;
   consulta pública retorna endereços. Reaplique: deve resultar em `changed=0`,
   sem recarga de rede ou reinício de serviços. O pi-lab não valida MagicDNS.

3. **Em LXC de teste com Tailscale autorizado, validar ambos os caminhos.**

   ```bash
   resolvectl query example.com
   getent ahostsv4 <peer>.<tailnet>.ts.net
   getent ahostsv4 <peer>
   resolvectl dns tailscale0
   resolvectl domain tailscale0
   systemctl list-timers lxc-magicdns.timer
   tailscale debug prefs
   ```

   Confira: público por eth0, FQDN e nome curto retornam o peer, timer ausente
   e `CorpDNS: false`. As linhas de tailscale0 devem estar vazias depois dos
   dois-pontos; DNS/domínio privado ficam no escopo global. Consultas bem-sucedidas
   e units removidas, sozinhas, não comprovam a limpeza do estado legado.
   Não publique a saída completa de prefs/status.
   Um lab que entre na tailnet usa auth key efêmera e `tag:lab`; nunca a chave
   de produção. Criá-lo ou mudar a ACL exige autorização própria.

4. **Conferir containers e persistência no teste.**

   ```bash
   dig @<ip-da-ponte-docker> example.com +short
   docker run --rm --pull=never <imagem-local-com-getent> getent ahostsv4 example.com
   systemctl restart systemd-resolved
   getent ahostsv4 example.com
   getent ahostsv4 <peer>
   systemctl restart tailscaled
   getent ahostsv4 example.com
   getent ahostsv4 <peer>
   ```

   Confira novamente após 15 segundos e após reboot autorizado do LXC.
   O teste de container usa imagem existente, sem `--network host` nem `--dns`.
   Reboot verifica que o Proxmox preservou symlink e drop-in. Esses passos são
   manuais porque reiniciam serviços ou a máquina; não rodar em produção sem
   janela. Um reinício do tailscaled pode interromper MagicDNS enquanto ele
   está parado, mas não deve afetar o DNS público de eth0.

5. **Somente depois do ensaio, e com autorização de produção, um LXC por vez.**

   ```bash
   ansible-playbook playbooks/lxc-dns.yml --limit caddy --check --diff
   ansible-playbook playbooks/lxc-dns.yml --limit caddy
   ```

   Confira todos os caminhos antes de repetir para Forgejo e Vaultwarden.
   O `--check` não comprova resolução nem disponibilidade pós-reinício.

## Rollback

Pela bridge ou console, com o snapshot que o passo 1 gravou para aquele
host (o nome do diretório muda de uma mudança para outra; o registro dos
hosts atuais fica no repo privado de operação):

```bash
ssh root@<ip-do-lxc> 'python3 /root/lxc-dns-estado.py restaurar /root/antes-lxc-dns-refatoracao'
ssh root@<ip-do-lxc> 'getent ahostsv4 example.com; systemctl is-active docker; readlink -f /etc/resolv.conf'
```

Confira DNS e serviços. O utilitário restaura a presença **ou ausência** dos
arquivos gerenciados, inclusive symlink original e marker do Proxmox; recarrega
a rede, reinicia resolved, restaura accept-dns e estados das units. Se o
snapshot era da versão com timer, restaura também essa integração. Docker só
recebe try-restart se estava ativo e seu arquivo mudou. Não habilita
accept-dns indiscriminadamente nem remove opções alheias do Docker.

Rollback é manual porque interrompe serviços e reconfigura a rede; não execute
pela única conexão que depende do DNS sendo reparado. Ele restaura o ponto do
snapshot: configurações posteriores nesses mesmos arquivos serão perdidas.
Não tenta reverter dados das aplicações nem alterações de topologia externas.

## Limitações

Esta política vale para os LXCs: os hosts físicos e o roteador têm DNS
próprio, fora deste role. Num host que aceita o DNS global da tailnet, o
Tailscale não garante a ordem dos upstreams: pode consultá-los em paralelo e
usar a resposta mais rápida.

Reverse DNS da tailnet e nomes compartilhados de outras tailnets não recebem
rotas adicionais aqui. Aplicações que escolhem DNS próprio contornam esta
política. TCP/853 bloqueado para ambos os provedores resulta em falha fechada;
não há downgrade para UDP/53 nem DoH automático no resolved.
