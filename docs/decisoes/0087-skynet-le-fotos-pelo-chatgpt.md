# 0087. O ChatGPT descreve as fotos para o Skynet, e o modelo gratuito responde

- **Status:** Aceita
- **Data:** 2027-01-01
- **Aceite:** no merge do PR que a traz.

## Contexto

O modelo do Skynet passa pelo plugin `opencode-free-acp`, que só aceita texto. Para um
modelo assim, o Hermes descreve a foto com outro, o de visão (`auxiliary.vision`), e
entrega a descrição em texto. O perfil não tinha um de visão, e a foto ficava sem
resposta. O ADR 0084 proíbe modelo reserva.

## Decisão

- **Só as fotos vão para o ChatGPT,** em `auxiliary.vision`, no
  `hermes_skynet_config`, com o login do Hermes principal.
- **Quem responde continua sendo o modelo gratuito,** sem reserva. A regra do ADR 0084
  vale para a resposta, e esta é a única exceção declarada.
- **No Matrix, o Skynet ganha `vision_analyze`,** a única ferramenta do toolset
  `vision`, para reler a foto com a pergunta ou ampliar um trecho. É uma exceção ao "só
  a busca na web" do ADR 0084. No terminal e nos agendamentos nada muda.
- **O role compara chaves de qualquer profundidade,** porque
  `auxiliary.vision.provider` tem três níveis.

## Alternativas descartadas

- **Fork do plugin, para mandar a foto ao modelo gratuito:** mais código para manter,
  num plugin que reenvia a conversa inteira a cada chamada, com limite de 4 MB por
  mensagem. Uma foto em base64 já pode passar disso.
- **Só a descrição automática, sem a ferramenta:** ela é curta e feita sem ver a
  pergunta. O Hermes ainda sugere ao modelo usar `vision_analyze`, e sem a ferramenta o
  plugin recusa a chamada e a resposta falha.
- **O Skynet inteiro no ChatGPT:** veria a foto direto, mas toda mensagem gastaria a
  cota do plano.

## Consequências

- O modelo gratuito lê descrições, não a foto, e é ele que decide quando reler.
- Cada foto vai para a OpenAI, e cada leitura gasta a cota do plano.
- A ferramenta aceita caminho de imagem local. O Hermes recusa arquivo de credencial e
  o que não é imagem, mas a separação entre os perfis fica menor que no ADR 0084.
- Ela também abre endereço de imagem da internet, e uma página pode induzi-lo a isso. A
  saída continua recusando a rede interna (ADR 0075).
- Deixar outras pessoas chamarem o Skynet pede rever também esta decisão.
- Sem cota, o modelo recebe o aviso de que a foto não pôde ser lida. Sem o login do
  ChatGPT, o Hermes ainda tenta outro provedor de visão que tenha credencial. Nos dois
  casos, o Skynet segue respondendo texto.
