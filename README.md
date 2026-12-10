# fragebogenpi

www.fragebogenpi.de

[Lizenz: MIT](LICENSE)

**fragebogenpi** ist ein Installations- und System-Setup für einen Raspberry Pi, der als isolierter Fragebogen- und Datenerfassungs-Server betrieben wird.

Ziel ist:
- Daten strukturiert in das Praxisverwaltungssystem zu bekommen
- Entwickelt für T2med -> modifizierbar für andere systeme
- **Anamnesebögen für Neupatienten**
- Patientenfoto für die Kartei
- optional: **Patientenaufruf auf einem Bildschirm**
- Befundfotos direkt in die Kartei vom Handy


[![Video-Titel](https://img.youtube.com/vi/nMGKcn7A4_Y/hqdefault.jpg)](https://www.youtube.com/watch?v=nMGKcn7A4_Y)




iPad:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/IMG_1169.png" alt="drawing" width="800"/>

Wird zu:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot 2026-02-01 at 00.28.35.png" alt="drawing" width="800"/>



Man braucht:
- **kein teures medizinsoftwarebla für xxxx,xx Euro**
- einen Raspberry ab version 4
- installieren mit Raspberry OS (ich nehme light) z.B. version 13
- eine High-Endurance-SD
- ein Plastikgehäuse für den Raspberry damit das WLAN nicht abgeschirmt wird
- Einen Netzwerkanschluss in der Nähe des Wartezimmers
- ein (altes) iPad für die Anamnesebögen
- ein (altes) iPhone für Kartei-Selfie wenn man möchte
- Befunde kann man mit seinem normalen Handy Fotografieren wenn es per VPN oder WLAN im Praxisnetz ist

Das Projekt richtet einen Raspberry Pi so ein, dass:
- im **LAN** ein normal erreichbarer Web- und Samba-Server läuft
- im **WLAN** ein **isoliertes Netz** („fragebogenpi“) bereitgestellt wird, das **ausschließlich** Zugriff auf den lokalen Web- und Zeitserver erlaubt
- **kein Routing** ins LAN oder Internet möglich ist

---

## Kernfunktionen

- **WLAN-Access-Point**
  - SSID: `fragebogenpi`
  - eigenes Subnetz (kein Internet, kein LAN-Zugriff)
  - nur HTTP/HTTPS und NTP zum Pi erlaubt
  - SSH & SMB im WLAN blockiert

- **LAN-Anbindung**
  - Webserver (HTTP / optional HTTPS)
  - Samba-Shares
  - SSH uneingeschränkt im LAN verfügbar

- **Webserver**
  - Apache + PHP
  - optional HTTPS mit dauerhafter lokaler Root-CA und täglich erneuertem Serverzertifikat
  - PHP-Schreibzugriff auf definierte Datenverzeichnisse

- **Datenablage (Variante A)**
  - `/srv/fragebogenpi/GDT`
  - `/srv/fragebogenpi/PDF`
  - **nicht** direkt per Web erreichbar
  - PHP (`www-data`) kann schreiben
  - Zugriff per Samba im LAN

- **Samba**
  - `GDT`, `PDF` (optional anonym oder per User `fragebogenpi`)
  - `WEBROOT` (`/var/www/html`) nur für Admin-User
  - Samba ausschließlich im LAN verfügbar

- **Sicherheit**
  - nftables-Firewall
  - WLAN strikt eingeschränkt
  - kein IP-Forwarding / kein Routing
  - SSH nur per Firewall im WLAN blockiert (sshd läuft normal)

- **Zeitsynchronisation**
  - Der Haupt-Pi synchronisiert sich per LAN mit Debian-NTP-Servern.
  - Chrony stellt NTP nur am isolierten WLAN-Access-Point bereit.
  - DHCPv4 kündigt `10.23.0.1` per Option 42 als Zeitserver an.
  - Die WLAN-Firewall erlaubt dafür ausschließlich UDP/123 zum Haupt-Pi.

---

## Installation

Auf dem Raspberry Pi oder in der VM ein Terminal öffnen, lokal oder per SSH.

```bash
wget -O fragebogenpi.sh https://raw.githubusercontent.com/thomaskien/fragebogenpi/refs/heads/main/fragebogenpi.sh
chmod +x fragebogenpi.sh
sudo bash ./fragebogenpi.sh
```

### VM mit externem WLAN oder VLAN

Ab Installer **1.7.5** kann die Vollinstallation auf einem Debian-System mit systemd
zwei vorhandene Netzwerkadapter verwenden. Auf einem Raspberry Pi richtet sie wie
bisher den lokalen Access Point auf `wlan0` ein.

1. Im Hypervisor einen Adapter mit dem Praxis-LAN und einen zweiten mit dem
   isolierten WLAN-VLAN verbinden. Alternativ ein dauerhaft eingerichtetes
   VLAN-Interface im Gast bereitstellen. Am externen Access Point die SSID diesem
   VLAN zuordnen. Das VLAN braucht ein eigenes Segment ohne Router ins Praxis-LAN
   oder Internet und ohne weiteren DHCP-Server.
2. Den Praxisadapter wie gewohnt konfigurieren. Den Fragebogenadapter im Gast
   ohne DHCP-Client und ohne Standardgateway bereitstellen. Der Installer setzt
   `10.23.0.1/24`. Dieses Subnetz muss für das Fragebogennetz frei sein.
3. Im Installer die angezeigten Adapternamen für beide Rollen eingeben,
   beispielsweise `ens18` für das Praxis-LAN und `ens19` für das Fragebogennetz.
   Samba läuft im Praxis-LAN. Im Fragebogennetz vergibt der Installer per DHCP
   Adressen von `10.23.0.50` bis `10.23.0.150`. Die Tablets erreichen den Server
   unter `10.23.0.1`. SSID und WLAN-Passwort werden am externen Access Point verwaltet.

Die Zeitserver- und HTTPS-Updates übernehmen die Adapter aus
`/etc/fragebogenpi/network-interfaces`.

### Samba und GDT

Die Vollinstallation setzt in `[global]` die drei Werte `smb2 leases = no`,
`oplocks = no` und `level2 oplocks = no`. Sie gelten damit auch für `GDT` und
`wartezimmer-GDT`. Hintergrund sind verzögert sichtbare GDT-Dateien, die der
Server lokal erstellt oder entfernt. Windows kann mit diesen Einstellungen
weniger zwischenspeichern, dadurch können zusätzliche SMB-Zugriffe entstehen.
Für die Übernahme auf einem bestehenden Server genügen diese drei Zeilen unter
`[global]` in `/etc/samba/smb.conf`, eine Prüfung mit `sudo testparm -s`, ein
`sudo systemctl reload smbd` und das anschließende Neuverbinden der Windows-Freigaben.
Die einzelnen Schritte und einen Funktionstest mit T2med beschreibt das
[Wiki zum GDT-Austausch über Samba](https://github.com/thomaskien/fragebogenpi/wiki/Samba-und-GDT).

### Bestehende Installationen aktualisieren

Seit Installer **1.7.1** wird der Zeitserver bei einer Vollinstallation
automatisch eingerichtet. Auf einem bereits eingerichteten fragebogenpi im
aktuellen Installer **6) Nur Zeitserver einrichten / aktualisieren** wählen.
Dieser Modus ergänzt Chrony, die DHCP-Ankündigung und die NTP-Firewallregel,
ohne Passwörter oder die übrige Einrichtung neu zu setzen. Die Modi 2–5
rüsten den Zeitserver nicht nach. DHCP-Clients erhalten die Ankündigung beim
nächsten Bezug bzw. Erneuern ihrer Adresse.

Seit Installer **1.7.2** richtet **7) Nur HTTPS / Zertifikate einrichten /
aktualisieren** den iPad-Betrieb mit eigener dauerhafter Root-CA ein. HTTP zeigt
die Installationsanleitung und den CA-Download; die Wartezimmer-Schnittstelle
bleibt über HTTP erreichbar. HTTPS öffnet das Formular beziehungsweise die
Tablet-Auswahl. Details, Sicherung, Timer und Abnahme: [HTTPS-Betrieb](HTTPS.md).
Version **1.7.3** behebt den Chrony-Zugriff im geschützten Erneuerungsdienst.
Bestehende HTTPS-Installationen dafür erneut mit Modus 7 aktualisieren; die
installierte Root-CA bleibt erhalten.

Seit **1.7.4** lädt der Installer die vier Webprogramme `tablet.php`,
`datenschutz.php`, `selfie.php` und `befund.php` in den WLAN-Webroot.
Wer beim Download von `anamnesebogen.php` einen 404 erhalten hat, lädt das
Installationsskript erneut. Für einen abgebrochenen Erstaufbau die
Vollinstallation bis zum Abschluss durchlaufen. Für ein bereits eingerichtetes
System aktualisiert **Modus 5** die Tablet-Programme samt nummerierten
Endpunkten und ergänzt die fehlenden Formularvorlagen. **Modus 2** dient dem
reinen Webroot-Update.

Für den **Wartezimmer-Aufrufschirm** auf ZWEITEM Raspberry pi:

```bash
wget https://raw.githubusercontent.com/thomaskien/fragebogenpi/refs/heads/main/wartezimmer.sh
chmod +x wartezimmer.sh
sudo bash ./wartezimmer.sh
```

Der Wartezimmer-Pi verwendet den im Installer angegebenen fragebogenpi
explizit als einzigen Chrony-Zeitserver. Optional kann eine tägliche
Abschaltzeit samt IANA-Zeitzone (Standard `Europe/Berlin`) eingerichtet werden.
Bei unsynchronisierter Uhr wird nicht heruntergefahren.

Zur Prüfung auf dem Haupt-Pi und dem Wartezimmer-Pi:

```bash
sudo chronyc tracking
sudo chronyc sources -v
```

Auf dem Wartezimmer-Pi zeigt `systemctl list-timers wartezimmer-poweroff.timer`
den nächsten Abschalttermin. `nein` oder eine leere Eingabe bei der
Installationsabfrage deaktiviert den eigenen Abschaltplan.

## Mehrgeraetebetrieb der Tablet-Formulare

Der Installer fragt, ob ein oder mehrere Tablets verwendet werden. Die
PHP-Dateien muessen bei mehreren Tablets nicht manuell dupliziert werden.
Der Installer legt automatisch `tablet1.php`, `tablet2.php` usw. an, maximal
bis `tablet9.php`.

Vollinstallation und Modus 5 installieren die Standardbögen aus `_yaml/` im
Formular-Share `/srv/fragebogenpi/formulare`. `ana.yaml` unterstützt die
GDT-Kennungen `ana` und `anam`. Eine vorhandene eigene `anam.yaml` hat für
`anam-i.gdt` Vorrang. Eigene Vorlagen und Prioritäten wie `5-act.yaml`
bleiben beim Ergänzen der fehlenden Bögen erhalten.

Für `dsgv-i.gdt` installiert der Installer `datenschutz.php` und das PDF-Paket
`php-tcpdf`. Bei erstmaliger Einrichtung ist die allgemeine Datenschutzerklärung
vorausgewählt. Auf Wunsch wird die Vorlage zur Patientenaktenübernahme verwendet.
Die gewählte Fassung liegt als `datenschutz.yaml` im Formular-Share. Vor dem
Einsatz die Platzhalter und den Text an die eigene Praxis anpassen.

Bei nur einem Tablet wird verwendet:

```text
Web-App:    tablet.php
Eingabe:    anam-i.gdt
Antwort:    anam-o.gdt
```

Bei mehreren Tablets erhaelt jedes Geraet eine eigene Web-App und ein eigenes
GDT-Praefix:

```text
Tablet 1:   tablet1.php     1-anam-i.gdt     1-anam-o.gdt
Tablet 2:   tablet2.php     2-anam-i.gdt     2-anam-o.gdt
```

Tablet 1 verarbeitet ausschliesslich GDT-Dateien mit `1-`, Tablet 2
ausschliesslich Dateien mit `2-` usw. Alle Tablets verwenden weiterhin den
gleichen flachen GDT-Ordner. Es gibt keine getrennten Warteschlangen oder
Unterverzeichnisse.

Im Mehrgeraetebetrieb ist `tablet.php` selbst nicht aktiv; verwendet werden
die erzeugten Endpunkte `tablet1.php` bis `tabletN.php`. Die Anzahl der
Tablets wird vom Installer gespeichert und kann bei einer erneuten
Einrichtung angepasst werden.

## Formularfolgen mit gemeinsamer GDT-Antwort

Seit `tablet.php` **1.8.3** werden die Ergebnisse eines Startbogens und seiner
bedingten Folgeformulare gemeinsam zurueckgegeben. Beispiel:

```text
ana-i.gdt -> Anamnese -> ISI -> PHQ-9 -> ana-o.gdt
```

Die Antwortdatei entsteht erst nach Abschluss der gesamten Folge. Sie enthaelt
die Ergebnisse aller beantworteten Boegen. Folgeformulare werden intern
verwaltet; fuer sie entstehen keine eigenen `-i.gdt` oder `-o.gdt`.
Die Namen und Tablet-Praefixe des Startauftrags bleiben erhalten, beispielsweise
`1-anam-i.gdt` -> `1-anam-o.gdt`.

Einzelaufrufe bleiben moeglich: Ein separat angefordertes `isi-i.gdt` erzeugt
weiterhin `isi-o.gdt`. In der Praxissoftware wird eine eigene GDT-Einrichtung
daher nur fuer die Boegen benoetigt, die direkt gestartet werden sollen.
Mehrere eigenstaendige Auftraege bleiben auch beim selben Patienten getrennt.

`follow_up_forms` in den YAML-Dateien funktioniert unveraendert. Alle Ziel-YAMLs
muessen im Formular-Share liegen; numerische Dateipraefixe bestimmen die
Reihenfolge innerhalb der Folge. Wiederholte Ziele werden pro Formular-ID nur
einmal bearbeitet. Formulare mit eigenem `meta.handler`, etwa die
Datenschutz-Unterschrift, werden weiterhin separat angefordert.

Die Antworten werden nach jedem abgesendeten Bogen im GDT-Verzeichnis in
verborgenen `.fragebogenpi-chain-*.json`-Dateien zwischengespeichert. Diese
enthalten Patientendaten und gehoeren nicht ins Webroot oder Git-Repository.
Beim Abschluss werden sie zusammen mit dem Startauftrag entfernt. Wird der
Startauftrag manuell entfernt, werden seine Zwischenstaende beim naechsten
Aufruf dieses Tablets verworfen. Auftraege waehrend einer laufenden Folge nicht
ersetzen; ein erkannter Wechsel wird ohne Vermischung der Antworten blockiert.

Beim Abbruch eines Folgeformulars bleiben die vorherigen Antworten erhalten;
der ausgelassene Bogen wird in der gemeinsamen Antwort gekennzeichnet und
weitere offene Boegen werden angeboten. Ein Abbruch des noch unbeantworteten
Startbogens verwirft den Auftrag ohne Antwortdatei.

Bereits vorhandene Antwortdateien werden nicht ueberschrieben. Nach ihrem
Import kann die gespeicherte Antwort durch erneutes Absenden oder Neuladen
bereitgestellt werden. Bei einem Prozessabbruch genau waehrend der Publikation
kann der Importstatus unklar sein: Dann bleiben die Daten gespeichert und die
Praxis muss pruefen, ob der Import bereits erfolgt ist, bevor sie den Auftrag
bereinigt. Eine moeglicherweise schon importierte Antwort wird nicht automatisch
ein zweites Mal erzeugt.

Für Programmupdates und fehlende Formulare Modus 5 verwenden. Änderungen an
bereits vorhandenen YAML-Vorlagen bei Bedarf mit der Praxisfassung abgleichen.
Bereits nach dem alten Verfahren erzeugte Folge-GDTs bleiben eigenständige
Aufträge. Das Update daher zwischen abgeschlossenen Formularfolgen durchführen.

Regressionstest ohne Zugriff auf reale Patientendaten:

```bash
php -l tablet.php
php tests/tablet_form_chains_test.php
python3 tests/installer_forms_test.py
```




<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot%202026-01-31%20at%2021.04.02.png" alt="drawing" width="700"/>

Im T2med muss man geräte anlegen, die beispieldateien sind runterzuladen z.B. GDTGeraet_Selfie_Konfiguration.json


<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot 2026-01-31 at 21.29.37.png" alt="drawing" width="800"/>

Das "Programm" ist hier irrelevant, kann aber nicht frei bleiben.

# Bilderstrecke

Standby am Mobilgerät für Selfie:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/9A8AEC1B-1EE7-4F10-817A-ED19C3FB55D8.png" alt="drawing" width="300"/>

Übertragen der Patientendaten für die Zuordnung:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot%202026-01-31%20at%2020.42.41.png" alt="drawing" width="800"/>

Selfie:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/8ECF114B-8403-4448-AA1B-5C730D52FE16.png" alt="drawing" width="300"/>

oder Befund

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/D0ACECB9-47EB-4619-84EF-C2F40E4E724F.png" alt="drawing" width="300"/>

Eingang des Selfies:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot%202026-01-31%20at%2020.43.44.png" alt="drawing" width="800"/>

Eingang des Befunds:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot%202026-01-31%20at%2020.45.40.png" alt="drawing" width="800"/>

Ansicht in der Akte:

<img src="https://github.com/thomaskien/fragebogenpi/blob/main/Screenshot%202026-01-31%20at%2020.46.29.png" alt="drawing" width="800"/>


# PVS
- T2med siehe screenshots
- x.concept läuft mit $ENABLE_XCONCEPT_3000_END_WORKAROUND = true; und aktuell noch einer weiteren anpassung im code (anleitung folgt)
- tomedo läuft, man muss "bei der Kodierung  NSUTF8StringEncoding wählen"



# FUNKTIONEN:


# Selfie-Erfassung (fragebogenpi)
(analog Befunderfassung)

Diese Funktion ermöglicht es, **Patientenfotos (Selfies)** direkt über ein mobiles Endgerät aufzunehmen  
und **kontrolliert per GDT** an die Praxissoftware zu übergeben.

Der Workflow ist bewusst **einfach, fehlertolerant und eindeutig**, um Verwechslungen zu vermeiden.

---

## Überblick

- 📄 Auftragssteuerung **ausschließlich über GDT**
- 📱 Aufnahme über **mobilen Browser (iOS/Android)**
- 🖼️ Bild wird **clientseitig skaliert (max. 800 px)** (nur selfie)
- 📎 Übergabe als **JPEG-Anhang per Antwort-GDT (6310)**
- 🧹 Automatisches Aufräumen (Auftragsdatei wird gelöscht)

---

## Technische Eckdaten

| Punkt | Wert |
|-----|-----|
| PHP-Datei | `selfie.php` |
| Auftragsdatei | `SLFT2MD.gdt` |
| Antwortdatei | `T2MDSLF.gdt` |
| Bildname | `selfie.jpg` |
| Verzeichnis | `/srv/fragebogenpi/GDT` |
| Max. Bildkante | 800 px |
| Version | ≥ v2.0 |

---

## Ablauf (Workflow)

### 1️⃣ Auftrag aus der Praxissoftware

Die Praxissoftware legt im GDT-Verzeichnis eine **Auftragsdatei** an:

/srv/fragebogenpi/GDT/SLFT2MD.gdt


Diese Datei enthält u. a.:

- Patienten-ID (3000)
- Vorname / Nachname (3102 / 3101)
- Kommunikationsfelder (8315 / 8316)

👉 **Nur wenn diese Datei existiert**, wird die Aufnahmeoberfläche freigeschaltet.

---

### 2️⃣ Warten auf Auftrag (Browser)

Solange **keine** `SLFT2MD.gdt` vorhanden ist:

- wird der Patient **namentlich angezeigt**
- aktualisiert sich die Seite **automatisch alle 3 Sekunden**

## Lizenz

Der eigene Programmcode von **fragebogenpi** und die zugehörige Dokumentation
stehen unter der [MIT-Lizenz](LICENSE).
Copyright (c) 2026 Thomas Kienzle.

Nutzung, Änderung und Weitergabe sind auch kommerziell erlaubt. Bei Weitergabe
von Kopien oder wesentlichen Teilen müssen der Copyright-Vermerk und der
vollständige Lizenztext erhalten bleiben.

Rechte an übernommenen Inhalten Dritter, insbesondere medizinischen
Fragebogentexten, bleiben unberührt. Die MIT-Lizenz erteilt hierfür keine
zusätzlichen Nutzungsrechte; deren Bedingungen sind gesondert zu prüfen.
