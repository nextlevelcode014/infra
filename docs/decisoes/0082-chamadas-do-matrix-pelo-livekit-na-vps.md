# 0082. As chamadas do Matrix passam por um LiveKit na VPS, com o acesso dado pelo Tuwunel

- **Status:** Aceita, substituída em parte pela 0086 (o compose compartilhado)
- **Data:** 2026-12-30
- **Aceite:** no merge do PR que a traz.

## Contexto

As chamadas do Element X (MatrixRTC) precisam de um servidor de mídia, que
recebe o áudio e o vídeo de cada pessoa e repassa às outras. O Tuwunel não tem
um embutido, e o que ele e os aplicativos suportam é o LiveKit.

## Decisão

- **LiveKit na VPS, no compose do Tuwunel.** A mídia precisa de um IP público
  que funcione sem a tailnet.
- **Quem dá a permissão é o próprio Tuwunel** (modo nativo), só a quem está na
  sala. O LiveKit avisa o Tuwunel de quem entra, e quem sai da sala sai da
  chamada, mesmo com a permissão ainda válida.
- **Uma porta UDP e uma TCP,** em vez da faixa de cem do guia do projeto. A TCP
  é a reserva de quem está numa rede que bloqueia UDP.
- **Rede do Docker com portas publicadas no IPv4,** e não a rede do host: assim
  o container não alcança os serviços que escutam em `127.0.0.1`. O Docker
  passa por cima do UFW, então quem limita as portas é o firewall da Hetzner.
- **Sem STUN de terceiros.** Por padrão, o LiveKit manda os aplicativos ao do
  Google. Com o servidor num IP público, ele não é necessário. O endereço
  configurado é do próprio aparelho e não pode ser o da porta de mídia: o
  WebRTC descarta a mídia que vem de um servidor STUN.
- **Sem registro das chamadas que funcionam:** o Caddy não grava o acesso, e o
  LiveKit só grava avisos, porque o nível normal inclui o IP de cada
  participante. O log de erro do Caddy ainda guarda o IP e a hora de uma
  tentativa que falhou.
- **O endereço e o segredo do LiveKit ficam no ambiente do container,** não no
  `tuwunel.toml`: o restore roda o Tuwunel só com esse arquivo, e ele recusa
  subir com a configuração do LiveKit pela metade.

## Alternativas descartadas

- **`lk-jwt-service`:** é quem dá a permissão no arranjo tradicional. Seria mais
  um container, e no modo simples não confere se a pessoa está na sala. Só
  serviria a aplicativos anteriores ao Element X 26.11.
- **Servidor TURN (coturn ou o do LiveKit):** ajudaria quem só tem a porta 443,
  que já é do Caddy. Fica para quando alguém precisar.
- **Jitsi:** maduro, mas é outro serviço, com outro acesso, fora do aplicativo.
- **LiveKit Cloud:** a mídia e os metadados passariam por terceiros.

## Consequências

- Mais duas portas abertas para a internet, e a VPS gasta banda e CPU com cada
  chamada.
- Reiniciar o LiveKit derruba a chamada em andamento. Ele não guarda nada, então
  não entra no backup.
- Aplicativo sem suporte ao modo nativo não faz chamada.
