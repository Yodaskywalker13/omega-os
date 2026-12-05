# Ômega OS

Distro Linux **live e instalável** baseada no Debian 13 "Trixie" (amd64), com KDE Plasma 6,
instalador Calamares e identidade visual própria — construída com [live-build](https://wiki.debian.org/DebianLive).

![Ômega OS](config/wallpaper/omega-wallpaper.jpeg)

## O que vem na ISO

- **Sessão live em KDE Plasma 6** (sessão X11, mais compatível com o console SPICE/QXL de VMs),
  com autologin no SDDM.
- **Instalador Calamares** com branding do Ômega (tela de boas-vindas, slideshow, wallpaper e logo)
  e um módulo de pós-instalação que configura os atalhos e repositórios do sistema instalado.
- **Autoboot**: o GRUB da ISO não mostra menu nem timeout, entra direto no sistema live.
- **Flathub** já configurado como remote do Flatpak.
- **Ômega Welcome** (PyQt5): guia interativo de boas-vindas exibido após a instalação.
- **Linux Toys**: painel de utilitários (drivers, codecs, ajustes rápidos) disponível no sistema instalado.
- **omega-prepare-disk**: em VMs com disco virtio (`/dev/vd*`) sem partições, cria automaticamente
  a tabela GPT com partição EFI e root antes da instalação.

## Estrutura do repositório

```
config/
  hooks/live/
    0100-flatpak-flathub.hook.chroot          adiciona o remote do Flathub
    0200-omega-kde-session.hook.chroot        sessão Plasma X11 + SDDM
    0250-omega-root-only.hook.chroot          sessão live como root
    0300-omega-calamares-branding.hook.chroot  integra o Calamares ao Ômega
    0400-omega-autoboot-live.hook.binary      GRUB sem menu na ISO
  includes.chroot/
    etc/calamares/                           branding e módulos do instalador
    etc/skel/, etc/xdg/                       atalhos, autostart e tema do KDE
    usr/local/bin/                           omega-welcome, omega-set-wallpaper,
                                             omega-prepare-disk, omega-postinstall
    usr/share/omega/                         atalhos do Ômega Welcome e do Linux Toys
  branding/                                  logo do Ômega
  wallpaper/                                 wallpaper do Ômega
```

Os diretórios `work/` (build do live-build) e `iso_out/` (ISO gerada) ficam fora do versionamento
por serem artefatos grandes e reproduzíveis.

## Buildando a ISO

Em Debian 13 (ou container Debian) como root, com `live-build` instalado:

```bash
sudo apt install live-build
cd omega-os

sudo lb clean --all
sudo lb config \
  --distribution trixie \
  --architecture amd64 \
  --binary-images iso-hybrid \
  --archive-areas "main contrib non-free non-free-firmware" \
  --debian-installer live \
  --bootappend-live "boot=live components username=root"

sudo lb build
```

O resultado é uma imagem `live-image-amd64.hybrid.iso`. A ISO original do projeto também foi
copiada para `iso_out/ISOS/`.

> **Nota:** a ISO tem cerca de 2,6 GB e não é versionada no repositório (excede os limites do GitHub).
> Distribua-a à parte ou publique-a em um servidor de downloads.

## Requisitos da ISO

- Arquitetura: amd64
- Boot: BIOS ou UEFI
- Instalação: Calamares (automática na maior parte do processo)

## Licença

[MIT](LICENSE) © 2026 Álvaro
