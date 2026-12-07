# 0047. O relatório do investigador vai pelo Matrix, numa sala cifrada, por um container de entrega em Go

- **Status:** Aceita
- **Data:** 2026-12-07

## Contexto

O plano de observabilidade escolheu o ntfy para o relatório do investigador
(etapa 3, 02/12/2026). No ensaio, o relatório passou do limite de texto do
ntfy e chegou sem hipótese e lacunas (lab#32). O relatório traz trecho de
log, hipótese e o caminho da falha: mais do que o aviso mínimo que o
`matrix.org` lê na sala do Kuma (ADR 0046). Esse ADR já deixou a sala
cifrada, com um bot cliente completo, para o investigador.

Cifrar no Matrix pede uma biblioteca com Olm/Megolm, um armazém de chaves e
um aparelho verificado. A `libolm`, base das bibliotecas Python
(`matrix-nio`, `mautrix-python`), foi descontinuada pelo próprio projeto.
O investigador do lab é Python só com a biblioteca padrão.

## Decisão

- **Relatório pelo Matrix, numa sala cifrada, com conta de bot e sala
  próprias.** Separadas da sala e do bot do Kuma: o aviso de
  disponibilidade não depende desta entrega. O aviso do Grafana continua
  pelo ntfy (ADR 0038); só o relatório sai do ntfy.
- **A entrega é um container à parte, em Go, com mautrix-go.** O
  investigador segue em Python e entrega cada relatório por HTTP
  (`POST /enviar`, em Markdown) ao `entrega-matrix`. Trocar a entrega
  depois não mexe no investigador.
- **Cifra pelo `goolm`, o Olm em Go do mautrix-go, sem `libolm`.** Na
  v0.33.0, a fixada, o padrão ainda é a `libolm`
  (`crypto/registerlibolm.go` com `//go:build !goolm`): o build passa
  `-tags goolm` e falha se `crypto/libolm` aparecer nas dependências. O
  cgo entra só pelo SQLite (`mattn/go-sqlite3`), que o `cryptohelper` do
  mautrix-go importa para o armazém de chaves; decidido pelo responsável em
  07/12/2026.
- **Só envia cifrado, e falha fechado.** O cliente do mautrix-go manda em
  claro quando o estado local não diz que a sala é cifrada; a entrega cifra
  explicitamente e recusa (`503`) enquanto a sala não estiver cifrada, sem
  convite pendente, com regra de entrada `public` ou histórico
  `world_readable`, ou com o próprio aparelho sem assinatura.
- **Login por senha a cada partida, reaproveitando o aparelho guardado.**
  Nenhum token fica salvo fora do armazém. A senha do bot e a chave de
  recuperação ficam no vault.
- **Armazém de chaves sem backup; a chave de recuperação refaz a
  confiança.** Na partida, se o aparelho não estiver assinado, a entrega o
  assina com a chave de recuperação (cross-signing). Perder o volume vira
  um aparelho novo da mesma identidade, que o Element do responsável fixou
  na primeira mensagem; a entrega não faz verificação por emoji.
- **Chave de sala só para aparelho assinado pelo dono**
  (`SendKeysMinTrust` em `CrossSignedTOFU`). O padrão do mautrix-go manda
  para qualquer aparelho listado na conta, inclusive um posto ali por quem
  tomasse a sessão.
- **Nada do relatório no log,** como no lab: os logs do LXC vão ao Loki e
  seriam lidos pela investigação seguinte.
- **Versões fixas** (ADR 0005): mautrix-go no `go.sum`, imagens do build e
  da execução por tag exata, no role.

## Alternativas descartadas

- **Manter o ntfy:** o limite de texto corta o relatório (lab#32), e
  dividir em várias mensagens não resolve a leitura no celular.
- **Sala sem cifra, como a do Kuma:** o `matrix.org` leria trecho de log e
  o caminho de uma falha da casa.
- **Python com `matrix-nio` ou `mautrix-python`:** dependem da `libolm`
  descontinuada.
- **`goolm` sem o `cryptohelper`, em SQLite puro Go (`modernc.org/sqlite`):**
  manteria `CGO_ENABLED=0`, mas com mais uma dependência e o login, o
  aparelho e o armazém montados à mão, num caminho menos usado do mautrix-go.
- **`matrix-rust-sdk`:** a implementação de referência, mas com build bem
  mais pesado para entregar uma mensagem.
- **Backup do armazém de chaves:** a chave de recuperação já refaz a
  confiança, e a entrega não precisa ler o histórico da sala.

## Consequências

- O `matrix.org` vê os metadados da sala (quem está, quando cada mensagem
  saiu, o tamanho), não o conteúdo. O conteúdo já vai à Anthropic, pelo
  investigador (plano, etapa 3).
- Criar a conta e a sala e guardar a chave de recuperação são passos
  manuais, uma vez (`ansible/docs/observabilidade.md`). Um aparelho velho
  do bot, de um volume perdido, fica listado na conta até ser apagado à mão.
- Aparelho do responsável sem verificação na própria conta não recebe a
  chave e mostra o relatório como ilegível.
- A imagem é construída no LXC: o build precisa do Docker Hub e do
  `proxy.golang.org`. Imagem que só existe no host leva `pull_policy: never`
  no compose: o `proxmox-atualizar.yml` (ADR 0033) faz `pull` de toda stack
  e falharia ao procurá-la num registry.
- Subir a versão do mautrix-go: na `main` deles (ainda sem versão), o
  `goolm` vira padrão (`//go:build !libolm`) e a tag `goolm` deixa de
  existir. A conferência de dependências continua valendo; a tag sai do
  build quando a versão nova entrar.
- Quem alcança a porta da entrega posta na sala. Ela fica só na rede
  `investigacao` do compose, interna, junto do investigador.
