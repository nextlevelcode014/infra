# 0062. O daemon.json do Docker tem um dono só e é declarado inteiro

- **Status:** Aceita
- **Data:** 2026-12-13

## Contexto

Três roles escreviam o `/etc/docker/daemon.json`: o `lxc_dns` lia o arquivo e
mesclava o `dns`, o `pi_host` gravava o `data-root` e o `features`, e o
`geerlingguy.docker` gravava o log da VPS e do runner. Nenhum conhecia o
arquivo inteiro. Nos LXCs, uma opção posta à mão sobrevivia à mescla e
sumiria na reconstrução sem ninguém saber que existia (#72).

## Decisão

- **O role `docker_daemon` é o único que escreve o arquivo,** com o
  `docker_daemon_config` do grupo, que é o conteúdo inteiro.
- **Opção que o host tem e o código não declara para o playbook.** Sai só com
  o nome em `docker_daemon_remover`.
- **Compara o conteúdo, não o texto,** e só reinicia o Docker que estava
  rodando. No Pi, um reinício por formatação derrubaria 37 containers.
- **Roda antes de instalar o Docker.** No Pi, o pacote sobe o serviço, que sem
  o arquivo criaria os dados fora do LUKS.
- **O pi-lab junta os dois grupos a que pertence** num `combine` escrito no
  `pi_staging`, em vez de depender da ordem de precedência do Ansible.

## Alternativas descartadas

- **`docker_daemon_options` do `geerlingguy.docker` para todos:** grava depois
  de instalar, tarde demais para o Pi, e apaga sem aviso o que não conhece.
- **Cada role mescla a sua parte:** é o que havia. O resultado depende do que
  já estava no host.
- **Remover as opções desconhecidas:** o arquivo ficaria igual ao código, mas
  um `data-root` esquecido faria o Docker subir vazio.
- **Recarregar em vez de reiniciar:** o `SIGHUP` do Docker não relê `dns`,
  `data-root` nem o log padrão.

## Consequências

- Opção nova entra no `group_vars` do grupo. O `docker_daemon_options` não se
  usa mais: o role falha se ele estiver definido.
- Tirar do código uma opção que o host tem também para o playbook, até a
  chave entrar em `docker_daemon_remover`.
- Na VPS, as opções passam pelo `vps_host`: mudá-las reinicia o Docker no
  próximo playbook dela, seja qual for.
- O limite de log do Pi não entra aqui. Ele pede reinício e containers
  recriados, e fica no #173.
