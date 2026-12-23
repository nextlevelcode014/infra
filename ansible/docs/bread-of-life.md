# Bread of Life no LXC do Proxmox

`playbooks/bread-of-life.yml` sobe o servidor de sincronização no LXC
`bread-of-life` (VMID 204, `10.50.0.204`).

| O quê | Onde |
|---|---|
| URL dos clientes | `https://bread-of-life.lab.nextlevelcode.pro` pelo Caddy do Proxmox |
| Backend | `bread-of-life-lxc:4000` no IPv4 Tailscale do LXC, acessível pelo Caddy |
| Dados | `/opt/bread-of-life/data/sync.db` e arquivos auxiliares do SQLite em WAL |

O servidor é o código oficial do [release v0.6.1](https://github.com/matt-shearing/bread-of-life/releases/tag/v0.6.1),
fixado por commit e SHA-256. `/health` ainda identifica o servidor como
`0.5.0`: o upstream não mudou a constante `VERSION`, então quem diz a versão
em uso é o commit em `roles/bread_of_life/defaults/main.yml`. Os clientes
negociam os recursos anunciados nesse endpoint; use clientes da série 0.6.
Com a criptografia de ponta a ponta ativa na conta (o registro `e2e.check`),
este servidor recusa diário, orações e notas em texto puro
(`reason: plaintext`). A checagem é do servidor, então vale para qualquer
cliente; a v0.5.2 só a fazia nas chaves de API.
Consulte a [documentação do servidor](https://github.com/matt-shearing/bread-of-life/tree/c32d996e9f3cd89eb2f7d64a7a1dc4d3b3d3255d/deploy/sync-server).

## Antes de aplicar

1. **Política e DNS.** Aplique [a política versionada](../tailscale/README.md)
   após o merge. Confira que os testes passam ao salvar e que o wildcard
   `*.lab.nextlevelcode.pro` aponta para o Caddy do Proxmox. A publicação da
   política depende do console autenticado. O Caddy usa o wildcard e o
   certificado DNS-01 já configurados.
2. **Segredos.** O LXC usa a chave compartilhada `vault_tailscale_authkey`
   para entrar na tailnet. Em `ansible/`, gere o segredo de assinatura
   e inclua-o no SOPS ([`docs/segredos.md`](../../docs/segredos.md)). Preencha
   `vault_bread_of_life_client_ips` com os IPs Tailscale exatos dos dois
   aparelhos. Use `tailscale ip -4` e `tailscale ip -6` no notebook ou
   consulte os nós em **Machines**. Inclua IPv4 e IPv6 conforme o acesso
   ao Caddy.

   ```bash
   openssl rand -hex 32
   sops inventory/group_vars/all.sops.yaml
   ```

   Confira no editor `vault_bread_of_life_token_secret` e a lista de IPs.
   O arquivo vai cifrado no git e não pede cópia à parte
   ([`docs/fora-da-infra.md`](../../docs/fora-da-infra.md)). Mantenha o mesmo
   segredo em reinstalações e restores. Trocá-lo invalida os tokens emitidos.

## Instalação

1. **Provisionar.** Em `terraform/`, com autorização para o ambiente real:

   ```bash
   plano_bread_of_life=$(mktemp)
   tofu plan -out="$plano_bread_of_life"
   # Revise o plano antes de rodar as duas linhas seguintes.
   tofu apply "$plano_bread_of_life"
   rm "$plano_bread_of_life"
   ```

   Antes do apply, confira que o plano cria apenas o LXC 204 e seu
   `ansible_host`. Se houver outra alteração, investigue antes de aplicar.
   O plano contém dados do ambiente: mantenha-o fora do Git. Depois, em
   `ansible/`, confira com `ansible-inventory --graph lxc`.
2. **Configurar a base.** Reautentique o salto SSH com
   `ssh root@<proxmox_host> true` se solicitado pelo Tailscale SSH. A etapa
   depende da identidade do operador. Em `ansible/`:

   ```bash
   ansible-playbook playbooks/lxc.yml --limit proxmox,bread-of-life -e '{"lxc_flags_alvos":["bread-of-life"]}'
   ```

   Confira que a tarefa de flags itera somente `bread-of-life` e que
   **Machines** mostra `bread-of-life-lxc`.
3. **Atribuir a tag.** Em **Machines → bread-of-life-lxc → Edit tags**,
   atribua apenas `tag:proxmox-lxc` e salve. A atribuição usa a sessão
   administrativa do console, conforme a [política da tailnet](../tailscale/README.md).
   Confira a tag no nó. O playbook do servidor exige essa identidade
   antes de publicar o backend.
4. **Subir o servidor.** Em `ansible/`:

   ```bash
   ansible-playbook playbooks/bread-of-life.yml --limit bread-of-life
   ansible-playbook playbooks/caddy.yml --limit caddy
   curl -fsS 'https://bread-of-life.lab.nextlevelcode.pro/health'
   ```

   Confira `ok: true`, `version: "0.5.0"` e `features` no notebook
   autorizado e no celular com Tailscale ativo. Teste IPv4 e IPv6 com
   `curl -4` e `curl -6` conforme os registros DNS disponíveis. No
   notebook, `curl --connect-timeout 5 http://bread-of-life-lxc:4000/health`
   deve falhar. Repita o acesso HTTPS com Tailscale desligado. De um
   terceiro nó com acesso ao Caddy, se disponível, confira HTTP 403
   inclusive com um cabeçalho `X-Forwarded-For` de cliente autorizado.
5. **Conectar clientes.** No celular e no notebook, use **Settings → Sync →
   Self-hosted**, informe a URL HTTPS e crie a conta em um aparelho. Entre
   com a mesma conta no outro. O passo é manual porque o app guarda as
   credenciais localmente. Use dados descartáveis para o aceite.
6. **Validar sincronização.** Crie duas notas de teste no celular e confira
   no notebook. Edite a primeira no notebook e confira no celular. Exclua a
   primeira no celular e confira a exclusão no notebook.
7. **Validar persistência.** Com autorização para interromper o serviço:

   ```bash
   ssh -J root@<proxmox_host> root@10.50.0.204 'docker compose -f /opt/bread-of-life/compose.yml restart sync'
   curl -fsS --retry 5 --retry-delay 2 --connect-timeout 5 'https://bread-of-life.lab.nextlevelcode.pro/health'
   ```

   Confira a saúde, que as sessões continuam válidas e que a primeira nota
   segue excluída. Em um perfil de teste limpo, entre na mesma conta e
   confirme que a segunda nota é baixada do servidor. Edite a segunda nota
   e confira que a edição chega ao outro cliente. Registre versões e
   resultados no PR, com dados de teste.

## Operação

O Uptime Kuma, na VPS, monitora `https://bread-of-life.lab.nextlevelcode.pro/health`:
o Caddy libera para o IP Tailscale da VPS só esse caminho, e o resto continua
restrito aos aparelhos. Suspender o acesso dos clientes, abaixo, não derruba o
monitor; parar o backend, sim.

A porta fica no IP Tailscale do LXC, que no boot pode chegar depois do Docker.
O role liga o `net.ipv4.ip_nonlocal_bind` para o container subir mesmo assim.
Para conferir depois de mudar essa parte, reinicie o LXC. O `sysctl` deve dar
`1` (prova que o valor volta no boot; o `/health` sozinho pode passar por
sorte, porque é uma corrida), e o `/health` deve voltar sem ninguém subir o
servidor. O `curl` sai de um aparelho autorizado:

```bash
ssh root@<proxmox_host> 'pct reboot 204'
ssh root@<proxmox_host> 'pct exec 204 -- sysctl -n net.ipv4.ip_nonlocal_bind'
curl -fsS --retry 12 --retry-delay 5 --retry-all-errors 'https://bread-of-life.lab.nextlevelcode.pro/health'
```

Para inspecionar o serviço, use no LXC
`docker compose -f /opt/bread-of-life/compose.yml ps`.
Para suspender o acesso, esvazie `vault_bread_of_life_client_ips` no SOPS
(`sops inventory/group_vars/all.sops.yaml`) e
reaplique `ansible-playbook playbooks/caddy.yml --limit caddy`.
Confira HTTP 403 na URL. Para parar também o backend, execute no LXC
`docker compose -f /opt/bread-of-life/compose.yml stop sync`. O backup da
noite continua rodando e não o religa: ele só sobe o servidor que ele mesmo
parou. Para retomar, reaplique o playbook do serviço e restaure a lista de IPs no
SOPS antes de reaplicar o Caddy.

Para atualizar, confira a compatibilidade dos clientes e as migrações do
SQLite. Atualize o commit e o SHA-256 em
`roles/bread_of_life/defaults/main.yml`, teste e reaplique o playbook.
Antes de atualizar uma instância com dados, rode um backup à mão (abaixo,
"Primeira vez"): ele para o servidor por alguns segundos, confere o SQLite e
arquiva. Os segredos já estão no SOPS, no git.

## Backup

O `data/` vai para o repositório Borg compartilhado com o prefixo
`bread-of-life-*`, às 02:45 (`docs/backup.md`), com o monitor push *Backup
Bread of Life* no Uptime Kuma. Em volta do `borg create`, o borgmatic para o
servidor, confere a integridade do `sync.db` (`conferir-sqlite.sh`, com o
node da imagem do servidor, sem rede) e sobe de novo
(`backup-servidor.sh`); com o servidor parado, o banco e o WAL ficam
consistentes. Servidor parado de propósito continua parado: o gancho só
sobe o que ele mesmo parou. Se o LXC reiniciar no meio do backup, o servidor
fica parado (o `unless-stopped` respeita o `stop`); o monitor *Bread of
Life* avisa, e reaplicar `playbooks/bread-of-life.yml` o sobe. Servidor em
`restarting` faz o backup falhar e avisar, sem arquivar. Se a conferência falhar, nada é arquivado, o
servidor sobe e o monitor avisa.

O `TOKEN_SECRET` não entra no archive: ele está no SOPS. Restore e o que
volta: [`docs/bread-of-life-restore.md`](bread-of-life-restore.md).

### Primeira vez

Em `ansible/`, depois do merge:

```bash
ansible-playbook playbooks/bread-of-life.yml --check --diff
ansible-playbook playbooks/bread-of-life.yml
ansible-playbook playbooks/uptime-kuma.yml --limit vps
```

O `--check` mostra o que muda; o segundo comando instala o borgmatic e o
timer no LXC e grava o config e os scripts; o terceiro cria o monitor
*Backup Bread of Life*. No `--check`, as tasks que dependem do borgmatic
podem falhar num LXC que ainda não o tem: aplique e confira depois. A ACL já libera o push do
LXC ao Uptime Kuma (o grant de `tag:proxmox-lxc`). Rode um backup à mão,
que para o servidor por alguns segundos, e confira, no LXC:

```bash
sudo borgmatic -c /etc/borgmatic/bread-of-life.yaml --verbosity 1 --stats
sudo borgmatic -c /etc/borgmatic/bread-of-life.yaml repo-list
```

O `borgmatic` deve terminar sem `ERROR`, o archive `bread-of-life-*` deve
aparecer na lista, e o monitor *Backup Bread of Life* deve ficar verde.
