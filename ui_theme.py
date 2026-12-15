"""
Wrapper Kompatibilitas Tema & Komponen UI Kasir Pintar:
Meneruskan fungsi ke modul baru `styles.py` dan `components.py` agar seluruh
halaman dan skrip tetap seragam dan kompatibel.
"""

from components import (
    ADMIN_MENU_ITEMS,
    KASIR_MENU_ITEMS,
    badge_status,
    ensure_session_defaults as init_app_session,
    get_brand_logo_svg,
    get_plotly_template,
    hero,
    is_dark_mode,
    kartu_kpi as render_animated_kpi_row,
    navbar,
    panel_login,
    render_app_sidebar as render_sidebar_shell,
    render_demo_banner_if_active,
)
from styles import apply_global_styles


def apply_theme_and_styles(page_mode: str = "app") -> None:
    """Menerapkan CSS global dari styles.py sesuai mode tema aktif."""
    apply_global_styles(dark=is_dark_mode(), page_mode=page_mode)


__all__ = [
    "ADMIN_MENU_ITEMS",
    "KASIR_MENU_ITEMS",
    "apply_theme_and_styles",
    "badge_status",
    "get_brand_logo_svg",
    "get_plotly_template",
    "hero",
    "init_app_session",
    "is_dark_mode",
    "navbar",
    "panel_login",
    "render_animated_kpi_row",
    "render_demo_banner_if_active",
    "render_sidebar_shell",
]
