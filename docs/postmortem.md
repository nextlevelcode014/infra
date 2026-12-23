# Postmortem

Um texto curto depois de cada queda real, para que ela renda uma melhoria e
não só um conserto. Sem culpa: a pergunta é o que no sistema deixou aquilo
acontecer, ou demorar, e não quem errou.

## Quando escrever

- serviço fora do ar, ou inutilizável, por 15 min ou mais, sem ser
  manutenção planejada;
- perda de dado, de qualquer tamanho, ou backup que não restaurou;
- problema que um alerta devia ter pego e não pegou.

Um ensaio conta como queda quando o objetivo é treinar a rotina: diga no
título que foi ensaio.

## Onde fica

Numa issue do repo privado `ops`, com o título `Postmortem: <o que parou>
(<data>)`. Aqui fica só o modelo: o relato de um incidente não entra em repo
público ([ADR 0071](decisoes/0071-runbook-por-alerta-e-postmortem-no-ops.md)).

1. Abra a issue até dois dias depois, enquanto a memória está fresca. O
   relatório do investigador e os avisos do ntfy dão a linha do tempo.
2. Cada item de "O que muda" vira uma issue: no repo do código, se o texto
   puder ser público, ou no `ops`, se descrever uma falha de defesa.
3. Se o runbook do alerta não ajudou, corrigi-lo é um dos itens.
4. Feche o postmortem quando todas as issues existirem, e não quando
   estiverem prontas.

## Modelo

```markdown
**Resumo:** <o que parou, por quanto tempo e por quê, em duas frases>

**Impacto:** <quem ou o que foi afetado, e quanto; houve perda de dado?>

## Linha do tempo

| Hora (local) | O que aconteceu |
|---|---|
| | começou (pelo gráfico, não pelo aviso) |
| | primeiro aviso, e por qual canal |
| | causa encontrada |
| | serviço de volta |

## Causa

<o mecanismo: o que falhou e por que isso derrubou o serviço>

## Detecção e resposta

- O alerta certo disparou? Quanto tempo depois do começo?
- O runbook ajudou? O que faltou nele?
- O que atrasou o conserto?

## O que muda

- [ ] <ação> (<issue>)
```
