# Audiobookshelf no Raspberry Pi

`playbooks/audiobookshelf.yml` sobe o Audiobookshelf no Pi: a estante de
audiolivros e podcasts, com app no celular que sincroniza o progresso. Ele só
lê pastas. Quem baixa livro por torrent é o qBittorrent da stack Arr, pela VPN.

| O quê | Onde |
|---|---|
| Interface | `https://audiobook.lab.nextlevelcode.pro` (Caddy → `ts_ip:13378`, rota em `caddy_lab_pi_routes`) |
| Dados | `/mnt/secure/appdata/audiobookshelf` (`audiobookshelf_data_dir`), no LUKS |
| Baixados | `audiobooks` e `ebooks`, em `/mnt/media-stack/data/media`, as pastas em que o qBittorrent grava |
| Stack | `/opt/audiobookshelf` |

| Pasta no app | Quem grava | No backup |
|---|---|---|
| `/torrents` (audiolivros) | o qBittorrent; o app só lê | não |
| `/ebooks` | o qBittorrent; o app só lê | não |
| `/livros` | você, pela interface | sim |
| `/podcasts` | o próprio app, por RSS | não |

As duas do qBittorrent são só leitura, para o app não alterar nem apagar um
arquivo que ele ainda semeia. Apagar um livro baixado é no qBittorrent.

## Antes de aplicar

- **ACL** (`tailscale/policy.hujson`): `tag:caddy` → `tag:pi:13378`. Cole a
  política no console (`tailscale/README.md`, "Aplicar uma mudança"). Sem
  isso, o Caddy dá timeout sem erro nenhum no Audiobookshelf.
- **Espaço e memória no Pi.** O container pode usar até 1 GB
  (`audiobookshelf_mem_limit`), e ocioso usa uns 100 MB:

  ```bash
  ssh ubuntu@nextlevelcode.<tailnet>.ts.net 'free -h; df -h /mnt/secure'
  ```

  Confira: a coluna `available` passa de 1 GB, e o disco tem espaço para os
  livros.

Não há segredo no SOPS: as contas ficam no banco do app.

## Instalação

1. **Testar no pi-lab:**

   ```bash
   ansible-playbook playbooks/audiobookshelf.yml --limit pi_staging
   ```

   Confira: `ssh root@10.50.0.203 'wget -qO- http://10.50.0.203:13378/healthcheck'`
   mostra `OK`.

2. **Só ao reinstalar, com um backup já feito.** Na primeira instalação, pule
   para o passo 3.

   Num Pi novo ou reformatado, restaure antes de aplicar
   (`docs/audiobookshelf-restore.md`). O app já sobe com as contas, as
   bibliotecas e o progresso de antes, e por isso o passo 4 (criar o root) já
   está feito. No 5, crie só a biblioteca que faltar: um backup antigo pode não
   ter todas. Com a stack Arr também restaurada, o 6 e o 7 já estão feitos.

3. **Aplicar no Pi e no Caddy** (o do Proxmox e o reserva do Pi leem a mesma
   rota):

   ```bash
   ansible-playbook playbooks/audiobookshelf.yml --limit rpi --check --diff
   ansible-playbook playbooks/audiobookshelf.yml --limit rpi
   ansible-playbook playbooks/caddy.yml
   ansible-playbook playbooks/caddy-pi.yml --limit rpi
   ```

   Confira: `curl -s https://audiobook.lab.nextlevelcode.pro/healthcheck`
   devolve `OK`.

4. **Criar o usuário root, logo depois do passo 3.** Abra
   `https://audiobook.lab.nextlevelcode.pro` e crie o root, com a senha no
   KeePass. Até lá, quem abrir a página primeiro vira o dono. É manual porque
   a conta nasce na interface, no banco do app. Para o dia a dia, crie um
   usuário comum em *Settings → Users*.

   Confira: a página inicial passa a pedir login.

5. **Bibliotecas.** Em *Settings → Libraries → Add Library*, crie as quatro. É
   manual porque a lista mora no banco do app.

   | Nome | Tipo | Pasta |
   |---|---|---|
   | Baixados | *Books* | `/torrents` |
   | E-books | *Books* | `/ebooks` |
   | Livros | *Books* | `/livros` |
   | Podcasts | *Podcasts* | `/podcasts` |

   Confira: em *Livros*, o botão de envio do topo aceita um livro, e ele
   aparece com capa e duração.

6. **qBittorrent.** Em `https://qbittorrent.lab.nextlevelcode.pro`. É manual
   porque ele guarda isto na própria config.

   1. Na barra lateral, em *Categories*, clique com o botão direito em *All* →
      *Add category*. Crie as duas:

      | Nome | Caminho |
      |---|---|
      | `audiobooks` | `/mnt/media-stack/data/media/audiobooks` |
      | `ebooks` | `/mnt/media-stack/data/media/ebooks` |

   2. Na engrenagem, aba *Downloads*, seção *Saving Management*, ponha
      *Default Torrent Management Mode* em *Automatic*. No *Manual*, o caminho
      da categoria é ignorado, e o Prowlarr só manda a categoria.
   3. Na mesma seção, confira que *Default Save Path* começa com
      `/mnt/media-stack/data`. O modo vale para todo download novo: os do
      Sonarr e do Radarr, se a categoria deles não tiver caminho, passam a uma
      subpasta dessa, com o nome da categoria.
   4. Na mesma seção, ligue a pasta de incompletos, que vem desligada, com o
      caminho `/mnt/media-stack/data/incomplete`. Sem ela, o app enxerga o
      livro pela metade durante o download.

   Nenhum dos caminhos pode ficar em `/downloads`, o padrão da imagem: ele não
   é um volume, e o que estiver lá some quando o container é recriado, como no
   backup do Arr.

7. **Prowlarr.** Em *Settings → Download Clients*, abra o qBittorrent (se
   não estiver na lista, adicione: host `gluetun`, porta `8090`, usuário e senha
   da interface dele). Em *Mapped Categories*, adicione a categoria `audiobooks` com
   *Audio/Audiobook* (3030) e a `ebooks` com *Books/EBook* (7020). Sem o
   mapeamento, o livro vai para a categoria padrão do cliente, fora das pastas
   do app. É manual porque o Prowlarr guarda isto no próprio banco.

   Confira: um livro baixado pela busca do Prowlarr mostra a categoria
   certa no qBittorrent e, ao terminar, aparece em *Baixados* ou em
   *E-books*. Se não aparecer sozinho, use *Scan* na biblioteca.

8. **Celular.** No app Audiobookshelf, com o Tailscale ligado, aponte para
   `https://audiobook.lab.nextlevelcode.pro`.

   Confira: ouça um minuto no celular e abra o mesmo livro no navegador, que
   continua de onde parou. Para ouvir sem o Tailscale, baixe o livro no app.

9. **Monitores, painel e primeiro backup.** O painel do Caddy só mostra o site
   depois do `observabilidade.yml`:

   ```bash
   ansible-playbook playbooks/uptime-kuma.yml
   ansible-playbook playbooks/observabilidade.yml
   ssh -t ubuntu@nextlevelcode.<tailnet>.ts.net sudo borgmatic -c /etc/borgmatic/audiobookshelf.yaml --verbosity 1 --stats
   ```

   Confira: *Audiobookshelf* e *Backup Audiobookshelf* ficam verdes. Esse
   backup é obrigatório: sem nenhum archive, o `pi-completo.yml` com restore
   para no Audiobookshelf (`docs/pi-reconstrucao.md`).

## Backup

Prefixo `audiobookshelf-*` no borgmatic do Pi (`docs/backup.md`), monitor
*Backup Audiobookshelf*. O container para durante a cópia, para o SQLite sair
consistente. Restore: `docs/audiobookshelf-restore.md`.

Entram o banco (contas, bibliotecas, progresso), as capas e o `/livros`. Ficam
de fora:

- **`/torrents`, `/ebooks` e `/podcasts`:** dá para baixar de novo, e
  ocupariam a cota do repositório. Livro que você não consegue repor vai no
  `/livros`.
- **Cache, logs e os backups internos do app:** refeitos por ele, ou
  repetidos do que o Borg já leva.

**O `/livros` tem limite: 5 GB** (ADR 0074). O repositório é o mesmo dos outros
serviços, e uma pasta grande gasta a cota e segura a trava de todos. Nada
barra o envio, então confira de vez em quando:

```bash
ssh ubuntu@nextlevelcode.<tailnet>.ts.net sudo du -sh /mnt/secure/appdata/audiobookshelf/livros
```

Depois de enviar muitos livros de uma vez, rode o backup à mão, de dia (o
comando do passo 9): às 02:30 ele poderia atrasar os dos outros hosts. O app
fica parado enquanto o backup roda.

## Operação

- **Instalou antes da pasta de e-books?** Reaplique o
  `playbooks/audiobookshelf.yml --limit rpi`, crie a biblioteca *E-books*
  (passo 5) e faça os passos 6 e 7.
- **Atualizar:** a versão é exata, porque o app migra o banco ao subir.

  1. Leia as notas da versão e faça um backup (passo 9).
  2. Anote o archive, que é a última linha de:

     ```bash
     ssh -t ubuntu@nextlevelcode.<tailnet>.ts.net sudo borgmatic -c /etc/borgmatic/audiobookshelf.yaml repo-list
     ```

  3. Troque o `audiobookshelf_image` no role e reaplique.

- **Voltar de versão:** a imagem antiga pede o banco antigo. Volte a variável,
  reaplique e restaure **o archive anotado**, e não o mais recente, que já
  pode ter o banco migrado (`docs/audiobookshelf-restore.md`, "Um archive
  específico").
- **Livro com a marca de ausente:** o arquivo sumiu da pasta. O progresso
  continua no banco e volta quando o arquivo voltar ao mesmo lugar.

## Limitações

- A busca de livro é manual, no Prowlarr: não há um *arr de livros na stack.
- **Sem recuperação de senha por e-mail.** O SMTP do app (*Settings → Email*) só
  serve para mandar e-book a um leitor, como o Kindle, e por isso fica sem
  configurar. A senha do root depende do KeePass; a dos outros usuários, o root
  troca em *Settings → Users*.
