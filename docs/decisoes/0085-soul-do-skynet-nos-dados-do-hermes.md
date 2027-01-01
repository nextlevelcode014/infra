# 0085. O `SOUL.md` do Skynet fica nos dados do Hermes, não no repo

- **Status:** Aceita, substituída em parte pela 0087 (a ferramenta das fotos)
- **Data:** 2026-12-30
- **Aceite:** no merge do PR que a traz.

## Contexto

O role repunha o `SOUL.md` do Skynet a cada aplicação (ADR 0084). Ajustar o texto
pedia PR e aplicação, e uma edição feita no Hermes se perdia. Esse arquivo dá o tom e
as instruções; o que limita o Skynet são as ferramentas e a memória desligada.

## Decisão

- **O `SOUL.md` do Skynet é editado no Hermes** e volta pelo backup, como o do
  principal (ADR 0081). O role não o lê nem o escreve.
- **As travas continuam no role:** só a busca na web, sem memória e sem modelo
  reserva, em `hermes_skynet_config`.

## Alternativas descartadas

- **Copiar só quando o arquivo não existe:** o `hermes profile create` já grava um
  `SOUL.md` genérico, e a cópia nunca aconteceria.
- **Copiar só ao criar o perfil:** deixaria no repo um texto que logo diverge do que
  está em uso.

## Consequências

- Um perfil criado do zero, sem restore, fica com o texto genérico até alguém trocá-lo:
  é um passo do guia (`ansible/docs/hermes.md`).
- Mudança no texto não passa por revisão nem fica no histórico do git.
