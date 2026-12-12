# AGENTS.md

Provisionamento dos containers LXC do homelab no Proxmox. **Aqui só se cria
infra; configurar o que roda dentro é o `../ansible/`.**

Proxmox só é alcançável pela Tailscale — sem ela nada aqui funciona.

## Comandos

```bash
tofu init
tofu plan      # sempre olhar o diff antes de aplicar
tofu apply
```

A ferramenta é o **OpenTofu** (`tofu`), não o Terraform: o state é cifrado
pelo bloco `encryption`, que o Terraform recusa (ADR 0050). Valores locais
ficam em `terraform.tfvars` (fora do git; ver `terraform.tfvars.example`). O
state é local e cifrado; a passphrase e a configuração da máquina estão em
"Estado".

## Convenção — VMID 200-299

Todo container gerenciado aqui usa a **faixa 200-299**, e hostname, VMID e
último octeto do IP são o **mesmo número**:

| Hostname | VMID | IP | Uso |
|---|---|---|---|
| caddy | 200 | 10.50.0.200 | reverse proxy |
| forgejo | 201 | 10.50.0.201 | git + CI |
| vaultwarden | 202 | 10.50.0.202 | senhas |
| pi-lab | 203 | 10.50.0.203 | staging do Raspberry Pi: grupos `staging` + `pi_staging`, volume `/mnt/secure` no papel do LUKS |
| bread-of-life | 204 | 10.50.0.204 | sincronização privada do Bread of Life |
| observabilidade | 205 | 10.50.0.205 | Prometheus, Loki, Grafana e o ntfy dos avisos |

`pi_staging` fica sob `pi_hosts` no Ansible, o grupo que recebe os playbooks
do Raspberry Pi.

O módulo `lxc` **valida** a faixa e falha o plano se você sair dela. Próximo
container livre: `206`.

Rede padrão (`local.tf`): bridge `vmbr1`, só do Proxmox, gateway
`10.50.0.1` (o próprio Proxmox, com NAT para fora), bootstrap DNS4EU Unfiltered
e Cloudflare por DNS comum (o Ansible depois configura TLS), datastore
`local-lvm`, template Ubuntu 26.04. A bridge não é do Terraform: quem a cria é
o Ansible (`playbooks/proxmox.yml`), e ela tem que existir antes do `apply`.
Mudar o DNS de bootstrap de um container que existe **reinicia o container**:
o provider aplica o `nameserver` com reboot (visto em 2026-12-10, ADR 0050).
Em serviço de produção, aplique fora de hora e um container por vez
(`-target=module.<nome>`).
Da sua máquina não há rota até `10.50.0.0/24`: o SSH salta pelo Proxmox
(ADR 0009, `../ansible/docs/proxmox.md`, "Rede dos LXCs").

`destroy` apaga o container **e os discos** (`purge_on_destroy`). Só há dados
 descartáveis aqui, mas confirme antes de destruir em produção.

## VM do runner

O VMID 300 corresponde à VM `forgejo-runner`, com inventário no grupo
`forgejo_runners`. O Terraform cria a VM desligada. A bridge e o filtro
precisam estar prontos para o provisionamento. Veja a ordem e as
verificações no [guia do runner](../ansible/docs/forgejo-runner.md).

## Como adicionar um container

1. Bloco novo em `containers.tf`, chamando `./modules/lxc` com o próximo número
   livre da faixa (hostname, `vm_id` e IP batendo).
2. Bloco novo em `inventory.tf`: recurso `ansible_host` com `groups = ["lxc"]`,
   `depends_on = [module.<nome>]` e as vars `ansible_host`, `ansible_user`,
   `ansible_ssh_private_key_file` e `lxc_vmid`. Máquina de teste entra também
   no grupo `staging` (`groups = ["lxc", "staging"]`), para o Ansible poder
   mirar só nela com `--limit staging` e ter `group_vars/staging.yml` próprio.
3. `tofu apply`.
4. Bloco novo em `imports.tf`, com o `to` do container e o ID
   `"${var.node_name}/<vmid>"`. Só depois do apply: import de um objeto que
   ainda não existe falha o plano. Confira que o `tofu plan` termina em
   `No changes.`
5. Ir para `../ansible/` e escrever o role do serviço.

Passo 2 é obrigatório: é o recurso `ansible_host` gravado no state que o
plugin `cloud.terraform` lê como inventário. Sem ele o Ansible não vê a máquina.
Passo 4 também: é ele que deixa o state ser refeito sem backup ("Estado").

## O que NÃO dá para fazer aqui

O provider autentica com um token (`terraform@pve!provider`). O Proxmox reserva
duas coisas ao usuário `root@pam`, e **nenhuma role resolve** — a checagem é
literal (`$authuser ne 'root@pam'`, em `PVE::LXC::check_ct_modify_config_perm`):

| Item | Erro com token |
|---|---|
| Feature flags, exceto `nesting` | `changing feature flags (except nesting) is only allowed for root@pam` |
| Device passthrough | `configuring device passthrough is only allowed for root@pam` |

Por isso `keyctl` fica `false` aqui e `/dev/net/tun` **não** está no recurso:
quem aplica os dois é o Ansible, pelo role `lxc_flags`, rodando `pct set` como
root no host via SSH.

`nesting` fica no Terraform porque é a única flag que um token consegue mexer
em container unprivileged.

As saídas seriam autenticar o provider com usuário/senha de `root@pam` (funciona,
ao custo de por a senha de admin no estado) ou manter o token e aplicar fora —
**escolhemos a segunda**.

## Hetzner (`hetzner/`)

A VPS e o firewall da Hetzner Cloud vivem numa **stack separada**, com state
próprio, em `hetzner/` (`hetzner/README.md`).
Os comandos rodam de dentro da pasta. A VPS foi importada (criada à mão
antes), tem `prevent_destroy` e as proteções da Hetzner ligadas: plano com
`destroy` ou `must be replaced` nela é erro, não se aplica.

## Estado

O state é **local e cifrado** pelo OpenTofu (ADR 0050): um
`terraform.tfstate` em cada stack (`terraform/` e `terraform/hetzner/`),
fora do git (`.gitignore`). O bloco `encryption` do `versions.tf` cifra
state e plano com AES-GCM, numa chave derivada de uma passphrase, a mesma
nas duas stacks. Ela mora cifrada no `state.sops.yaml` (ADR 0055), e o
`chave-do-state.sh` a entrega ao `key_provider "external"` com a chave age
da máquina, sem pedir nada. Com `enforced = true`, o tofu recusa gravar
qualquer um dos dois em texto puro. Sem a chave age, o tofu para em
`Unable to fetch encryption key data`.

Ele não é só o estado do OpenTofu: é a **fonte do inventário do Ansible**
(recursos `ansible_host`). O plugin `cloud.terraform` roda `tofu show -json`
nesta pasta e decifra do mesmo jeito. Sem a chave age, sem `tofu init`
ou sem state, o grupo `lxc` fica vazio.

**O state não tem backup, de propósito.** O `imports.tf` de cada stack lista
cada objeto real, e um `tofu apply` numa pasta sem state refaz tudo por
import e só cria os `ansible_host`, que não existem fora dele. Perder o
state, ou a passphrase, custa esse apply, não a infra. Isso exige que todo
alvo de import exista: sem state, import de um objeto que sumiu (pi-lab
destruído, Proxmox refeito, VPS trocada) falha o plano inteiro. Tire o
bloco e o recurso desse objeto antes do apply, ou recrie o objeto primeiro. Os blocos de import
ficam no código depois do primeiro apply por isso: com o objeto já no state,
eles não fazem nada.

Lock: o do próprio arquivo, que só vale nesta máquina. Com um operador só,
basta. Se outra máquina aplicou, o state daqui fica velho, mas o `plan`
relê tudo do Proxmox e da Hetzner, e objeto criado lá entra pelo import.

**Nenhum recurso que gera segredo entra aqui** (`random_password`,
`tls_private_key`, senha em `user_account`). A cifra protegeria o valor, mas
ele só existiria no state: o import não o traz de volta, e perder o state
seria perder o segredo. Segredo vai no SOPS do Ansible (`../docs/segredos.md`).

### Configurar uma máquina

Feito uma vez por máquina.

1. **OpenTofu e SOPS**, pelos pacotes da distro (precisa de `sudo`):

   ```bash
   sudo pacman -S opentofu sops age
   tofu version
   ```

2. **Chave age.** A mesma que o Ansible usa
   ([`../docs/segredos.md`](../docs/segredos.md), "Preparar uma máquina").
   A passphrase não se copia: ela vem cifrada no git.

   Fica fora do `~/Work` de propósito: o Nextcloud sincroniza o `~/Work`
   (ADR 0018), e a cópia do state que vai junto só vale cifrada se a chave
   não for com ela.

3. **As duas stacks**, da raiz do repo:

   ```bash
   (cd terraform && tofu init && tofu plan)
   (cd terraform/hetzner && tofu init && tofu plan)
   ```

   Sem state na pasta, o plano importa tudo (`7 to import` no Proxmox,
   `4 to import` na Hetzner com o piloto de correio ligado), cria os 7
   `ansible_host` e termina em `0 to destroy`. Os `to change` que vêm junto
   são campos que o import não lê e que só existem no state: `timeout_*`,
   `vm_id`, `reboot_after_update` e o `timeout` do `agent` no Proxmox,
   `cpu` e `memory` com os mesmos valores do código, e `keep_disk`,
   `shutdown_before_deletion` e `ignore_remote_firewall_ids` na Hetzner.
   Com só isso, `tofu apply` nas duas, e o plano seguinte dá `No changes.`
   Qualquer outro campo, `must be replaced` ou `destroy` é o código longe
   da infra real (ou arquivo restaurado errado: outra `id_ed25519.pub`,
   `tfvars` velho): **não aplique**, investigue.

Confira que o state ficou cifrado: `grep -c ansible_host terraform.tfstate`
dá `0`, porque fora do `meta` da chave o arquivo é só `encrypted_data`. E o
inventário, de `../ansible/`: `ansible-inventory --graph` lista `lxc` e
`forgejo_runners`.

### Trocar a passphrase

Passo manual: a frase nova entra pelo pipe, sem passar pelo terminal nem
pelo chat. Troca quando uma chave age vaza: ela abre a frase em todo o
histórico do git e, com a frase, as cópias do state no Nextcloud. Também é
o passo da primeira vez, quando não existe `state.sops.yaml`.

O state não se recifra com a frase nova: o caminho é apagá-lo e refazê-lo
por import, o mesmo de "Estado". Da raiz do repo:

1. Grave a frase nova, aleatória:

   ```bash
   openssl rand -base64 48 | tr -d '\n' | python3 -c 'import json,sys;print(json.dumps({"passphrase":sys.stdin.read()}))' | sops --encrypt --filename-override terraform/state.sops.yaml --input-type json --output-type yaml /dev/stdin > terraform/state.sops.yaml.novo && mv terraform/state.sops.yaml.novo terraform/state.sops.yaml
   ```

   Confira: `grep -c 'passphrase: ENC\[' terraform/state.sops.yaml` dá `1`.

2. Apague os dois states e refaça por import, como em "Configurar uma
   máquina", passo 3:

   ```bash
   rm terraform/terraform.tfstate* terraform/hetzner/terraform.tfstate*
   (cd terraform && tofu plan)
   (cd terraform/hetzner && tofu plan)
   ```

   Confira o plano de import (`0 to destroy`), aplique nas duas e repita o
   `tofu plan`: `No changes.` Commit do `state.sops.yaml` no fluxo de
   sempre.

### Deixar o HCP Terraform

Até o ADR 0050 o state morava no HCP Terraform (ADR 0019). A HashiCorp
suspendeu o serviço em 2026-12-09 (boletim HCSEC-2026-64), então a conta só
se apaga quando ele voltar. Passo manual: o console exige login com 2FA, e
apagar conta não tem API. Em ordem:

1. No clone principal, depois do merge, tire o ponteiro para o backend
   `cloud` antes do primeiro `tofu init`, e siga "Configurar uma máquina",
   passo 3:

   ```bash
   rm -rf terraform/.terraform terraform/hetzner/.terraform
   ```

   O `.terraform/` só guarda esse ponteiro e os providers; o state nunca
   esteve ali.
2. `app.terraform.io` → org `NextLevelCode` → workspace `infra-proxmox` →
   **Settings → Destruction and Deletion** → *Delete from HCP Terraform*.
   **Não** use *Queue destroy plan*: é o botão que pede para destruir a
   infra. Repita para `infra-hetzner`.
3. **Settings → General** da org → *Delete this organization*.
4. **Account settings → Tokens**: revogue o token do `terraform login`. Na
   máquina, apague a cópia local:

   ```bash
   rm ~/.terraform.d/credentials.tfrc.json
   ```

5. Apague a conta (**Account settings**), e tire o login do HCP da entrada
   `infra` do KeePass.

Confira: a org não aparece mais em `app.terraform.io`, e
`ls ~/.terraform.d/credentials.tfrc.json` responde que o arquivo não existe.

`.terraform.lock.hcl` **é** versionado: é ele que fixa as versões dos
providers. As entradas são do registry do OpenTofu
(`registry.opentofu.org`); depois de `tofu init -upgrade`, rode
`tofu providers lock -platform=linux_amd64` para gravar os hashes.
