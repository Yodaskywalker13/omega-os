"""Particionamento, formatação, montagem e geração do ``/etc/fstab``."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import system, ui

__all__ = [
    "PartitionPlan",
    "auto_partition",
    "disk_summary",
    "manual_partition",
    "mount_plan",
    "unmount_plan",
    "write_fstab",
]

MIB = 1024 * 1024


@dataclass
class PartitionPlan:
    disk: str
    root: str
    efi: str | None
    swap: str | None
    uefi: bool
    format_root: bool = True
    format_efi: bool = True


def _wait_for_partitions(disk: str) -> None:
    system.run(["partprobe", disk], check=False)
    system.run(["udevadm", "settle"], check=False)
    for _ in range(20):
        if system.disk_partitions(disk):
            return
        system.run(["sleep", "0.5"], check=False)


def ensure_not_mounted(disk: str) -> None:
    """Recusa apagar um disco que tenha partições montadas."""
    for partition in system.disk_partitions(disk):
        if partition.get("mountpoint"):
            raise RuntimeError(
                f"A partição {partition.get('name')} está montada em "
                f"{partition['mountpoint']}. Desmonte antes de continuar."
            )


def auto_partition(disk: system.Disk, uefi: bool) -> PartitionPlan:
    """Cria automaticamente GPT+ESP (UEFI) ou MBR (BIOS), swap e raiz ext4."""
    device = disk.device
    ensure_not_mounted(device)
    total_mib = max(4096, disk.size_bytes // MIB)
    swap_mib = 2048 if total_mib >= 24 * 1024 else 0

    ui.info(f"Apagando a tabela de partições de {device}...")
    system.run(["wipefs", "-a", device], check=False)

    if uefi:
        efi_end = 513
        commands = [
            "parted", "-s", device,
            "mklabel", "gpt",
            "mkpart", "ESP", "fat32", "1MiB", f"{efi_end}MiB",
            "set", "1", "esp", "on",
        ]
        next_start = efi_end
        if swap_mib:
            swap_end = next_start + swap_mib
            commands += [
                "mkpart", "swap", "linux-swap", f"{next_start}MiB", f"{swap_end}MiB",
            ]
            next_start = swap_end
        commands += ["mkpart", "root", "ext4", f"{next_start}MiB", "100%"]
        system.run(commands)
        _wait_for_partitions(device)
        efi = system.partition_device(device, 1)
        swap = system.partition_device(device, 2) if swap_mib else None
        root = system.partition_device(device, 3 if swap_mib else 2)
    else:
        if swap_mib:
            root_end = total_mib - swap_mib
            commands = [
                "parted", "-s", device,
                "mklabel", "msdos",
                "mkpart", "primary", "ext4", "1MiB", f"{root_end}MiB",
                "set", "1", "boot", "on",
                "mkpart", "primary", "linux-swap", f"{root_end}MiB", "100%",
            ]
        else:
            commands = [
                "parted", "-s", device,
                "mklabel", "msdos",
                "mkpart", "primary", "ext4", "1MiB", "100%",
                "set", "1", "boot", "on",
            ]
        system.run(commands)
        _wait_for_partitions(device)
        root = system.partition_device(device, 1)
        swap = system.partition_device(device, 2) if swap_mib else None
        efi = None

    ui.info(f"Formatando {root} como ext4...")
    system.run(["mkfs.ext4", "-F", "-L", "omega-root", root])
    if efi:
        ui.info(f"Formatando {efi} como FAT32 (EFI)...")
        system.run(["mkfs.vfat", "-F", "32", "-n", "OMEGA-EFI", efi])
    if swap:
        ui.info(f"Preparando swap em {swap}...")
        system.run(["mkswap", "-L", "omega-swap", swap])
        system.run(["swapon", swap])
    return PartitionPlan(disk=device, root=root, efi=efi, swap=swap, uefi=uefi)


def _partition_label(partition: dict) -> str:
    device = f"/dev/{partition.get('name')}"
    details = [str(partition.get("size") or "")]
    if partition.get("fstype"):
        details.append(str(partition["fstype"]))
    if partition.get("mountpoint"):
        details.append(f"montado em {partition['mountpoint']}")
    if partition.get("label"):
        details.append(f"rótulo {partition['label']}")
    return f"{device} · {' · '.join(d for d in details if d)}"


def manual_partition(disk: system.Disk, uefi: bool) -> PartitionPlan:
    """Abre o cfdisk e depois pergunta quais partições usar."""
    device = disk.device
    ensure_not_mounted(device)
    if os.environ.get("OMEGA_SKIP_CFDISK") != "1":
        ui.info(f"Abrindo cfdisk em {device}. Crie as partições e saia com 'Quit'.")
        ui.pause("Pressione Enter para abrir o cfdisk...")
        subprocess.call(["cfdisk", device])
    _wait_for_partitions(device)

    partitions = system.disk_partitions(device)
    if not partitions:
        raise RuntimeError("Nenhuma partição encontrada após o cfdisk.")

    options = [
        (partition, _partition_label(partition), "")
        for partition in partitions
    ]
    root_choice = ui.menu("Qual partição será a raiz (/) ?", options)
    root = f"/dev/{root_choice['name']}"

    efi: str | None = None
    efi_is_fat = False
    if uefi:
        efi_options = [
            (partition, _partition_label(partition), "")
            for partition in partitions
            if partition.get("fstype") in ("vfat", "fat32", None)
        ]
        if not efi_options:
            raise RuntimeError(
                "Modo UEFI exige uma partição EFI (FAT32). Crie-a no cfdisk e tente de novo."
            )
        efi_choice = ui.menu("Qual partição será a EFI (/boot/efi) ?", efi_options)
        efi = f"/dev/{efi_choice['name']}"
        efi_is_fat = efi_choice.get("fstype") in ("vfat", "fat32")

    swap_options = [(None, "Sem swap", "")]
    swap_options += [
        (f"/dev/{partition['name']}", _partition_label(partition), "")
        for partition in partitions
        if partition.get("fstype") == "swap"
    ]
    swap = ui.menu("Partição de swap:", swap_options)

    format_root = ui.confirm(f"Formatar {root} como ext4? (apaga o conteúdo)", default=True)
    format_efi = False
    if efi:
        format_efi = ui.confirm(
            f"Formatar {efi} como FAT32? (apaga o conteúdo)", default=not efi_is_fat
        )
        if not format_efi and not ui.confirm(
            f"Usar {efi} sem formatar? Os arquivos EFI existentes serão mantidos.",
            default=True,
        ):
            raise ui.Cancelled("Particionamento cancelado.")

    if format_root:
        system.run(["mkfs.ext4", "-F", "-L", "omega-root", root])
    if efi and format_efi:
        system.run(["mkfs.vfat", "-F", "32", "-n", "OMEGA-EFI", efi])
    if swap:
        system.run(["swapon", swap])
    return PartitionPlan(
        disk=device,
        root=root,
        efi=efi,
        swap=swap,
        uefi=uefi,
        format_root=format_root,
        format_efi=format_efi,
    )


def mount_plan(plan: PartitionPlan, target: str | Path) -> None:
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    system.run(["mount", plan.root, str(target)])
    if plan.efi:
        efi_dir = target / "boot" / "efi"
        efi_dir.mkdir(parents=True, exist_ok=True)
        system.run(["mount", plan.efi, str(efi_dir)])
    if plan.swap:
        system.run(["swapon", plan.swap], check=False)


def unmount_plan(plan: PartitionPlan, target: str | Path) -> None:
    target = str(target)
    system.umount_chroot(target)
    if plan.swap:
        system.run(["swapoff", plan.swap], check=False)
    system.run(["umount", "-R", target], check=False)


def _blkid(device: str, field: str) -> str:
    result = system.run(
        ["blkid", "-s", field, "-o", "value", device], check=False, capture=True
    )
    return (result.stdout or "").strip()


def write_fstab(plan: PartitionPlan, target: str | Path) -> None:
    """Gera o /etc/fstab usando UUIDs estáveis das partições."""
    target = Path(target)
    lines = ["# /etc/fstab gerado pelo instalador do Ômega OS", "# <fs> <ponto> <tipo> <opções> <dump> <pass>"]
    root_fstype = _blkid(plan.root, "TYPE") or "ext4"
    lines.append(
        f"UUID={_blkid(plan.root, 'UUID')} / {root_fstype} defaults,errors=remount-ro 0 1"
    )
    if plan.efi:
        efi_fstype = _blkid(plan.efi, "TYPE") or "vfat"
        lines.append(
            f"UUID={_blkid(plan.efi, 'UUID')} /boot/efi {efi_fstype} umask=0077 0 2"
        )
    if plan.swap:
        lines.append(f"UUID={_blkid(plan.swap, 'UUID')} none swap sw 0 0")
    (target / "etc").mkdir(parents=True, exist_ok=True)
    (target / "etc" / "fstab").write_text("\n".join(lines) + "\n", encoding="utf-8")


def disk_summary(plan: PartitionPlan) -> list[tuple[str, str]]:
    rows = [
        ("Disco", plan.disk),
        ("Raiz (/)", plan.root),
    ]
    if plan.efi:
        rows.append(("EFI", plan.efi))
    if plan.swap:
        rows.append(("Swap", plan.swap))
    rows.append(("Firmware", "UEFI" if plan.uefi else "BIOS/Legacy"))
    return rows
