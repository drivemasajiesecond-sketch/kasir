"""
Modul Design Tokens & Global CSS untuk Kasir Pintar:
- Menyimpan seluruh variabel CSS :root (Mode Terang & Mode Gelap)
- Font Plus Jakarta Sans (Google Fonts + fallback lokal offline-aman)
- Gaya tombol, kartu membulat 16-24px, navbar sticky, hero, panel login dua kolom,
  kartu KPI, badge status, dan responsivitas mobile (< 900px).
"""

import streamlit as st


def get_theme_tokens(dark: bool) -> dict:
    """Mengembalikan kamus nilai warna & bayangan sesuai Mode Terang atau Gelap."""
    if dark:
        return {
            "primary": "#2563EB",
            "primary_hover": "#1D4ED8",
            "navy": "#E2E8F0",
            "navy_solid": "#0B2A6F",
            "orange": "#F97316",
            "yellow": "#FBBF24",
            "bg_gradient": "linear-gradient(135deg, #070D19 0%, #0F172A 55%, #171429 100%)",
            "surface": "#131C31",
            "surface_soft": "#1B2640",
            "surface_glass": "rgba(19, 28, 49, 0.88)",
            "sidebar_bg": "#0D1526",
            "border": "rgba(148, 163, 184, 0.22)",
            "text": "#F8FAFC",
            "text_body": "#CBD5E1",
            "muted": "#94A3B8",
            "shadow_card": "0 12px 32px rgba(0, 0, 0, 0.42)",
            "shadow_primary": "0 10px 24px rgba(37, 99, 235, 0.35)",
            "input_bg": "#0F172A",
            "plotly_template": "plotly_dark",
        }
    return {
        "primary": "#1D4ED8",
        "primary_hover": "#1E40AF",
        "navy": "#0B2A6F",
        "navy_solid": "#0B2A6F",
        "orange": "#F97316",
        "yellow": "#FBBF24",
        "bg_gradient": "linear-gradient(135deg, #EEF4FF 0%, #F7F9FF 48%, #FFF4EA 100%)",
        "surface": "#FFFFFF",
        "surface_soft": "#F8FAFF",
        "surface_glass": "rgba(244, 248, 255, 0.86)",
        "sidebar_bg": "#FFFFFF",
        "border": "rgba(11, 42, 111, 0.10)",
        "text": "#0B2A6F",
        "text_body": "#334155",
        "muted": "#64748B",
        "shadow_card": "0 12px 32px rgba(11, 42, 111, 0.07)",
        "shadow_primary": "0 10px 24px rgba(29, 78, 216, 0.25)",
        "input_bg": "#FFFFFF",
        "plotly_template": "plotly_white",
    }


def apply_global_styles(dark: bool = False, page_mode: str = "app") -> None:
    """
    Menyuntikkan Design Tokens CSS (:root) dan aturan tata letak ke Streamlit.

    Args:
        dark: True jika Mode Gelap aktif melalui st.session_state.
        page_mode: 'landing', 'login', atau 'app'. Pada landing & login, elemen
                   bawaan Streamlit (sidebar, header, footer) disembunyikan.
    """
    t = get_theme_tokens(dark)
    is_public = page_mode in ("landing", "login")

    chrome_hide_css = (
        """
        header[data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        #MainMenu,
        footer {
            display: none !important;
        }
        .main .block-container {
            padding-top: 0.75rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1240px !important;
        }
        """
        if is_public
        else """
        [data-testid="stSidebarNav"],
        #MainMenu,
        footer {
            display: none !important;
        }
        header[data-testid="stHeader"] {
            background: transparent !important;
        }
        .main .block-container {
            padding-top: 1.25rem !important;
            padding-bottom: 2.5rem !important;
        }
        """
    )

    css = f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root {{
        --kp-primary: {t['primary']};
        --kp-primary-hover: {t['primary_hover']};
        --kp-navy: {t['navy']};
        --kp-navy-solid: {t['navy_solid']};
        --kp-orange: {t['orange']};
        --kp-yellow: {t['yellow']};
        --kp-bg-grad: {t['bg_gradient']};
        --kp-surface: {t['surface']};
        --kp-surface-soft: {t['surface_soft']};
        --kp-surface-glass: {t['surface_glass']};
        --kp-sidebar-bg: {t['sidebar_bg']};
        --kp-border: {t['border']};
        --kp-text: {t['text']};
        --kp-text-body: {t['text_body']};
        --kp-muted: {t['muted']};
        --kp-radius-card: 20px;
        --kp-radius-lg: 24px;
        --kp-radius-md: 16px;
        --kp-radius-pill: 999px;
        --kp-shadow: {t['shadow_card']};
        --kp-shadow-primary: {t['shadow_primary']};
        --kp-input-bg: {t['input_bg']};
    }}

    {chrome_hide_css}

    html, body, .stApp {{
        background: var(--kp-bg-grad) !important;
        color: var(--kp-text-body) !important;
        font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, -apple-system, sans-serif !important;
    }}

    /* Terapkan font modern ke komponen teks & input tanpa merusak ikon Material/Bootstrap */
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
    .stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea,
    .stApp select, .stApp button, .stApp a,
    [data-testid="stMarkdownContainer"],
    [data-testid="stMetricValue"],
    [data-testid="stMetricLabel"] {{
        font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, -apple-system, sans-serif !important;
    }}

    .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
        color: var(--kp-text) !important;
        font-weight: 800 !important;
        letter-spacing: -0.02em;
    }}
    .stApp p, .stApp li, .stApp label {{
        color: var(--kp-text-body);
    }}
    .kp-muted {{
        color: var(--kp-muted) !important;
        font-size: 0.92rem;
    }}

    /* Sidebar modern */
    [data-testid="stSidebar"] {{
        background: var(--kp-sidebar-bg) !important;
        border-right: 1px solid var(--kp-border) !important;
    }}
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] span,
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3,
    [data-testid="stSidebar"] h4 {{
        color: var(--kp-text) !important;
    }}

    /* Kartu Streamlit border=True & Metric */
    [data-testid="stVerticalBlockBorderWrapper"] {{
        background: var(--kp-surface) !important;
        border: 1px solid var(--kp-border) !important;
        border-radius: var(--kp-radius-card) !important;
        box-shadow: var(--kp-shadow) !important;
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    }}
    [data-testid="stMetric"] {{
        background: var(--kp-surface) !important;
        border: 1px solid var(--kp-border) !important;
        border-radius: var(--kp-radius-md) !important;
        padding: 14px 16px !important;
        box-shadow: var(--kp-shadow) !important;
    }}
    [data-testid="stMetricLabel"] p {{
        color: var(--kp-muted) !important;
        font-weight: 600 !important;
    }}
    [data-testid="stMetricValue"] {{
        color: var(--kp-text) !important;
        font-weight: 800 !important;
    }}

    /* Input & Select konsisten di Mode Terang dan Gelap */
    .stTextInput input, .stNumberInput input, .stTextArea textarea,
    [data-baseweb="select"] > div {{
        background-color: var(--kp-input-bg) !important;
        color: var(--kp-text) !important;
        border-radius: 12px !important;
        border-color: var(--kp-border) !important;
    }}

    /* Tombol Utama (Gradasi Biru) & Sekunder (Putih/Surface bergaris tipis) */
    .stButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"],
    .stDownloadButton > button[kind="primary"],
    button[data-testid="stBaseButton-primary"] {{
        background: linear-gradient(135deg, #1D4ED8 0%, #2563EB 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 14px !important;
        font-weight: 700 !important;
        box-shadow: var(--kp-shadow-primary) !important;
        transition: transform 0.16s ease, box-shadow 0.16s ease, background 0.16s ease !important;
    }}
    .stButton > button[kind="primary"] *,
    .stFormSubmitButton > button[kind="primary"] *,
    .stDownloadButton > button[kind="primary"] *,
    button[data-testid="stBaseButton-primary"] * {{
        color: #FFFFFF !important;
    }}
    .stButton > button[kind="primary"]:hover,
    .stFormSubmitButton > button[kind="primary"]:hover,
    .stDownloadButton > button[kind="primary"]:hover,
    button[data-testid="stBaseButton-primary"]:hover {{
        background: linear-gradient(135deg, #1E40AF 0%, #1D4ED8 100%) !important;
        transform: translateY(-1px);
    }}

    .stButton > button[kind="secondary"],
    .stDownloadButton > button[kind="secondary"],
    button[data-testid="stBaseButton-secondary"] {{
        background: var(--kp-surface) !important;
        color: var(--kp-text) !important;
        border: 1px solid var(--kp-border) !important;
        border-radius: 14px !important;
        font-weight: 600 !important;
        box-shadow: 0 2px 10px rgba(11, 42, 111, 0.04) !important;
        transition: border-color 0.16s ease, transform 0.16s ease !important;
    }}
    .stButton > button[kind="secondary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover {{
        border-color: var(--kp-primary) !important;
        color: var(--kp-primary) !important;
        transform: translateY(-1px);
    }}

    /* Segmented control peran Login (biru aktif) */
    [data-testid="stSegmentedControl"] button[aria-selected="true"],
    [data-testid="stSegmentedControl"] button[aria-checked="true"] {{
        background: var(--kp-primary) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }}
    [data-testid="stSegmentedControl"] button[aria-selected="true"] *,
    [data-testid="stSegmentedControl"] button[aria-checked="true"] * {{
        color: #FFFFFF !important;
    }}

    /* Tabs modern */
    [data-baseweb="tab-list"] {{
        gap: 8px;
    }}
    [data-baseweb="tab"] {{
        border-radius: 12px 12px 0 0 !important;
        font-weight: 600 !important;
        color: var(--kp-muted) !important;
    }}
    [data-baseweb="tab"][aria-selected="true"] {{
        color: var(--kp-primary) !important;
        font-weight: 700 !important;
    }}

    /* Sticky Navbar */
    .kp-nav-wrap {{
        position: sticky;
        top: 0.4rem;
        z-index: 999;
        background: var(--kp-surface-glass);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border: 1px solid var(--kp-border);
        border-radius: 20px;
        padding: 10px 18px;
        box-shadow: var(--kp-shadow);
        margin-bottom: 1.35rem;
    }}
    .kp-brand {{
        display: flex;
        align-items: center;
        gap: 11px;
        text-decoration: none !important;
    }}
    .kp-brand-title {{
        font-size: 1.12rem;
        font-weight: 800;
        color: var(--kp-text) !important;
        line-height: 1.1;
    }}
    .kp-brand-sub {{
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        color: var(--kp-orange) !important;
        text-transform: uppercase;
        margin-top: 2px;
    }}
    .kp-nav-links {{
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        flex-wrap: wrap;
    }}
    .kp-nav-link {{
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 0.9rem;
        font-weight: 600;
        color: var(--kp-text-body) !important;
        text-decoration: none !important;
        transition: background 0.15s ease, color 0.15s ease;
        white-space: nowrap;
    }}
    .kp-nav-link:hover, .kp-nav-link.active {{
        background: rgba(29, 78, 216, 0.10);
        color: var(--kp-primary) !important;
    }}

    /* Hero Section */
    .kp-pill-badge {{
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: var(--kp-surface);
        border: 1px solid var(--kp-border);
        border-radius: 999px;
        padding: 7px 15px;
        font-size: 0.85rem;
        font-weight: 700;
        color: var(--kp-text) !important;
        box-shadow: 0 4px 14px rgba(11, 42, 111, 0.06);
        margin-bottom: 18px;
    }}
    .kp-orange-dot {{
        width: 9px;
        height: 9px;
        border-radius: 50%;
        background: var(--kp-orange);
        display: inline-block;
        box-shadow: 0 0 0 4px rgba(249, 115, 22, 0.18);
    }}
    .kp-hero-h1 {{
        font-size: clamp(40px, 4.3vw, 64px) !important;
        line-height: 1.08 !important;
        font-weight: 800 !important;
        letter-spacing: -0.03em !important;
        color: var(--kp-text) !important;
        margin: 0 0 18px 0 !important;
    }}
    .kp-hero-gradient {{
        background: linear-gradient(90deg, #1D4ED8 0%, #7C3AED 45%, #F97316 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }}
    .kp-hero-dot-end {{
        color: var(--kp-orange) !important;
        -webkit-text-fill-color: var(--kp-orange) !important;
    }}
    .kp-hero-desc {{
        font-size: 1.05rem;
        line-height: 1.65;
        color: var(--kp-text-body) !important;
        max-width: 560px;
        margin-bottom: 22px;
    }}

    /* Avatar Bukti Sosial Jujur */
    .kp-social-proof {{
        display: flex;
        align-items: center;
        gap: 14px;
        margin-top: 22px;
        flex-wrap: wrap;
    }}
    .kp-avatars {{
        display: flex;
        align-items: center;
    }}
    .kp-avatar {{
        width: 34px;
        height: 34px;
        border-radius: 50%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        color: #FFFFFF !important;
        font-size: 0.74rem;
        font-weight: 800;
        border: 2px solid var(--kp-surface);
        margin-left: -9px;
        box-shadow: 0 3px 8px rgba(15, 23, 42, 0.14);
    }}
    .kp-avatar:first-child {{
        margin-left: 0;
    }}

    /* Kartu Standar, Fitur, Langkah & Animasi Melayang */
    .kp-card {{
        background: var(--kp-surface);
        border: 1px solid var(--kp-border);
        border-radius: var(--kp-radius-card);
        padding: 22px;
        box-shadow: var(--kp-shadow);
        height: 100%;
        transition: transform 0.2s ease, border-color 0.2s ease;
    }}
    .kp-card:hover {{
        transform: translateY(-3px);
        border-color: var(--kp-primary);
    }}
    .kp-icon-circle {{
        width: 46px;
        height: 46px;
        border-radius: 14px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        margin-bottom: 12px;
    }}
    .kp-section-kicker {{
        display: inline-flex;
        align-items: center;
        gap: 10px;
        font-size: 0.78rem;
        font-weight: 800;
        letter-spacing: 0.12em;
        color: var(--kp-orange) !important;
        text-transform: uppercase;
        margin-bottom: 6px;
    }}
    .kp-section-kicker::before {{
        content: "";
        display: inline-block;
        width: 24px;
        height: 2.5px;
        border-radius: 2px;
        background: var(--kp-orange);
    }}

    /* Hero Visual & Floating Cards */
    .kp-hero-visual {{
        position: relative;
        width: 100%;
        padding: 10px 4px;
    }}
    .kp-float-a {{
        animation: kpFloatA 4.2s ease-in-out infinite;
    }}
    .kp-float-b {{
        animation: kpFloatB 4.8s ease-in-out infinite;
    }}
    @keyframes kpFloatA {{
        0%, 100% {{ transform: translateY(0px); }}
        50% {{ transform: translateY(-7px); }}
    }}
    @keyframes kpFloatB {{
        0%, 100% {{ transform: translateY(0px); }}
        50% {{ transform: translateY(6px); }}
    }}

    /* Login Panel Kiri (Biru Gradasi Gelap) */
    .kp-login-hero {{
        background: linear-gradient(155deg, #071D52 0%, #0B2A6F 48%, #1D4ED8 100%);
        border-radius: var(--kp-radius-lg);
        padding: 36px 32px;
        color: #FFFFFF !important;
        box-shadow: 0 20px 45px rgba(11, 42, 111, 0.26);
        position: relative;
        overflow: hidden;
    }}
    .kp-login-hero * {{
        color: #FFFFFF !important;
    }}
    .kp-login-badge {{
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: rgba(255, 255, 255, 0.14);
        border: 1px solid rgba(255, 255, 255, 0.24);
        border-radius: 999px;
        padding: 6px 14px;
        font-size: 0.82rem;
        font-weight: 700;
        margin-bottom: 18px;
    }}
    .kp-login-point {{
        display: flex;
        align-items: flex-start;
        gap: 12px;
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 14px;
        padding: 12px 14px;
        margin-top: 12px;
    }}
    .kp-login-point-icon {{
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: rgba(251, 191, 36, 0.20);
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}

    /* Status Pill Badges (Selalu ikon + teks) */
    .kp-badge-ok, .kp-badge-warn, .kp-badge-crit {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        white-space: nowrap;
    }}
    .kp-badge-ok {{
        background: rgba(22, 163, 74, 0.15);
        color: #15803D !important;
        border: 1px solid rgba(22, 163, 74, 0.28);
    }}
    .kp-badge-warn {{
        background: rgba(249, 115, 22, 0.15);
        color: #C2410C !important;
        border: 1px solid rgba(249, 115, 22, 0.32);
    }}
    .kp-badge-crit {{
        background: rgba(220, 38, 38, 0.15);
        color: #DC2626 !important;
        border: 1px solid rgba(220, 38, 38, 0.30);
    }}

    /* KPI Card Grid */
    .kp-kpi-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
        gap: 14px;
        margin: 8px 0 14px 0;
    }}
    .kp-kpi-card {{
        background: var(--kp-surface);
        border: 1px solid var(--kp-border);
        border-radius: var(--kp-radius-card);
        padding: 16px 18px;
        box-shadow: var(--kp-shadow);
    }}

    /* Sidebar Profile Card */
    .kp-profile-card {{
        background: var(--kp-surface-soft);
        border: 1px solid var(--kp-border);
        border-radius: 16px;
        padding: 12px 14px;
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 10px;
    }}

    .kp-demo-banner {{
        background: linear-gradient(90deg, rgba(29, 78, 216, 0.12), rgba(249, 115, 22, 0.12));
        border-left: 4px solid var(--kp-orange);
        border-radius: 14px;
        padding: 11px 16px;
        margin-bottom: 16px;
        color: var(--kp-text) !important;
    }}

    /* Responsif di bawah 900px (Tablet & HP) */
    @media (max-width: 900px) {{
        [data-testid="stHorizontalBlock"] {{
            flex-direction: column !important;
            gap: 0.9rem !important;
        }}
        [data-testid="column"],
        [data-testid="stColumn"] {{
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }}
        .kp-nav-wrap {{
            padding: 10px 12px;
            border-radius: 16px;
        }}
        .kp-nav-links {{
            justify-content: flex-start;
            gap: 4px;
            overflow-x: auto;
            padding-top: 6px;
        }}
        .kp-nav-link {{
            padding: 5px 10px;
            font-size: 0.82rem;
        }}
        .kp-hero-h1 {{
            font-size: clamp(32px, 8.8vw, 44px) !important;
        }}
        .kp-login-hero {{
            padding: 24px 20px;
            border-radius: 18px;
        }}
        .kp-kpi-grid {{
            grid-template-columns: 1fr !important;
        }}
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)
