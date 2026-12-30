from __future__ import annotations
import time
from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QMessageBox
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qt_phase3 import VideoBatchQtPhase3Window


def collect_project_state(self: VideoBatchQtPhase3Window) -> dict[str, object]:
    state = dict(self._project_state)
    state.update(
        {
            "project_name": self.project_panel.name.text().strip() or "Neues Projekt",
            "quick_note": self.project_panel.note.toPlainText()[:2000],
            "audio_paths": [str(path) for path in self.audio.production_paths()],
            "media_paths": [str(path) for path in self.media.production_paths()],
            "playlist_paths": list(state.get("playlist_paths", [])),
            "output_dir": self.output.text().strip(),
            "quick_mode": str(self.mode.currentData() or "smart_auto"),
            "resolution": str(self.resolution.currentData() or "Original"),
            "profile": str(self.quality.currentData() or "balanced"),
            "visual_effect": str(self.effect.currentData() or "none"),
            "effect_intensity": int(self.effect_intensity.value()),
            "transition": str(self.transition.currentData() or "none"),
            "transition_duration": float(self.fade_seconds.value()),
            "verification": self.verification.currentText(),
            "slideshow_transition_seconds": self.slideshow.transition_seconds,
            "assignment_mode": self.slideshow.assignment_mode,
            "slideshow_transition": self.slideshow.transition_preset,
            "slideshow_scene_sync": self.slideshow.scene_sync_enabled,
            "meta": {
                **(state.get("meta", {}) if isinstance(state.get("meta"), dict) else {}),
                "frontend": "qt-phase3",
            },
        }
    )
    return state


def apply_project_state(self: VideoBatchQtPhase3Window, state: dict[str, object]) -> None:
    self._loading_project = True
    try:
        self._project_state = dict(state)
        self.project_panel.set_project(self._project_file, state)

        self.audio.clear()
        self.media.clear()
        requested_audio = [Path(str(value)) for value in list(state.get("audio_paths", []))]
        requested_media = [Path(str(value)) for value in list(state.get("media_paths", []))]
        self.audio.add_paths(requested_audio)
        self.media.add_paths(requested_media)

        self.output.setText(str(state.get("output_dir", self.output.text()) or self.output.text()))
        for key, widget in (
            ("resolution", self.resolution),
            ("profile", self.quality),
            ("visual_effect", self.effect),
            ("transition", self.transition),
        ):
            if key in state:
                index = widget.findData(str(state[key]))
                if index >= 0:
                    widget.setCurrentIndex(index)
        if "effect_intensity" in state:
            try:
                strength = float(state["effect_intensity"])
                if strength.is_integer() and 0 <= strength <= 100:
                    self.effect_intensity.setValue(int(strength))
            except (TypeError, ValueError, OverflowError):
                pass
        if "transition_duration" in state:
            try:
                duration = float(state["transition_duration"])
                if 0 <= duration <= 5:
                    self.fade_seconds.setValue(duration)
            except (TypeError, ValueError, OverflowError):
                pass
        if "slideshow_transition_seconds" in state:
            try:
                seconds = float(state["slideshow_transition_seconds"])
                if 0 <= seconds <= 5:
                    self.slideshow.custom_transition_seconds.setValue(seconds)
            except (TypeError, ValueError, OverflowError):
                pass
        verification_index = self.verification.findText(str(state.get("verification", "Vollständig")))
        if verification_index >= 0:
            self.verification.setCurrentIndex(verification_index)
        mode_index = self.mode.findData(str(state.get("quick_mode", "smart_auto")))
        if mode_index >= 0:
            self.mode.setCurrentIndex(mode_index)

        assignment_index = self.slideshow.assignment.findData(str(state.get("assignment_mode", "pairwise")))
        if assignment_index >= 0:
            self.slideshow.assignment.setCurrentIndex(assignment_index)
        transition_index = self.slideshow.transition.findData(str(state.get("slideshow_transition", "auto")))
        if transition_index >= 0:
            self.slideshow.transition.setCurrentIndex(transition_index)
        self.slideshow.scene_sync.setChecked(bool(state.get("slideshow_scene_sync", False)))
        self._refresh()

        missing_audio = len(requested_audio) - len(self.audio.paths())
        missing_media = len(requested_media) - len(self.media.paths())
        if missing_audio or missing_media:
            self._write_log(
                "Projekt geladen, aber nicht alle Quelldateien sind erreichbar: "
                f"Audio fehlt {max(0, missing_audio)} · Medien fehlen {max(0, missing_media)}."
            )
    finally:
        self._loading_project = False
        self._project_dirty = False


def load_project(self: VideoBatchQtPhase3Window, path: Path, *, load_project_state) -> None:
    project_path, state, healed = load_project_state(path)
    previous_file = self._project_file
    previous_state = self._collect_project_state()
    previous_dirty = self._project_dirty
    try:
        self._project_file = project_path
        self._apply_project_state(state)
        self.project_panel.set_project(project_path, state, healed=healed)
    except Exception:
        # Applying a project touches many Qt widgets. Restore the old
        # workspace as well as its name instead of leaving a mixed state.
        self._project_file = previous_file
        try:
            self._apply_project_state(previous_state)
            self.project_panel.set_project(previous_file, previous_state)
        finally:
            self._project_dirty = previous_dirty
        raise
    self._write_log(
        f"Projekt {'repariert und ' if healed else ''}geladen: {project_path.name}."
    )


def open_project(self: VideoBatchQtPhase3Window, *, projects_dir) -> None:
    selected, _ = QFileDialog.getOpenFileName(
        self,
        "VideoBatch-Projekt öffnen",
        str(projects_dir()),
        "VideoBatch-Projekt (*.vbfast.json);;JSON (*.json)",
    )
    if not selected:
        return
    if self._project_dirty and not self._save_current_project():
        # A failed save must never be followed by replacing the workspace.
        return
    try:
        self._load_project(Path(selected).expanduser())
    except (OSError, ValueError, TypeError) as exc:
        QMessageBox.warning(
            self, "Projekt konnte nicht geöffnet werden",
            "Die Projektdatei ist derzeit nicht lesbar oder konnte nicht "
            "sicher wiederhergestellt werden. Das bisherige Projekt bleibt "
            f"geöffnet.\n\nGrund: {exc}"
        )
        return
    self._route_workspace("project")


def new_project(self: VideoBatchQtPhase3Window, *, projects_dir, save_project_state) -> None:
    if self.runner.running or self.preparing:
        QMessageBox.warning(self, "Produktion läuft", "Während einer laufenden Produktion wird kein neues Projekt angelegt.")
        return
    if self._project_dirty and not self._save_current_project():
        # Do not discard changes on a failed autosave.
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")
    candidate = projects_dir() / f"projekt_{stamp}.vbfast.json"
    counter = 1
    while candidate.exists():
        candidate = projects_dir() / f"projekt_{stamp}_{counter}.vbfast.json"
        counter += 1
    # Reserve the new project safely BEFORE clearing the old workspace.
    try:
        save_project_state(candidate, {"project_name": "Neues Projekt"})
    except (OSError, ValueError, TypeError) as exc:
        QMessageBox.warning(
            self, "Neues Projekt nicht erstellt",
            "Das neue Projekt konnte nicht gespeichert werden. "
            f"Das bisherige Projekt bleibt erhalten.\n\nGrund: {exc}"
        )
        return
    self._project_file = candidate
    self._project_state = {"project_name": "Neues Projekt"}
    self._loading_project = True
    try:
        self.project_panel.name.setText("Neues Projekt")
        self.project_panel.note.clear()
        self.audio.clear()
        self.media.clear()
        # Keep the user-selected global destination when creating a project.
        mode_index = self.mode.findData("smart_auto")
        if mode_index >= 0:
            self.mode.setCurrentIndex(mode_index)
        self.slideshow.assignment.setCurrentIndex(0)
        transition_index = self.slideshow.transition.findData("auto")
        if transition_index >= 0:
            self.slideshow.transition.setCurrentIndex(transition_index)
        self.slideshow.scene_sync.setChecked(False)
        self._refresh()
    finally:
        self._loading_project = False
    self._project_dirty = True
    saved = self._save_current_project(silent=True)
    self._route_workspace("project")
    if saved:
        self._write_log(f"Neues Projekt sicher angelegt: {candidate.name}.")
    else:
        QMessageBox.warning(
            self, "Neues Projekt noch nicht vollständig gespeichert",
            "Das neue Projekt wurde angelegt, aber seine aktuellen Angaben "
            "konnten nicht gespeichert werden. Das Projekt bleibt geöffnet "
            "und als ungespeichert markiert. Bitte erneut speichern."
        )
