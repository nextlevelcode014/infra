# 0083. O OpenCode CLI do Hermes é instalado pelo role, fora da imagem e do backup

- **Status:** Aceita
- **Data:** 2026-12-29

## Contexto

O provider OpenCode Free (ACP) do Hermes usa o OpenCode CLI, que não vem na
imagem oficial. A imagem é fixada por digest (ADR 0005) e não deve virar uma
imagem própria só por causa de um binário. O instalador do projeto baixa a
versão da vez para o `HOME`; num rebuild limpo a versão poderia ser outra, sem
um checksum declarado no repo e sem controle do Ansible.

O diretório `installs/` dos dados do Hermes já fica fora do backup: é o que se
baixa de novo. O CLI pode morar nele, mas o plugin precisa encontrá-lo sem
depender do `HOME` ou do `PATH` do processo.

## Decisão

- **O role instala o CLI** do tarball npm `@opencode/cli-linux-x64`, linux-x64,
  com versão e sha256 fixos no `defaults`, em
  `/opt/hermes/data/installs/opencode/<versão>`, e mantém o link `atual`. O
  compose aponta `HERMES_OPENCODE_ACP_COMMAND` para o link.
- **O binário fica fora do backup:** o restore não traz runtime, e o role o
  repõe com a versão do repo.
- **O plugin fica no Hermes, instalado à mão,** como o modelo e a chave
  (ADR 0075 e 0081). O repo não fixa a versão dele; o guia registra o comando.

## Alternativas descartadas

- **CLI na imagem do Hermes:** exigiria uma imagem própria ou um fork, e cada
  atualização do CLI passaria por build e digest.
- **Instalador oficial no role:** grava no `HOME` e baixa a versão da vez, sem
  o pin nem o checksum no repo.
- **Binário no backup:** o archive carregaria um runtime grande que o role
  repõe, e o restore ficaria preso ao binário guardado em vez da versão do
  repo.
- **Instalar o plugin no role:** ele é configuração do Hermes, que o próprio
  Hermes atualiza; o guia registra o comando manual.

## Consequências

- A versão do CLI só precisa existir para `x86_64`; o role recusa outra
  arquitetura, porque o checksum é o do pacote linux-x64.
- Atualizar o CLI é trocar as duas variáveis e reaplicar o playbook. O link
  `atual` muda sem reiniciar o Hermes, e as versões antigas ficam para volta.
- Um restore não traz o CLI; reaplicar `playbooks/hermes.yml` o repõe.
- O CLI roda como o usuário do Hermes dentro do container, sem sandbox de SO
  própria; o isolamento continua sendo o do container e o proxy de saída
  (ADR 0075). As conversas vão para o provedor dos modelos gratuitos, com os
  termos dele; não servem para dado confidencial.
- O plugin é instalado à mão e pode mudar por fora do repo.
