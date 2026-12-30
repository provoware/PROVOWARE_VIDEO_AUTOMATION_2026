"""Status feedback for multi-image productions."""

def update_slideshow_status(self, pending, audios, images, output_ready, ready, jobs):
    if pending and not self.runner.running and not self.preparing:
        self._status("ANALYSE")
        self.next_step.setText("Audioanalyse läuft. Danach wird Schritt 3 automatisch freigegeben.")
    elif not self.runner.running and not self.preparing:
        if not audios:
            self.next_step.setText("Nächster Schritt: 1 · Mindestens eine Audiodatei auswählen.")
        elif not images:
            self.next_step.setText("Nächster Schritt: 1 · Bilder für die Diashow auswählen.")
        elif not output_ready:
            self.next_step.setText("Nächster Schritt: 2 · Einen Ausgabeordner wählen.")
        else:
            self.next_step.setText(f"Bereit: {jobs} Diashow-Video(s). Nächster Schritt: 3 · Videos erstellen.")
        self._status("BEREIT" if ready else "PRÜFEN")
