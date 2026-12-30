"""Read the complete implementation of a UI contract after module extraction."""
from pathlib import Path

_MODULE_PARTS = {
    "qt_main_layout.py": ("qt_main_header.py", "qt_main_settings.py", "qt_main_scale.py", "qt_main_focus.py"),
    "qt_source_panel.py": ("qt_source_columns.py",),
    "qt_workspace_layout.py": ("qt_workspace_overview.py", "qt_workspace_footer.py", "qt_adaptive_start_button.py"),
    "qt_theme.py": ("qt_theme_palette.py", "qt_theme_base.py"),
    "qt_media_list.py": ("qt_media_display.py",),
}


def contract_source(path: Path) -> str:
    return "\n".join(
        source.read_text(encoding="utf-8")
        for source in (path, *(path.with_name(name) for name in _MODULE_PARTS.get(path.name, ())))
    )
