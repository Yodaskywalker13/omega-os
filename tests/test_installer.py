"""Testes da lógica pura do instalador do Ômega OS (sem tocar em discos)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "config/includes.chroot/usr/lib/omega-installer"))

from omega_installer import profiles, releases, system, ui  # noqa: E402

FORBIDDEN = ("brave", "tor-browser", "tor", "lutris")
ALLOWED_BROWSERS = {"falkon", "firefox-esr"}


class ProfilesTest(unittest.TestCase):
    def test_browsers_are_restricted(self):
        for choice in profiles.BROWSERS:
            self.assertTrue(set(choice.packages) <= ALLOWED_BROWSERS, choice.key)

    def test_no_forbidden_packages_in_any_combination(self):
        for profile in ("default", "gamer", "windows", "full"):
            for desktop in ("kde", "xfce", "gnome", "sway", "none"):
                for browser in ("falkon", "firefox", "both"):
                    packages = profiles.packages_for(profile, desktop, browser)
                    for forbidden in FORBIDDEN:
                        self.assertNotIn(
                            forbidden,
                            packages,
                            f"{forbidden} apareceu em {profile}/{desktop}/{browser}",
                        )

    def test_no_duplicate_packages(self):
        for profile in ("default", "gamer", "windows", "full"):
            packages = profiles.packages_for(profile, "kde", "both")
            self.assertEqual(len(packages), len(set(packages)))

    def test_i386_only_for_steam_or_wine_profiles(self):
        self.assertFalse(profiles.needs_i386("default"))
        for profile in ("gamer", "windows", "full"):
            self.assertTrue(profiles.needs_i386(profile))
            self.assertTrue(any(p.endswith(":i386") for p in profiles.i386_packages(profile)))

    def test_full_is_superset_of_other_profiles(self):
        full = set(profiles.packages_for("full", "kde", "both"))
        for profile in ("default", "gamer", "windows"):
            self.assertTrue(set(profiles.packages_for(profile, "kde", "both")) <= full)

    def test_heroic_and_linuxtoys_per_profiles(self):
        names = lambda key: {app.name for app in profiles.external_apps(key)}  # noqa: E731
        self.assertEqual(names("default"), set())
        self.assertEqual(names("gamer"), {"Heroic Games Launcher", "Linux Toys"})
        self.assertEqual(names("windows"), {"Linux Toys"})
        self.assertEqual(names("full"), {"Heroic Games Launcher", "Linux Toys"})

    def test_only_one_desktop_provider(self):
        for choice in profiles.DESKTOPS:
            self.assertIsInstance(choice.display_manager, (str, type(None)))


class ReleasesTest(unittest.TestCase):
    def test_arch_filter(self):
        self.assertTrue(releases._is_arch_ok("Heroic-2.22.4-linux-amd64.deb", ("amd64", "x86_64")))
        self.assertTrue(releases._is_arch_ok("linuxtoys_1.0-1_amd64.deb", ("amd64", "x86_64")))
        self.assertFalse(releases._is_arch_ok("Heroic-2.22.4-linux-arm64.deb", ("amd64", "x86_64")))
        self.assertFalse(releases._is_arch_ok("Heroic-2.22.4-linux-amd64.AppImage", ("amd64",)))
        self.assertFalse(releases._is_arch_ok("pacote_i386.deb", ("amd64",)))

    def test_latest_stable_skips_prereleases_and_arm(self):
        fixture = [
            {
                "tag_name": "v3.0.0-beta.2",
                "draft": False,
                "prerelease": True,
                "assets": [
                    {
                        "name": "Heroic-3.0.0-beta.2-linux-amd64.deb",
                        "browser_download_url": "https://example/beta.deb",
                        "size": 10,
                        "digest": None,
                    }
                ],
            },
            {
                "tag_name": "v2.99.0",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "Heroic-2.99.0-linux-arm64.deb",
                        "browser_download_url": "https://example/arm.deb",
                        "size": 10,
                        "digest": None,
                    }
                ],
            },
            {
                "tag_name": "v2.22.4",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "Heroic-2.22.4-linux-amd64.deb",
                        "browser_download_url": "https://example/stable.deb",
                        "size": 42,
                        "digest": "sha256:abc123",
                    }
                ],
            },
        ]
        with mock.patch.object(releases, "_api_get", return_value=fixture):
            asset = releases.latest_stable_deb("Heroic-Games-Launcher/HeroicGamesLauncher")
        self.assertEqual(asset.tag, "v2.22.4")
        self.assertEqual(asset.name, "Heroic-2.22.4-linux-amd64.deb")
        self.assertEqual(asset.sha256, "abc123")

    def test_no_stable_deb_raises(self):
        fixture = [
            {
                "tag_name": "v1",
                "draft": False,
                "prerelease": False,
                "assets": [{"name": "app.AppImage", "browser_download_url": "x", "size": 1}],
            }
        ]
        with mock.patch.object(releases, "_api_get", return_value=fixture):
            with self.assertRaises(releases.ReleaseError):
                releases.latest_stable_deb("org/repo")


class SystemTest(unittest.TestCase):
    def test_partition_device(self):
        self.assertEqual(system.partition_device("/dev/nvme0n1", 2), "/dev/nvme0n1p2")
        self.assertEqual(system.partition_device("/dev/mmcblk0", 1), "/dev/mmcblk0p1")
        self.assertEqual(system.partition_device("/dev/sda", 3), "/dev/sda3")

    def test_human_size(self):
        self.assertEqual(system.human_size(512), "512 B")
        self.assertEqual(system.human_size(2 * 1024 * 1024), "2.0 MiB")
        self.assertEqual(system.human_size(3 * 1024 * 1024 * 1024), "3.0 GiB")


class UiTest(unittest.TestCase):
    def test_username_validation(self):
        for valid in ("omega", "joao", "user_1", "_x", "a-b"):
            self.assertTrue(ui.validate_username(valid), valid)
        for invalid in ("", "Omega", "1user", "com espaço", "usuário"):
            self.assertFalse(ui.validate_username(invalid), invalid)

    def test_hostname_validation(self):
        self.assertTrue(ui.validate_hostname("omega"))
        self.assertTrue(ui.validate_hostname("omega-pc"))
        self.assertFalse(ui.validate_hostname("-omega"))
        self.assertFalse(ui.validate_hostname("omega_pc"))


if __name__ == "__main__":
    unittest.main()
