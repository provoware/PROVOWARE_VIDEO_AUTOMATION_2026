# Aktueller Entwicklungsstatus · 09.12.2026

**Version:** 2.8.3-rc24 · Entwicklungsstand.

| Nachweis | Geprüfter Stand |
|---|---|
| Update-Dauerhaftigkeit | #338 synchronisiert den Paketkandidaten vor dem Journal. #339 synchronisiert nach Verzeichniswechsel und Rücktausch beide Elternverzeichnisse. Je 18 reguläre PR-Jobs und fünf Main-Jobs erfolgreich. |
| Qt-Oberfläche und Raster | #340 auf Main `d1e3afd88ff7478a796e4fe61fc0f2c516708d11`. 21 reguläre PR-Jobs und 8 Main-Jobs erfolgreich. |
| Startdiagnose | #341 auf Main `575f47449fff94fde1179264b139d9dd46ae41c3`. Diagnoseberichte verdecken erkennbare Zugangsdaten. Die Startpfade verwenden den geprüften Python-Interpreter. 126 lokale Tests, 18 reguläre PR-Jobs und fünf Main-Jobs erfolgreich. |
| Größen-/Schriftmatrix | 42 Fälle, 126 Aufnahmen und 54 Fokusziele. Bei 800×600 und 200 % sind alle vier Reiter lesbar. |
| Dateimanifest und Dateiindex | 560 Release-Dateien und 678 Indexeinträge am geprüften Entwicklungsstand. |
| Responsiver Rastervertrag | #262 nach Quellvergleich, 26 lokalen Rastertests und nativer Wayland-Nachprüfung abgeschlossen. |

**Verbleibend:** #255 (Qt-Erststart eines aktualisierten Pakets und weitere Ausfallgrenzen), #254 (Sichtprüfung am Endkandidaten), #334 (echter Start ohne Reparatur auf Kubuntu), #336 (Startfehler des Trusted-Workflows), #257 (weitere ältere Testverträge), #256/#137/#80 (Adapter und Architektur), #258/#233/#234/#235/#238 (Einsteigerführung und Dashboard-/Medienindex-Parität), #317 (optionales AUTO-VIDEO). Siehe [offene Aufgaben](TODO.md). Persönliche Kubuntu-/Wayland-Abnahme und Langzeitrender folgen am eingefrorenen Endkandidaten.

## Repository-Inventur – 08.12.2026

- Vollständiger Git-Baum: 679 Dateien, davon 164 unter src, 157 unter tests, 100 unter scripts und 156 unter docs. 560 Release-Dateien; die übrigen sind gemäß Dateivertrag ausgeschlossen oder separat behandelt.
- Zweigbestand vor #331: 137 Namen / 131 verschiedene Commit-SHAs; 27 exakt einem gemergten PR zugeordnet, 65 einem geschlossenen ungemergten PR, 45 übrige einschließlich main und aktiver/gesicherter Stände. Nach #331: 136 Zweige. Nicht gleichbedeutend mit Entbehrlichkeit.
- Verifizierte lokale Vorschau-Rekonstruktion: 677/679 Baumdateien (zwei debugging-Dateien nicht im Vorschau-ZIP), 384 Python-Dateien syntaktisch geprüft, 651 Textdateien auf vier verbreitete Secret-Muster untersucht (keine Treffer), alle JSON-Dateien lesbar. Keine vollständige Git-Historien- oder manuelle Sicherheitsprüfung. Eine nichtleere Byte-Dublette betrifft bewusst benannte Bild-Testfixtures; nicht löschen.
- Festgestellte Informationsfehler: alte Pfade im Status, Generator überschreibt manuelle Statusnotizen, alte Fortschrittszahlen und drei überlappende Dashboard-Masteraufträge. Aktuelle Entwicklung und eingefrorene historische RC24-Nachweise strikt trennen. Branch-Löschung und Issue-Schließung nur nach Einzelprüfung.

Die Zahlen sind commit-/zeitgebunden, keine Live-Anzeige und keine Freigabe. Aktuelle [PRs](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pulls) und [CI](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions) separat kontrollieren.

## Historischer RC24-Nachweis (nicht der aktuelle Entwicklungsstand)

<!-- release-status:start -->
# provoware - videoautomation - 2026 · 2.8.3-rc24

**Kanal:** rc
**Kanonische Quelle:** `diagnostics/release_readiness/RELEASE_EVIDENCE.json`
**Freigegebener Qualitätsbericht:** `VideoBatch_Fast_2.8.3-rc24_BUILD_REPORT_save_.json`

- 325/325 automatisierte Tests bestanden
- 82.43 % Zeilenabdeckung
- 67.21 % Zweigabdeckung
- 18/18 visuelle Szenarien bestanden
- Release-Manifest: 496 Dateien
- Kubuntu-CI-Matrix: 1/1 Kombinationen bestanden

### Offene Stable-Gates

- Physische Kubuntu-26.04-Plasma-Wayland-Abnahme: Der reale 125-%-Screenshot vom 06.10.2026 zeigte abgeschnittene und überladene Arbeitsbereiche. Der daraus abgeleitete seitengetrennte Qt-Stand muss vor Stable erneut real auf Kubuntu 26.04 / KDE Plasma / Wayland bei 100 %, 125 %, 150 % und 200 % geprüft werden.
<!-- release-status:end -->

> **Nachweisgrenze:** Die vorstehenden RC24-Zahlen (325 Tests, 496 Release-Dateien) stammen aus dem unveränderten historischen Nachweis. Sie sind **keine** Prüfung des Integrationskandidaten PR #240 (Dateiumfang laut aktuellem `RELEASE_MANIFEST.json`). Dessen separate, commitgebundene Ergebnisse stehen unter `diagnostics/release_readiness/CANDIDATE_PR240_CI_EVIDENCE.json` und `CANDIDATE_PR240_QUALITY_STATUS.json`. Es gibt keine neue Stable-Freigabe; eine reale Kubuntu-/Wayland-Sichtabnahme bei 100/125/150/200 % fehlt.


<!-- release-files:start -->
## Release-Dateistatus

Only standalone user and release deliverables receive _save_. Source modules, CI workflows, canonical manifests, entrypoints and README retain stable technical names.

| Releasefertig (`_save_`) | Noch nicht releasefertig |
|---|---|
| `docs/start/START_HIER_save_.md`<br>Schnellstart: Geprüfter Nutzerstart und sichere erste Schritte | `docs/TODO.md`<br>Offene Arbeitsliste: Automatisierte Gates werden für den seitengetrennten Qt-Stand neu geprüft; danach ist die reale 100/125/150/200-%-Sichtabnahme und anschließend die Stable-Promotion offen. |
| `docs/start/AUTOINSTALLATION_save_.md`<br>Installationsanleitung: Benutzerpfade, A/B-Slots und Berechtigungsschutz dokumentiert | `docs/LONG_RENDER_2.8.3-rc24.md`<br>Langzeitrender: Prüfvertrag bleibt als Referenz erhalten; Langzeitrender wurde am 29.09.2026 manuell als in Ordnung bestätigt |
| `docs/start/PROJEKTORDNERSTRUKTUR_save_.md`<br>Projektübersicht: Ordner, Start, Sicherheit und Funktionen beschrieben | `docs/STABLE_ACCEPTANCE_EVIDENCE.md`<br>Stable-Abnahmenachweis: Basisfreigaben bleiben dokumentiert; der reale 125-%-Befund vom 06.10.2026 verlangt eine neue 100/125/150/200-%-Sichtabnahme des korrigierten Qt-Stands. |
| `docs/archive/rc24/RELEASE_NOTES_save_.md`<br>Releasehinweise: Aktueller RC24-Funktionsstand dokumentiert | `config/status/QUALITY_ENVIRONMENT_STATUS.json`<br>Qualitätsumgebung: Maschinenlesbarer Qualitätsstatus; nach der Layoutkorrektur müssen die automatisierten Gates erneut grün sein und die physische 100/125/150/200-%-UI-Abnahme bleibt offen. |
| `docs/archive/rc24/TEST_REPORT_save_.md`<br>Testbericht: Automatisierte und offene Prüfungen getrennt ausgewiesen | `registries/VISUAL_INSPECTION_MANIFEST.json`<br>Visuelles Prüfmanifest: Automatisierte visuelle Verträge bleiben Referenz; die reale 100/125/150/200-%-Sichtabnahme des seitengetrennten Qt-Stands steht noch aus. |
| `docs/archive/rc24/FRESH_PACKAGE_REPORT_save_.md`<br>Paketbericht: Saubere Paketprüfung für RC24 dokumentiert | — |
| `docs/archive/rc24/CODE_QUALITY_REPORT_2.8.3-rc24_save_.md`<br>Codequalitätsbericht: Interne Qualitätsprüfung ohne Befund | — |
| `docs/archive/rc24/IMPLEMENTATION_REPORT_2.8.3-rc24_save_.md`<br>Implementierungsbericht: Umgesetzte Funktions- und Sicherheitsverträge dokumentiert | — |
| `docs/archive/rc24/FINAL_AUDIT_2.8.3-rc24_save_.md`<br>RC-Abschlussaudit: RC-Gates und offene Stable-Gates ehrlich getrennt | — |
| `docs/archive/rc24/VideoBatch_Fast_2.8.3-rc24_BUILD_REPORT_save_.json`<br>Maschinenlesbarer Buildbericht: Aus der kanonischen RELEASE_EVIDENCE.json erzeugt | — |
<!-- release-files:end -->


## Historische Bestandsaufnahme 31.10.2026

🟢 **PR-Rückstand am Prüfzeitpunkt:** `0 offen · 0 Entwürfe`. Nach der damaligen Integration von PR #264 war `main` auf `b6d715ea65407afc7bb8a9838cea99af19ffb5d6`; **3/3 nachgelagerte GitHub-Workflows** (Release-Vertrag, Merge-Vorprüfung, Kubuntu-/Wayland-Vorschauvertrag) waren erfolgreich. Diese Aussage ist auf **diesen Commit** begrenzt – den Live-Stand immer erneut unter [GitHub-PRs](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/pulls) und [GitHub-Prüfungen](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions) kontrollieren.

🟠 **Keine Stable-Freigabe:** Der abschließende reale GUI-/Bedientest auf Kubuntu 26.04/KDE/Wayland bei 100/125/150/200 %, eine echte FFmpeg-Produktion und der geforderte Langzeitrender auf dem **unveränderten Endkandidaten** sind noch nicht als abschließend abgenommen belegt. Der historische RC24-Block oben bleibt davon getrennt.

🔵 **Benutzerweg:** [README mit drei Hilfestufen](../README.md) → [Startanleitung](start/START_HIER_save_.md) → [Fehlerhilfe](manuals/ERROR_HANDLING.md). **Entwicklungsbefehle:** `bash ./scripts/dev/test.sh --docs` bzw. `bash ./scripts/dev/test.sh --core` aus dem Projektstamm.

## Historischer Entwicklungsstand (20.10.2026; nicht mehr aktuell)

- **Historischer Integrationsstand:** PR #246 (Ordnerstruktur) und PR #251 (Qt-Layout) wurden integriert. PR #252 (Raster) war damals noch ein Entwicklungsentwurf; diese Angabe beschreibt nur den 20.10.2026. Neuer QA-Bericht: `docs/design/VIDEOBATCH_QA_AUDIT_2026-10-20.md`.
- **Letzter vollständig geprüfter Commit vor diesem Dokumentationsupdate:** `2ae2ae51fb1147b46150fe107b97a53e4a65495f` – alle acht GitHub-Prüfläufe erfolgreich.
- **Entpacktes Benutzerpaket:** ZIP erstellt, Integrität geprüft, **7 Hauptordnerdateien**, interner Kommando-Einstieg über Bash erfolgreich getestet; [Paketprüflauf](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/39339430217).
- **Damals offen:** vollständige Offline-Erstinstallation und Qt-GUI-Start *aus dem entpackten Paket*. Spätere GitHub-Tests haben einen Wayland-Paketstart nachgewiesen; die **persönliche reale Kubuntu-Endabnahme** des finalen eingefrorenen Kandidaten bleibt weiterhin offen.
- **Pfadstandard:** `STARTEN.sh` im Hauptordner, interne Startskripte unter `scripts/cli/`, Installationsskripte unter `scripts/install/`, Verträge unter `config/contracts/`, Sperrdateien unter `config/requirements/`.

Diese Entwicklungsnotiz ist bewusst **nicht** Teil des automatisch aus historischen RC24-Belegen erzeugten Statusblocks.
