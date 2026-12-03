#!/usr/bin/env python3
import streamlit as st
import streamlit.components.v1 as components
import sys
import os
import io
import base64
import importlib
from datetime import datetime
from typing import Optional, Dict, List, Any
import pandas as pd
import qrcode

# Make the existing secure backend importable
sys.path.insert(0, os.path.dirname(__file__))
import secure_eticket
importlib.reload(secure_eticket)
from secure_eticket import (
    SecureETicketApp,
    ROLE_ATTENDEE,
    ROLE_GATE,
    ROLE_ADMIN,
    VALID_ROLES,
    check_password_rules,
)

# ---------------------------------------------------------------------------
# Page Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Secure E-Ticketing System",
    page_icon="🎟️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ---------------------------------------------------------------------------
# Session State Helpers
# ---------------------------------------------------------------------------
def get_app() -> SecureETicketApp:
    if "app" not in st.session_state:
        st.session_state.app = SecureETicketApp()
    return st.session_state.app

def is_logged_in() -> bool:
    return st.session_state.get("logged_in", False)

def current_user() -> Optional[Dict[str, Any]]:
    return st.session_state.get("user")

def do_login(username: str, password: str) -> bool:
    app = get_app()
    if app.login(username, password) and app.current_user:
        st.session_state.logged_in = True
        st.session_state.user = dict(app.current_user)
        return True
    return False

def do_logout():
    app = get_app()
    app.logout()
    st.session_state.logged_in = False
    st.session_state.user = None
    st.session_state.pop("last_ticket", None)
    st.session_state.pop("viewing_ticket", None)

def generate_qr_base64(token_str: str) -> str:
    """Generate a high-contrast QR code image as a base64 data URI."""
    try:
        qr = qrcode.QRCode(version=1, box_size=6, border=2)
        qr.add_data(token_str)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
        buffer = io.BytesIO()
        img.save(buffer, "PNG")  # type: ignore
        b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"
    except Exception:
        return ""

# Initialize gate scan history in session state
if "scan_history" not in st.session_state:
    st.session_state.scan_history = []

# ---------------------------------------------------------------------------
# Custom CSS Styling
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap');

    :root {
        --navy: #003366; --steel: #336699; --sky: #6699CC; --ice: #99CCFF; --aqua: #CCFFFF;
        --bg-soft: #F4FAFF; --surface: #FFFFFF; --border: #BFDFFF;
        --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        --font-mono: 'JetBrains Mono', Consolas, monospace;
    }

    body, .stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, [data-testid="stMarkdownContainer"] {
        font-family: var(--font-sans);
    }
    code, pre, .ticket-token-box { font-family: var(--font-mono) !important; }

    .stApp { background-color: var(--bg-soft); color: var(--navy); }
    .stApp h1, .stApp h2, .stApp h3, .stApp h4 {
        color: var(--navy); font-family: var(--font-sans);
        letter-spacing: -0.015em; font-weight: 700;
    }

    /* Sidebar (compact width, full-width text, left-aligned footer, preserve Material Symbols) */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #003366 0%, #336699 100%);
        min-width: 250px !important; max-width: 250px !important;
    }
    [data-testid="stSidebarHeader"] {
        display: flex !important; justify-content: flex-end !important; align-items: center !important;
        padding: 0.65rem 0.75rem 0.15rem !important; height: auto !important;
    }
    [data-testid="stSidebarHeader"] button,
    [data-testid="stSidebarCollapseButton"] button {
        width: 36px !important; height: 36px !important; min-width: 36px !important;
        background: rgba(204,255,255,0.22) !important; border: 1.5px solid #99CCFF !important;
        border-radius: 9px !important; box-shadow: 0 2px 10px rgba(0,20,45,0.28) !important;
        display: flex !important; align-items: center !important; justify-content: center !important;
    }
    [data-testid="stSidebarHeader"] button:hover,
    [data-testid="stSidebarCollapseButton"] button:hover {
        background: rgba(204,255,255,0.38) !important; border-color: #CCFFFF !important;
    }
    [data-testid="stSidebarHeader"] [data-testid="stIconMaterial"],
    [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {
        font-size: 1.35rem !important; color: #FFFFFF !important; opacity: 1 !important;
    }
    [data-testid="stSidebarContent"] { padding: 0 !important; }
    [data-testid="stSidebarUserContent"] {
        min-height: calc(100vh - 3.6rem); width: 100% !important;
        display: flex; flex-direction: column;
        padding: 0.2rem 0.85rem 1rem !important;
    }
    [data-testid="stSidebarUserContent"] > div { flex: 1; width: 100% !important; display: flex; flex-direction: column; }
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
        flex: 1; width: 100% !important; display: flex; flex-direction: column;
        align-items: stretch !important;
    }
    [data-testid="stSidebar"] [data-testid="stElementContainer"],
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
        width: 100% !important; text-align: left !important;
    }
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] > div:last-child {
        margin-top: auto !important; padding-top: 0.4rem; width: 100% !important; text-align: left !important;
    }
    [data-testid="stSidebar"] *:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded) {
        color: #F0F9FF !important;
    }
    [data-testid="stSidebar"] [data-testid="stIconMaterial"],
    [data-testid="stSidebar"] .material-symbols-rounded { color: #F0F9FF !important; }
    [data-testid="stSidebar"] hr {
        border: none !important; border-top: 1px solid rgba(153,204,255,0.32) !important;
        margin: 0.85rem 0 !important;
    }
    [data-testid="stSidebar"] code {
        background: rgba(204,255,255,0.16) !important; color: #CCFFFF !important;
        border: 1px solid rgba(153,204,255,0.3) !important; border-radius: 4px;
        padding: 0.1rem 0.35rem; font-family: var(--font-mono) !important;
    }
    .sidebar-welcome {
        background: rgba(204,255,255,0.12); border: 1px solid rgba(153,204,255,0.38);
        border-radius: 10px; padding: 0.85rem 0.95rem; font-size: 0.86rem; line-height: 1.48; color: #F0F9FF;
    }

    /* Tabs & Progress & Inputs */
    .stTabs [data-baseweb="tab-list"] { gap: 0.35rem; border-bottom: 1px solid var(--border) !important; }
    .stTabs [data-baseweb="tab"] {
        color: var(--steel) !important; font-weight: 600 !important; font-size: 0.92rem !important;
        padding: 0.5rem 0.95rem !important; border-radius: 8px 8px 0 0 !important;
        border-bottom: 3px solid transparent !important;
    }
    .stTabs [data-baseweb="tab"]:hover { color: var(--navy) !important; background: rgba(204,255,255,0.4) !important; }
    .stTabs [data-baseweb="tab"][aria-selected="true"] {
        color: var(--navy) !important; font-weight: 700 !important;
        background: rgba(153,204,255,0.22) !important; border-bottom: 3px solid var(--navy) !important;
    }
    [data-baseweb="tab-highlight"], [data-baseweb="tab-border"] { display: none !important; }
    [data-testid="stProgress"] > div > div > div > div { background: linear-gradient(90deg, #003366, #336699, #6699CC) !important; }
    [data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within, [data-baseweb="select"] > div:focus-within {
        border-color: var(--steel) !important; box-shadow: 0 0 0 1px var(--steel) !important;
    }

    /* Buttons (main canvas + sidebar override) */
    [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"],
    [data-testid="stFormSubmitButton"] button, button[kind="primary"], button[kind="primaryFormSubmit"] {
        background: linear-gradient(135deg, #003366 0%, #336699 100%) !important; color: #FFFFFF !important;
        border: 1px solid #003366 !important; border-radius: 8px !important; font-weight: 600 !important;
        font-size: 0.92rem !important; padding: 0.55rem 1.2rem !important; transition: filter 0.15s, box-shadow 0.15s !important;
    }
    [data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover,
    [data-testid="stFormSubmitButton"] button:hover, button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover {
        filter: brightness(1.12); box-shadow: 0 4px 14px rgba(0,51,102,0.28) !important;
    }
    .stApp [data-testid="stBaseButton-secondary"], .stApp button[kind="secondary"] {
        background: #FFFFFF !important; color: var(--navy) !important; border: 1px solid var(--ice) !important;
        border-radius: 8px !important; font-weight: 600 !important; font-size: 0.92rem !important;
    }
    .stApp [data-testid="stBaseButton-secondary"]:hover, .stApp button[kind="secondary"]:hover {
        background: #E6F4FF !important; border-color: var(--steel) !important;
    }
    [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"],
    [data-testid="stSidebar"] button[kind="secondary"],
    [data-testid="stSidebar"] button {
        background: rgba(204,255,255,0.16) !important; border: 1.5px solid rgba(153,204,255,0.5) !important;
        color: #FFFFFF !important; border-radius: 8px !important; font-weight: 600 !important;
    }
    [data-testid="stSidebar"] button * { color: #FFFFFF !important; }
    [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover,
    [data-testid="stSidebar"] button[kind="secondary"]:hover,
    [data-testid="stSidebar"] button:hover {
        background: rgba(204,255,255,0.28) !important; border-color: #CCFFFF !important;
    }

    /* Cards & Containers */
    [data-testid="stVerticalBlockBorderWrapper"] { background: var(--surface); border-color: var(--border) !important; border-radius: 12px !important; }
    .hero-container {
        background: radial-gradient(circle at 88% 20%, rgba(204,255,255,0.22), transparent 42%),
                    radial-gradient(circle at 12% 85%, rgba(153,204,255,0.20), transparent 45%),
                    linear-gradient(135deg, #003366 0%, #336699 65%, #4A7FB3 100%);
        border: 1px solid rgba(153,204,255,0.35); border-radius: 16px;
        padding: 1.55rem 1.9rem; margin-bottom: 1.25rem;
        box-shadow: 0 12px 28px -8px rgba(0,51,102,0.32); color: #FFFFFF;
    }
    .hero-eyebrow {
        display: inline-flex; align-items: center; gap: 0.4rem;
        font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em;
        color: #CCFFFF; background: rgba(204,255,255,0.14); border: 1px solid rgba(153,204,255,0.45);
        padding: 0.2rem 0.65rem; border-radius: 999px; margin-bottom: 0.5rem;
    }
    .hero-eyebrow::before {
        content: ""; width: 7px; height: 7px; border-radius: 50%;
        background: #CCFFFF; box-shadow: 0 0 8px #CCFFFF; animation: pulseDot 2s ease-in-out infinite;
    }
    .hero-title {
        font-size: 2rem; font-weight: 800; letter-spacing: -0.025em; margin-bottom: 0.25rem;
        background: linear-gradient(90deg, #FFFFFF 0%, #CCFFFF 65%, #99CCFF 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }
    .hero-subtitle {
        font-size: 0.96rem; font-weight: 500; color: #BAE6FD; margin-bottom: 0.95rem;
        line-height: 1.7; animation: heroFadeSlide 0.7s ease-out both;
    }
    .anim-phrase {
        display: inline-block; padding: 0.08rem 0.45rem; border-radius: 6px;
        border-bottom: 2px solid transparent; transition: all 0.4s ease;
    }
    .ap-1 { animation: phraseGlow 6s ease-in-out infinite 0s; }
    .ap-2 { animation: phraseGlow 6s ease-in-out infinite 2s; }
    .ap-3 { animation: phraseGlow 6s ease-in-out infinite 4s; }
    @keyframes phraseGlow {
        0%, 100% { color: #BAE6FD; background: transparent; border-bottom-color: transparent; transform: translateY(0); }
        10%, 28% { color: #FFFFFF; background: rgba(204,255,255,0.20); border-bottom-color: #CCFFFF; transform: translateY(-1px); text-shadow: 0 0 12px rgba(204,255,255,0.55); }
        38%      { color: #BAE6FD; background: transparent; border-bottom-color: transparent; transform: translateY(0); }
    }
    @keyframes heroFadeSlide { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }
    @keyframes pulseDot { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.45; transform: scale(0.75); } }
    .sb-divider { border-top: 1px solid rgba(153,204,255,0.24); margin: 0.55rem 0; }
    .sidebar-footer {
        background: rgba(0,20,45,0.30); border: 1px solid rgba(153,204,255,0.22);
        border-radius: 10px; padding: 0.55rem 0.75rem; margin-top: 0.45rem;
        font-size: 0.71rem; line-height: 1.45; color: #E0F2FE !important;
    }
    .sidebar-footer b { color: #CCFFFF !important; }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
        box-shadow: 0 2px 8px rgba(0,51,102,0.04);
    }
    .sidebar-brand {
        display: flex; align-items: center; gap: 0.6rem;
        background: linear-gradient(135deg, rgba(204,255,255,0.16) 0%, rgba(153,204,255,0.08) 100%);
        border: 1px solid rgba(153,204,255,0.45); border-radius: 11px;
        padding: 0.55rem 0.7rem; margin-bottom: 0.15rem;
        box-shadow: 0 4px 14px rgba(0,20,45,0.22);
    }
    .sidebar-brand-icon {
        width: 32px; height: 32px; border-radius: 8px; flex-shrink: 0;
        background: linear-gradient(135deg, #CCFFFF, #99CCFF); color: #003366 !important;
        display: flex; align-items: center; justify-content: center; font-size: 1rem;
        box-shadow: 0 2px 8px rgba(153,204,255,0.35);
    }
    .sidebar-brand-title { font-size: 0.94rem; font-weight: 800; color: #FFFFFF !important; line-height: 1.15; letter-spacing: -0.01em; }
    .sidebar-brand-sub { font-size: 0.68rem; color: #99CCFF !important; font-weight: 500; margin-top: 0.1rem; }
    .arch-list { display: flex; flex-direction: column; gap: 0.52rem; margin-top: 0.45rem; }
    .arch-group { display: flex; flex-direction: column; gap: 0.08rem; }
    .arch-head {
        font-size: 0.86rem; font-weight: 700; line-height: 1.25;
        color: #FFFFFF !important; display: flex; align-items: center; gap: 0.45rem;
    }
    .arch-sub {
        font-size: 0.75rem; font-weight: 400; line-height: 1.3;
        color: #BAE6FD !important; padding-left: 1.05rem;
    }
    .arch-dot { width: 7px; height: 7px; border-radius: 50%; background: #5EEAD4; flex-shrink: 0; box-shadow: 0 0 6px rgba(94,234,212,0.65); }
    .sec-badge {
        display: inline-flex; align-items: center; gap: 0.35rem;
        padding: 0.3rem 0.7rem; border-radius: 9999px;
        font-size: 0.77rem; font-weight: 600; margin: 0 0.45rem 0.3rem 0;
    }
    .badge-primary { background: #E6F4FF; color: #003366; border: 1px solid #99CCFF; }
    .badge-success { background: #E6FFFA; color: #004D4D; border: 1px solid #99E6E6; }
    .badge-warning { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; }
    .badge-danger  { background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5; }
    .hero-container .badge-primary, .hero-container .badge-success, .hero-container .badge-warning {
        background: rgba(204,255,255,0.16); color: #CCFFFF; border-color: rgba(153,204,255,0.45);
    }
    .pillar-card {
        background: var(--surface); border: 1px solid var(--border); border-top: 3px solid var(--accent, var(--steel));
        border-radius: 12px; padding: 1rem 1.05rem; min-height: 112px; height: 100%;
        box-shadow: 0 2px 8px rgba(0,51,102,0.05); transition: transform 0.2s, box-shadow 0.2s;
    }
    .pillar-card:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(0,51,102,0.12); }
    .pillar-title { font-size: 0.95rem; font-weight: 700; color: var(--navy); margin-bottom: 0.3rem; }
    .pillar-desc { font-size: 0.83rem; color: var(--steel); line-height: 1.48; }
    .showcase-card {
        background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--steel);
        border-radius: 12px; padding: 1rem 1.15rem; margin-bottom: 0.85rem;
        box-shadow: 0 2px 8px rgba(0,51,102,0.05);
    }
    .ticket-container {
        background: linear-gradient(135deg, #003366 0%, #336699 100%);
        border: 1.5px solid #99CCFF; border-radius: 16px; padding: 1.6rem;
        box-shadow: 0 14px 28px -6px rgba(0,51,102,0.32); margin: 1.2rem 0; color: #FFFFFF;
    }
    .ticket-header {
        border-bottom: 2px dashed rgba(204,255,255,0.35); padding-bottom: 1rem; margin-bottom: 1rem;
        display: flex; justify-content: space-between; align-items: center;
    }
    .ticket-event-title { font-size: 1.45rem; font-weight: 800; color: #FFFFFF; margin-bottom: 0.25rem; }
    .ticket-token-box {
        background: #002244; border: 1px solid #6699CC; border-radius: 8px;
        padding: 0.75rem 1rem; font-size: 0.86rem; color: #CCFFFF; word-break: break-all; margin-top: 0.5rem;
    }
    .user-profile-card {
        background: rgba(255,255,255,0.10); border: 1px solid rgba(153,204,255,0.35);
        border-radius: 10px; padding: 1rem; margin-bottom: 1rem; color: #FFFFFF;
    }
    .user-avatar {
        width: 44px; height: 44px; border-radius: 50%;
        background: linear-gradient(135deg, #6699CC, #99CCFF); color: #003366 !important;
        display: flex; align-items: center; justify-content: center;
        font-weight: 800; font-size: 1.1rem; margin-bottom: 0.5rem;
    }
    .result-granted { background: #ECFDF5; border: 1.5px solid #10B981; border-left: 5px solid #059669; border-radius: 12px; padding: 1.15rem 1.4rem; margin: 1rem 0; color: #064E3B; }
    .result-denied  { background: #FEF2F2; border: 1.5px solid #EF4444; border-left: 5px solid #DC2626; border-radius: 12px; padding: 1.15rem 1.4rem; margin: 1rem 0; color: #7F1D1D; }
    [data-testid="stMetric"] {
        background: var(--surface); border: 1px solid var(--border);
        border-radius: 12px; padding: 0.85rem 1rem; box-shadow: 0 2px 6px rgba(0,51,102,0.05);
    }
    [data-testid="stMetricLabel"] { font-weight: 600; color: var(--steel); }
    [data-testid="stMetricValue"] { color: var(--navy); font-weight: 800; }
    .pw-checklist {
        display: flex; flex-direction: column; gap: 0.3rem;
        background: var(--bg-soft); border: 1px solid var(--border);
        border-radius: 10px; padding: 0.7rem 0.9rem; margin: 0.35rem 0 0.5rem; font-size: 0.84rem; line-height: 1.45;
    }
    .pw-rule-item { display: block; }
    .auth-switch-text {
        background: #E6F4FF; border-left: 3px solid var(--navy);
        border-radius: 6px; padding: 0.5rem 0.75rem; min-height: 38px;
        display: flex; align-items: center; color: var(--navy); font-weight: 600; font-size: 0.88rem;
    }
    [class*="st-key-goto_"] button {
        background: #CCFFFF !important; color: #003366 !important; border: 1.5px solid #336699 !important;
        border-radius: 8px !important; font-weight: 700 !important;
        box-shadow: 0 2px 8px rgba(0,51,102,0.12) !important; transition: background 0.15s, transform 0.15s !important;
    }
    [class*="st-key-goto_"] button:hover { background: #99CCFF !important; transform: translateY(-1px); }
    .booking-meta { font-size: 0.85rem; color: var(--steel); margin: 0.2rem 0 0.5rem; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Component: Modern Header / Hero
# ---------------------------------------------------------------------------
def render_header(title: str, subtitle: str, role_badge: Optional[str] = None, eyebrow: str = "CRYPTOGRAPHICALLY VERIFIED EVENT PLATFORM"):
    badge_html = f'<span class="sec-badge badge-primary">{role_badge}</span>' if role_badge else ""
    st.markdown(f"""
    <div class="hero-container">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 0.75rem;">
            <div>
                <span class="hero-eyebrow">{eyebrow}</span>
                <div class="hero-title">{title}</div>
                <div class="hero-subtitle">{subtitle}</div>
            </div>
            <div>{badge_html}</div>
        </div>
        <div>
            <span class="sec-badge badge-success">🛡️ PBKDF2 Password Hashing</span>
            <span class="sec-badge badge-primary">🔐 HMAC-SHA256 Ticket Signing</span>
            <span class="sec-badge badge-warning">⚡ Atomic Single-Use Redemption</span>
            <span class="sec-badge badge-primary">🛑 ACID Seat Protection</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

def _render_gate_result(ok: bool, msg: str, info: Optional[Dict[str, Any]] = None):
    if ok:
        attendee = info["attendee_name"] if info else "Verified Attendee"
        event = info["event_title"] if info else "General Admission"
        seats = info["seats"] if info else "1"
        st.markdown(f"""
        <div class="result-granted">
            <div style="font-size: 1.2rem; font-weight: 800; color: #059669; margin-bottom: 0.35rem;">✓ ENTRY GRANTED – TICKET REDEEMED</div>
            <div style="font-size: 0.96rem; color: #064E3B;"><b>Attendee:</b> {attendee} &nbsp;•&nbsp; <b>Event:</b> {event} &nbsp;•&nbsp; <b>Seats:</b> {seats}</div>
            <div style="font-size: 0.84rem; color: #047857; margin-top: 0.35rem;">{msg} | Single-use status updated atomically.</div>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="result-denied">
            <div style="font-size: 1.2rem; font-weight: 800; color: #DC2626; margin-bottom: 0.35rem;">✗ ENTRY DENIED – SECURITY ALERT</div>
            <div style="font-size: 0.96rem; color: #7F1D1D;"><b>Reason:</b> {msg}</div>
            <div style="font-size: 0.84rem; color: #991B1B; margin-top: 0.35rem;">Security incident logged to system audit trail.</div>
        </div>""", unsafe_allow_html=True)


def _render_auth_switch(prompt: str, btn_label: str, key: str, target_mode: str):
    sw_l, sw_r = st.columns([1.6, 1], vertical_alignment="center")
    sw_l.markdown(f'<div class="auth-switch-text">{prompt}</div>', unsafe_allow_html=True)
    if sw_r.button(btn_label, key=key, use_container_width=True):
        st.session_state.auth_mode = target_mode
        st.rerun()

def _render_live_pw_checker(password: str):
    labels = {
        "length": "At least 8 characters",
        "capital": "Capital letter (A-Z)",
        "small": "Small letter (a-z)",
        "number": "Number (0-9)",
        "sign": "Special character (@, #, !, $)",
    }
    rules = check_password_rules(password)
    has_pw = bool(password)
    items = "".join(
        f"<div id='pw-rule-{k}' class='pw-rule-item' style='color:{'#16a34a' if rules[k] else ('#dc2626' if has_pw else '#64748b')};font-weight:{'600' if rules[k] else '400'};'>"
        f"{'✓' if rules[k] else ('✗' if has_pw else '○')} {lbl}</div>"
        for k, lbl in labels.items()
    )
    st.markdown(f'<div class="pw-checklist">{items}</div><span id="pw-strength-badge" class="sec-badge" style="display:none;margin-bottom:0.6rem;"></span>', unsafe_allow_html=True)
    components.html("""<script>
    (function(){
        const doc=window.parent.document, labels={length:"At least 8 characters",capital:"Capital letter (A-Z)",small:"Small letter (a-z)",number:"Number (0-9)",sign:"Special character (@, #, !, $)"};
        const badges=[[5,"✓ Strong password","rgba(16,185,129,0.15)","#059669","rgba(16,185,129,0.35)"],[3,"Medium","rgba(245,158,11,0.15)","#D97706","rgba(245,158,11,0.35)"],[0,"Weak","rgba(239,68,68,0.15)","#DC2626","rgba(239,68,68,0.35)"]];
        function attach(){
            const inp=doc.querySelector('input[type="password"][placeholder="Create a strong password"]');
            if(!inp||inp.dataset.pwBound)return; inp.dataset.pwBound="1";
            function upd(){
                const v=inp.value||"", r={length:v.length>=8,capital:/[A-Z]/.test(v),small:/[a-z]/.test(v),number:/[0-9]/.test(v),sign:/[^A-Za-z0-9\\s]/.test(v)};
                let okCount=0;
                for(const[k,ok]of Object.entries(r)){ if(ok)okCount++; const el=doc.getElementById("pw-rule-"+k); if(el){ el.style.color=ok?"#16a34a":(v?"#dc2626":"#64748b"); el.style.fontWeight=ok?"600":"400"; el.textContent=(ok?"✓ ":(v?"✗ ":"○ "))+labels[k]; } }
                const b=doc.getElementById("pw-strength-badge"); if(!b)return;
                if(!v){ b.style.display="none"; return; }
                const[,txt,bg,col,brd]=badges.find(([m])=>okCount>=m);
                b.style.cssText=`display:inline-flex;margin-bottom:0.6rem;background:${bg};color:${col};border:1px solid ${brd};`;
                b.textContent=okCount===5?txt:`${txt} — missing ${5-okCount} rule(s)`;
            }
            inp.addEventListener("input",upd); upd();
        }
        attach(); new MutationObserver(attach).observe(doc.body,{childList:true,subtree:true});
    })();
    </script>""", height=0)

# ---------------------------------------------------------------------------
# View: Login Page
# ---------------------------------------------------------------------------
def _render_admin_table(
    title: str,
    df: pd.DataFrame,
    default_cols: List[str],
    col_config: Dict[str, Any],
    key_prefix: str,
):
    """Render an auto-sized dataframe with user controls for columns, rows, density, and height."""
    hdr_l, hdr_r = st.columns([3, 1.3], vertical_alignment="center")
    hdr_l.markdown(f"#### {title} ({len(df)})")
    with hdr_r:
        with st.popover("⚙️ Table View", use_container_width=True):
            cols = st.multiselect(
                "Visible columns",
                options=list(df.columns),
                default=[c for c in default_cols if c in df.columns],
                key=f"{key_prefix}_cols",
            )
            density = st.radio(
                "Row spacing",
                ["Compact", "Normal", "Comfortable"],
                index=1,
                horizontal=True,
                key=f"{key_prefix}_density",
            )
            size_mode = st.radio(
                "Table height",
                ["Auto", "Custom"],
                index=0,
                horizontal=True,
                key=f"{key_prefix}_hmode",
            )
            custom_h = st.slider(
                "Height (px)", 160, 700, 340, 20,
                disabled=(size_mode == "Auto"),
                key=f"{key_prefix}_height",
            )
            max_rows = st.slider(
                "Max rows displayed",
                min_value=1,
                max_value=max(1, len(df)),
                value=len(df),
                key=f"{key_prefix}_rows",
            )

    chosen_cols = cols or default_cols
    row_px = {"Compact": 32, "Normal": 40, "Comfortable": 48}[density]
    tbl_h: Any = "auto" if size_mode == "Auto" else custom_h
    st.dataframe(
        df.head(max_rows)[chosen_cols],
        column_config={k: v for k, v in col_config.items() if k in chosen_cols},
        width="stretch",
        height=tbl_h,
        hide_index=True,
        row_height=row_px,
    )

def page_login():
    render_header(
        title="🎟️ Secure Online Event Booking & E-Ticketing",
        subtitle="Tamper-proof seat reservations, signed QR admission passes & atomic single-use gate verification",
    )

    pillars = [
        ("#003366", "🛡️ Authentication", "Salted PBKDF2-HMAC-SHA256 (260k rounds) protects accounts from offline cracking."),
        ("#336699", "🔏 Ticket Integrity", "HMAC-SHA256 signatures prevent ticket forgery or token tampering."),
        ("#6699CC", "⚡ Anti-Replay Gate", "Atomic database redemption blocks duplicate or replayed tickets."),
        ("#003366", "🛑 Seat Integrity", "Transactional booking locks guarantee zero overbooking under load."),
    ]
    for col, (accent, p_title, p_desc) in zip(st.columns(4), pillars):
        col.markdown(
            f'<div class="pillar-card" style="--accent:{accent};"><div class="pillar-title">{p_title}</div><div class="pillar-desc">{p_desc}</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    login_col, quick_col = st.columns([1.1, 1.3], gap="large")

    with login_col:
        st.session_state.setdefault("auth_mode", "signin")
        if "signup_success" in st.session_state:
            st.success(st.session_state.pop("signup_success"))

        if st.session_state.auth_mode == "signin":
            st.markdown("### 🔐 Account Sign In")
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input("Username", placeholder="rashid, hamza, admin...")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                if st.form_submit_button("Sign In", type="primary", use_container_width=True):
                    if not username.strip() or not password:
                        st.error("Please provide both username and password.")
                    elif do_login(username.strip(), password):
                        st.success(f"Welcome back, {st.session_state.user['full_name']}!")
                        st.rerun()
                    else:
                        st.error("Invalid credentials. Login attempt logged in audit trail.")
            _render_auth_switch("Don't have an attendee account?", "Sign Up →", "goto_signup", "signup")
        else:
            st.markdown("### 📝 Create Attendee Account")
            with st.container(border=True):
                su_name = st.text_input("Full Name", placeholder="e.g. Sara Ali", key="su_name")
                su_email = st.text_input("Email", placeholder=" sara@example.com", key="su_email")
                su_username = st.text_input("Username", placeholder="sara_ali", key="su_username")
                su_password = st.text_input("Password", type="password", placeholder="Create a strong password", key="su_password")
                su_confirm = st.text_input("Confirm Password", type="password", placeholder="Re-enter your password", key="su_confirm")
                _render_live_pw_checker(su_password or "")
                if st.button("Create Account", type="primary", use_container_width=True, key="su_submit"):
                    if su_password != su_confirm:
                        st.error("Passwords do not match.")
                    else:
                        ok, msg = get_app().signup(su_username, su_password, su_name, su_email)
                        if ok:
                            st.session_state.signup_success = msg
                            st.session_state.auth_mode = "signin"
                            st.rerun()
                        else:
                            st.error(msg)
            _render_auth_switch("Already have an account?", "← Sign In", "goto_signin", "signin")

    with quick_col:
        st.markdown("### 🚀 Live Events")
        events = get_app().list_events()[:4]
        ev_cols = st.columns(2, gap="small")
        for idx, ev in enumerate(events):
            left = ev["seats_left"]
            badge_cls = "badge-success" if left > 0 else "badge-danger"
            badge_txt = "OPEN" if left > 0 else "FULL"
            with ev_cols[idx % 2]:
                st.markdown(f"""
                <div class="showcase-card" style="padding:0.7rem 0.85rem;margin-bottom:0.55rem;min-height:84px;">
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.4rem;">
                        <b style="font-size:0.86rem;color:#003366;line-height:1.25;">{ev['title']}</b>
                        <span class="sec-badge {badge_cls}" style="margin:0;font-size:0.65rem;padding:0.15rem 0.45rem;flex-shrink:0;">{badge_txt}</span>
                    </div>
                    <div style="font-size:0.76rem;color:#336699;margin-top:0.35rem;">
                        📅 {ev.get('event_date') or 'TBA'} &nbsp;•&nbsp; 🎟️ <b>{left}</b>/{ev['capacity']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with st.expander("🔑 One-Click Demo Access (Click to expand)", expanded=False):
            st.caption("Select a pre-seeded demo role to sign in for evaluation:")
            demo_accounts = [
                ("👑 Admin", "admin", "Admin@123"),
                ("👤 Attendee (Rashid)", "rashid", "Pass@123"),
                ("🚪 Gate Staff", "gate1", "Gate@123"),
                ("👤 Attendee (Hamza)", "hamza", "Pass@123"),
            ]
            q_cols = st.columns(2)
            for idx, (label, u, pw) in enumerate(demo_accounts):
                with q_cols[idx % 2]:
                    if idx >= 2:
                        st.write("")
                    if st.button(label, key=f"demo_{u}", use_container_width=True) and do_login(u, pw):
                        st.rerun()

            st.write("")
            if st.toggle("Show demo credentials", value=False, key="reveal_demo_creds"):
                st.markdown("""
| Username | Password | Role |
| :--- | :--- | :--- |
| `admin` | `Admin@123` | Administrator |
| `gate1` | `Gate@123` | Gate Staff |
| `rashid` | `Pass@123` | Attendee |
| `hamza` | `Pass@123` | Attendee |
                """)

        with st.expander("ℹ️ Roles & Privilege Boundaries Guide", expanded=False):
            st.markdown("""
            | Role | Target Identity | Granted Capabilities | Security Enforcements |
            | :--- | :--- | :--- | :--- |
            | **`admin`** | System Administrator | Event creation, user provisioning, full booking audits, forensic logs | Multi-role mediation |
            | **`gate_staff`** | Gate Check-in Officer | Ticket validation & single-use redemption, event occupancy statistics | No access to booking edits or audit logs |
            | **`attendee`** | Event Goer | Browse events, purchase seats, generate signed tickets for owned bookings | Strict ownership checks (IDOR prevention) |
            """)


# ---------------------------------------------------------------------------
# View: Attendee Dashboard
# ---------------------------------------------------------------------------
def page_attendee():
    app = get_app()
    user = current_user()
    if not user:
        st.error("Please sign in.")
        return

    render_header(
        title=f"Welcome, {user['full_name']} 👋",
        subtitle="Browse events, reserve seats, and manage your cryptographically signed e-tickets.",
        role_badge="ROLE: ATTENDEE"
    )

    if "attendee_flash" in st.session_state:
        st.success(st.session_state.pop("attendee_flash"))

    tab1, tab2, tab3 = st.tabs([
        "📅 Available Events & Booking",
        "🎫 My Bookings & E-Tickets",
        "🛡️ Ticket Protection"
    ])

    my_all_bookings = app.my_bookings()
    bookings_by_event: Dict[int, List[Dict[str, Any]]] = {}
    for bk in my_all_bookings:
        bookings_by_event.setdefault(bk["event_id"], []).append(bk)

    status_meta = {
        "active": ("🟢 ACTIVE", "badge-success"),
        "used": ("🔵 USED", "badge-primary"),
        "expired": ("🔴 EXPIRED", "badge-danger"),
        "not_generated": ("🟡 NOT GENERATED", "badge-warning"),
        "cancelled": ("⚫ CANCELLED", "badge-danger"),
    }

    # ---- Tab 1: Available Events & Booking ----
    with tab1:
        st.subheader("Upcoming Events")
        events = app.list_events()

        if not events:
            st.info("No active events currently available for booking.")
        else:
            for e in events:
                capacity = e["capacity"]
                left = e["seats_left"]
                booked = capacity - left
                pct = int((booked / capacity) * 100) if capacity > 0 else 0
                owned = bookings_by_event.get(e["id"], [])
                owned_active = sum(1 for x in owned if x.get("ticket_status") in ("active", "not_generated"))
                owned_used = sum(1 for x in owned if x.get("ticket_status") == "used")
                owned_exp = sum(1 for x in owned if x.get("ticket_status") == "expired")

                status_badge = '<span class="sec-badge badge-success">Available</span>' if left > 10 else (
                    '<span class="sec-badge badge-warning">Filling Fast</span>' if left > 0 else
                    '<span class="sec-badge badge-danger">Sold Out</span>'
                )
                owned_parts = []
                if owned_active:
                    owned_parts.append(f"{owned_active} Active")
                if owned_used:
                    owned_parts.append(f"{owned_used} Used")
                if owned_exp:
                    owned_parts.append(f"{owned_exp} Expired")
                owned_summary = ", ".join(owned_parts)

                with st.container(border=True):
                    col_info, col_book = st.columns([2.5, 1.2], gap="medium")

                    with col_info:
                        owned_badge = (
                            f' <span class="sec-badge badge-primary">🎟️ You hold {len(owned)} ticket(s)</span>'
                            if owned else ""
                        )
                        st.markdown(f"### {e['title']} {status_badge}{owned_badge}", unsafe_allow_html=True)
                        st.write(e.get("description") or "No description provided.")
                        st.caption(f"📅 **Date:** {e.get('event_date') or 'TBA'}  •  🎟️ **Capacity:** {capacity} total seats")

                        st.progress(pct / 100)
                        st.caption(f"**{left}** seats remaining ({booked}/{capacity} booked)")

                    with col_book:
                        st.markdown("#### Reserve Your Seat")
                        if owned:
                            st.info(f"You already have **{len(owned)}** ticket(s) for this event ({owned_summary}).")
                        if left > 0:
                            seats = 1
                            st.caption("One booking creates one individually signed, single-use ticket.")
                            if st.button("Confirm Booking", key=f"book_btn_{e['id']}", type="primary", use_container_width=True):
                                ok, msg, bid = app.book_seats(e["id"], seats)
                                if ok:
                                    st.session_state.attendee_flash = f"🎉 {msg} Open 'My Bookings & E-Tickets' to view your pass."
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg}")
                        else:
                            st.warning("Event is completely sold out.")

    # ---- Tab 2: My Bookings & E-Tickets ----
    with tab2:
        st.subheader("My Reservations & Digital Tickets")
        bookings = my_all_bookings

        if not bookings:
            st.info("You haven't made any bookings yet. Head over to the 'Available Events' tab to book seats!")
        else:
            b_col, ticket_col = st.columns([1.2, 1.5], gap="large")

            with b_col:
                st.markdown("#### Tickets Grouped by Event")
                for eid, grp_items in bookings_by_event.items():
                    ev_title = grp_items[0]["title"]
                    ev_date = grp_items[0].get("event_date") or "TBA"
                    counts = {
                        "active": sum(1 for x in grp_items if x.get("ticket_status") == "active"),
                        "not_generated": sum(1 for x in grp_items if x.get("ticket_status") == "not_generated"),
                        "used": sum(1 for x in grp_items if x.get("ticket_status") == "used"),
                        "expired": sum(1 for x in grp_items if x.get("ticket_status") == "expired"),
                    }
                    summary_bits = [
                        f"{counts['active']} Active" if counts["active"] else "",
                        f"{counts['not_generated']} Ready" if counts["not_generated"] else "",
                        f"{counts['used']} Used" if counts["used"] else "",
                        f"{counts['expired']} Expired" if counts["expired"] else "",
                    ]
                    summary_text = " · ".join(b for b in summary_bits if b)

                    with st.expander(f"🎟️ {ev_title} ({len(grp_items)} ticket(s)) — {summary_text}", expanded=True):
                        st.caption(f"📅 Event Date: **{ev_date}**")
                        for b in grp_items:
                            t_status = b.get("ticket_status", "not_generated")
                            t_label, t_cls = status_meta.get(t_status, ("CONFIRMED", "badge-success"))
                            extra_note = ""
                            if t_status == "used" and b.get("ticket_redeemed_at"):
                                extra_note = f" • Redeemed: {b['ticket_redeemed_at']}"
                            elif t_status == "expired":
                                extra_note = f" • Event passed ({ev_date})"

                            with st.container(border=True):
                                st.markdown(
                                    f"<div style='display:flex;justify-content:space-between;align-items:center;gap:0.5rem;'>"
                                    f"<b>Booking #{b['id']}</b>"
                                    f"<span class='sec-badge {t_cls}' style='margin:0;'>{t_label}</span>"
                                    f"</div>"
                                    f"<div class='booking-meta'>📅 Booked {b['created_at']}{extra_note}</div>",
                                    unsafe_allow_html=True,
                                )
                                btn_lbl = (
                                    "🔍 View Used Pass" if t_status == "used"
                                    else ("🔍 View Expired Pass" if t_status == "expired"
                                    else ("✨ Generate & View Pass" if t_status == "not_generated"
                                    else "🎫 Open E-Ticket Pass"))
                                )
                                btn_type = "secondary" if t_status in ("used", "expired") else "primary"
                                if st.button(btn_lbl, key=f"view_{b['id']}", type=btn_type, use_container_width=True):
                                    ok, msg, ticket = app.generate_ticket(b["id"])
                                    if ok and ticket:
                                        st.session_state.viewing_ticket = {
                                            **ticket,
                                            "booking_id": b["id"],
                                            "event_title": b["title"],
                                            "event_date": ev_date,
                                            "seats": b["seats"],
                                            "attendee_name": user["full_name"],
                                            "ticket_status": t_status if t_status != "not_generated" else "active",
                                            "redeemed_at": b.get("ticket_redeemed_at") or ticket.get("redeemed_at"),
                                        }
                                        st.rerun()
                                    else:
                                        st.warning(msg)

            with ticket_col:
                st.markdown("#### Active E-Ticket Boarding Pass")
                t = st.session_state.get("viewing_ticket")

                if not t:
                    with st.container(border=True):
                        st.info("Select a ticket from any event group on the left to view your QR pass and status.")
                else:
                    token = t.get("token", "")
                    sig = t.get("signature", "")
                    qr_b64 = generate_qr_base64(token) if token else ""
                    pass_status = t.get("ticket_status", "active")
                    if pass_status == "used":
                        st.warning(f"🔵 **USED PASS:** This ticket was already redeemed at the gate ({t.get('redeemed_at') or 'verified'}).")
                        pass_badge = "🔵 USED / REDEEMED"
                    elif pass_status == "expired":
                        st.error(f"🔴 **EXPIRED PASS:** This event date ({t.get('event_date') or 'past'}) has already passed.")
                        pass_badge = "🔴 EXPIRED"
                    else:
                        pass_badge = "✓ VALID · HMAC-SHA256"

                    # Render Boarding Pass
                    st.markdown(f"""
                    <div class="ticket-container">
                        <div class="ticket-header">
                            <div>
                                <span class="sec-badge badge-primary" style="background:rgba(204,255,255,0.16);color:#CCFFFF;border-color:rgba(153,204,255,0.45);">🎟️ OFFICIAL ADMISSION PASS</span>
                                <div class="ticket-event-title">{t.get('event_title', 'Conference Admission')}</div>
                                <div style="color: #99CCFF; font-size: 0.9rem;">Booking Ref: <b>#{t.get('booking_id')}</b> &nbsp;•&nbsp; 📅 {t.get('event_date', 'TBA')}</div>
                            </div>
                            <div style="text-align: right;">
                                <span class="sec-badge badge-success" style="background:rgba(204,255,255,0.16);color:#CCFFFF;border-color:rgba(153,204,255,0.45);">{pass_badge}</span>
                            </div>
                        </div>
                        <div style="display: flex; gap: 1.5rem; align-items: center; flex-wrap: wrap;">
                            <div style="flex: 1; min-width: 220px;">
                                <div style="color: #99CCFF; font-size: 0.78rem; text-transform: uppercase;">Attendee</div>
                                <div style="color: #FFFFFF; font-weight: 700; font-size: 1.15rem; margin-bottom: 0.8rem;">{t.get('attendee_name', user['full_name'])}</div>
                                <div style="color: #99CCFF; font-size: 0.78rem; text-transform: uppercase;">Seats Reserved</div>
                                <div style="color: #CCFFFF; font-weight: 800; font-size: 1.2rem; margin-bottom: 0.8rem;">{t.get('seats', 1)} Seat(s)</div>
                                <div style="color: #99CCFF; font-size: 0.78rem; text-transform: uppercase;">Cryptographic Signature</div>
                                <div style="font-family: monospace; font-size: 0.75rem; color: #E0F2FE; word-break: break-all;">{sig[:32]}...</div>
                            </div>
                            <div style="text-align: center; background: white; padding: 0.6rem; border-radius: 12px; box-shadow: 0 4px 10px rgba(0,0,0,0.3);">
                                <img src="{qr_b64}" width="150" height="150" alt="Ticket QR Code" style="display: block;" />
                                <div style="color: #003366; font-weight: 800; font-size: 0.7rem; margin-top: 0.2rem;">SCAN AT GATE</div>
                            </div>
                        </div>
                        <div style="margin-top: 1.2rem;">
                            <div style="color: #99CCFF; font-size: 0.78rem; text-transform: uppercase; margin-bottom: 0.2rem;">Single-Use Gate Token</div>
                            <div class="ticket-token-box">{token}</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    st.caption("🔒 **Security Assurance:** This token is cryptographically signed. Any tampering or duplicate use is rejected at the gate.")

    # ---- Tab 3: Ticket Protection ----
    with tab3:
        st.markdown("### How Your E-Ticket Is Protected")
        st.caption("Your booking and digital pass are safeguarded end-to-end from checkout to venue entry.")
        protection_cards = [
            (
                "#003366",
                "🔏 Tamper-Proof Digital Passes",
                "Every confirmed booking generates a unique, cryptographically signed QR pass. Altered, screenshot-edited, or counterfeit passes are automatically rejected at gate check-in."
            ),
            (
                "#336699",
                "🚫 Single-Use Entry Guarantee",
                "One booking reserves one seat and issues one personal single-use pass. As soon as your pass is scanned at the venue, it is locked to prevent duplicate or unauthorized reuse."
            ),
            (
                "#6699CC",
                "🔐 Account & Seat Protection",
                "Your account password is protected with strong multi-round hashing, and seat availability is locked during checkout so your confirmed spot is never oversold."
            ),
        ]
        for col, (accent, c_title, c_desc) in zip(st.columns(3, gap="medium"), protection_cards):
            col.markdown(
                f'<div class="pillar-card" style="--accent:{accent};">'
                f'<div class="pillar-title">{c_title}</div>'
                f'<div class="pillar-desc">{c_desc}</div></div>',
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# View: Gate Staff Dashboard
# ---------------------------------------------------------------------------
def page_gate():
    app = get_app()
    user = current_user()
    if not user:
        st.error("Please sign in.")
        return

    render_header(
        title="Gate Check-In & Validation Console 🚪",
        subtitle="Validate attendee tokens, enforce single-use entry, and monitor venue occupancy.",
        role_badge="ROLE: GATE STAFF"
    )

    tab_scan, tab_stats = st.tabs(["🔍 Token Scanner & Validation", "📊 Venue & Event Statistics"])

    with tab_scan:
        st.subheader("Scan / Enter Ticket Token")

        # Quick Test Helper for Demonstration
        with st.expander("🛠️ Gate Quick-Test Utilities"):
            st.caption("Quickly test valid, forged, and replayed tokens without manual copying:")
            
            # Fetch sample tokens from DB
            sample_unredeemed = None
            sample_redeemed = None
            try:
                cur = app.db.conn.execute("SELECT token FROM tickets WHERE redeemed = 0 LIMIT 1")
                row = cur.fetchone()
                if row:
                    sample_unredeemed = row["token"]
                cur = app.db.conn.execute("SELECT token FROM tickets WHERE redeemed = 1 LIMIT 1")
                row = cur.fetchone()
                if row:
                    sample_redeemed = row["token"]
            except Exception:
                pass

            col_t1, col_t2, col_t3 = st.columns(3)
            with col_t1:
                if sample_unredeemed:
                    if st.button("📋 Load Valid Token", use_container_width=True):
                        st.session_state.gate_token_input = sample_unredeemed
                        st.rerun()
                else:
                    st.caption("No unredeemed ticket available in DB yet.")

            with col_t2:
                if sample_unredeemed:
                    if st.button("⚠️ Load Forged Token", use_container_width=True):
                        # Alter the token string to break HMAC
                        st.session_state.gate_token_input = sample_unredeemed[:-4] + "HACK"
                        st.rerun()
                else:
                    if st.button("⚠️ Load Fake Token", use_container_width=True):
                        st.session_state.gate_token_input = "invalid_token_tampered_12345"
                        st.rerun()

            with col_t3:
                if sample_redeemed:
                    if st.button("🔁 Load Replayed Token", use_container_width=True):
                        st.session_state.gate_token_input = sample_redeemed
                        st.rerun()
                else:
                    st.caption("No redeemed ticket available to replay yet.")

        # Input & Validate
        with st.container(border=True):
            token_input = st.text_input(
                "Ticket Token",
                value=st.session_state.get("gate_token_input", ""),
                placeholder="Paste token or scan barcode/QR code here...",
                key="gate_token_box"
            )
            v_col1, v_col2 = st.columns([1.2, 3.8])
            with v_col1:
                validate_clicked = st.button("Validate & Check-In", type="primary", use_container_width=True)

        if validate_clicked:
            clean_token = (token_input or "").strip()
            if not clean_token:
                st.error("Please enter a ticket token to validate.")
            else:
                ok, msg = app.validate_and_redeem(clean_token)
                info = app.get_ticket_info(clean_token)

                # Record in scan history
                st.session_state.scan_history.insert(0, {
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "token": clean_token[:16] + "...",
                    "result": "GRANTED" if ok else "DENIED",
                    "details": msg,
                    "event": info["event_title"] if info else "Unknown",
                    "attendee": info["attendee_name"] if info else "Unknown",
                    "seats": info["seats"] if info else "-"
                })

                _render_gate_result(ok, msg, info)

        # Recent Scans Table
        st.write("")
        st.markdown("#### Session Scan Log")
        if st.session_state.scan_history:
            df_scans = pd.DataFrame(st.session_state.scan_history)
            st.dataframe(
                df_scans,
                column_config={
                    "timestamp": "Time",
                    "token": "Token Snippet",
                    "result": st.column_config.TextColumn("Verdict"),
                    "details": "System Message",
                    "event": "Event Title",
                    "attendee": "Attendee",
                    "seats": "Seats"
                },
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No tokens scanned in this gate session yet.")

    with tab_stats:
        st.subheader("Event Capacity & Live Check-in Statistics")
        events = app.list_events()
        if not events:
            st.info("No active events found.")
        else:
            selected_eid = st.selectbox(
                "Select Event to Inspect",
                options=[e["id"] for e in events],
                format_func=lambda x: next(e["title"] for e in events if e["id"] == x)
            )

            stats = app.get_event_stats(int(selected_eid)) if selected_eid is not None else None
            if stats:
                cap = stats["capacity"]
                left = stats["seats_left"]
                sold = cap - left
                redeemed = stats["redeemed_tickets"]
                checkin_pct = int((redeemed / sold * 100)) if sold > 0 else 0

                s1, s2, s3, s4 = st.columns(4)
                with s1:
                    st.metric("Total Venue Capacity", cap)
                with s2:
                    st.metric("Seats Reserved", sold)
                with s3:
                    st.metric("Available Seats Left", left)
                with s4:
                    st.metric("Redeemed at Gates", redeemed, delta=f"{checkin_pct}% of attendees")

                st.write("")
                st.write("**Live Gate Check-In Progress:**")
                st.progress(checkin_pct / 100 if sold > 0 else 0)
                st.caption(f"{redeemed} of {sold} booked attendees checked in ({checkin_pct}%)")


# ---------------------------------------------------------------------------
# View: Admin Dashboard
# ---------------------------------------------------------------------------
def page_admin():
    app = get_app()
    user = current_user()
    if not user:
        st.error("Please sign in.")
        return

    render_header(
        title="System Administration & Security Telemetry 🛠️",
        subtitle="Manage event inventory, provision accounts, monitor bookings, and inspect audit forensics.",
        role_badge="ROLE: SYSTEM ADMIN"
    )

    # Top KPI Metrics Cards
    metrics = getattr(app, "get_system_metrics", lambda: None)()
    if metrics:
        k1, k2, k3, k4, k5, k6 = st.columns(6)
        with k1:
            st.metric("Active Events", metrics["total_events"])
        with k2:
            st.metric("Total Users", metrics["total_users"])
        with k3:
            st.metric("Bookings", metrics["total_bookings"])
        with k4:
            st.metric("Tickets Issued", metrics["total_tickets"])
        with k5:
            st.metric("Gate Check-Ins", metrics["redeemed_tickets"])
        with k6:
            st.metric("Audit Records", metrics["total_logs"])

    st.write("")

    tabs = st.tabs([
        "📅 Event Management",
        "👥 Users & Access Control",
        "📋 Bookings & Tickets",
        "🚪 Gate Validation Scanner",
        "📜 Security Audit Trail"
    ])

    # ---- 1. Event Management ----
    with tabs[0]:
        e_col1, e_col2 = st.columns([1.45, 1], gap="large")

        with e_col1:
            events = app.list_events()
            if events:
                df_events = pd.DataFrame(events)
                df_events["booked"] = df_events["capacity"] - df_events["seats_left"]
                df_events["occupancy"] = (df_events["booked"] / df_events["capacity"].replace(0, 1) * 100).round(0)
                df_events["status"] = df_events["seats_left"].apply(
                    lambda s: "🟢 Open" if s > 10 else ("🟡 Filling" if s > 0 else "🔴 Full")
                )
                _render_admin_table(
                    title="Current Events",
                    df=df_events,
                    default_cols=["id", "title", "status", "seats_left", "capacity", "occupancy", "event_date"],
                    col_config={
                        "id": st.column_config.NumberColumn("ID"),
                        "title": st.column_config.TextColumn("Event Title"),
                        "status": st.column_config.TextColumn("Status"),
                        "seats_left": st.column_config.NumberColumn("Left"),
                        "capacity": st.column_config.NumberColumn("Capacity"),
                        "booked": st.column_config.NumberColumn("Booked"),
                        "occupancy": st.column_config.ProgressColumn("Booked %", min_value=0, max_value=100, format="%.0f%%"),
                        "event_date": st.column_config.TextColumn("Date"),
                        "description": st.column_config.TextColumn("Description"),
                    },
                    key_prefix="adm_events",
                )
            else:
                st.markdown("#### Current Events (0)")
                st.info("No events configured yet.")

        with e_col2:
            ev_tab_create, ev_tab_edit = st.tabs(["➕ Create Event", "✏️ Edit Event"])
            with ev_tab_create:
                with st.form("create_event_form"):
                    title = st.text_input("Event Title", placeholder="e.g. AI & Security Summit 2026")
                    desc = st.text_area("Event Description", placeholder="Brief description of the event...")
                    cap = st.number_input("Total Seating Capacity", min_value=1, max_value=10000, value=100)
                    date_val = st.date_input("Event Date", value=datetime(2026, 12, 20))

                    if st.form_submit_button("Create Event", type="primary", use_container_width=True):
                        if not title.strip():
                            st.error("Event title is required.")
                        else:
                            ok, msg = app.create_event(title.strip(), desc.strip(), cap, str(date_val))
                            if ok:
                                st.success(f"✓ {msg}")
                                st.rerun()
                            else:
                                st.error(f"✗ {msg}")

            with ev_tab_edit:
                events_for_edit = app.list_events()
                if not events_for_edit:
                    st.info("No events available to edit.")
                else:
                    selected_id = st.selectbox(
                        "Select Event to Edit",
                        options=[e["id"] for e in events_for_edit],
                        format_func=lambda eid: next(f"#{e['id']} — {e['title']}" for e in events_for_edit if e["id"] == eid),
                        key="edit_event_select",
                    )
                    ev_cur = next(e for e in events_for_edit if e["id"] == selected_id)
                    booked_count = ev_cur["capacity"] - ev_cur["seats_left"]
                    try:
                        default_dt = datetime.strptime(ev_cur.get("event_date") or "2026-12-20", "%Y-%m-%d").date()
                    except ValueError:
                        default_dt = datetime(2026, 12, 20).date()

                    with st.form(f"edit_event_form_{selected_id}"):
                        ed_title = st.text_input("Event Title", value=ev_cur["title"])
                        ed_desc = st.text_area("Event Description", value=ev_cur.get("description") or "")
                        ed_cap = st.number_input(
                            "Total Seating Capacity",
                            min_value=max(1, booked_count),
                            max_value=10000,
                            value=max(ev_cur["capacity"], max(1, booked_count)),
                            help=f"Minimum {max(1, booked_count)} ({booked_count} seat(s) already booked).",
                        )
                        ed_date = st.date_input("Event Date", value=default_dt)

                        if st.form_submit_button("Save Changes", type="primary", use_container_width=True):
                            ok, msg = app.update_event(selected_id, ed_title, ed_desc, int(ed_cap), str(ed_date))
                            if ok:
                                st.success(f"✓ {msg}")
                                st.rerun()
                            else:
                                st.error(f"✗ {msg}")

    # ---- 2. Users & Access Control ----
    with tabs[1]:
        u_col1, u_col2 = st.columns([1.45, 1], gap="large")

        with u_col1:
            users = app.list_users()
            if users:
                role_map = {"admin": "👑 Admin", "gate_staff": "🚪 Gate Staff", "attendee": "👤 Attendee"}
                df_users = pd.DataFrame(users)
                df_users["role_label"] = df_users["role"].map(lambda r: role_map.get(r, r))
                _render_admin_table(
                    title="Registered User Directory",
                    df=df_users,
                    default_cols=["id", "username", "role_label", "full_name", "email"],
                    col_config={
                        "id": st.column_config.NumberColumn("ID"),
                        "username": st.column_config.TextColumn("Username"),
                        "role": st.column_config.TextColumn("Raw Role"),
                        "role_label": st.column_config.TextColumn("Role"),
                        "full_name": st.column_config.TextColumn("Full Name"),
                        "email": st.column_config.TextColumn("Email"),
                        "created_at": st.column_config.TextColumn("Joined"),
                    },
                    key_prefix="adm_users",
                )
            else:
                st.markdown("#### Registered User Directory (0)")
                st.info("No users registered.")

        with u_col2:
            st.subheader("Provision New Account")
            with st.form("register_user_form"):
                u_name = st.text_input("Username")
                u_pass = st.text_input(
                    "Password",
                    type="password",
                    help="Min 8 chars: capital (A-Z), small (a-z), number (0-9), and special character (@, #, !, $).",
                )
                st.caption("Requires 8+ chars, capital, small, number, and special character.")
                u_role = st.selectbox("Role", list(VALID_ROLES), format_func=lambda r: f"{r.upper()} ({r})")
                u_full = st.text_input("Full Name")
                u_email = st.text_input("Email Address")

                submitted = st.form_submit_button("Create User Account", type="primary", use_container_width=True)
                if submitted:
                    if not u_name.strip() or not u_pass:
                        st.error("Username and password are required.")
                    else:
                        ok, msg = app.register_user(u_name.strip(), u_pass, u_role, u_full.strip(), u_email.strip())
                        if ok:
                            st.success(f"✓ {msg}")
                            st.rerun()
                        else:
                            st.error(f"✗ {msg}")

    # ---- 3. Bookings & Tickets ----
    with tabs[2]:
        bookings = app.my_bookings()
        if bookings:
            df_b = pd.DataFrame(bookings)
            df_b["status_label"] = df_b["status"].apply(lambda s: "✅ Confirmed" if s == "confirmed" else "⚠️ Cancelled")
            _render_admin_table(
                title="Master Bookings & Ticket Generation",
                df=df_b,
                default_cols=["id", "username", "title", "seats", "status_label", "created_at"],
                col_config={
                    "id": st.column_config.NumberColumn("Booking ID"),
                    "event_id": st.column_config.NumberColumn("Event ID"),
                    "username": st.column_config.TextColumn("Reserved By"),
                    "title": st.column_config.TextColumn("Event"),
                    "seats": st.column_config.NumberColumn("Seats"),
                    "status": st.column_config.TextColumn("Raw Status"),
                    "status_label": st.column_config.TextColumn("Status"),
                    "created_at": st.column_config.TextColumn("Booked At"),
                },
                key_prefix="adm_bookings",
            )
        else:
            st.markdown("#### Master Bookings & Ticket Generation (0)")
            st.info("No bookings recorded in database.")

        st.markdown("---")
        st.subheader("Generate Ticket for Booking")
        g_c1, g_c2 = st.columns([1, 2])
        with g_c1:
            bid = st.number_input("Target Booking ID", min_value=1, step=1, value=1)
            gen_btn = st.button("Generate HMAC Ticket", type="primary", use_container_width=True)

        with g_c2:
            if gen_btn:
                ok, msg, ticket = app.generate_ticket(bid)
                if ok and ticket and "token" in ticket:
                    st.success(f"✓ {msg}")
                    st.markdown(f'<div class="ticket-token-box">{ticket["token"]}</div>', unsafe_allow_html=True)
                    st.caption(f"HMAC Signature: `{ticket.get('signature', '')}`")
                else:
                    st.warning(msg)

    # ---- 4. Gate Validation Simulator ----
    with tabs[3]:
        st.subheader("Gate Scanner Simulator")
        st.caption("Administrators have dual privilege to validate and check-in tickets:")

        sim_token = st.text_input("Ticket Token to Validate", placeholder="Paste token here...", key="admin_sim_token")
        if st.button("Validate & Check-In Ticket", type="primary"):
            clean_sim = (sim_token or "").strip()
            if not clean_sim:
                st.error("Please enter a token.")
            else:
                ok, msg = app.validate_and_redeem(clean_sim)
                _render_gate_result(ok, msg, app.get_ticket_info(clean_sim))

    # ---- 5. Security Audit Trail & Forensics ----
    with tabs[4]:
        st.subheader("Restricted Audit Trail & Forensic Telemetry")
        st.caption("Logs actor actions, timestamps, and security events without exposing sensitive credentials or complete keys.")

        f_col1, f_col2, f_col3 = st.columns([1.3, 1, 1], vertical_alignment="bottom")
        with f_col1:
            fetch_all = st.checkbox("Fetch all audit records", value=True, key="audit_fetch_all")
            limit = None if fetch_all else st.slider("Number of Recent Records", min_value=10, max_value=500, value=50, step=10)
        logs = app.view_audit_log(limit=limit)
        known_actions = [
            "LOGIN_SUCCESS", "LOGIN_FAILED", "USER_SIGNUP", "USER_SIGNUP_FAILED",
            "USER_REGISTER", "EVENT_CREATE", "EVENT_UPDATE", "BOOKING_SUCCESS", "BOOKING_FAILED",
            "TICKET_GENERATED", "REDEEM_SUCCESS", "REDEEM_FAIL",
        ]
        seen_actions = sorted({l["action"] for l in logs} | set(known_actions))
        with f_col2:
            action_filter = st.selectbox("Filter Action", ["ALL"] + seen_actions)
        with f_col3:
            outcome_filter = st.selectbox("Filter Outcome", ["ALL", "Successes Only", "Failures/Alerts Only"])

        if logs:
            # Apply Filters
            filtered_logs = logs
            if action_filter != "ALL":
                filtered_logs = [l for l in filtered_logs if l["action"] == action_filter]
            if outcome_filter == "Successes Only":
                filtered_logs = [l for l in filtered_logs if l["success"] == 1]
            elif outcome_filter == "Failures/Alerts Only":
                filtered_logs = [l for l in filtered_logs if l["success"] == 0]

            # Security Telemetry Counters
            fail_logins = sum(1 for l in logs if l["action"] == "LOGIN_FAILED")
            fail_redeems = sum(1 for l in logs if l["action"] == "REDEEM_FAIL")
            fail_bookings = sum(1 for l in logs if l["action"] == "BOOKING_FAILED")

            a1, a2, a3 = st.columns(3)
            with a1:
                st.metric("Failed Login Attempts (Brute Force Alerts)", fail_logins)
            with a2:
                st.metric("Ticket Verification Failures (Forgery/Replay)", fail_redeems)
            with a3:
                st.metric("Booking Overcapacity Blocks", fail_bookings)

            st.write("")
            if not filtered_logs:
                st.info("No audit log entries match the selected filters.")
            else:
                df_logs = pd.DataFrame(filtered_logs)
                df_logs["verdict"] = df_logs["success"].apply(lambda s: "✅ SUCCESS" if s == 1 else "❌ FAILED")
                df_logs["actor_display"] = df_logs["actor_id"].apply(lambda a: f"User #{int(a)}" if pd.notna(a) else "Anonymous")
                _render_admin_table(
                    title="Audit Log Entries",
                    df=df_logs,
                    default_cols=["id", "created_at", "verdict", "action", "actor_display", "details"],
                    col_config={
                        "id": st.column_config.NumberColumn("Log ID"),
                        "created_at": st.column_config.TextColumn("Timestamp"),
                        "verdict": st.column_config.TextColumn("Outcome"),
                        "action": st.column_config.TextColumn("Action"),
                        "actor_id": st.column_config.NumberColumn("Actor ID"),
                        "actor_display": st.column_config.TextColumn("Actor"),
                        "details": st.column_config.TextColumn("Details"),
                        "success": st.column_config.NumberColumn("Success Flag"),
                    },
                    key_prefix="adm_audit",
                )
        else:
            st.info("Audit log is currently empty.")


# ---------------------------------------------------------------------------
# Main Application Router
# ---------------------------------------------------------------------------
def main():
    # Sidebar Navigation & Status
    with st.sidebar:
        st.markdown("### 🎟️ Secure E-Ticketing")
        st.caption("Cryptographic Event Ticketing")
        st.markdown("---")

        user = current_user()
        if is_logged_in() and user:
            name = user.get("full_name") or "User"
            uname = user.get("username") or ""
            role_str = str(user.get("role") or "").upper()
            initials = "".join([part[0].upper() for part in name.split()[:2]]) if name else "U"

            st.markdown(
                f'<div class="user-profile-card">'
                f'<div class="user-avatar">{initials}</div>'
                f'<div style="font-weight:700;color:#FFFFFF;font-size:1.05rem;">{name}</div>'
                f'<div style="color:#99CCFF;font-size:0.85rem;">@{uname}</div>'
                f'<div style="margin-top:0.5rem;"><span class="sec-badge badge-primary" '
                f'style="background:rgba(204,255,255,0.16);color:#CCFFFF;border-color:rgba(153,204,255,0.45);">{role_str}</span></div>'
                f'<div style="color:#CCFFFF;font-size:0.8rem;margin-top:0.4rem;">● Session Active</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            if st.button("Sign Out", type="secondary", use_container_width=True):
                do_logout()
                st.rerun()
        else:
            st.markdown(
                '<div class="sidebar-welcome">👋 Sign in or create an attendee account to book events and manage tickets.</div>',
                unsafe_allow_html=True,
            )

        st.markdown("---")
        st.markdown("#### 🔒 Security Architecture")
        st.markdown(
            '<div class="arch-list">'
            '<div class="arch-group"><div class="arch-head"><span class="arch-dot"></span>Storage</div><div class="arch-sub">SQLite (WAL Mode)</div></div>'
            '<div class="arch-group"><div class="arch-head"><span class="arch-dot"></span>Hashing</div><div class="arch-sub">PBKDF2-HMAC-SHA256</div></div>'
            '<div class="arch-group"><div class="arch-head"><span class="arch-dot"></span>Signing</div><div class="arch-sub">HMAC-SHA256</div></div>'
            '<div class="arch-group"><div class="arch-head"><span class="arch-dot"></span>Redemption</div><div class="arch-sub">Atomic BEGIN IMMEDIATE</div></div>'
            '<div class="arch-group"><div class="arch-head"><span class="arch-dot"></span>Forensics</div><div class="arch-sub">Parameterized Audit Trail</div></div>'
            '</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            '<hr>'
            '<div style="font-size:0.78rem;line-height:2.5;opacity:0.88;text-align:left;width:100%;">'
            '<b>Project Team:</b><br>'
            '• Hamza Rahim (56776)<br>'
            '• Rashid Islam (54384)<br>'
            '<b>Instructor:</b> Dr. Jawaid Iqbal<br>'
            '<b>Course:</b> Information Security (CCP)'
            '</div>',
            unsafe_allow_html=True,
        )

    # Main Content Router
    user = current_user()
    if not is_logged_in() or not user:
        page_login()
    else:
        role = user.get("role")
        if role == ROLE_ATTENDEE:
            page_attendee()
        elif role == ROLE_GATE:
            page_gate()
        elif role == ROLE_ADMIN:
            page_admin()
        else:
            st.error(f"Unknown user role '{role}'. Please logout and try again.")


if __name__ == "__main__":
    main()
