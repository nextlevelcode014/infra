# Audiobookshelf no Raspberry Pi

`playbooks/audiobookshelf.yml` sobe o Audiobookshelf no Pi: a estante de
audiolivros e podcasts, com app no celular que sincroniza o progresso. Ele só
lê pastas. Quem baixa livro por torrent é o qBittorrent da stack Arr, pela VPN.

| O quê | Onde |
|---|---|
| Interface | `https://audiobook.lab.nextlevelcode.pro` (Caddy → `ts_ip:13378`, rota em `caddy_lab_pi_routes`) |
| Dados | `/mnt/secure/appdata/audiobookshelf` (`audiobookshelf_data_dir`), no LUKS |
| Livros baixados | `/mnt/media-stack/data/media/audiobooks`, a pasta em que o qBittorrent grava |
| Stack | `/opt/audiobookshelf` |

| Pasta no app | Quem grava | No backup |
|---|---|---|
| `/torrents` | o qBittorrent; o app só lê | não |
| `/livros` | você, pela interface | sim |
| `/podcasts` | o próprio app, por RSS | não |

O `/torrents` é só leitura para o app não alterar nem apagar um arquivo que o
qBittorrent ainda semeia. Apagar um livro baixado é no qBittorrent.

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

2. **Dados.** Com backup a trazer, restaure antes de aplicar
   (`docs/audiobookshelf-restore.md`): contas, bibliotecas e progresso voltam,
   e os passos 4 e 5 não se aplicam.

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

5. **Bibliotecas.** Em *Settings → Libraries → Add Library*, crie as três. É
   manual porque a lista mora no banco do app.

   | Nome | Tipo | Pasta |
   |---|---|---|
   | Baixados | *Books* | `/torrents` |
   | Livros | *Books* | `/livros` |
   | Podcasts | *Podcasts* | `/podcasts` |

   Confira: em *Livros*, o botão de envio do topo aceita um livro, e ele
   aparece com capa e duração.

6. **qBittorrent.** Em `https://qbittorrent.lab.nextlevelcode.pro`, crie a
   categoria `audiobooks` com o caminho
   `/mnt/media-stack/data/media/audiobooks`. É manual porque o qBittorrent
   guarda as categorias na própria config. Ao adicionar um livro, escolha a
   categoria e o modo de gerenciamento *Automatic*: no *Manual*, o caminho da
   categoria é ignorado.

   Em *Options → Downloads*, confira se *Keep incomplete torrents in* está
   ligado. Sem ele, o app enxerga o livro pela metade durante o download.

   Confira: um livro terminado aparece na biblioteca *Baixados*. Se não
   aparecer sozinho, use *Scan* na biblioteca.

7. **Celular.** No app Audiobookshelf, com o Tailscale ligado, aponte para
   `https://audiobook.lab.nextlevelcode.pro`.

   Confira: ouça um minuto no celular e abra o mesmo livro no navegador, que
   continua de onde parou. Para ouvir sem o Tailscale, baixe o livro no app.

8. **Monitores, painel e primeiro backup.** O painel do Caddy só mostra o site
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

- **`/torrents` e `/podcasts`:** dá para baixar de novo, e o áudio ocuparia a
  cota do repositório. Livro que você não consegue repor vai no `/livros`.
- **Cache, logs e os backups internos do app:** refeitos por ele, ou
  repetidos do que o Borg já leva.

**O `/livros` tem limite: 5 GB** (ADR 0074). O repositório é o mesmo dos outros
serviços, e uma pasta grande gasta a cota e segura a trava de todos. Nada
barra o envio, então confira de vez em quando:

```bash
ssh ubuntu@nextlevelcode.<tailnet>.ts.net sudo du -sh /mnt/secure/appdata/audiobookshelf/livros
```

Depois de enviar muitos livros de uma vez, rode o backup à mão, de dia (o
comando do passo 8): às 02:30 ele poderia atrasar os dos outros hosts. O app
fica parado enquanto o backup roda.

## Operação

- **Atualizar:** a versão é exata, porque o app migra o banco ao subir.

  1. Leia as notas da versão e faça um backup (passo 8).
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

- A busca de livro é manual, no qBittorrent: não há um *arr de livros na stack.
