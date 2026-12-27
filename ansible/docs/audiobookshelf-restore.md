# Restore do Audiobookshelf

Substitui o banco (`config/`), as capas (`metadata/`) e os livros próprios
(`livros/`) pelos do archive `audiobookshelf-*` mais recente feito pelo Pi
(`audiobookshelf_restore_source_host: ubuntu`). O `audiobookshelf.yml` nunca
restaura.

**O que entrou depois do backup se perde:** progresso, contas e livros enviados
ao `/livros`. Os livros baixados e os podcasts não são tocados, e também não
estão no backup.

## Antes de executar

1. **LUKS aberto** (`docs/pi.md`, "A cada boot"). O restore confere e para se
   `/mnt/secure` não estiver montado.

2. **Espaço para o archive.** Ele é extraído inteiro em `/mnt/secure/restore`
   antes de substituir o que existe:

   ```bash
   ssh -t ubuntu@nextlevelcode.<tailnet>.ts.net 'df -h /mnt/secure; sudo borgmatic -c /etc/borgmatic/audiobookshelf.yaml info --archive latest'
   ```

   Confira: o espaço livre é maior que o *Original size* do archive. Num Pi
   novo o config ainda não existe: conte com os 5 GB do limite do `/livros`
   (ADR 0074).

3. **O Audiobookshelf instalado ou não, tanto faz.** Com a stack em
   `/opt/audiobookshelf`, o restore para, troca os dados e sobe. Sem ela (Pi
   novo), só põe os dados no lugar, e o `audiobookshelf.yml` sobe depois já com
   eles.

## Executar

**No Pi:**

```bash
ansible-playbook playbooks/audiobookshelf-restore.yml --limit rpi \
  -e audiobookshelf_restore_confirmation=RESTORE_AUDIOBOOKSHELF
```

Sempre com `--limit`: o playbook mira `pi_hosts`, que inclui o pi-lab.

**No Pi novo, junto com todo o resto:** `docs/pi-reconstrucao.md`, com
`-e pi_restaurar_tudo=RESTAURAR_PI`, que vale como a confirmação deste.

Confira na task "Extrair o archive" que a data é a do backup esperado.

**Um archive específico** (voltar de versão): acrescente
`-e borg_restore_archive=<archive>`, com o nome que o `repo-list` mostra. Só
neste playbook: no `pi-completo.yml` o nome valeria para todos os serviços.

**Se parar em "Bloquear extração com aviso"**, nada foi trocado: libere espaço e
rode de novo. Se falhar depois disso, o app fica parado com os dados pela
metade, e rodar de novo refaz a troca inteira.

## Conferir

```bash
curl -s https://audiobook.lab.nextlevelcode.pro/healthcheck
```

Devolve `OK`. No navegador, o login de antes funciona, a biblioteca *Livros*
toca um livro e o progresso é o do backup.

Num Pi novo, *Baixados*, *E-books* e *Podcasts* aparecem marcados como
ausentes, porque os arquivos não estão no backup. Baixe de novo para o mesmo caminho, e o progresso
volta a valer.

## Ensaio no pi-lab

O `/mnt/secure` de lá é pequeno e guarda também as imagens do Docker: confira o
espaço antes, como no passo 2 de "Antes de executar".

```bash
ansible-playbook playbooks/audiobookshelf.yml --limit pi_staging
ansible-playbook playbooks/audiobookshelf-restore.yml --limit pi_staging \
  -e audiobookshelf_restore_confirmation=RESTORE_AUDIOBOOKSHELF
```

Confira, com um túnel, porque o pi-lab não está na tailnet:

```bash
ssh -N -L 13378:10.50.0.203:13378 root@10.50.0.203
```

Em `http://localhost:13378`, entre com a conta de produção: as bibliotecas e o
progresso estão lá, e um livro de *Livros* toca. Limpe no fim, porque o banco
tem as contas e o segredo das sessões:

```bash
ansible-playbook playbooks/pi-lab-limpar.yml
```
