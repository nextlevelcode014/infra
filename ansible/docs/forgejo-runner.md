# Forgejo Runner

O [ADR 0027](../../docs/decisoes/0027-runner-do-forgejo-em-vm-com-rede-propria.md)
define os limites do executor. O Terraform cria `forgejo-runner` desligada
e sem partida automática. A VM fica no grupo `forgejo_runners`, com
endereço fixo numa bridge exclusiva. Os parâmetros da rede são lidos de
[`ansible/vars/rede-runner.yml`](../vars/rede-runner.yml). O registro
do infra pertence ao repositório `nextlevelcode/infra`. O lab tem registro
próprio, restrito a `nextlevelcode/lab`. As duas conexões usam o mesmo
controlador na VM, com capacidade total de um job e o mesmo isolamento.

## Preparar e criar

Com autorização de aplicação e a revisão mergeada:

1. Conferir no Proxmox espaço em `local-lvm`, disponibilidade do VMID
   e da bridge, ausência de sobreposição de rota e permissões do token
   de provisionamento na VM, storage e rede. Conferir também o
   volume `local:import/ubuntu-26.04-server-cloudimg-amd64.qcow2` com
   `pvesm list local --content import`. A cópia base é importada no
   disco da VM. Se o volume faltar, verifique a imagem cloud pela soma
   publicada pelo Ubuntu e envie pelo storage **local → Import → Upload**
   no Proxmox. A importação pelo Terraform pressupõe o volume no storage.
2. Da pasta `ansible/`, aplicar e conferir a rede dedicada:

   ```bash
   ansible-playbook playbooks/forgejo-runner-rede.yml --limit proxmox
   ssh root@<proxmox_host> 'ip -br addr show vmbr3; nft list table inet forgejo_runner'
   ```

   Confira o endereço do gateway e as chains de entrada, encaminhamento
   e NAT. A bridge carrega a tabela antes de subir. A tabela limita saídas
   ao gateway da uplink observado na aplicação. Se o Proxmox trocar de
   rede, reaplique antes de ligar a VM. Se faltar gateway no boot, a bridge
   pode ficar indisponível até a uplink obter rota e a rede ser reaplicada.
3. Da pasta `terraform/`, rode `tofu plan` e confira que a alteração
   cria apenas a VM e seu host no inventário. Com o plano aprovado, rode
   `tofu apply`. Confirme com `ssh root@<proxmox_host> 'qm status 300'`
   que ela está parada. Depois de conferir a tabela no Proxmox, o operador
   liga a VM com `ssh root@<proxmox_host> 'qm start 300'`. A partida fica
   com o operador devido à dependência da rede e às verificações prévias.
4. Confira a chave de host pelo console Proxmox com
   `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Ao conectar pela
   primeira vez com `ssh -J root@<proxmox_host> ubuntu@10.70.0.2`,
   aceite a chave só se a impressão coincidir. Essa conferência usa
   o console porque é independente do primeiro acesso SSH.
5. Da pasta `ansible/`, prepare o Docker, o filtro local e o serviço:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner \
     -e forgejo_runner_ativar=false -e forgejo_runner_lab_ativar=false
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 'systemctl is-active docker forgejo-runner-firewall; systemctl is-active forgejo-runner'
   ```

   Docker e firewall devem estar ativos. O runner deve aparecer
   `inactive`. Esse primeiro playbook também assume a rede da VM e desliga
   o cloud-init ("Rede e cloud-init"): rode-o depois que
   `ssh -J root@<proxmox_host> ubuntu@10.70.0.2 cloud-init status` disser
   `done`. Os dois `-e` são obrigatórios aqui: o
   `group_vars/forgejo_runners` declara os registros ativados (ADR 0034).
   Sem o primeiro, o runner subiria e aceitaria job antes de "Conferir rede
   e HTTPS". Sem o segundo, o preparo exigiria o token do lab no SOPS mesmo
   com o serviço parado. Vale também para a reconstrução da VM.

## Conferir rede e HTTPS

Da pasta `ansible/`, com o runner parado ou ocioso:

```bash
ansible-playbook playbooks/forgejo-runner-conferir.yml
```

Ele só confere: não instala nada e não liga o runner. Em ordem:

1. no Proxmox, a bridge `UP`, a tabela `inet forgejo_runner` e os drops do
   filtro;
2. na VM, o filtro local ativo;
3. sondas que devem falhar: o Proxmox pela bridge do runner e pela LAN, o
   roteador, os gateways dos LXCs e do lab, cada LXC, o Pi pela tailnet, o
   DNS da tailnet e o IPv6;
4. DNS, HTTPS e `git ls-remote` do `infra` (e do `lab`, se ativado). Falha
   nesse passo é o Forgejo fora ou subindo, não quebra de isolamento: rode
   de novo antes de seguir "Se o isolamento falhar";
5. as mesmas sondas de dentro de um container numa rede Docker própria (o
   IPv6 incluído), mais o gateway do Docker e o SSH da própria VM; a rede é
   criada e apagada;
6. os drops do filtro de novo, que têm que ter subido.

Qualquer falha interrompe. O fim mostra quantos alvos recusaram e quanto os
drops subiram. Os endereços do Proxmox (LAN, roteador, `vmbr1`, `vmbr2`) são
lidos do host na hora. O `proxmox-atualizar.yml` roda a mesma conferência
antes de religar o runner (`roles/forgejo_runner/tasks/conferir.yml`).

O que continua manual:

- **O desafio do Anubis na API anônima.** A política da VPS
  (`playbooks/anubis.yml`) libera o RPC do runner e o Git de leitura, mas a
  API anônima tem que continuar sob o desafio:

  ```bash
  curl -sS -o /dev/null -w '%{content_type}\n' https://forge.nextlevelcode.pro/api/v1/version
  ```

  De fora da VM, a resposta deve ser a página do desafio (`text/html`), não
  JSON.
- **O fetch com o token do job e o envio de logs:** conferidos no piloto
  ("Piloto, atualização e recuperação").

## Atualizar os resolvedores do runner

`ansible/vars/rede-runner.yml` alimenta a lista de destinos DNS permitidos
no Proxmox e o DNS da VM, que o Ansible grava no netplan (ADR 0035). Faça a
troca em janela autorizada, porque ela afeta a resolução dos jobs.

1. Troque `runner_rede_dns` num PR. Depois do merge, espere os jobs ativos
   terminarem e desative o runner (`ssh -J root@<proxmox_host>
   ubuntu@10.70.0.2 sudo systemctl disable --now forgejo-runner`).
2. Da pasta `ansible/`, libere os resolvedores novos no filtro do Proxmox:

   ```bash
   ansible-playbook playbooks/forgejo-runner-rede.yml --limit proxmox
   ```

   Confira com `ssh root@<proxmox_host> 'nft list table inet forgejo_runner'`
   que os endereços novos estão liberados em UDP e TCP na porta 53.
3. Grave o DNS na VM, com o runner ainda desligado:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner \
     -e forgejo_runner_ativar=false
   ```

   Confira com `ssh -J root@<proxmox_host> ubuntu@10.70.0.2 resolvectl dns eth0`
   que a lista é a nova. Teste também cada resolvedor sozinho, trocando os
   IPs pelos do YAML: a conferência do passo 5 passa mesmo com um deles fora,
   porque o resolved usa o outro.

   ```bash
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 'for ip in 86.54.11.100 1.1.1.1; do
     for modo in notcp tcp; do
       echo "$ip $modo: $(dig +short +$modo +time=3 +tries=1 @$ip forge.nextlevelcode.pro A | tail -1)"
     done
   done'
   ```

   Confira: as quatro linhas trazem o mesmo IP.
4. De `terraform/`, alinhe o state ao YAML:
   `tofu apply -target=proxmox_virtual_environment_vm.forgejo_runner`.
   O plan deve mostrar só o DNS do `initialization`. Ele muda o drive do
   cloud-init, que a VM ignora: um aviso de reboot pendente pode aparecer, e
   não há o que reiniciar.
5. Rode o `forgejo-runner-conferir.yml` ("Conferir rede e HTTPS"), religue o
   runner (`sudo systemctl enable --now forgejo-runner` na VM) e confirme no
   Forgejo que os registros voltaram a receber jobs.

## Rede e cloud-init

O cloud-init só roda no primeiro boot (ADR 0035). O primeiro
`forgejo-runner.yml` depois dele ("Preparar e criar", passo 5) grava a rede
em `/etc/netplan/60-forgejo-runner.yaml`, apaga o `50-cloud-init.yaml` e cria
`/etc/cloud/cloud-init.disabled`. Na primeira vez, ele recusa rodar antes
de o `cloud-init status` dizer `done`; depois do marcador, o status passa a
ser `disabled` e a conferência não se aplica. O `netplan apply` roda quando o
arquivo muda ou quando o DNS efetivo da VM diverge do `rede-runner.yml`, e o
role confere o DNS depois.

**Migrar a VM que já existe.** A VM criada antes do ADR 0035 ainda tem o
cloud-init ligado e o `search` da tailnet. A próxima execução do
`forgejo-runner.yml` faz o `netplan apply` ao vivo, então faça a migração com
o runner desligado, numa janela:

1. Espere os jobs terminarem e desative o runner:

   ```bash
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 sudo systemctl disable --now forgejo-runner
   ```

2. Aplique, sem religar:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner \
     -e forgejo_runner_ativar=false
   ```

3. Confira na VM:

   ```bash
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 'ls /etc/netplan; resolvectl dns eth0; resolvectl domain eth0; cloud-init status'
   ```

   Deve listar só o `60-forgejo-runner.yaml`, os resolvedores do
   `rede-runner.yml`, nenhum domínio em `eth0` e `status: disabled`.
4. Rode o `forgejo-runner-conferir.yml` ("Conferir rede e HTTPS") e religue
   (`sudo systemctl enable --now forgejo-runner` na VM).

**Chave de host mudou.** Com o cloud-init desligado, um desliga-e-liga não
troca mais a chave. Se o SSH reclamar de `REMOTE HOST IDENTIFICATION HAS
CHANGED`, não aceite antes de comparar com a chave em disco, lida pelo guest
agent, que não passa pela rede:

```bash
ssh root@<proxmox_host> 'qm guest exec 300 -- ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub'
```

Só se a impressão for a mesma que o SSH mostrou, troque a entrada:

```bash
ssh-keygen -R 10.70.0.2
ssh -o StrictHostKeyChecking=ask -J root@<proxmox_host> ubuntu@10.70.0.2 true
```

Impressão diferente é incidente: siga "Se o isolamento falhar".

**A rede caiu depois do `netplan apply`.** O SSH some, mas o guest agent
continua. Leia o estado e o arquivo:

```bash
ssh root@<proxmox_host> 'qm guest exec 300 -- networkctl status eth0'
ssh root@<proxmox_host> 'qm guest exec 300 -- cat /etc/netplan/60-forgejo-runner.yaml'
```

Corrija o `rede-runner.yml` no repo e monte, na sua máquina, o arquivo
certo a partir de `roles/forgejo_runner/templates/netplan.yaml.j2`: os
valores do `rede-runner.yml`, a interface `eth0` e o MAC de
`ssh root@<proxmox_host> 'qm config 300 | grep ^net0'`. Grave-o na VM pelo
guest agent, que recebe o conteúdo pela entrada padrão, e aplique:

```bash
ssh root@<proxmox_host> 'qm guest exec 300 --pass-stdin 1 -- tee /etc/netplan/60-forgejo-runner.yaml' < 60-forgejo-runner.yaml
ssh root@<proxmox_host> 'qm guest exec 300 -- bash -c "chmod 600 /etc/netplan/60-forgejo-runner.yaml && netplan generate && netplan apply"'
```

Confira: `ssh root@<proxmox_host> 'qm guest exec 300 -- networkctl status eth0'`
mostra `routable`, e
`ssh -J root@<proxmox_host> ubuntu@10.70.0.2 true` conecta. Depois,
reaplique o `forgejo-runner.yml` para o arquivo voltar a ser o do Ansible.

## Publicar a imagem e registrar

O Anubis encaminha descoberta e emissão de token OCI no endereço público
do Forgejo. O tráfego de manifests, blobs e uploads fica restrito ao
pacote `nextlevelcode/infra-ci`. Depois de aplicar a política, confira com
`curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' https://forge.nextlevelcode.pro/v2/`
que a resposta é a do registry (200 ou 401), e confira o pull anônimo pelo
digest depois da publicação. Para escrever, autentique o Docker com
`docker login forge.nextlevelcode.pro` usando um token com acesso de
escrita ao pacote. Faça o login na estação de build.

O containerd pode combinar o escopo `*` do desafio inicial com o escopo
`repository:nextlevelcode/infra-ci:pull,push`. Para conferir a negociação
sem enviar credenciais nem imprimir o token da resposta:

```bash
curl -sS -G -o /dev/null -w '%{http_code} %{content_type}\n' \
  --data-urlencode 'service=container_registry' \
  --data-urlencode 'scope=*' \
  --data-urlencode 'scope=repository:nextlevelcode/infra-ci:pull,push' \
  https://forge.nextlevelcode.pro/v2/token
curl -sS -o /dev/null -w '%{http_code}\n' \
  -H 'Content-Type: application/x-www-form-urlencoded; charset=utf-8' \
  --data 'grant_type=password' https://forge.nextlevelcode.pro/v2/token
```

O GET deve retornar 200 com JSON. O POST deve receber o 404 do Forgejo,
que faz o cliente voltar ao GET com autenticação Basic.

1. Com autorização de publicação, construa a imagem de ferramentas e
   publique no registry público escolhido, de uma máquina com Docker,
   acesso de escrita ao registry e checkout da revisão preparada:

   ```bash
   export IMAGEM_CI='forge.nextlevelcode.pro/nextlevelcode/infra-ci:piloto-1'
   docker build --platform linux/amd64 --tag "$IMAGEM_CI" ansible/roles/forgejo_runner/files
   docker push "$IMAGEM_CI"
   docker image inspect "$IMAGEM_CI" --format '{{json .RepoDigests}}'
   ```

   Quando o build sai como **índice OCI** (o BuildKit põe a atestação de
   proveniência junto, por padrão), o `RepoDigests` mostra o digest do
   índice, e o runner não consegue puxar por ele: o pull consulta
   `/referrers`, que o Anubis responde com a página de desafio (`failed to
   decode referrers index`, #97). Pegue o digest do manifesto de dentro do
   índice, o da linha `Platform: linux/amd64`, não o da `unknown/unknown`,
   que é a atestação:

   ```bash
   docker buildx imagetools inspect "$IMAGEM_CI"
   ```

   Guarde a referência `imagem@sha256:...` desse manifesto e confira o pull
   **no próprio runner**, antes de reaplicar: na estação de build, a imagem
   em cache e o login no registry escondem o que o Anubis bloqueia.

   ```bash
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 sudo docker pull 'forge.nextlevelcode.pro/nextlevelcode/infra-ci@sha256:<digest>'
   ```

   O pull tem que terminar com `Status:` e o digest, sem
   `failed to decode`. A publicação depende do registry e da conta escolhidos
   pelo responsável. A VM não recebe credencial do registry.
2. Com autorização de registro, abra **Settings → Actions → Runners →
   Create new runner** no repositório `nextlevelcode/infra`. Copie UUID e
   token. Use `sops inventory/group_vars/all.sops.yaml` na pasta
   `ansible/` para guardar o token em `vault_forgejo_runner_token`.
   O passo na interface usa o escopo do repositório e entrega o segredo
   diretamente ao responsável.
3. Declare os valores públicos do registro e da imagem em
   `inventory/group_vars/forgejo_runners/vars.yml`, num PR (ADR 0034):
   `forgejo_runner_ativar: true`, `forgejo_runner_uuid` e
   `forgejo_runner_imagem` (`imagem@sha256:digest`). Depois do merge e de
   "Conferir rede e HTTPS", nessa pasta, ative. É a primeira aplicação sem
   o `-e forgejo_runner_ativar=false`:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner
   ```

   Confira que o registro específico ficou online e anunciou a label
   `infra-ci`. O token fica num arquivo local root-only e o systemd entrega
   a credencial ao controlador por `LoadCredential`.

## Conectar o registro do lab

Com autorização para a aplicação e o registro:

1. Na pasta `ansible/`, execute
   `ansible-playbook playbooks/anubis.yml --limit vps`.
   Confira a leitura Git dos dois repositórios pelos comandos acima.
2. No repositório `nextlevelcode/lab`, abra **Settings → Actions →
   Runners → Create new runner**. Na pasta `ansible/`, rode
   `sops inventory/group_vars/all.sops.yaml` e guarde o token
   em `vault_forgejo_runner_lab_token`. A interface entrega a credencial do
   registro de repositório diretamente ao responsável. O UUID é público:
   declare `forgejo_runner_lab_uuid` e `forgejo_runner_lab_ativar: true` em
   `inventory/group_vars/forgejo_runners/vars.yml`, num PR (ADR 0034).
3. Depois do merge, com o runner ocioso, rode da pasta `ansible/`:

   ```bash
   ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner
   ```

   A mudança reinicia o controlador. Confira em **Settings → Actions →
   Runners** de cada repositório que o registro correspondente aparece
   online com a label `infra-ci`. Execute um PR de cada repo e confira no
   Forgejo o registro que recebeu o job. Use o mesmo comando com
   `-e forgejo_runner_lab_ativar=false` para retirar a conexão do lab uma
   vez e manter a do infra. Para tornar a retirada persistente, ponha
   `forgejo_runner_lab_ativar: false` num PR, esvazie o
   `vault_forgejo_runner_lab_token` no SOPS e revogue o registro no painel do lab.

## Piloto, atualização e recuperação

No piloto, observe dois jobs sucessivos com a label `infra-ci`, uma
falha deliberada, um cancelamento e recuperação após reboot. Confira
os limites e os mounts com `docker inspect <id-do-container>` enquanto o
job roda. No job, o socket Docker, a credencial e os arquivos da VM
devem estar inacessíveis. Use um marcador fictício para conferir que o
workspace de um job não aparece no próximo. Meça tempo e disco com
`df -h /var/lib/docker; sudo docker system df`.

Para interrupção ou manutenção, execute na VM
`sudo systemctl stop forgejo-runner` e confira que ficou inativo.
Inventarie resíduos com `sudo docker ps -a; sudo docker network ls;
sudo docker volume ls`. Remova só os resíduos identificados com
`sudo docker rm <container>`, `sudo docker network rm <rede>` ou
`sudo docker volume rm <volume>`. Para atualizar o runner, revise a
versão e o SHA256 no role e o digest em `forgejo_runner_imagem`
(`group_vars/forgejo_runners`) num PR, reaplique depois do merge e rode
novamente o piloto.

Exceção: quando o próprio PR precisa da imagem nova para passar no check
obrigatório (uma ferramenta nova que o `verificar.py` passa a chamar), a
imagem pode ir ao runner **antes do merge**, aplicada a partir da branch
do PR. Isso só vale se a imagem nova for um superconjunto da anterior,
porque o `lab` e os outros PRs usam a mesma label `infra-ci`. Antes,
confira o pull no próprio runner pelo digest do manifesto ("Publicar a
imagem e registrar", passo 1). No PR, registre que o runner ficou à
frente do `main`. Até o merge, não reaplique a partir do `main`, que
voltaria à imagem velha. Depois do merge, reaplique a partir do `main` e
confira que a aplicação sai sem mudança. Se a imagem nova tira alguma
ferramenta, separe em dois PRs: primeiro a imagem com as duas, depois a
remoção. Foi o caso do `tofu`, no PR #191. Os pacotes do SO, o Docker incluído, são do
`proxmox-atualizar.yml` (`docs/proxmox.md`, "Atualizar"): ele espera o job,
para o runner, confere o isolamento e religa. Para rotacionar, pare o serviço, revogue o registro
no mesmo painel e repita o registro e a ativação.

Se o isolamento falhar, pare o serviço, desligue a VM e revogue **os dois**
registros, o do `infra` e o do `lab`: os dois tokens estavam na VM
(`/etc/forgejo-runner/token` e `token-lab`). Confirme o estado com
`qm status 300` no Proxmox e pelo painel de cada repositório. A
reconstrução repete a preparação da rede e o provisionamento, com os dois
`-e` de "Preparar e criar", passo 5. Depois vêm os registros novos: tokens
novos no SOPS e, num PR só, os dois UUIDs novos no
`group_vars/forgejo_runners`. Se o lab não for registrado de novo agora, o
mesmo PR põe `forgejo_runner_lab_ativar: false`; sem isso, a primeira
aplicação sem `-e` tenta conectar o lab com o token revogado. Se precisar remover a exceção do Anubis, reverta as
regras específicas do CI e reaplique o playbook da VPS. Confira o desafio
e o acesso normal ao Forgejo depois da reaplicação.

## QEMU guest agent

Com o agent, o `qm guest exec 300` responde e o backup do Proxmox congela o
disco antes da cópia. O pacote vem do role (`forgejo-runner.yml`); o canal
é do Terraform (`agent` no `terraform/runner.tf`) e só aparece depois que a
VM desliga e liga de novo. Um reboot de dentro do guest não basta. Feito uma
vez, nesta ordem:

1. Reaplique o `forgejo-runner.yml`
   (`ansible-playbook playbooks/forgejo-runner.yml --limit forgejo-runner`).
   Confira na VM:
   `ssh -J root@<proxmox_host> ubuntu@10.70.0.2 dpkg -s qemu-guest-agent | grep Status`
   mostra `install ok installed`.
2. Na pasta `terraform/`, aplique só a VM:

   ```bash
   tofu plan -target=proxmox_virtual_environment_vm.forgejo_runner
   tofu apply -target=proxmox_virtual_environment_vm.forgejo_runner
   ```

   O plan deve mostrar `update in-place`, com o bloco `agent` e
   `reboot_after_update = false`; nada de `must be replaced`. O `-target`
   é porque o plan completo de 2026-12-02 também trazia drift do DNS de
   bootstrap dos LXCs, que não é deste passo. Com `reboot_after_update =
   false` o provider não reinicia a VM: o agent fica pendente no Proxmox, e
   o apply avisa que falta reiniciar. Se ele falhar em vez de avisar, faça o
   passo 3 com a VM desligada e repita o apply antes do `qm start`.
3. Desative o runner (ele fica `enabled` e subiria sozinho no boot, antes
   da conferência), desligue e ligue a VM:

   ```bash
   ssh -J root@<proxmox_host> ubuntu@10.70.0.2 sudo systemctl disable --now forgejo-runner
   ssh root@<proxmox_host> 'qm shutdown 300 && qm start 300'
   ```

4. Confira o agent e a rede:

   ```bash
   ssh root@<proxmox_host> 'qm agent 300 ping && qm guest exec 300 -- systemctl is-active unattended-upgrades'
   ```

   O `ping` sai sem erro e o `exec` responde `"out-data" : "active\n"`.
   Se o SSH reclamar de chave de host mudada, veja "Rede e cloud-init": numa
   VM em que o cloud-init ainda estava ligado, o desliga-e-liga recriou as
   chaves.
   Depois, rode o `forgejo-runner-conferir.yml` ("Conferir rede e HTTPS")
   e religue o runner (`sudo systemctl enable --now forgejo-runner`).

