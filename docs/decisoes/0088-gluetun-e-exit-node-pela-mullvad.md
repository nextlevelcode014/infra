# 0088. O gluetun e o exit node saem pela Mullvad, sem port forwarding

- **Status:** Aceita
- **Data:** 2027-01-02
- **Aceite:** no merge do PR que a traz.

## Contexto

O gluetun e o exit node são dois túneis WireGuard separados, e o staging tem o
dele. O provedor precisa dar uma chave por túnel, aceitar P2P por causa do
qBittorrent, ter saída no Brasil por causa do exit node e estar na lista que o
gluetun traz na imagem (ADR 0011). A ProtonVPN atendia, com filtros próprios
dela no compose.

## Decisão

- **Os túneis saem pela Mullvad**, cada um com a sua config WireGuard.
- **O gluetun fica sem filtro de servidor:** todos aceitam P2P, e o
  `PORT_FORWARD_ONLY` é recusado para este provedor.
- **O exit node fixa país e cidade, e não o servidor.** Com mais de um servidor
  na cidade, a queda de um não tira o nó do ar.
- **O endereço do túnel do exit node vai para o SOPS:** na Mullvad ele é próprio
  de cada chave, e não um valor igual para todos.

## Alternativas descartadas

- **Plano gratuito da ProtonVPN:** bloqueia P2P e aceita uma conexão só.
- **AirVPN:** tem port forwarding, que nada aqui usa hoje.
- **Sair pela VPS:** o IP é de um dono só, então não se mistura com o de
  outras pessoas, e busca automática e P2P prejudicariam a reputação dele.
- **SPN da Safing:** depende do Portmaster em cada máquina, e não se encontrou
  como ligá-lo ao gluetun.

## Consequências

- O qBittorrent continua sem receber conexão de fora, como antes: o port
  forwarding não estava ligado. O que se perde é a opção de ligá-lo.
- O `latest` da 0011 continua valendo. O que muda nela é a saída se a lista
  envelhecer: o `UPDATER_PERIOD` esbarrava na senha da Proton, e para a Mullvad
  ele consulta uma API pública, sem credencial. O exit node já não depende de um servidor fixo.
- A Mullvad limita a conta a cinco dispositivos, e três ficam com os túneis.
- Trocar de provedor de novo pede rever os filtros: o gluetun não sobe com um
  filtro que o provedor não aceita.
