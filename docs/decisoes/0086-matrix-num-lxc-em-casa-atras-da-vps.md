# 0086. O servidor Matrix mora num LXC do Proxmox, e a VPS só repassa

- **Status:** Aceita
- **Data:** 2026-12-31
- **Aceite:** no merge do PR que a traz.

Substitui a [0078](0078-servidor-matrix-proprio-com-tuwunel.md) no lugar em que
o servidor roda, e a [0082](0082-chamadas-do-matrix-pelo-livekit-na-vps.md) no
compose compartilhado. O resto das duas continua valendo.

## Contexto

O histórico das conversas e a mídia não são apagados por idade, então os dados
só crescem. O disco da VPS é pequeno e dividido com outros serviços. O do
Proxmox tem folga, e aumentar o de um LXC é uma linha no Terraform.

## Decisão

```text
aplicativo ──► VPS: Caddy ──tailnet──► LXC: Tuwunel e os dados
     └─ mídia ► VPS: LiveKit ──aviso──────┘
```

- **O Tuwunel e os dados ficam num LXC só deles.** O endereço público, as
  contas e os IDs não mudam.
- **O Caddy e o LiveKit ficam na VPS.** A mídia das chamadas precisa de um IP
  público que funcione sem a tailnet.
- **Só a VPS chega à porta do Tuwunel.** Ele acredita no `X-Forwarded-For` de
  quem conecta, e é por esse IP que limita as tentativas de senha. O LXC tem uma
  tag própria na ACL.
- **O aviso do LiveKit vai direto pela tailnet,** sem passar pelo Caddy, que
  continua repassando só `/_matrix/*`. O Tuwunel confere a assinatura.
- **Sem banco, o playbook prepara e não sobe.** Um servidor vazio pareceria
  certo, e o backup dele viraria o mais recente. Começar do zero pede
  `tuwunel_banco_novo=true`.
- **O LXC entra no `node_exporter`,** ao contrário dos outros (0042), pelo
  disco: ele não aparece nas métricas do Proxmox.

## Alternativas descartadas

- **Só a mídia em casa,** por S3 ou por uma pasta de rede: o banco continuaria
  na VPS, e a cópia do banco e da mídia no mesmo instante passaria a depender de
  duas máquinas.
- **Volume da Hetzner:** resolve o espaço com um custo mensal que cresce com o
  histórico.
- **Apagar a mídia antiga:** o histórico é para ficar.
- **O LiveKit em casa também:** pediria abrir portas no roteador.
- **O webhook pelo Caddy público:** abriria uma rota do Tuwunel para a internet
  sem necessidade.

## Consequências

- Casa sem energia ou internet é Matrix fora do ar. Os aplicativos mostram o que
  já baixaram e enviam o resto na volta.
- A VPS ainda abre o TLS. O que ela vê não muda; o que fica guardado sai dela.
- O Matrix depende da tailnet entre a VPS e a casa.
- As notificações do celular passam a sair pelo IP de casa, não pelo da VPS.
- O Pi não assume o Matrix quando o Proxmox cai. A volta é o restore num LXC.
- Os avisos do Uptime Kuma e do investigador seguem no matrix.org (0046 e 0047).
