#!/usr/bin/env python3
"""Installer mit simulierten Netzwerkadaptern, ohne Änderungen am Testrechner."""
import json
import unittest

from installer_time_test import ShellHarness


class InstallerNetworkTest(unittest.TestCase):
    def setUp(self):
        self.sh = ShellHarness(self, "fragebogenpi.sh")
        self.addCleanup(self.sh.close)
        self.root = self.sh.root
        self.net = self.root / "net"
        self.sh.source.write_text(self.sh.source.read_text().replace("/sys/class/net/", f"{self.net}/"))
        for name in ("ens18", "ens19.23", "lo"):
            self.interface(name)
        self.sh._stub("ip", '''
case "$*" in
  "-j -4 addr show") cat "$TEST_ROOT/addresses.json" ;;
  *"route show default dev "*) cat "$TEST_ROOT/default" ;;
  *"addr show dev ens19.23") echo "3: ens19.23 inet 10.23.0.1/24 scope global ens19.23" ;;
esac''')
        self.sh._stub("systemd-escape", 'echo sys-subsystem-net-devices-ens19.23.device')
        self.sh._stub("apt-get")
        self.addresses()
        (self.root / "default").touch()

    def interface(self, name):
        path = self.net / name
        path.mkdir(parents=True)
        (path / "type").write_text("1")
        (path / "address").write_text("02:00:00:00:00:01\n")

    def addresses(self, other="192.0.2.10", isolated=None):
        def link(name, addr):
            return {"ifname": name, "addr_info": [{"local": addr, "prefixlen": 24}] if addr else []}
        (self.root / "addresses.json").write_text(json.dumps([link("ens18", other), link("ens19.23", isolated)]))

    def shell(self, body, **kwargs):
        return self.sh.run('''
NETWORK_CONFIG="$TEST_ROOT/etc/network-interfaces"
NFTABLES_MAIN_CONF="$TEST_ROOT/nftables.conf"
NFTABLES_EXTERNAL_CONF="$TEST_ROOT/etc/network.nft"
NFTABLES_CONF="$NFTABLES_MAIN_CONF"
SYSCTL_CONF="$TEST_ROOT/sysctl.conf"
DNSMASQ_CONF="$TEST_ROOT/dnsmasq.conf"
CHRONY_CONF="$TEST_ROOT/chrony.conf"
AP_IP_SERVICE="$TEST_ROOT/fragebogenpi-ap-ip.service"
APACHE_LAN_BIND_HELPER="$TEST_ROOT/apache-lan"
SHARE_BASE="$TEST_ROOT/share"
is_raspberry_pi() { return 1; }
''' + body, **kwargs)

    def test_external_full_setup(self):
        main_conf = self.root / "nftables.conf"
        main_conf.write_text("table inet custom {}\n")
        result = self.shell('''
require_root() { :; }
ask_hostname_setup() { :; }
ask_ap_ssid_setup() { die "SSID-Dialog in VM"; }
configure_local_access_point() { die "hostapd in VM"; }
configure_nm_unmanage_wlan0() { die "NetworkManager-Eingriff in VM"; }
ask_choice_http_https() { echo http; }
ask_tablet_count() { :; }
ask_yes_no() { return 1; }
# Alle systemverändernden Funktionen, die außerhalb der Adapterkonfiguration liegen, ersetzen.
for fn in manage_users_interactive set_hostname setup_share_dirs setup_webroot_perms \\
          ensure_sshd_normal_listen configure_php_settings download_bootstrap_files_to_webroot \\
          install_tablet_forms install_tablet_endpoints enable_auto_updates schedule_reboot_10s; do
  eval "$fn() { :; }"
done
setup_samba() { write_samba_global_block > "$TEST_ROOT/smb-global"; }
setup_apache_instances() { install_apache_lan_bind_helper; }
port_in_use() { return 1; }
main <<'INPUT'
lo
ens18
ens18
ens19.23
INPUT
''')
        self.assertIn("Fragebogennetz:   ens19.23", result.stdout)
        self.assertNotIn("WLAN Passwort", result.stdout)
        commands = self.sh.log.read_text()
        self.assertNotIn("hostapd", commands)
        self.assertNotIn("restart nftables", commands)
        self.assertIn("enable nftables", commands)
        self.assertIn("restart dnsmasq", commands)
        self.assertIn("binddevice ens19.23", (self.root / "chrony.conf").read_text())
        self.assertIn("interface=ens19.23", (self.root / "dnsmasq.conf").read_text())
        self.assertIn("interfaces = lo ens18", (self.root / "smb-global").read_text())
        self.assertIn('LAN_INTERFACE="ens18"', (self.root / "apache-lan").read_text())
        service = (self.root / "fragebogenpi-ap-ip.service").read_text()
        self.assertIn("Requires=sys-subsystem-net-devices-ens19.23.device", service)
        self.assertIn("ip address replace 10.23.0.1/24 dev ens19.23", service)
        self.assertNotIn("flush", service)
        self.assertEqual((self.root / "etc/network-interfaces").read_text(), "external ens18 ens19.23\n")
        self.shell('''
load_network_config
setup_firewall_nftables_wlan_only http
validate_fragebogenpi_firewall_structure "$NFTABLES_CONF" "$TEST_ROOT/ntp"
https_firewall_candidate "$TEST_ROOT/https"
''')
        nft = (self.root / "etc/network.nft").read_text()
        self.assertIn('iifname "ens19.23" drop', nft)
        self.assertIn('oifname "ens19.23" drop', nft)
        self.assertNotIn("ens18", nft)
        self.assertNotIn("flush ruleset", nft)
        self.assertEqual(main_conf.read_text(), f'table inet custom {{}}\n\ninclude "{self.root}/etc/network.nft"\n')
        self.assertEqual((self.root / "ntp").read_text(), nft)
        self.assertIn('iifname "ens19.23" ip daddr 10.23.0.1 tcp dport 443 accept', (self.root / "https").read_text())

    def test_raspberry_pi_default_and_packages(self):
        for name in ("eth0", "wlan0"):
            self.interface(name)
        result = self.shell('''
is_raspberry_pi() { return 0; }
select_network_interfaces </dev/null
install_packages_full
print_questionnaire_connection example
printf "Rollen: %s %s %s" "$NETWORK_MODE" "$LAN_INTERFACE" "$AP_INTERFACE"
''')
        self.assertIn("Rollen: ap eth0 wlan0", result.stdout)
        self.assertIn("WLAN Passwort:    example", result.stdout)
        self.assertIn("hostapd iw", self.sh.log.read_text())

    def test_conflicts_abort_before_changes(self):
        for other, isolated, default in [
                ("10.23.0.30", None, ""), ("192.0.2.10", "172.16.0.12", ""),
                ("192.0.2.10", None, "default via 192.0.2.1 dev ens19.23")]:
            with self.subTest(other=other, isolated=isolated, default=default):
                self.addresses(other, isolated)
                (self.root / "default").write_text(default)
                result = self.shell("select_network_interfaces <<<'ens18\nens19.23'", check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("systemctl", self.sh.log.read_text())
                self.assertFalse((self.root / "etc/network-interfaces").exists())

    def test_external_roles_reused_and_partial_modes_do_not_prompt(self):
        self.addresses(isolated="10.23.0.1")
        self.shell('''
select_network_interfaces <<<'ens18\nens19.23'
save_network_config
load_network_config
select_network_interfaces <<<'\n'
''')
        for mode, entry in [("time-server", "validate_time_server_only_prerequisites"), ("https-only", "setup_https_only")]:
            with self.subTest(mode=mode):
                result = self.shell(f'''
mkdir -p "$SHARE_BASE"
require_root() {{ :; }}
ask_choice_existing_install() {{ echo {mode}; }}
{entry}() {{ echo "Update $LAN_INTERFACE $AP_INTERFACE $NFTABLES_CONF"; exit 0; }}
main </dev/null''')
                self.assertIn(f"Update ens18 ens19.23 {self.root}/etc/network.nft", result.stdout)

    def test_invalid_saved_roles_rejected(self):
        config = self.root / "etc/network-interfaces"
        config.parent.mkdir()
        for row in ["external ens18 ens18", "external ens18 lo", "external ens18 ../x", "external x y z"]:
            with self.subTest(row=row):
                config.write_text(row + "\n")
                self.assertNotEqual(self.shell("load_network_config", check=False).returncode, 0)

    def test_samba_settings_stay_in_global_section_on_rerun(self):
        initial = "   [Global]\nworkgroup = PRAXIS\n   [Fremd]\npath = /srv/fremd\n"
        (self.root / "smb.conf").write_text(initial)
        self.shell('''
cd "$TEST_ROOT"
LAN_INTERFACE=ens18
write_samba_global_block > block
for iteration in 1 2; do
  strip_samba_managed_blocks smb.conf stripped
  strip_samba_share_sections stripped shares
  insert_samba_global_block shares block smb.conf
done
''')
        global_part, foreign = (self.root / "smb.conf").read_text().split("   [Fremd]")
        for line in ["smb2 leases = no", "oplocks = no", "level2 oplocks = no"]:
            self.assertEqual([x.strip() for x in global_part.splitlines()].count(line), 1)
        self.assertNotIn("posix locking", global_part)
        self.assertNotIn("sync always", global_part)
        self.assertEqual(foreign, "\npath = /srv/fremd\n")


if __name__ == "__main__":
    unittest.main()
