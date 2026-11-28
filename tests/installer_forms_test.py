#!/usr/bin/env python3
"""Installer downloads from a local repository into temporary web and Samba roots."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "fragebogenpi.sh").read_text().rsplit('main "$@"', 1)[0]
WEB = {"tablet.php", "datenschutz.php", "selfie.php", "befund.php"}
FORMS = {"ana", "act", "alka", "bart", "cat", "fage", "goeb", "isi", "phq2", "phq9", "datenschutz"}
ALTERNATIVE = "datenschutz-v1.6.1-anonymisiert.yaml"


class InstallerFormsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fragebogenpi-forms-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.repo = self.base / "download"
        self.repo.mkdir()
        for filename in WEB | {"bootstrap"}:
            shutil.copyfile(ROOT / filename, self.repo / filename)
        shutil.copytree(ROOT / "_yaml", self.repo / "_yaml")
        self.share = self.base / "pi"
        self.share.mkdir()
        self.forms = self.share / "formulare"
        self.web = self.share / "webroot-wlan"
        self.web.mkdir()
        self.count = self.base / "tablet-count"
        self.apt = self.base / "apt-calls"
        self.source = self.base / "installer.sh"
        self.source.write_text(SOURCE.replace("/sys/class/net/", "${TEST_BASE}/net/"))
        for iface in ["eth0", "wlan0"]:
            (self.base / "net" / iface).mkdir(parents=True)
        # As in the tablet tests, JSON fixtures are valid YAML. Native php-yaml takes
        # precedence. The fallback only reads aliases from our synthetic fixtures.
        (self.base / "yaml.php").write_text("""<?php
if (!function_exists('yaml_parse_file')) {
    function yaml_parse_file($path) { return json_decode(file_get_contents($path), true); }
}
""")

    def shell(self, commands, *, mode="tablets", answer="", check=True):
        env = dict(os.environ, TEST_BASE=str(self.base), MODE=mode,
                   REPO_URL=(self.repo / "bootstrap").as_uri())
        setup = '''
source "$TEST_BASE/installer.sh"
SHARE_BASE="$TEST_BASE/pi"
SHARE_FORMULARE="$SHARE_BASE/formulare"
WEBROOT_WLAN="$SHARE_BASE/webroot-wlan"
WEBROOT_LAN="$TEST_BASE/lan"
WEBROOT="$WEBROOT_WLAN"
TABLET_COUNT_FILE="$TEST_BASE/tablet-count"
BOOTSTRAP_URL="$REPO_URL"
require_root() { :; }
ask_choice_existing_install() { echo "$MODE"; }
ask_tablet_count() { TABLET_COUNT=2; }
setup_samba_tablet_only() { :; }
apt-get() { echo "$*" >> "$TEST_BASE/apt-calls"; }
chown() { :; }
setfacl() { :; }
runuser() { [[ "$1 $2 $3" == "-u www-data --" ]] || exit 2; shift 3; "$@"; }
php() { command php -d "auto_prepend_file=$TEST_BASE/yaml.php" "$@"; }
'''
        result = subprocess.run(["bash", "-c", setup + commands], input=answer + "\n",
                                capture_output=True, text=True, env=env)
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_fresh_full_install_downloads_real_files(self):
        # Exercise the actual full-install download sequence without configuring a host.
        start = SOURCE.index("\n  configure_php_settings\n", SOURCE.index("\nmain() {"))
        end = SOURCE.index("\n  enable_auto_updates\n", start)
        self.shell("install_packages_full\nconfigure_php_settings() { :; }\n" + SOURCE[start:end])
        self.assertEqual({p.name for p in self.web.iterdir()}, WEB)
        for name in WEB:
            self.assertEqual((self.web / name).read_bytes(), (self.repo / name).read_bytes())
        self.assertEqual({p.name for p in self.forms.iterdir()}, {f"{f}.yaml" for f in FORMS})
        for form in self.forms.iterdir():
            self.assertEqual(form.read_bytes(), (self.repo / "_yaml" / form.name).read_bytes())
        self.assertEqual(self.count.read_text().strip(), "1")
        self.assertIn("php-tcpdf", self.apt.read_text())

    def test_mode_5_keeps_practice_forms_and_installs_selected_privacy_text(self):
        self.forms.mkdir()
        existing = {"anam.yaml": {}, "5-act.yaml": {}, "praxis.yaml": {"meta": {"form_ids": ["cat"]}}}
        for name, data in existing.items():
            (self.forms / name).write_text(json.dumps(data))
        self.shell("main", answer="y")
        self.assertEqual({p.name for p in self.web.iterdir()},
                         {"tablet.php", "tablet1.php", "tablet2.php", "datenschutz.php"})
        self.assertEqual((self.web / "tablet2.php").read_bytes(), (self.repo / "tablet.php").read_bytes())
        self.assertEqual(self.count.read_text().strip(), "2")
        self.assertTrue((self.forms / "ana.yaml").is_file())
        for duplicate in ["act.yaml", "cat.yaml", ALTERNATIVE]:
            self.assertFalse((self.forms / duplicate).exists())
        privacy = self.forms / "datenschutz.yaml"
        self.assertEqual(privacy.read_bytes(), (self.repo / "_yaml" / ALTERNATIVE).read_bytes())
        privacy.write_text("individuelle Praxisfassung")
        before = {p.name: p.read_bytes() for p in self.forms.iterdir()}
        (self.forms / "isi.yaml").unlink()
        self.shell("main")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.forms.iterdir()})
        for name, data in existing.items():
            self.assertEqual((self.forms / name).read_text(), json.dumps(data))
        self.assertIn("php-yaml", self.apt.read_text())
        self.assertIn("php-tcpdf", self.apt.read_text())

    def test_webroot_only_leaves_forms_and_lan_alone(self):
        self.forms.mkdir()
        (self.forms / "5-act.yaml").write_text("individuell")
        self.shell("main", mode="webroot")
        self.assertEqual({p.name for p in self.web.iterdir()}, WEB)
        self.assertEqual(list(self.forms.iterdir()), [self.forms / "5-act.yaml"])
        self.assertEqual((self.forms / "5-act.yaml").read_text(), "individuell")
        self.assertFalse(self.count.exists())
        self.assertFalse((self.base / "lan").exists())
        self.assertNotIn("php-tcpdf", self.apt.read_text())

    def test_custom_aliases_keep_control_of_existing_requests(self):
        self.forms.mkdir()
        for name, aliases in [("7-praxis.yaml", ["ana", "anam"]), ("einwilligung.yaml", ["dsgv"])]:
            (self.forms / name).write_text(json.dumps({"meta": {"form_ids": aliases}}))
        self.shell("main")
        self.assertFalse((self.forms / "ana.yaml").exists())
        self.assertFalse((self.forms / "datenschutz.yaml").exists())
        self.assertTrue((self.forms / "phq9.yaml").is_file())

    def test_failed_downloads_preserve_installed_files_and_retry(self):
        target = self.web / "tablet.php"
        target.write_text("installed PHP")
        (self.repo / "tablet.php").unlink()
        self.assertNotEqual(self.shell("main", mode="webroot", check=False).returncode, 0)
        self.assertEqual(target.read_text(), "installed PHP")
        shutil.copyfile(ROOT / "tablet.php", self.repo / "tablet.php")
        (self.repo / "_yaml/isi.yaml").unlink()
        self.assertNotEqual(self.shell("main", check=False).returncode, 0)
        self.assertEqual(list(self.forms.iterdir()), [])
        shutil.copyfile(ROOT / "_yaml/isi.yaml", self.repo / "_yaml/isi.yaml")
        self.shell("main")
        self.assertEqual(len(list(self.forms.glob("*.yaml"))), len(FORMS))


if __name__ == "__main__":
    unittest.main()
