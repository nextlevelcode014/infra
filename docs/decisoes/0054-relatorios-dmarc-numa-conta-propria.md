# 0054. Os relatórios DMARC vão para uma conta própria, e o DMARC dos três domínios vem do código

- **Status:** Aceita
- **Data:** 2026-12-12

## Contexto

Os registros DMARC dos subdomínios (`piloto-mail.` e `mail.`) saíam do
`mailserver-dns.yml` sem `rua`, então nenhum provedor mandava relatório: não
dava para ver quem envia como os domínios nem se o SPF e o DKIM passam
fora daqui. O `_dmarc.nextlevelcode.pro` não estava em código nenhum. Ele
era da época do Proton, e a migração do MX o deixou como estava.

Com o MX e o SPF do domínio principal já só na VPS (sem o `include` do
Proton), nada mais envia pelo domínio fora do Mailserver, e o registro pode
passar ao código com o mesmo texto dos subdomínios.

## Decisão

Os três domínios publicam o mesmo `mailserver_dmarc` (`p=reject`,
`sp=reject`, alinhamento estrito e `rua=mailto:dmarc@nextlevelcode.pro`),
pela etapa `dmarc` do `mailserver-dns.yml`, e a etapa `entrega` usa o mesmo
texto. Os relatórios vão para uma **conta própria**, `dmarc@`, declarada nos
mapas do Mailserver, com a senha no gerenciador. A etapa e a validação do
`mailserver.yml` recusam o `rua` se a conta não existir.

## Alternativas descartadas

- **Alias para a caixa de trabalho:** sem conta nova, mas um leitor
  automático dos relatórios (#205) precisaria entrar na caixa de trabalho
  inteira, e os relatórios encheriam uma caixa de uso diário.
- **Deixar o catch-all receber:** já entregava, mas sem endereço declarado,
  e com o mesmo problema da caixa de trabalho.
- **Endereço fora do domínio** (um serviço de relatórios): os relatórios
  dizem quem envia como o domínio, e o princípio é não entregar esse dado a
  terceiros. E pediria o registro `_report._dmarc` no domínio de destino.

## Consequências

- O DMARC dos três domínios muda num lugar só (`vars/mailserver.yml`) e se
  publica com um comando.
- A conta `dmarc@` é mais uma caixa para o backup e para a senha no
  gerenciador. Quando o leitor do #205 chegar, a senha também vai ao SOPS.
- Regra: relatório automático de serviço vai para uma conta própria, não
  para uma caixa de pessoa.
