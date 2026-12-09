# Archivierte Diagnose-Checkpoints

Dieser Ordner enthält historische Diagnose- und Gate-Nachweise aus früheren Entwicklungscheckpoints.

## Herkunft

- `diagnostics/checkpoint2/`
- `diagnostics/checkpoint3/`

## Status

Diese Dateien sind **historische Evidence**. Sie werden von keinem aktuellen Laufzeit-, Test-, Release- oder Diagnosepfad referenziert.

Sie wurden aus dem aktiven `diagnostics/`-Bereich hierher verschoben, damit:

- aktive Diagnostik nur aktuelle Werkzeuge und aktuelle Evidence enthält,
- historische Nachweise erhalten bleiben,
- keine Löschung von Entwicklungsbelegen erfolgt,
- der Releasevertrag unverändert bleibt.

Der gesamte Pfad `docs/archive/` ist im Release-Dateivertrag ausgeschlossen.

## Branch-Hygiene und CI-Startbefund · 09.12.2026

Ausgangscommit: `edc25ce713cadd5efd713996710ba2bcff728282` (PR #332). Momentaufnahme: 136 Branches, 130 eindeutige Branch-Tips, keine offenen PRs. Die beiden folgenden Gruppen haben jeweils exakt denselben Git-Commit; die angegebenen Anker müssen erhalten bleiben.

| Commit | Erhaltungsanker | Weitere Namen (nur Löschkandidaten) |
|---|---|---|
| `3f842f5480007d3370d5166ef54433f509b4eca0` | `agent/release-readiness-dashboard-v2` (archivierter, ungemergter PR #51) | `agent/release-readiness-dashboard-v2-backup`, `agent/release-readiness-dashboard-v2-stage`, `agent/release-readiness-dashboard-v2-stage2`, `agent/release-readiness-dashboard-v2-stage3` |
| `c3d65a944d644b0c9c616f2c77e5e0700b3f5803` | `bootstrap/i009-a17-p0-bindung-20260814` | `staging/i009-a14-github-bindung-20260814`, `staging/i009-a17-github-bindung-20260814` |

### Befund und Löschsperre

- Vergleich Altstand...main: Gruppe A divergiert (main 1126 Commits voraus, 22 zurück; gemeinsamer Vorfahr `76689511d2c35bb2ef626e96cb513c3d3672b20c`); Gruppe B divergiert (main 796 voraus, 3 zurück; gemeinsamer Vorfahr `bf1a13dd92349910e31b5cb69ab9c3e2793cd8e6`). Kein Altstand ist allein durch main vollständig erreichbar.
- Die PR-Inventur fand #51 am Anker der Gruppe A; keine offenen PRs. Code-Suche nach den Namensfamilien ergab keine Treffer, ist aber kein vollständiger Nachweis gegen externe Verweise, historische Kommentare, nicht indexierte Dateien oder laufende Arbeiten.
- Sechs Namen sind anhand identischer Commit-Tips redundant, nicht automatisch zur Löschung freigegeben. Vor einer tatsächlichen Löschung: Anker und Kandidaten erneut per Remote-Ref verifizieren, Namen gegen relevante PRs/Issues/Automatisierung abgleichen, Wiederherstellung per protokolliertem SHA sicherstellen und ausschließlich mit exakter Ref-Lease löschen. Danach Anker-SHAs und verbleibende Referenzen erneut kontrollieren.
- Keine Branches, Tags, Issues, Artefakte oder Schutzregeln wurden verändert oder gelöscht. Die vorhandenen Anker bleiben die Sicherung; dieses Protokoll dokumentiert die Zuordnung, ersetzt aber keine Git-Referenz. Alle 65 geschlossenen ungemergten Entwicklungszweige bleiben von der Bereinigung ausgeschlossen, sofern ihre sichere Übernahme nicht belegt ist.

### Trusted PR ancestry guard

PR #332, Head `73750c9cfc3d213022c80d0c0ba8f3e88655b90c`: [Lauf 48182885317](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/48182885317) und [Lauf 48190534454](https://github.com/provoware/PROVOWARE_VIDEO_AUTOMATION_2026/actions/runs/48190534454) melden `startup_failure`, Event `pull_request_target`, jeweils 0 Jobs. Kein Joblog verfügbar. Workflow `.github/workflows/pr-ancestry-target-guard.yml` ist aktiv; die reguläre PR-Ancestry-Prüfung bestand. Beide Workflows verwenden denselben Runner-Label und denselben Checkout-Pin. Die Ursache des Startfehlers bleibt unbelegt; keine spekulative Änderung an Sicherheitsprüfung, Trigger, Berechtigungen oder Schutzregeln. Vor weiterer Integration Workflow-Startmeldung und aktuellen unveränderten PR-HEAD prüfen; ein fehlender Trusted-Nachweis darf nicht als PASS gelten.

**Änderungsscope:** ausschließlich dieses archivierte Auditprotokoll und der zugehörige Dateiindex. Archivpfade sind vom Release-Dateivertrag ausgeschlossen; keine Produktänderung und kein Stable-Nachweis. Offene Arbeit: Referenzqualifikation, tatsächliche Branch-Löschung und CI-Ursachenklärung. 
