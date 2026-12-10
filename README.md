# Ômega OS

Distro Linux baseada no Debian 13 "Trixie" (amd64) com identidade visual própria,
construída com [live-build](https://wiki.debian.org/DebianLive) e instalada por um
**instalador TUI em Python 3** (`omega-installer`) — sem Calamares e sem sessão live
gráfica pesada. A ISO enxuta tem alvo abaixo de **800 MB** e cabe com folga no
limite de 2 GB do GitHub Releases.

![Ômega OS](config/wallpaper/omega-wallpaper.jpeg)

## O que vem na ISO

- **Live em modo texto** (console na tty1, root autologado) que abre o instalador
  automaticamente. O sistema live contém apenas kernel, systemd, NetworkManager,
  firmwares essenciais e ferramentas de terminal.
- **Instalador `omega-installer`** com dois modos:
  - **Offline**: copia a base mínima do sistema live (kernel, systemd,
    NetworkManager, firmwares e terminal) sem precisar de internet.
  - **Online**: valida a conexão (abre o `nmtui` quando necessário) e libera a
    escolha de navegador, ambiente gráfico e perfil.
- **Navegadores**: apenas `falkon` e/ou `firefox-esr`. Sem Brave e sem Tor Browser.
- **Ambientes gráficos**: KDE Plasma (minimalista, recomendado), XFCE, GNOME,
  Sway (Wayland) ou nenhum (apenas terminal).
- **Perfis**: Padrão, Gamer, Windows User (migração) e Full.
  - **Gamer/Full**: `i386` habilitado antes do `apt update`, Mesa/Vulkan,
    `steam-installer`, `gamemode`, **Heroic Games Launcher** (último `.deb` estável
    da API do GitHub, ignorando pré-releases) e **Linux Toys** (psygreg).
  - **Windows User**: KDE com layout familiar ao Windows (barra inferior única,
    menu iniciar à esquerda, duplo clique no Dolphin, tema escuro), `wine`,
    `winetricks`, Steam pronto para Proton, suíte office compatível e Linux Toys.
  - **Full**: combina os três perfis.
- **Particionamento** automático (detecta UEFI/GPT ou BIOS/MBR) ou manual
  (`cfdisk`), criação de usuário com `sudo`, instalação do GRUB (UEFI e BIOS) e
  aplicação do ecossistema Ômega (`omega-launcher`, `omega-welcome`, wallpapers).

## Créditos

- **José Álvaro Costa Leal Ferreira** — criador e desenvolvedor principal.
- **Cleiton Cauã** — design da marca e identidade visual.
- **Darlan Augusto Campos da Silva** — primeiro apoiador do projeto.
- **psygreg** — criador do Linux Toys, integrado ao sistema.

Os créditos também aparecem na tela do `omega-welcome` no sistema instalado.

## Estrutura do repositório

```
auto/config                                  configuração do live-build
VERSION                                      versão usada no nome da ISO/tag
scripts/
  01_validate.sh                             py_compile, bash -n/sh -n e testes
  02_prepare.sh                              lb clean/config/build + checksum
  03_release.sh                              publicar . + gh release create
config/
  package-lists/omega-live.list.chroot        pacotes da ISO live enxuta
  hooks/live/
    0100-omega-live-console.hook.chroot       autologin/instalador na tty1
    0400-omega-autoboot-live.hook.binary      GRUB da ISO sem menu
  includes.chroot/
    usr/local/bin/omega-installer             launcher do instalador
    usr/local/bin/omega-welcome               guia de boas-vindas (PyQt5)
    usr/local/bin/omega-launcher              lançador de aplicativos (PyQt5)
    usr/local/bin/omega-windows-layout        layout estilo Windows no KDE
    usr/local/bin/omega-set-wallpaper         wallpaper do Plasma
    usr/lib/omega-installer/omega_installer/  módulos do instalador
    usr/share/omega/                         atalhos e assets do ecossistema
    usr/share/wallpapers/omega/               wallpaper oficial
  branding/omega-logo.png                    logo
  wallpaper/omega-wallpaper.jpeg             wallpaper do repositório
tests/test_installer.py                      testes da lógica do instalador
```

Os diretórios `work/` (build do live-build) e `iso_out/` (ISO gerada) ficam fora
do versionamento por serem artefatos grandes e reproduzíveis.

## Buildando a ISO

Requisitos: Debian 13 (ou container Debian), `live-build`, `debootstrap`,
`xorriso`, `squashfs-tools`, `python3` e acesso root.

```bash
sudo apt install live-build debootstrap xorriso squashfs-tools
cd omega-os
sudo ./scripts/02_prepare.sh
```

O script valida a sintaxe, limpa a árvore anterior, roda `lb config`/`lb build` e
grava `iso_out/omega-os-amd64-<versão>.iso` + `.sha256`, falhando se a ISO passar
do limite de 2 GB. Sem root no host, use um container privilegiado:

```bash
docker run --privileged --rm -v "$PWD:/build" -w /build debian:trixie \
  bash -c 'apt update && apt install -y live-build debootstrap xorriso squashfs-tools && ./scripts/02_prepare.sh'
```

## Publicando

Com o GitHub CLI autenticado (`gh auth login`):

```bash
./scripts/03_release.sh
```

O script executa `publicar .`, cria a tag `v<versão>` e publica a Release com a
ISO e o checksum anexados:

```bash
gh release create v5.0.1 iso_out/omega-os-amd64-5.0.iso \
  iso_out/omega-os-amd64-5.0.iso.sha256 \
  --title "Ômega OS v5.0.1" \
  --notes "ISO enxuta com instalador TUI (modos Offline e Online: Padrão, Gamer, Windows User e Full)."
```

## Requisitos da ISO

- Arquitetura: amd64
- Boot: BIOS (MBR) ou UEFI (GPT)
- Instalação: `omega-installer` (TUI) no console

## Licença

[MIT](LICENSE) © 2026 Álvaro
