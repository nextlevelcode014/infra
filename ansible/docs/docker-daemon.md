# Opções do Docker (`daemon.json`)

O role `docker_daemon` é o único que escreve o `/etc/docker/daemon.json`
([ADR 0062](../../docs/decisoes/0062-daemon-json-do-docker-com-um-dono-so.md)).
O conteúdo inteiro é o `docker_daemon_config` do grupo:

| Host | Onde | Opções | Quem chama o role |
|---|---|---|---|
| LXCs | `group_vars/lxc` | `dns` | `lxc_dns` |
| Pi | `group_vars/pi_hosts` | `data-root`, `features` | `pi_host` |
| pi-lab | `group_vars/pi_staging` | as dos dois acima | `pi_host` e `lxc_dns` |
| VPS | `group_vars/vps` | `log-driver`, `log-opts` | `vps_host` |
| VM do runner | `group_vars/forgejo_runners` | `ipv6`, `log-driver`, `log-opts` | `forgejo_runner` |

O role compara o conteúdo, valida com `dockerd --validate` e só então grava.
Se gravou, reinicia o Docker que estava rodando; parado, continua parado. O
Pi é a exceção: o `pi_host` reinicia por conta própria, depois de conferir o
volume cifrado.

## Mudar uma opção

**Mudar reinicia o Docker e derruba os containers por alguns segundos** (no
Pi, todos os 37). A opção vale para o grupo inteiro: sem `--limit`, o Docker
de todos os LXCs reinicia junto, o Caddy, o Forgejo e o Vaultwarden
inclusive. Aplique um host por vez, começando pelo pi-lab.

| Host | Playbook | `--limit` |
|---|---|---|
| pi-lab | `pi.yml` | `pi_staging` |
| LXC | `lxc-dns.yml` | o nome do LXC (`caddy`) |
| Pi | `pi.yml` | `rpi` |
| VPS | `vps.yml` | `hetzner` |
| VM do runner | `forgejo-runner.yml` | `forgejo_runners` |

1. Edite o `docker_daemon_config` do grupo. Não repita opção que já esteja
   na linha de comando do `dockerd` (`systemctl cat docker`): com a mesma
   opção nos dois lugares, ele não sobe.

2. Veja o diff, de dentro de `ansible/`:

   ```bash
   ansible-playbook playbooks/<playbook>.yml --limit <host> --check --diff
   ```

   Confira: a task *Gravar o daemon.json* mostra só a opção que você mudou.

3. Aplique sem o `--check`, com o mesmo `--limit`, e confira, no host:

   ```bash
   cat /etc/docker/daemon.json; systemctl is-active docker; docker ps --format '{{.Names}} {{.Status}}'
   ```

   `active`, e os containers `Up`. Opção de log só vale para container criado
   depois: recrie a stack para adotá-la.

   Se o playbook parou depois de gravar o arquivo e antes de reiniciar, rodar
   de novo não reinicia: o conteúdo já está igual. Compare a hora do arquivo
   com a do serviço e, se o arquivo for mais novo, reinicie à mão:

   ```bash
   stat -c %y /etc/docker/daemon.json; systemctl show docker -p ActiveEnterTimestamp
   sudo systemctl restart docker
   ```

## O playbook parou por opção não declarada

A mensagem diz o nome (`log-opts.max-file` é a chave `max-file` dentro de
`log-opts`). Se ela deve ficar, declare-a no `group_vars`. Se deve sair:

```bash
ansible-playbook playbooks/<playbook>.yml --limit <host> --check --diff -e '{"docker_daemon_remover": ["<opção>"]}'
```

Confira o diff e repita sem o `--check`. Nunca tire o `data-root` assim: o
Docker sobe vazio, com os dados no diretório antigo.

## Voltar atrás

Reverta o `group_vars` e reaplique, um host por vez. Se a versão nova acrescentou uma opção,
tire-a com `docker_daemon_remover`, como acima.

Sem o Ansible, cada gravação deixa a versão anterior ao lado, com a data no
nome. No host, como root:

```bash
ls -t /etc/docker/daemon.json.*~
cp /etc/docker/daemon.json.<data>~ /etc/docker/daemon.json
dockerd --validate --config-file=/etc/docker/daemon.json && systemctl restart docker
```

Confira: `configuration OK`, e os containers de volta no `docker ps`.

## Testes locais

De dentro de `ansible/`, sem inventário nem Docker:

```bash
ansible-playbook -i localhost, -c local roles/docker_daemon/tests/test.yml
```

Confira: `failed=0`. Os dois erros em vermelho no meio são as recusas que o
teste provoca (`rescued=2`).
