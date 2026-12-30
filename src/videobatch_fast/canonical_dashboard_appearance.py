from __future__ import annotations
from tkinter import ttk
from .canonical_shell_contract import CANONICAL_THEME_LABELS, FONT_PROFILES
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .canonical_dashboard_mixin import CanonicalDashboardMixin


def build_dashboard_appearance_card(self: CanonicalDashboardMixin, parent):
    card = ttk.Frame(parent, style="ShellCard.TFrame", padding=(14, 12))
    card.columnconfigure(0, weight=1)
    ttk.Label(card, text="Darstellung", style="SectionHeader.TLabel").grid(
        row=0,
        column=0,
        sticky="w",
    )
    appearance_hint = ttk.Label(
        card,
        text="Theme und Schrift wirken sofort und werden gespeichert.",
        style="Hint.TLabel",
    )
    appearance_hint.grid(row=1, column=0, sticky="ew", pady=(3, 6))
    self._dashboard_appearance_hint = appearance_hint
    appearance_hint.bind(
        "<Configure>",
        lambda event: appearance_hint.configure(wraplength=max(180, event.width - 4)),
        add="+",
    )

    theme_reverse = {label: key for key, label in CANONICAL_THEME_LABELS.items()}
    controls = ttk.Frame(card, style="ShellCard.TFrame")
    controls.grid(row=2, column=0, sticky="ew")
    controls.columnconfigure(0, weight=1)
    controls.columnconfigure(1, weight=1)
    ttk.Label(controls, text="Theme", style="Hint.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 4))
    ttk.Label(controls, text="Schrift", style="Hint.TLabel").grid(row=0, column=1, sticky="w", padx=(4, 0))
    self.shell_theme_combo = ttk.Combobox(controls, values=list(theme_reverse), state="readonly")
    self.shell_theme_combo.set(
        CANONICAL_THEME_LABELS.get(self.theme_name.get(), "Midnight Blue")
    )
    self.shell_theme_combo.grid(row=1, column=0, sticky="ew", padx=(0, 4))
    self.shell_theme_combo.bind(
        "<<ComboboxSelected>>",
        lambda _event: self._set_canonical_theme(
            theme_reverse[self.shell_theme_combo.get()]
        ),
    )

    self.shell_font_combo = ttk.Combobox(
        controls,
        values=list(FONT_PROFILES),
        state="readonly",
    )
    self.shell_font_combo.set(self._font_profile_for_scale(self.global_font_scale.get()))
    self.shell_font_combo.grid(row=1, column=1, sticky="ew", padx=(4, 0))
    self.shell_font_combo.bind(
        "<<ComboboxSelected>>",
        lambda _event: self._set_global_zoom(
            FONT_PROFILES[self.shell_font_combo.get()]
        ),
    )
    return card
