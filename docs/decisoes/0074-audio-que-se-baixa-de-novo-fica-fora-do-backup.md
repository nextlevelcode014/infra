# 0074. Áudio que se baixa de novo fica fora do backup, e os livros próprios têm limite

- **Status:** Aceita
- **Data:** 2026-12-26

## Contexto

O Audiobookshelf junta três origens de áudio: livros do qBittorrent, podcasts
por RSS e livros próprios. O ADR 0016 manda serviço com dado grande para um
repositório Borg próprio, porque no compartilhado ele gasta a cota e segura a
trava de todos.

## Decisão

- **Entram no backup** o banco, as capas e a pasta dos livros próprios, no
  repositório compartilhado.
- **Livros baixados e podcasts ficam de fora:** dá para baixar de novo, e o
  progresso está no banco.
- **Os livros próprios têm limite de 5 GB.** Abaixo disso, o serviço não conta
  como dado grande. Acima, a pasta vai para um repositório próprio, pelo
  caminho do ADR 0016.

## Alternativas descartadas

- **Repositório próprio desde já:** mais um repositório criado à mão e mais dois
  segredos, para uma pasta que começa vazia.
- **Todo o áudio no backup:** paga cota para guardar o que se repõe.
- **Só o banco e as capas:** um livro próprio perdido não volta.

## Consequências

- O limite é uma regra, e nada o impõe: o guia do serviço diz como conferir.
- Envio grande pede backup à mão, de dia, para não atrasar os outros hosts.
- Num Pi reconstruído, os livros baixados e os podcasts aparecem como ausentes
  até serem baixados para o mesmo caminho.
