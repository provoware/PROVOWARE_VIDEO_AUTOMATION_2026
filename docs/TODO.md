# TODO – Stable-Finalisierung 2.8.3-rc24

## P1 · Architekturprüfung vor #352 (30.12.2026)

- [ ] #257/#352 – Zwölf überschrittene Modulgrenzen funktionserhaltend auf getrennte GUI-, Cache-, Diagnose- und Identitätsmodule verteilen. Lokaler Architektur-Audit: 12 → 0 Befunde; Altgrenzen gesenkt, zwei Standardgrenzen wieder erreicht. Qt-/Wayland- und vollständige Update-/Rollback-CI sowie Main-Nachprüfung bleiben offen. Nachlauf: 27 interne Qualitätsbefunde reproduziert und funktionserhaltend durch Modulaufteilungen, echte Lock-Pfade und gesenkte Altgrenzen behoben; internes Gate lokal 0 Befunde, maximale Komplexität 30. Vollständiger Update-/Qt-Erststart- und Rückfallnachweis ist weiterhin Pflicht. #352 wurde auf dem früheren Stand trotz fehlgeschlagenem Qt6-Workflow integriert; #353 ist der Nachfolge-PR für die 27 Befunde und den offenen Lebenszyklusnachweis.

## P0 · Update-Journal #255 – eindeutige Wiederherstellungsdaten (09.12.2026)

- [x] #337 – Doppelte JSON-Schlüssel in allen drei Journal-Lesern zurückweisen; Originale, Sicherung und Journal unverändert lassen. Zwei bekannte Controller-Vorgänger per SHA-256 akzeptieren und separat dauerhaft sichern. 329 Kernregressionen, 18/18 reguläre PR-Jobs, 5/5 Main-Jobs PASS; integriert `3963feb94ffc5626dfbaa118bf1948a9b82df643`, alle sieben geänderten Blobs identisch. #336 separat offen.
- [x] #338 – Kopierte Kandidatendateien und Verzeichnisse vor dem ersten Journal per fsync sichern. 77 lokale Update-Tests und 18 reguläre PR-Jobs inklusive Wayland bestanden. Squash-Main `0706db908de0e6519d95d31b7f275ae8ea5520e2` ist baumidentisch mit dem geprüften PR-Head `540995d35dc275714e6917708aee896ce387e17f`.
- [x] #339 – Beide Elternverzeichnisse nach Aktivierung, Ablage der Vorversion und Rücktausch synchronisieren. Bei fehlgeschlagener Synchronisation nach einem Rücktausch bleibt das Journal bis zum erfolgreichen Wiederanlauf erhalten. 105 lokale Update- und Starttests, 336 CI-Kernregressionen sowie 18 reguläre PR-Jobs am unveränderten Head bestanden. Integriert als `80b9660ed4414c86f1784f0d94fd469c201bb36b`, baumidentisch mit dem geprüften PR-Head. Echte Stromabschaltung und der Qt-Erststart eines aktualisierten Pakets bleiben offen.

- [x] #344 – SIGKILL-/ENOSPC-Recovery und Schutz gegen umgeleitete Pfade: integriert in `b14f52c`; 415 CI-Kernregressionen, fünf PR-Workflows sowie Sicherheitsprüfung bestanden. Physischer Stromausfall und reale Qt-Endabnahme bleiben offen.

## P0 · #345 – Pillow-Migration und Screenshot-Vertrag (29.12.2026)

- [x] XComposite-Aufnahme des gemappten Tk-Clients mit automatischer Redirection, begrenztem Repaint-Handshake, geprüftem Pixelformat und Freigabe von XImage/Pixmap/Redirection/Display. Keine Desktopaufnahme und keine abgesenkten Bildgrenzen. Zwei neue Negativtests für Ressourcenfreigabe; echter Tk-PhotoImage-Farbtest und Wiederholungsaufnahme im bestehenden Wayland-CI-Workflow auf HEAD `5af7765a74ed668be881cd5ff4a3469b393a0706` (Run 52628174577, Job 162860164628, Schritte 11/12) erfolgreich. Zusätzlich wird der produktive Tk-Auswahlvorschau-Pfad per Screenshot geprüft. Integriert in `be4a0c8`; reale KDE/XWayland-Abnahme offen.
- [x] P0-Audit: CI-Artefakt 18187949392 meldet CVE-2026-137940 für Pillow 13.0.0, ohne Fix-Version. Cache-Paralleltest an begrenzten Prozessvertrag und gültige Probe-Dimensionen angepasst; lokal weiterhin genau ein Aufruf. Pillow aus Laufzeit, Toolchain, Bootstrap, portablem Builder und aktiven Testfixtures entfernt; alte Wheelhouses werden kontrolliert gefiltert und ausgemusterte Wheels abgewiesen. EXIF: begrenzter nativer Parser mit eingefrorenen Referenzdaten; visuelle Regression: 18 Referenzen und 54 Vergleichsfälle mit eingefrorenem Legacy-Orakel. Qt6-CI und Audit nach Entfernung von Pillow bestanden; integriert in `be4a0c8`. Reale KDE-Endabnahme bleibt offen. Nicht als Stable freigegeben.

## P1 · #346 – Medienintegrität statt Dateigröße (30.12.2026)

- [ ] Reproduziert: gültiges 5.655-Byte-MP4 (4 s) vom eingefrorenen RC wurde wegen der 50-kB-Schwelle abgelehnt. Beide pauschalen Mindestgrößen entfernt; Schnellprüfung kontrolliert Datei, Streams, Dauer und Probe-Fehler, vollständige Prüfung zusätzlich beide dekodierten Streams, leere Streams und terminale Dekodierdauer. 26 lokal direkt ausgeführte Testfälle bestanden, darunter echte kleine MP4s und acht reale Negativfälle; vollständige pytest-CI, Audit und Integration ausstehend. Keine Stable-Freigabe.


## NI-20261209-01 – DateiFinder-Prinzipien für den vorhandenen VideoBatch-Start (#334)

- [x] Statische und isolierte Reproduktion: `--check-only` ist ein interner echter Qt-Lifecycle-Test und bleibt unverändert. Vier neue Shell-Vertragstests zeigten am bisherigen Starter Fehlverhalten bei Hilfe, Diagnose, offenem Update und unbekannten Optionen (4 FAIL / 1 PASS); keine echten Systemänderungen ausgelöst.
- [x] #335 · Lesende Startdiagnose und Hilfe vor Recovery und Bootstrap integriert. `--check` prüft vorhandene Komponenten, unbekannte Optionen enden kontrolliert.
- [x] #335 · `--no-repair` nutzt den vorhandenen Startpfad mit geprüfter Laufzeit, ohne Launcherpflege und automatische Paketinstallation. Ein offenes Update-Journal blockiert diesen Modus.
- [x] #335 · Startmeldungen sind an die Bootstrap-Sitzung gebunden. Feste Hinweise klassifizieren Speicherplatz, Rechte, dpkg-Sperren, DNS und Grafikfehler. Integriert als `783316e11e2d81c2c3bdb56c46ddeb172ea2b739`, 18 reguläre PR-Jobs und 5 Main-Jobs erfolgreich.
- [ ] #334 · Zwei reproduzierte Befunde korrigiert: begrenzte Protokollauszüge und Diagnoseberichte verdecken erkennbare Zugangsdaten. Beim Ersatz- und portablen Start wird derselbe Python-Pfad verwendet, der die Laufzeitprüfung bestanden hat. 126 gezielte lokale Tests erfolgreich. Der isolierte `--no-repair`-Lauf nutzte den geprüften Ersatzpfad und erreichte die Zielsystemprüfung. Die Bedienabnahme auf Kubuntu, Kandidaten-CI und Main-Nachprüfung bleiben offen.

## NI-20261208-02 – Repository-Bereinigung und Informationspflege

- [x] Bestand am 08.12.2026 vollständig auf Baum- und Branch-Ebene erfasst: 679 versionierte Dateien, 13 offene Issues, zunächst 137 Branches und ein offener PR. Nach #331: 136 Branches und 0 offene PRs; Werte sind datierte Momentaufnahmen.
- [x] #331 per Squash-Merge `a41dd64b3e0c703507a3c6811488bd4ad73262f6` integriert; 12/12 PR-Checks, 5/5 reguläre Main-Checks, 291 Kernregressionen, identischer geprüfter Baum, 678 Indexeinträge ohne Drift.
- [x] P1 · #257 | Statusgenerator bewahrt manuelle Notizen und lehnt fehlende, doppelte oder verkehrt angeordnete Marker ab. Die Vertragsprüfungen dafür sind Teil von „Release contract sync“. Dokumentrendering und Statusdatei konnten auf Main geprüft werden.
- [ ] P1 · #257 | Historische Start-, Layout-, Portable- und Fehlerlabor-Tests auf heutige Skript-, Sperrdatei- und Vertragspfade umstellen. Elf Testfehler wegen veralteter Pfade reproduziert. Nach der Korrektur lokal 49 Tests einschließlich Paketbau und Auspacken bestanden. Zwei Namespace-Tests wurden in der Testumgebung übersprungen. Kandidaten-CI und Main-Nachprüfung ausstehend.
- [ ] P1 · Branch-Hygiene | 27 Zweige mit exakt zugeordnetem gemergtem PR, 65 mit geschlossenem ungemergtem PR, 45 übrige vor #331. Zwei Gruppen mit identischen Commit-SHAs (6 redundante Namen). Keine Löschung ohne Ancestry-/Baum-/Referenzprüfung und Sicherung; geschlossene ungemergte Zweige bewahren, insbesondere #262-Quellstände. Keine Änderung der Schutzregeln.
- [ ] P1 · #137/#80 | Architektur- und historische I009-Aufgaben am aktuellen Qt-/Wayland-Stand abgleichen; keine alten Baselines ungeprüft importieren. Fertig erst bei Nachweis der relevanten produktiven Funktionsparität.
- [ ] P1 · #233/#234/#235/#238 | Überschneidende Dashboard-/Medienindex-Aufträge zu einem Kriterienregister abgleichen. #238 verweist auf nicht mehr vorhandene CP-A-Bestandsaufnahme; aktuelle Unterlagen und spätere Drei-Schritt-UI-Entscheidung berücksichtigen. Keine Dubletten ohne belegte Übernahme schließen; widersprüchliche Anforderungen separat entscheiden.

## NI-20261208-01 – Gesicherte Restentwicklung vor persönlicher Endabnahme

- [x] P0 · Checkpoint | `checkpoint/2026-12-08-rc24-post-pr323-326` zeigt auf `be220243f55881968d1f55b8cadac37e069a20e5`; beide PRs integriert, 0 offene PRs, 5/5 reguläre Main-Checks, 678 Indexeinträge ohne Drift.
- [x] P0 · #255 | Teilfix #328 – Lokaler Update-Rückfall: atomarer Verzeichnistausch, Journal und externer Starter sind vorhanden. Reproduzierter Restfehler: Exitcode 0 ohne UI_READY ließ neuen Stand aktiv; fehlende bestätigte Sicherung blockierte den Start nicht vorab. Isolierter Unterprozesstest mit SHA-identischem alten Starter: 2 Fehler / 3 bestanden; korrigierter Starter: 5/5 bestanden. Produktpatch und Regression in bestehender Testdatei; erster PR-HEAD `379be1c9d9e02120030ef5ddcc43a54ca8bdfb23` 12/12 CI-Checks und 258 Kernregressionen bestanden. Gemeinsamer HEAD `9c2d6ffb8f48cb43cd38b8cc04d6a6f0a9d32aa0`: 12/12 PR-Checks, Squash-Merge `473cb061de8bf6734bbf0192c54b40481f5a4e6f`, 5/5 reguläre Main-Checks, identischer Git-Baum; PRs 1 → 0.
- [x] P0 · #255 | Teilfix #328 – Kontrollierte Migration des exakt bekannten Vorgänger-Controllers (SHA-256), dauerhafter Hardlink der Altdatei vor atomarem Austausch, unbekannte Controller/Wrapper/Archive, Links und offene Transaktionen blockieren. Zwölf neue Regressionen für Migration, Wiederholung, Fremddateien, Datenträgerfehler, erneute Verzeichnissynchronisation und echte Prozessabbrüche vor/nach Austausch im gemeinsamen Kernlauf (270/270) bestanden und integriert. Alt-Updater kann sich nicht selbst migrieren: geprüftes Vollpaket als Übergangsweg, keine erzwungenen Teilupdates. Vollständige Abbruch-/Datenträgerfehler- und Wiederanlaufprüfung bleibt bis zum Nachweis offen.
- [ ] P0 · #255 | Restnachweis unabhängig vom A/B-Weg: vollständige Ausfallmatrix und echter Qt-Erststart nach lokalem Update einschließlich Diagnose und Rückfall. #328 und #331 sind integriert, #255 bleibt offen.
- [x] P0 · #254 | Teilfix #329 – 42 technische Größen-/Zoomfälle und 126 Aufnahmen am integrierten Stand `473cb061de8bf6734bbf0192c54b40481f5a4e6f` (identischer Baum zum PR-HEAD `9c2d6ff`) nachgewiesen. ZIP-Artifact 16220662324 verifiziert; 18 Bilder einzeln gesichtet. Abgeschnittene Startbeschriftung in `800x600_150_03_produktion.jpg` und `1024x768_200_03_produktion.jpg` auf beiden geprüften Bildsätzen reproduziert. Patch ersetzt starre Zoomgrenze durch echte Qt-Textflächenmessung und stabile kompakte Layoutbreite; vollständige Bedeutung und vorhandene Aktionen bleiben erhalten. Matrix prüft tatsächlich verfügbaren Textplatz, Caption-Wahl und Sichtbarkeit auf allen 42 Produktionsansichten. #329 integriert auf `fb5e6b25981c1876e68a150b7dcce2cb7101ba2a`, 15/15 PR-Checks, 8/8 reguläre Main-Checks, 42/42 Textflächenmessungen, 126/126 Bilddateien technisch vollständig, mindestens 16 px Textflächenreserve; beide Fehler im direkten Bildvergleich behoben. Übersicht aller 126 Ansichten gesichtet, vollständige Detailprüfung und physische Abnahme separat offen.
- [x] P0 · #254 | Teilfix #330 – Vertikalen Arbeitsraum bei 800×600/175–200 % vergrößern. Ausgangsbild `800x600_200_03_produktion.jpg` aus Artifact 16222014493 zeigt rund 128 px Arbeitsseite, hohe Menü-/Schriftwahl-Kontrollen und vollständigen Handlungshinweis. Entwicklungsänderung reduziert ausschließlich vertikale Innenabstände/Mindesthöhe der beiden Kopfkontrollen bei knapper Breite/Höhe und großem Zoom anhand der aktuellen Schriftmetrik; normale Geometrie bei Vergrößerung wiederherstellen. Ziel mindestens 155 px Produktionsarbeitsraum, lesbare Kopfkontrollen, weiterhin sichtbare Start-/Abbruch-/Fortschrittsanzeigen und Hinweis; 126 neue Geometriemessungen, Tastaturmatrix und Bildvergleich vor Integration. Keine globale Schriftverkleinerung und keine Kürzung von Hinweisen. Erster HEAD `6f22a0a32bd42976848e0e42ffc3146803cd1615`: 13/15 CI-Checks, 270 Kernregressionen, 125/126 Matrixansichten bestanden. Verifiziertes Artifact 16222859113 (SHA-256 `76739084352162db2747f9a374109c8d4f58a8f4f827d68d9ab9106a94fb4572`): Produktionsarbeitsraum bei 175 % 191 px, bei 200 % 153 px; einziges Finding: 2 px unter Mindestziel 155 px. Kopftextmessungen bestanden, 200 % Menü 50 px, Schriftwahl 52 px, Schriftmetrik 38 px. Korrektur: ausschließlich vertikale Layoutabstände 5 → 3 px im kompakten Modus, normale Abstände bei Vergrößerung wiederherstellen und messen. Ziel unverändert 155 px. #330 integriert auf `48bb1cce70936314a94780d0a8a2fbc14c5417c9`, 15/15 PR-Checks, 8/8 Main-Checks, 126/126 Bilddateien, 42/42 Fälle, Arbeitsraum 201 px bei 175 % und 163 px bei 200 %. Physische Endabnahme bleibt offen.
- [x] P0 · #255 | Teilfix #331 – Neu nachgewiesene Inkompatibilität: `_release_manifest_snapshot` erwartet volle Dateiliste, aktuelles Paket enthält Schema 3/compact (560 Dateien, SHA-256-Digest). Isolierte Reproduktion mit Main-Manifest scheitert an Dateizahl; Schema-2-Kontrollfixture akzeptiert. Separater Patch unterstützt Schema 2/3, verwendet den laufenden gemeinsamen Dateivertrag ohne Kandidaten-Git-Index und prüft Inhalt, Größe, Modus, Dateimenge und eindeutige Pfade. Kandidatenvergleich erfasst zusätzlich tatsächliche Dateimodi und Linkziele. Reales Vorschaupaket (Artifact 16226535930): alle 560 Release-Dateien verifiziert. Lokal 59 gezielte Update-/Startertests erneut bestanden, inklusive 21 neuer Fälle. #331 integriert: 12/12 PR-Checks, 5/5 Main-Checks, 291 Kernregressionen. Realer Qt-Erststart nach lokalem Update und restliche Ausfallmatrix separat offen. Keine Abschwächung der Integritätsprüfung.
- [x] P0 · #254 | #340 hält alle vier Reiter bei 800×600 und 200 % sichtbar. „3 · Produktion“ ist über alle Schriftstufen einheitlich. Der Produktionsbereich wächst im CI-Vergleich von 163 auf 197 px. 42 Größen-/Schriftfälle, 126 Aufnahmen, 54 Fokusziele, 21 reguläre PR-Jobs und 8 Main-Jobs erfolgreich. Die persönliche Sichtprüfung am eingefrorenen Kandidaten und Nachweise für Kontrast und alle Bedienzustände bleiben offen.
- [x] P1 · #262 | Portabler 120×80-Rastervertrag, HTML-Referenz und Qt-Anbindung aus #252 über #253 integriert. 26 Rastertests lokal, 21 reguläre PR-Jobs in #340 und 8 Main-Jobs erfolgreich. Der GitHub-Auftrag ist geschlossen. Die physische Abnahme bleibt Teil von #254 und #258.
- [ ] P1 · #257/#256 | Übrige historische Aufgaben gegen aktuelle Code- und CI-Nachweise abgleichen. Legacy-Adapter nur mit funktionsgleichen Regressionen bearbeiten und Nachweise synchron halten.
- [ ] P2 · #258, #317 und Dashboard-Masteraufträge #233/#234/#235/#238 | Überschneidungen, vorhandene Umsetzung und verbleibende Funktionslücken verifizieren. Optionale Erweiterungen erst nach P0; keine Aufgabe ohne Nachweis schließen.
- [ ] Abschluss | Nach sämtlichen vereinbarten Entwicklungsaufgaben technische Gesamtprüfung, Kandidaten-Freeze, danach persönliche Kubuntu-/Wayland-Sicht- und Medienabnahme. Kein automatischer Stable-Release.

## PR #326 – Versionsprüfung und reproduzierbarer Kanaltest (08.12.2026)

- [x] P1 · Versionsvertrag | Verschachtelte JSON-Buildfelder kontrolliert zurückweisen; Regressionstest und kanonische Fixture-Pfade abgleichen | Nachweis: zwei gezielte lokale Pytest-Fälle mit bytegenauem Produkt- und Testblob; vorheriger PR-HEAD `a320f0b9f8c3c8b7644722556694fdc9f908d972` 12/12 CI-Checks erfolgreich. Gemeinsame Integration am 08.12.2026 nachgewiesen (siehe Abschluss unten).
- [x] P1 · Kanalvertrag | Vorhandene zeitunabhängige Positivprüfung aus main erhalten und expliziten Negativfall nach Ablauf ergänzen | Nachweis: 253 Kernregressionen am vorherigen PR-HEAD `a320f0b9f8c3c8b7644722556694fdc9f908d972` bestanden, einschließlich Kanalvertrag.
- [x] P0 · Integration | #326 per Squash-Merge in `be220243f55881968d1f55b8cadac37e069a20e5` integriert; 12/12 PR-Checks, 5/5 reguläre Main-Checks, identischer Git-Baum und 678 Indexeinträge ohne Abweichung. Keine Stable-Freigabe; persönliche Endabnahme bleibt offen.

## NI-20261102-03 – PR-Konsolidierung (02.11.2026)

**Auftrag:** Geprüfte Änderungen aus #316 (Startsperre), #315 (Pflichtnachweise), #314 (EXIF), #313 (Schnellnotiz) und #320 (Zeitlimit-Standard) im gemeinsamen Zweig `integration/pr313-320-consolidated-20261102` bündeln. Diese Iteration ist **keine Stable-Freigabe**. Der bereits integrierte #318 bleibt unverändert.

- [x] #322 · #313–#316 gebündelt übernommen: Schnellspeicher, EXIF-Sortierung, Pflichtnachweise und Start-Sperrdatei einschließlich ihrer Regressionstests.
- [x] #322 · Dokumentierten Zeitlimit-Standard aus #320 integriert. Separate Laufzeit-Watchdogs bleiben prüfpflichtig.
- [x] #322 · Release-Manifest und Dateiindex im Integrationsbaum erneuert. PR-Head `953b002c017b60c61172f371d90c4ebf82db39a4` und Squash-Main `bc08e8f795c126eeb4ae9e5c6f0749da65bb0501` sind baumidentisch. Die regulären PR-Workflows sowie fünf Main-Jobs waren erfolgreich. Die Quell-PRs sind geschlossen.


## PR #323 – Integrität der Kandidaten-Nachweise (08.12.2026)

- [x] P1 · Diagnosevertrag | Ungültige JSON-Strukturen, Prüfnamen/-ergebnisse sowie Job-/Run-IDs kontrolliert zurückweisen; Originalnachweise unverändert lassen. Vor Dokumentationsabgleich: 67 Kandidaten-Nachweistests und 26 Release-Vertragstests auf HEAD `2dbb918a1f15e7b90ef5acab4d520c68fd126063` bestanden. Abgeschlossen: 12/12 PR-Checks am HEAD `6171003ebae0ae7299844f4681b41947c0a72a61`; Squash-Merge `1b460262e1a59e0f6ba28e02e513e7b56bc0fb19` mit identischem Git-Baum und 5/5 grünen Main-Checks. Offene PRs 2 → 1.
- [ ] P2 · Nachweisgrenze | Positive numerische IDs belegen das Format, nicht die tatsächliche Echtheit externer Prüfläufe. Keine Stable-Freigabe; reale Endabnahme bleibt separat.

## Aktueller Stand – 31.10.2026

**Bestandsprüfung:** Zum Abschluss des Dokumentations-PRs [#305](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pull/305) waren **0 offene PRs und 0 Entwürfe** vorhanden. Der bestätigte `main`-Commit lautet `63e0322bce05718fea4bcf59f86a7662c56aa857`; 2/2 nachgelagerte Pflicht-Prüfabläufe waren grün. **Dieses Ergebnis gilt für diesen Commit, nicht automatisch für spätere Änderungen.**

- [x] 2026-10-31 | Dokumentation | Dreistufige README und veraltete Startbefehle bereinigt | prüfen: PR #305, GitHub-Checks und `main`-Nachkontrolle | fertig wenn: Prüfung auf dem exakten Commit grün und PR integriert.
- [ ] 2026-10-31 | Release | Finale reale Zielsystemprüfung auf Kubuntu 26.04, KDE Plasma und Wayland durchführen | prüfen: 100/125/150/200 % mit Bildschirmbildern und erreichbaren Bedienfeldern | fertig wenn: alle vier Ansichten und Tastaturwege auf dem eingefrorenen Kandidaten persönlich bestätigt.
- [ ] 2026-10-31 | Medien | Echte FFmpeg-Ausgabe und vollständigen Langzeitrender auf dem finalen Kandidaten prüfen | prüfen: Anfang/Mitte/Ende, Bild/Ton, Medienintegrität, Protokolle | fertig wenn: nachvollziehbare Endabnahme ohne offene sicherheitskritische Fehler.
- [ ] 2026-10-31 | Pflege | Historische To-do-Einträge nach tatsächlichem Funktionsstand einzeln abgleichen | prüfen: Code, Tests, verknüpfte Issues und SHA | fertig wenn: jede offene historische Aufgabe als erledigt, weiterhin offen oder überholt mit Beleg eingeordnet ist.

🟠 **Freigabegrenze:** Erfolgreiche Entwicklungstests sind **keine** Stable-Freigabe. Ohne echte Sicht-, Bedien- und Medienabnahme bleibt die Veröffentlichung gesperrt.

### Historischer Entwicklungsplan ab 20.10.2026

Die älteren Abschnitte ab hier bleiben für Nachvollziehbarkeit erhalten. Aussagen wie „PR #253 ist ein Entwurf“ beschreiben nur den **damaligen** Stand und dürfen **nicht** als aktuelle GitHub-Zählung verstanden werden.

---

## Verbindlicher Entwicklungsplan ab 20.10.2026 – nach dem QA-Audit

**Arbeitsstand:** PR [#253](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pull/253), aufbauend auf Raster-PR [#252](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pull/252). Historische RC24- und PR-#240/#246-Nachweise sind keine neue Freigabe. #246 und #251 sind inzwischen in `main` übernommen; die früheren Hinweise „#246 offen“ in der nachfolgenden historischen Arbeitsliste sind überholt.

**Arbeitsweise:** Entwicklung und Prüfungen auf getrennten Zweigen, kein direktes Stable-Merge. Zuerst echte Funktion und Sicherheit, danach optische Verfeinerung. Kein Punkt erhält ein Häkchen, bevor ein aktueller Commit und reproduzierbare Belege vorliegen.

### Neue Umsetzung: kleine Ansichten, Qt-Direktmethoden und externer Update-Starter (20.10.2026)

- [x] Bei 800×600 / 175–200 % den **dekorativen Kopf** verkleinert, ohne die Arbeits-Schriftstufe global zu ändern; Datei-Auswahltasten, Quellenüberschriften und Auftrags-Spalten erhalten kurze sichtbare Texte sowie vollständige Tooltips. Ein zuvor verdeckt seitwärts verschobener Quellbereich wird auf die linke Ausgangsposition begrenzt; ein zusätzlicher Qt-Test prüft den linken Rand. `tests/qt_phase3_42_matrix.py` prüft die kompakte Darstellung.
- [x] Diashow-Reihenfolge sowie vier Qt-Phase-3-Abläufe (**Optionen, Aktualisieren, Laufzeitstatus, Start**) aus der dynamischen Klassenersetzung in ausdrücklich definierte Methoden überführt; die vier Importdialog-Einstiege ebenfalls direkt an Qt Phase 3 gebunden. Die bestehenden Qt-Roundtrip-/Smoke-Verträge bleiben Teil der CI.
- [x] Vor dem lokalen Aktivieren eines Updates wird `<Installationsordner>-SICHER-STARTEN.sh` **außerhalb** des austauschbaren Ordners angelegt, zusammen mit dem eigenständigen Standardbibliothek-Python-Starter. Er prüft die persistierte Transaktion und kann einen kaputten neuen `STARTEN.sh` **und** `debug_launcher.py` unabhängig von neuen Programmimporten zurückrollen. Ein neuer echter Unterprozesstest zerstört beide neuen Startdateien und verlangt einen erfolgreichen Start der Vorversion.
- [ ] Alle neuen technischen UI-/Sicherheitsprüfungen, Release-Manifest und Dateiindex **auf genau einem finalen Commit** erfolgreich auswerten; bei Fehlern zuerst den Quellcode reparieren.
- [ ] Die verbleibenden echten Qt-Kompatibilitätsadapter für **DropList-Ansicht/Produktionsreihenfolge und PreviewPanel** mit unabhängigen Verhaltenstests in die jeweiligen Klassen übertragen. Keine pauschale Altcode-Löschung.
- [ ] Die neu erzeugten **126 echten Screenshots** vollständig begutachten, insbesondere 800×600 mit 175/200 %, und mögliche Restüberläufe beheben. Automatischer Geometrie- und Fokusnachweis sind keine physische Barrierefreiheitsfreigabe.
- [ ] Den sichtbaren Bedienweg zur externen Sicherungs-Startdatei und bestehende Startverknüpfungen auf einem echten Kubuntu-System kontrollieren. Ein völlig zerstörtes **ursprüngliches** STARTEN.sh muss über die externe Sicherungsdatei gestartet werden; der alternative Pfad darf nicht verschwiegen werden.

### Entwicklungsrunde 20.10.2026 – 126 Ansichten, native Qt-Listen/Vorschau

- [x] **Alle 126 Screenshots** aus dem 42-Fälle-Artefakt des Ausgangscommits `9aa42b3` als sechs Seitenübersichten (3 Arbeitsseiten × 2 Bildserien) durchgesehen; kritische 800×600-/175–200-%-Ansichten zusätzlich vergrößert. Befund: keine von der Prüfung erkannte verwaiste Hauptseite; kleine Ansichten schneiden **längere Hinweistexte am unteren Sichtausschnitt** ab, deren Scrollbarkeit bereits nachgewiesen ist. Das ist eine Einschränkung der direkten Sichtbarkeit, keine behauptete endgültige ergonomische Freigabe.
- [x] **`DropList`:** Sortier-, Hinzufügen-/Entfernen-, Anzeige- und Produktionsreihenfolge sowie Leeren als ausdrückliche native Qt-Klassenmethoden implementiert; die alte `_patch_drop_list()`-Zuweisung entfernt. Die Produktionsreihenfolge bleibt beim bloßen Sortieren erhalten; erstmaliges Übernehmen erfordert weiter die eigene Nutzeraktion.
- [x] **`PreviewPanel`:** Bilddarstellung im Scrollbereich, Zoom von 25–800 %, Einpassen und Vollbild als native Methoden implementiert; die alte `_patch_preview_panel()`-Ersetzung einschließlich Constructor-Patch entfernt. Gleichwertigkeit wird mit unveränderter Qt-Phase-3-Smoke- und einer zusätzlichen Bildpixel-Zoomprüfung abgesichert.
- [x] Kleinstansichten 800×600 und >=175 %: Mindesthöhe des feststehenden Hinweis-Fußbereichs von 52 auf 82 Pixel erhöht; zusätzliches 42-Fälle-Prüfkriterium verhindert Rückschritte.
- [ ] Neue 126 Bilddateien **nach** diesen Änderungen erneut einzeln bewerten, insbesondere ob Hinweistext in allen kritischen Ansichten ohne zusätzliche Scrollaktion unmittelbar lesbar bleibt. Erkannte Textabbrüche sachlich dokumentieren.
- [ ] Gesamte Qt-/Wayland-, FFmpeg-, Update- und Release-Prüfkette auf **exakt einem neuen unveränderten Commit** grün nachweisen; danach keine nachträglichen Änderungen ohne erneuten Prüflauf.
- [ ] Die physische, interaktive Kubuntu-26.04-/KDE-Plasma-/Wayland-Abnahme samt tatsächlicher Desktop-Verknüpfung und externem Sicherheitsstarter bleibt bis zum vollständigen Entwicklungs-Freeze zurückgestellt. CI/offscreen ist kein Ersatz für die reale Nutzerumgebung.

### P0 – grafische Vollprüfung (Issue [#254](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/issues/254))

- [x] Echtes Qt-Phase-3-Fenster in einer automatisierten **42-Fälle-Schleife** erfassen: sechs Größen (800×600, 1024×768, 1280×720, 1366×768, 1920×1080, 2560×1440) × sieben Schriftstufen (80/100/110/125/150/175/200 %).
- [x] **Drei Arbeitsseiten pro Fall** (Dateien, Ausgabe, Produktion) fotografieren; erwartete Gesamtzahl: **126 Bilder**. `tests/qt_phase3_42_matrix.py` und `.github/workflows/qt6-phase3-smoke.yml` sind als neue Entwicklungsprüfungen eingebunden.
- [ ] Tatsächlichen Prüflauf am finalen unveränderten Commit vollständig grün nachweisen, Bericht und Bilder als CI-Artefakt archivieren; fehlgeschlagene Fälle mit Bildname und Ursache dokumentieren.
- [ ] Alle Hauptregister, Texte, Schaltflächen, Überläufe, Scrollbereiche, Fokusringe und Tastaturwege bei 800×600 und 200 % **sichtbar** prüfen und gefundene Fehler korrigieren. Die erste automatisierte Geometrieprüfung ersetzt keine qualifizierte Sichtauswertung.
- [ ] Farbkontrast und Barrierefreiheit inklusive Touch-/Maus-Zielgrößen ergänzen; mindestens drei Schritte immer verständlich beschriften.
- [ ] Physische Kubuntu-26.04-/KDE-Plasma-/Wayland-Abnahme bei 100/125/150/200 % **erst nach Kandidaten-Freeze** ausführen; kein CI-Offscreen-Ergebnis als physische Freigabe ausgeben.

### P0 – stromausfallfeste Aktualisierung (Issue [#255](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/issues/255))

- [x] Update-Sicherungen gegen versehentliches Überschreiben geschützt, abgefangene Aktivierungsfehler mit Rollback-Tests geprüft (PR #253).
- [x] Bereits vorhandenen A/B-Slotstarter als geeigneten Referenzweg identifiziert: `scripts/ab_launcher.py` mit persistiertem `pending_transaction.json` und atomarer `current`-Umschaltung.
- [x] Der zweite lokale Updateweg besitzt einen unabhängigen Starter außerhalb des Installationsordners und ein dauerhaftes Transaktionsjournal. Atomarer Verzeichnistausch erhält den Installationspfad. #338 und #339 ergänzen die Synchronisation von Paketkandidat und beiden Elternverzeichnissen.
- [ ] Prozessabbruch/KILL vor und nach jeder kritischen Schreiboperation; beschädigte Startverweise, gesperrte/volle Platte, verlorene Bestätigung und unerwarteten Neustart mit Unterprozessprüfungen reproduzieren.
- [ ] Immer letzte bestätigte Installation und alle Benutzerprojekte erhalten; Diagnosebericht und sicheren Rückfall automatisch nachweisen.

### P1 – funktionstreues Qt-/Tk-Refactoring (Issue [#256](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/issues/256))

- [ ] Produktiv verwendete Tk-/Legacy-Aufrufketten und alle Speicher-/Menü-/Dialogverträge maschinenprüfbar inventarisieren.
- [ ] Nachträgliche Klassen-Methodenersetzung in `qt_phase3_components.py` und `qt_legacy_parity_completion.py` schrittweise durch direkte Qt-Methoden und testbare Dienste ersetzen.
- [ ] Zwei oder mehr Zustandsquellen für Sortierung/Ansicht, globale und bereichsspezifische Schriftgröße, Projekteinstellungen und Dialoge prüfen; nur fachlich identische Pfade zusammenführen.
- [ ] Paritätstests vor **jeder** Entfernung; danach reale Qt-GUI, Projekt-Roundtrip, FFmpeg-Erstellung, Plugin-Schutz, Update und Benutzerpaket prüfen.

### P1 – Freigabebelege und Dokumentation (Issue [#257](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/issues/257))

- [ ] Alle relevanten **auch früheren** Tests auf einem einzigen unveränderten Commit ausführen, veraltete Annahmen reparieren und Resultate eindeutig speichern.
- [ ] `RELEASE_MANIFEST.json` und `registries/PROJECT_FILE_INDEX.json` nach der **letzten** Änderung erzeugen, Driftprüfungen erfolgreich durchführen. Nachträgliche Schreibänderungen verlangen einen neuen Nachweis.
- [ ] Frisch entpacktes Benutzerpaket mit höchstens acht Hauptordnerdateien, echte Qt-Bereitschaft, Offline-Start, reale FFmpeg-Ausgabe und Unterbrechungs-Rückfall miteinander prüfen.
- [ ] `docs/STATUS.md`, Dokumentationswegweiser, Bedienungsanleitung, Update-Anleitung und Entwicklungsbericht am geprüften Stand synchronisieren, historische RC24-Werte unverändert lassen.
- [ ] Stable nur nach explizitem Freeze, sauberer automatisierter Gesamtabnahme und danach gebündelter persönlicher Kubuntu-Endprüfung.

### P2 – Einsteigerführung und Barrierefreiheit (Issue [#258](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/issues/258))

- [ ] Hauptnavigation, Schritt-Hinweise und Hilfe einheitlich **1 Dateien → 2 Ausgabe/Einstellungen → 3 Produktion** benennen.
- [ ] Kurze, gut lesbare Bedienelemente; flexible Umbrüche und bedarfsweise vertikales Scrollen ohne versteckte horizontale Inhalte; vollständige Tastaturbedienung.
- [ ] Nicht benötigte erweiterte Werkzeuge standardmäßig ausblenden, doppelte Schaltflächen/Sortierwege vermeiden.
- [ ] Drei geeignete Erscheinungsbilder (dunkel, hell, hoher Kontrast) mit tatsächlichem Kontrast-, Schrift- und Fokusnachweis prüfen; optische Kosmetik bleibt bis zum Abschluss von P0 nachrangig.

### Ergänzung 20.10.2026 – tatsächliche Implementierung auf PR #253

- [x] Qt-Phase-3-Lebenszyklus von den beiden importseitig ersetzten `__init__`-Methoden getrennt: ausdrückliche, in Reihenfolge gestartete Qt-Paritätsdienste in `qt_phase3.py`.
- [x] Importseitig ersetztes `closeEvent` entfernt: Sicht- und Sortiereinstellungen werden über `persist_parity_on_close` direkt beim Schließen der Qt-Phase-3-Oberfläche gesichert. Weiter bestehende Medienlisten-, Vorschau- und Optionenadapter bleiben bis zu gleichwertigen Einzeltests aktiv.
- [x] Tastaturtest für 800×600 bei 175/200 % auf Eingabefelder, Auswahlfelder, Schalter und Einstellregler erweitert; die automatisierte Prüfung ersetzt keine vollständige Sichtabnahme auf einem physischen Monitor.
- [x] Echter Unterprozess-Negativtest ergänzt: geprüftes Update mit absichtlich defektem `scripts/bootstrap.py` installieren, wirklichen `debug_launcher.py` ausführen und alte Version automatisch erneut starten. Nicht abgedeckt: defekter Debug-Starter selbst vor Ausführung des Wiederanlaufcodes; dafür ist ein unabhängiger, außerhalb des Programmordners gelegener Starter nötig.
- [ ] Alle Tests, einschließlich der erweiterten Qt-Tastaturprüfung, am letzten unveränderten Commit abschließend grün nachweisen; `RELEASE_MANIFEST.json` und Git-Dateiindex nach der letzten Quellcodeänderung synchronisieren.
- [ ] Restliche dynamische Methodenadapter in `_patch_phase2_class`, `_patch_drop_list`, `_patch_preview_panel` und `_patch_media_browsers` funktionsgleich in definierte Klassen/Dienste überführen.
- [ ] Vollständige Sichtkontrolle aller 126 Bilder, tatsächliche Register-/Tastatur-Reihenfolge, Bildschirmlesbarkeit bei 800×600/175–200 % und physische Kubuntu-Endabnahme nach Freeze.

### Freigabegrenze

- [ ] PR #253 und der darauf folgende Entwicklungsstand sind nur **Entwürfe**; bestandene Teilprüfungen sind nicht gleichbedeutend mit bestandenem Gesamtrelease.
- [ ] Die einmalige **physische** Kubuntu-Endabnahme bleibt ausdrücklich bis zum Abschluss aller Entwicklungsarbeiten aufgeschoben.

---

### Folgeschritt – 20.10.2026, verifizierbar erst auf neuem Commit

- [x] Sechs Dialogaufrufe (Plugins, Update, Wiederherstellung, Archiv, visuelle Freigabe) sind explizit in `qt_phase2.py` gebunden; Importzeit-Klassenüberschreibungen und die früheren Dialog-Instanzpatches wurden entfernt. Der Qt-Phase-3-Smoke prüft, dass keine dynamischen Instanzmethoden zurückbleiben.
- [x] `tests/qt_phase3_keyboard_matrix.py` prüft auf der echten Qt-Phase-3-Oberfläche **800×600 bei 175/200 %**, jeweils auf den drei Hauptseiten, den Tastaturfokus und die tatsächliche Sichtbarkeit beim Scrollen; in `.github/workflows/qt6-phase3-smoke.yml` eingebunden.
- [x] Der lokale Paket-Updateweg behält sein Journal nach erfolgreicher Dateiumschaltung **bis zur normalen UI_READY-Erststartbestätigung**. `scripts/debug_launcher.py` führt bei Startfehler oder erforderlichem Safe-Mode den Rückfall auf die bestätigte Vorversion mit **einem** neuen Startversuch aus.
- [x] Vier neue Update-Sicherheitsfälle testen die Erststartbestätigung, den Rückfall, einen harten Abbruch nach dem dauerhaften Journal und das Verbot einer Bestätigung bei fehlender Alt-Sicherung.
- [ ] **Neue Tests und alle acht Gesamtprüfläufe auf einem eingefrorenen Commit erfolgreich belegen.** Bei Änderungen Manifeste und Dateiindex erneut synchronisieren.
- [ ] **Restliches Refactoring:** `install_legacy_parity()`, `install_parity_completion()` und Legacy-Sortier-/Skalierungsbrücken nur nach separaten Gleichwertigkeitsprüfungen ablösen.
- [ ] **Restliches Update-Gate:** Sicherung auch dann von einem unabhängig installierten Starter erreichen, wenn die neue Python-Laufzeit oder `debug_launcher.py` vor dem ersten Import kaputt ist. Dafür produktiven A/B-Controller als primären Aufrufpfad nutzen oder gleichwertigen externen Starter schaffen.
- [ ] **Visuelle Endbewertung:** vollständige Einzelbildsichtung aller 126 Aufnahmen, echte KDE-/Kubuntu-Sichtabnahme wie vereinbart erst am fertigen Kandidaten. Ein grüner Tastaturtest ersetzt dies nicht.

### Aktuelle Zwischenbilanz der drei Arbeitsschritte

- [x] Visueller 200-%-Befund: Historische Expertenleiste überdeckte den Ausgabebereich. Automatische Öffnung abgestellt, manuelle Menüfunktion erhalten. Produktionsseite scrollbar; neue vollständige Screenshot-Abnahme offen.

- [x] 42 technische Fälle mit 126 Aufnahmen auf Commit `3144447` grün. **Visuell nicht bestanden:** bei 800×600 und 200 % überlappen und verschwinden Titel, Ressourcenfelder und Arbeitsinhalte.
- [x] Ausgabe-Einstellungen in die zweite Arbeitsseite verschoben; kompakte Menütaste und geringere Kopflast bei >=150 % eingebaut. Der verschärfte Qt-Test sucht jetzt auch abgeschnittene Titel und zu flache Arbeitsseiten. **Neue Sichtprüfung erforderlich.**
- [x] Zwei Plugin-Dialogroutinen aus Import-Zeit-Methodenersetzung in direkte Qt-Klassenbindungen überführt. **Weitere Legacy-Doppelstrukturen offen.**
- [x] Lokalen Linux-Update-Ordnerwechsel atomar gemacht; drei Testfälle beenden echte Unterprozesse vor/nach dem Wechsel und nach der Sicherung. **Persistenter Wiederanlauf vor dem GUI-Start umgesetzt; Erststart-Rückfall nach einem späteren Programmfehler noch offen. CI-Nachweis für den neuen Stand ausstehend.**
- [x] Nach 42/42 erfolgreicher Geometrieprüfung neue Bilder gesehen: In Schritt 2 sprang die Anzeige wegen Tastaturfokus zur Expertenkontrolle statt zu den Ausgabe-Grundeinstellungen. Fokus und Anfangsposition korrigiert, zusätzliche 42-Fälle-Prüfregel hinzugefügt. **Erneuten Bildsatz prüfen.**
- [ ] Nach jedem Quellcode-Update 42er-Sichtprüfung, Gesamtregression, Release-Manifest und Git-Dateiindex auf exakt einem Commit wiederholen.

## Fokus (ältere Arbeitsnotizen – zeitlich einordnen)

**Zielplattform:** Kubuntu 26.04 LTS · KDE Plasma · natives Wayland · PySide6/Qt 6.

Der Langzeitrender und die frühere Kubuntu-Basisabnahme sind dokumentiert. **Die reale Prüfung bei 125 % am 06.10.2026 hat jedoch einen echten Layoutfehler sichtbar gemacht: zu viele Hauptbereiche waren gleichzeitig eingeblendet. Dieser Befund wird mit getrennten Arbeitsseiten behoben und muss danach neu abgenommen werden.**

## P0 – jetzt

### Konsolidierung und Benutzerpaket

- [x] PR-Bestand bereinigt: #247, #248 und #250 geschlossen; nur #246 bleibt offen.
- [x] CI auf `2ae2ae5`: 8/8 GitHub-Prüfläufe erfolgreich.
- [x] Frisch gebautes ZIP entpackt und kontrolliert: **7 Hauptordnerdateien**, Kommando-Hilfe funktioniert.
- [ ] Offline-Erstinstallation und tatsächlichen grafischen Qt-Start **aus demselben entpackten Paket** automatisiert nachweisen.
- [ ] Geänderte Dokumentation und Manifest/Index auf einem neuen unveränderten Commit erneut vollständig prüfen.
- [x] #246 ist in `main` integriert. Der Merge-Commit `55482b8ac68867c921191e6ea31bb57df6d35a14` liegt in der Main-Historie.



### 1. Kubuntu-/Wayland-Sichtabnahme — OFFEN

- [x] Basisabnahme vom 29.09.2026 unter `diagnostics/release_readiness/KUBUNTU_OPERATOR_ACCEPTANCE_2026-09-29.json` erhalten.
- [x] Realen 125-%-Befund vom 06.10.2026 dokumentiert: abgeschnittene Texte, zu flache Listen und unnötiges Hauptbereich-Scrollen.
- [x] Hauptablauf in eigene Seiten für Dateien, Ausgabe und Produktion getrennt; Projekt/Hilfe/Diagnose verdrängen den Arbeitsbereich nicht mehr.
- [x] PR #230 ist historisch in `main` übernommen; alte Prüfungen sind keine neue Freigabe für PR #240.
- [x] Strukturmigration #246: CI-Prüfungen auf Commit `2ae2ae5` vollständig grün, inklusive entpacktem ZIP mit 7 Hauptordnerdateien.
- [ ] Korrigierten Stand real bei 100 %, 125 %, 150 % und 200 % prüfen: kein Clipping, keine Überlagerung, alle Hauptschalter sichtbar, Fokus sichtbar, Listen ausreichend hoch, keine Hauptseiten-Scrollleiste.
- [ ] Sortierung prüfen: reine Ansichtssortierung darf die Produktionspaarung nicht ändern; Übernahme nur nach ausdrücklichem Klick.
- [ ] Erst nach dieser Sichtabnahme `physical_kubuntu_26_04_wayland` wieder auf `passed` setzen.

### 2. Realer Langzeitrender — GRÜN

- [x] Ausgeführten Langzeitrender durch den Projektverantwortlichen als in Ordnung bestätigt.
- [x] Kanonisches Gate `large_media_soak` auf `passed` gesetzt.
- [x] Manuelle Provenienz unter `diagnostics/release_readiness/LONG_RENDER_OPERATOR_ACCEPTANCE_2026-09-29.json` dokumentiert.
- [x] Keine nicht vorliegenden Einzelmesswerte, Hashwerte oder Prüfschritte werden nachträglich erfunden.

## Stable-Finalisierung – ein reales UI-Gate offen

- [x] Expliziten Operator-Freigabevertrag als fail-closed Alternative zum klassischen Nachweispfad implementieren; keine Messwerte werden rekonstruiert.
- [x] Historische Integrationsentscheidung zu #246 abgeschlossen. Die physische Kubuntu-Abnahme bleibt am eingefrorenen Releasekandidaten offen.
- [ ] Reale 100/125/150/200-%-Sichtabnahme dokumentieren und Release-Evidence erneut ableiten.
- [ ] Danach Stable 2.8.3 in getrennter Arbeitskopie erzeugen, deterministisch doppelt paketieren, Stable-Branch/Tag und GitHub-Release veröffentlichen.

## Repository-Schutz und Ordnung

- [x] `main` ist durch das aktive Ruleset **„Design manifest contract“** geschützt.
- [x] **Design manifest contract** und **Release contract sync** sind verpflichtende GitHub-Actions-Prüfungen.
- [x] Externe GitHub Actions sind durch einen SHA-Pinning-Vertrag gegen bewegliche Tags/Branches geschützt.
- [x] Reine technische Referenzdokumente sind unter `docs/reference/` gebündelt; Start-, Release- und Vertragsdateien bleiben im Hauptverzeichnis.
- [ ] Weitere schwere CI-Gates nur separat und risikobasiert als Pflichtchecks bewerten; Qt6-/Wayland- und Langzeitrender-Gates nicht beiläufig hochstufen.

## Danach – Qt-Migration abschließen

Diese Arbeiten bleiben bis zur realen Zielsystemabnahme zurückgestellt:

- [ ] Entscheiden, ob der kanonische Startpfad vollständig auf Qt Phase 3 umgeschaltet werden kann.
- [ ] Verbleibende Tk-/Legacy-UI-Pfade auf tatsächliche Restverwendung prüfen.
- [ ] Nicht mehr benötigte Legacy-Teile separat und mit Regressionstest entfernen.
- [ ] Projekt-, Diagnose-, Vorschau- und Diashow-Funktionen auf dem realen Zielsystem vollständig durchlaufen.

## Wartbarkeit

- [ ] Neue rein interne historische Nachweise unter `docs/archive/` ablegen; freigegebene Release-Unterlagen im Hauptverzeichnis nicht nachträglich verschieben.
- [ ] Keine parallele CI-Matrix einführen, solange der Einzielvertrag Kubuntu 26.04 / Wayland gilt.
- [ ] Nach Plattformänderungen `config/contracts/PLATFORM_SUPPORT.json`, Stable-Abnahmevertrag, Nutzeranleitungen und CI gemeinsam gegen Drift prüfen.
- [ ] Pro Entwicklungsiteration höchstens **zwei Umsetzungsschritte**, danach Kurzabnahme und vollständiges Gate.

## Abschlussregel

**Der Langzeitrender bleibt fachlich grün; die physische UI-Sichtabnahme ist nach dem realen 125-%-Befund und der daraus folgenden Layoutkorrektur offen.** Stable darf erst nach der neuen 100/125/150/200-%-Abnahme promotet werden. Vorhandene Evidenz wird nicht rückwirkend umgedeutet oder künstlich aktualisiert.

## NI-20261102-04 – Abschlussstatus, Farbrollen und Größensteuerung

**Quelle:** Nutzerauftrag vom 02.11.2026 nach Oberflächenaudit (VideoAudit_002/003), Ausgangsstand `bc08e8f`. REQUIRES: bestehende Qt-Oberfläche; kein Umbau des Start- oder Renderpfads. Ausgangsbestand: 1 offener Draft (#323, anderer Scope). Ziel: derselbe Ablauf mit verlässlichem Ergebnis und lesbaren, konsistenten Themes. Nutzer-Endabnahme bleibt letzter Schritt.

- [x] 2026-11-02 | P1 · Ergebnis | Abschlussstatus nach Erfolg, Teilfehler und Abbruch erhalten, bewusste neue Eingabe/neue Prüfung hebt Ergebnis auf | prüfen: echte Qt-Widgets, Paarung und Diashow, Folgeaktualisierung | fertig wenn: Status, Hinweis und Tabelle nicht zur Bereitschaft zurückspringen.
- [x] 2026-11-02 | P1 · Gestaltung | Gemeinsame Farbrollen und ein synchronisierter gespeicherter globaler Größenwert | prüfen: vier Themes, 80–200 %, Neustart, Fokus, Fortschritt und Zustände | fertig wenn: keine allgemeinen Fensterfarbregeln Hauptaktion/Fehler überlagern und beide Größenanzeigen denselben Wert führen.
- [x] 2026-11-02 | P1 · Oberfläche | Echte Qt-Fenster aufnehmen und Tastatur-/Größenmatrix prüfen | prüfen: vorhandene 42-Fälle- und Tastaturprüfung, Theme-Bilder, Soll/Ist | fertig wenn: technisch erreichbare Bedienelemente nachgewiesen, Sichtbefunde dokumentiert; physische Kubuntu-Endabnahme ausdrücklich weiter offen.

**Soll/Ist vor Gestaltungspatch:** Struktur und Anordnung bleiben Drei-Schritt-Ablauf mit geschlossenen Zusatzdocks. Maße und Proportionen: Ausgangsmatrix 42 Kombinationen/126 Bilder technisch bestanden; 800×600/200 % zeigt große Schalter und stark begrenzten, vertikal rollbaren Arbeitsraum. Keine neuen Pixel-Sollmaße. Typografie: zwei widersprechende globale Größenregler → ein gespeicherter Wert. Farben: allgemeine Fensterüberschreibung → semantische Rollen einschließlich Fokus und Fortschritt. Abstände: bestehende Layoutwerte erhalten. Zustände: Abschluss darf nicht zu BEREIT springen. Clipping/Überlagerung: vor und nach Korrektur dieselbe vorhandene Geometrie- und Fokusprüfung; tatsächliche neue Befunde separat dokumentieren. Kein Stable-Nachweis.

**Nachweis NI-20261102-04:** Technische Qt-Prüfung und bekannte Altfehler siehe `docs/UI_AUDIT_20261102.md`. Native Kubuntu-Endabnahme bleibt offen.

- [x] 2026-11-02 | P0 · Diashow-Rückfall #324 | Nach Abschluss Startbereitschaft bei 1 Audio + mehreren Bildern erneut berechnen, ohne Abschlussstatus/Hinweis zu verlieren; Quellkorrektur und echter Qt-Test im PR ergänzt | prüfen: Qt-Regression auf neuem HEAD, Projektdateiindex, Release-Manifest und GitHub-Pflichtprüfungen | fertig wenn: alle passenden Prüfungen erfolgreich und Übernahme nach main nachkontrolliert sind.
- [x] 2026-11-02 | P1 · Integration NI-20261102-04 | Aktuellen Entwicklungs-PR nach erfolgreichen Pflichtprüfungen integrieren und main separat nachprüfen | prüfen: unveränderter PR-HEAD, kein Konflikt, Tests/Manifest/Index | fertig wenn: geprüfte Übernahme und Main-Nachkontrolle dokumentiert.

**Integrationsnachweis 02.11.2026 (NI-20261102-04):** [PR #324](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pull/324) mit Diashow-Regression und aktualisiertem Projektdateiindex/Release-Manifest nach acht erfolgreichen PR-Prüfabläufen regulär integriert; Merge-Commit [`dcd9cb08`](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/commit/dcd9cb08d9ff933f65d7adb1f58f175d1754dc90). Nachgelagerte `main`-Prüfungen: [Release contract sync](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/41468254604), [Repository merge preflight](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/41468254638) und [Wayland-Vorschauvertrag](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/41468254675) jeweils erfolgreich. **Keine Stable-Freigabe:** Reale Kubuntu-/Wayland-Sichtabnahme und Langzeitrender auf final eingefrorenem Kandidaten bleiben offen.
