"""
Unit test ringan untuk memastikan modul `styles.py` dan `components.py`
serta konfigurasi `.streamlit/config.toml` berjalan konsisten tanpa mengubah logika bisnis.
"""

import os

from components import badge_status, get_brand_logo_svg, get_landing_live_snapshot
from styles import get_theme_tokens


def test_design_tokens_light_and_dark():
    light = get_theme_tokens(dark=False)
    dark = get_theme_tokens(dark=True)

    assert light["primary"] == "#1D4ED8"
    assert light["primary_hover"] == "#1E40AF"
    assert light["navy"] == "#0B2A6F"
    assert light["orange"] == "#F97316"
    assert light["yellow"] == "#FBBF24"
    assert dark["plotly_template"] == "plotly_dark"
    assert light["plotly_template"] == "plotly_white"


def test_badge_status_pills_have_icon_and_text():
    ok_html = badge_status("Aman")
    warn_html = badge_status("Segera restok")
    crit_html = badge_status("Kritis")

    assert "kp-badge-ok" in ok_html and "Aman" in ok_html and "<svg" in ok_html
    assert "kp-badge-warn" in warn_html and "Segera restok" in warn_html and "<svg" in warn_html
    assert "kp-badge-crit" in crit_html and "Kritis" in crit_html and "<svg" in crit_html


def test_brand_logo_svg_inline_no_external_img():
    svg = get_brand_logo_svg(38)
    assert svg.startswith("<svg")
    assert "Logo Kasir Pintar" in svg
    assert "<img" not in svg.lower()


def test_streamlit_config_and_live_snapshot():
    cfg_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".streamlit", "config.toml")
    assert os.path.exists(cfg_path)
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg_txt = f.read()
    assert "#1D4ED8" in cfg_txt
    assert "showSidebarNavigation = false" in cfg_txt

    snap = get_landing_live_snapshot()
    assert snap["tx_count"] > 0
    assert snap["prod_count"] >= 30
    assert snap["day_count"] >= 90
    assert 0.0 < snap["acc_pct"] <= 100.0
