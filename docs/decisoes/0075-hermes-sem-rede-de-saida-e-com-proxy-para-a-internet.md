# 0075. O Hermes não tem rede de saída: só um proxy, que alcança a internet e recusa LAN e tailnet

- **Status:** Aceita
- **Data:** 2026-12-28

## Contexto

O Hermes Agent executa comandos e lê páginas da web. Uma página pode trazer uma
instrução escondida, então o limite não pode depender do modelo. O ADR 0048
resolveu um caso parecido com uma lista de domínios, mas um agente que pesquisa
não cabe numa lista.

## Decisão

- **O container do Hermes só está em redes internas.** Sai pelo Smokescreen,
  o mesmo do ADR 0048, que aceita qualquer domínio e recusa IP privado e a
  faixa da tailnet. Quem ignora o proxy fica sem rede.
- **As redes internas são `isolated`:** o LXC não tem endereço nelas, então o
  Hermes também não alcança o que escuta no próprio LXC.
- **A interface entra por um Caddy pequeno,** porque um container só em rede
  interna não publica porta. Ela fica em `*.lab`, com a senha do Hermes.
- **O role confere o isolamento a cada aplicação,** de dentro do container.
- **O `config.yaml` é do Hermes.** O role garante só as chaves do Webapp, pelo
  `hermes config set`. O modelo e a chave dele entram pelo `hermes setup`.
- **Acesso a um serviço da casa é exceção declarada no código,** uma por vez.

## Alternativas descartadas

- **Rede comum do Docker:** o agente alcançaria a LAN e a tailnet pelo LXC.
- **Lista de domínios, como no ADR 0048:** cada pesquisa pediria um PR.
- **Regras de firewall no LXC:** teriam de conviver com as cadeias do Docker,
  e olham o IP sem saber o nome pedido.
- **Template do `config.yaml` no Ansible:** o Hermes reescreve o arquivo, e
  cada aplicação desfaria o que se mudou na interface.

## Consequências

- Um proxy limita o destino, não o conteúdo: o agente só recebe dado que possa
  ir para a internet.
- Programa que não usa `HTTPS_PROXY` falha dentro do Hermes. É o esperado.
- O modelo tem de estar na internet. Um modelo na rede de casa pede exceção.
- O modelo e a chave não estão no código. Voltam pelo backup.
