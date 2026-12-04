#!/usr/bin/env python3
import streamlit as st
import streamlit.components.v1 as components
import sys
import os
import io
import base64
from html import escape
from pathlib import Path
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
    initial_sidebar_state="auto"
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
    st.session_state.pop("gate_token_box", None)
    st.session_state.pop("attendee_flash", None)
    st.session_state.pop("attendee_tabs", None)
    st.session_state.pop("gate_tabs", None)
    st.session_state.pop("admin_tabs", None)
    st.session_state.pop("admin_event_feedback", None)
    st.session_state.pop("open_attendee_tickets", None)
    st.session_state.scan_history = []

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
st.markdown(
    "<style>" + Path(__file__).with_name("interface.css").read_text(encoding="utf-8") + "</style>",
    unsafe_allow_html=True,
)

ROLE_NAMES = {
    ROLE_ATTENDEE: "Attendee",
    ROLE_GATE: "Gate staff",
    ROLE_ADMIN: "Administrator",
}


def render_header(title: str, subtitle: str):
    st.markdown(f"""
    <header class="hero-container landing-hero">
        <div class="landing-hero-copy">
            <span class="hero-eyebrow">Cryptographically verified tickets</span>
            <h1 class="hero-title">{escape(title)}</h1>
            <p class="hero-subtitle">{escape(subtitle)}</p>
            <ul class="landing-hero-features" aria-label="Security features">
                <li>PBKDF2 password hashing</li>
                <li>HMAC-SHA256 ticket signing</li>
                <li>Single-use redemption</li>
                <li>Transactional seat protection</li>
            </ul>
        </div>
        <div class="hero-ticket-art" aria-hidden="true">
            <div class="hero-ticket-back"></div>
            <div class="hero-ticket-front">
                <div class="hero-ticket-check">✓</div>
                <div class="hero-ticket-lines"><span></span><span></span><span></span></div>
                <div class="hero-ticket-stub"></div>
            </div>
        </div>
    </header>
    """, unsafe_allow_html=True)


def render_workspace_header(tab_key: str, sections: Dict[str, str]):
    """Describe the selected horizontal tab above the workspace."""
    active = st.session_state.get(tab_key)
    if active not in sections:
        active = next(iter(sections))
    st.markdown(
        '<header class="hero-container workspace-heading">'
        f'<h1 class="hero-title">{escape(active)}</h1>'
        f'<p class="hero-subtitle">{escape(sections[active])}</p></header>',
        unsafe_allow_html=True,
    )


def _render_gate_result(ok: bool, msg: str, info: Optional[Dict[str, Any]] = None):
    if ok:
        attendee = (info.get("attendee_name") or "").strip() if info else ""
        welcome = f'<div class="result-welcome">Welcome, <strong>{escape(attendee)}</strong></div>' if attendee else ""
        event = escape(info["event_title"]) if info else "General Admission"
        seats = info["seats"] if info else "1"
        st.markdown(f"""
        <div class="result-granted">
            <div class="result-heading">
                <div class="result-title">ENTRY GRANTED</div>
                {welcome}
            </div>
            <div class="result-details"><b>Event:</b> {event} &nbsp;•&nbsp; <b>Seats:</b> {seats}</div>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="result-denied">
            <div class="result-title">ENTRY DENIED</div>
            <div class="result-details"><b>Reason:</b> {escape(msg)}</div>
        </div>""", unsafe_allow_html=True)


def _render_auth_switch(prompt: str, btn_label: str, key: str, target_mode: str):
    st.caption(prompt)
    if st.button(btn_label, key=key, width="stretch"):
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
            max_rows = len(df)
            if len(df) > 1:
                max_rows = st.slider(
                    "Max rows displayed",
                    min_value=1,
                    max_value=len(df),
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

def render_security_cards(cards: list[tuple[str, str, str]]):
    content = "".join(
        f'<div class="pillar-card" style="--accent:{accent};">'
        f'<div class="pillar-title">{escape(title)}</div>'
        f'<div class="pillar-desc">{escape(description)}</div></div>'
        for accent, title, description in cards
    )
    st.markdown(f'<div class="pillar-grid">{content}</div>', unsafe_allow_html=True)


def page_login():
    render_header(
        title="Secure Online Event Booking & E-Ticketing",
        subtitle="Reserve your seat, get a signed QR pass, and check in once at the gate.",
    )

    pillars = [
        ("#003366", "🛡️ Authentication", "Salted PBKDF2-HMAC-SHA256 (260k rounds) slows offline password guessing."),
        ("#336699", "🔏 Ticket Integrity", "HMAC-SHA256 signatures prevent ticket forgery or token tampering."),
        ("#6699CC", "⚡ Anti-Replay Gate", "Atomic database redemption blocks duplicate or replayed tickets."),
        ("#003366", "🛑 Seat Integrity", "A SQLite transaction checks availability and reserves the seat together."),
    ]
    render_security_cards(pillars)

    st.write("")
    login_col, quick_col = st.columns([1, 1.25], gap="large")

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
        st.subheader("Upcoming events", anchor=False)
        events = get_app().list_events()[:4]
        if not events:
            st.info("No events are currently listed.")
        ev_cols = st.columns(2, gap="small")
        for idx, ev in enumerate(events):
            left = ev["seats_left"]
            badge_cls = "badge-success" if left > 0 else "badge-danger"
            badge_txt = "OPEN" if left > 0 else "FULL"
            with ev_cols[idx % 2]:
                st.markdown(f"""
                <div class="showcase-card" style="padding:0.7rem 0.85rem;margin-bottom:0.55rem;min-height:84px;">
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.4rem;">
                        <b style="font-size:0.86rem;color:#003366;line-height:1.25;">{escape(ev['title'])}</b>
                        <span class="sec-badge {badge_cls}" style="margin:0;font-size:0.65rem;padding:0.15rem 0.45rem;flex-shrink:0;">{badge_txt}</span>
                    </div>
                    <div style="font-size:0.76rem;color:#336699;margin-top:0.35rem;">
                        📅 {escape(ev.get('event_date') or 'TBA')} &nbsp;•&nbsp; 🎟️ <b>{left}</b>/{ev['capacity']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with st.expander("Try a demo account", expanded=False):
            st.caption("Local demo accounts for the attendee, gate, and admin workflows.")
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
                    if st.button(label, key=f"demo_{u}", use_container_width=True):
                        if do_login(u, pw):
                            st.rerun()
                        st.error("This demo account is unavailable in the current database.")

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

    tickets_tab = "🎫 My Bookings & E-Tickets"
    if st.session_state.pop("open_attendee_tickets", False):
        st.session_state.attendee_tabs = tickets_tab

    sections = {
        "📅 Available Events & Booking": "Browse upcoming events, check availability, and reserve a seat.",
        tickets_tab: "View your bookings, open a QR pass, and check its status.",
        "🛡️ Ticket Protection": "See how the system protects your bookings and checks your tickets.",
    }
    render_workspace_header("attendee_tabs", sections)
    tab1, tab2, tab3 = st.tabs(list(sections), key="attendee_tabs", on_change="rerun")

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
                        st.markdown(f"### {escape(e['title'])} {status_badge}{owned_badge}", unsafe_allow_html=True)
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
                                    st.session_state.attendee_flash = msg
                                    st.session_state.open_attendee_tickets = True
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg}")
                        else:
                            st.warning("Event is completely sold out.")

    # ---- Tab 2: My Bookings & E-Tickets ----
    with tab2:
        st.subheader("My Reservations & Digital Tickets")
        if "attendee_flash" in st.session_state:
            st.success(st.session_state.pop("attendee_flash"))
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
                                        st.session_state.open_attendee_tickets = True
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
                                <div class="ticket-event-title">{escape(t.get('event_title') or 'Conference Admission')}</div>
                                <div style="color: #99CCFF; font-size: 0.9rem;">Booking Ref: <b>#{t.get('booking_id')}</b> &nbsp;•&nbsp; 📅 {t.get('event_date', 'TBA')}</div>
                            </div>
                            <div style="text-align: right;">
                                <span class="sec-badge badge-success" style="background:rgba(204,255,255,0.16);color:#CCFFFF;border-color:rgba(153,204,255,0.45);">{pass_badge}</span>
                            </div>
                        </div>
                        <div style="display: flex; gap: 1.5rem; align-items: center; flex-wrap: wrap;">
                            <div style="flex: 1; min-width: 220px;">
                                <div style="color: #99CCFF; font-size: 0.78rem; text-transform: uppercase;">Attendee</div>
                                <div style="color: #FFFFFF; font-weight: 700; font-size: 1.15rem; margin-bottom: 0.8rem;">{escape(t.get('attendee_name') or user.get('full_name') or 'Attendee')}</div>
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
        render_security_cards(protection_cards)


# ---------------------------------------------------------------------------
# View: Gate Staff Dashboard
# ---------------------------------------------------------------------------
def page_gate():
    app = get_app()
    user = current_user()
    if not user:
        st.error("Please sign in.")
        return

    sections = {
        "🔍 Token Scanner & Validation": "Verify a ticket and record the attendee’s check-in.",
        "📊 Venue & Event Statistics": "Review seat reservations, remaining capacity, and gate check-ins.",
    }
    render_workspace_header("gate_tabs", sections)
    tab_scan, tab_stats = st.tabs(list(sections), key="gate_tabs", on_change="rerun")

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
                        st.session_state.gate_token_box = sample_unredeemed
                        st.rerun()
                else:
                    st.caption("No unredeemed ticket available in DB yet.")

            with col_t2:
                if sample_unredeemed:
                    if st.button("⚠️ Load Forged Token", use_container_width=True):
                        # Alter the token string to break HMAC
                        st.session_state.gate_token_box = sample_unredeemed[:-4] + "HACK"
                        st.rerun()
                else:
                    if st.button("⚠️ Load Fake Token", use_container_width=True):
                        st.session_state.gate_token_box = "invalid_token_tampered_12345"
                        st.rerun()

            with col_t3:
                if sample_redeemed:
                    if st.button("🔁 Load Replayed Token", use_container_width=True):
                        st.session_state.gate_token_box = sample_redeemed
                        st.rerun()
                else:
                    st.caption("No redeemed ticket available to replay yet.")

        # Input & Validate
        with st.container(border=True):
            token_input = st.text_input(
                "Ticket Token",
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

    sections = {
        "Events": "Create or edit events and monitor seat availability.",
        "Users & access": "Review accounts or create a user with the appropriate role.",
        "Bookings & tickets": "Review reservations and generate passes for bookings.",
        "Check-in simulator": "Verify a ticket and see the gate’s check-in decision.",
        "Audit trail": "Filter recorded activity and review security events.",
    }
    render_workspace_header("admin_tabs", sections)

    # Top KPI Metrics Cards
    metrics = getattr(app, "get_system_metrics", lambda: None)()
    if metrics:
        figures = [
            ("Active Events", "total_events"),
            ("Total Users", "total_users"),
            ("Bookings", "total_bookings"),
            ("Tickets Issued", "total_tickets"),
            ("Gate Check-Ins", "redeemed_tickets"),
            ("Audit Records", "total_logs"),
        ]
        with st.container(key="admin_metrics"):
            for column, (label, key) in zip(st.columns(len(figures)), figures):
                column.metric(label, metrics[key])

    st.write("")

    tabs = st.tabs(list(sections), key="admin_tabs", on_change="rerun")

    # ---- 1. Event Management ----
    with tabs[0]:
        feedback = st.session_state.pop("admin_event_feedback", None)
        if feedback:
            st.success(feedback)

        events = app.list_events()
        with st.container(key="admin_event_actions"):
            create_column, edit_column = st.columns(2, gap="medium")

            with create_column, st.container(key="admin_create_event"), st.expander("Create Event", icon=":material/add:", expanded=False):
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
                                st.session_state.admin_event_feedback = msg
                                st.rerun()
                            else:
                                st.error(f"✗ {msg}")

            with edit_column, st.container(key="admin_edit_event"), st.expander("Edit Event", icon=":material/edit:", expanded=False):
                if not events:
                    st.info("No events available to edit.")
                else:
                    events_by_id = {event["id"]: event for event in events}
                    selected_id = st.selectbox(
                        "Select Event to Edit",
                        options=list(events_by_id),
                        format_func=lambda eid: f"#{eid} — {events_by_id[eid]['title']}",
                        key="edit_event_select",
                    )
                    ev_cur = events_by_id[selected_id]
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
                                st.session_state.admin_event_feedback = msg
                                st.rerun()
                            else:
                                st.error(f"✗ {msg}")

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
    user = current_user() if is_logged_in() else None
    role = user.get("role") if user else None

    sidebar_key = "signed_in_sidebar" if user else "guest_sidebar"
    with st.sidebar, st.container(key=sidebar_key):
        st.markdown(
            '<div class="app-brand"><span class="brand-mark" aria-hidden="true"></span>'
            '<div><strong>Secure E-Ticketing</strong><small>Event booking & check-in</small></div></div>',
            unsafe_allow_html=True,
        )

        if not user:
            st.caption("Sign in to access your workspace.")
            st.divider()
            st.markdown("#### Security architecture")
            st.markdown(
                "- **Database** — SQLite with WAL\n"
                "- **Passwords** — PBKDF2-HMAC-SHA256\n"
                "- **Tickets** — HMAC-SHA256\n"
                "- **Redemption** — atomic single-use update\n"
                "- **Audit** — restricted event log"
            )
            with st.container(key="sidebar_project_team"):
                st.markdown("#### Project team")
                st.caption("Hamza Rahim (56776) · Rashid Islam (54384)")
                st.caption("Instructor: Dr. Jawaid Iqbal")
                st.caption("Information Security · Complex Computing Problem")
        elif role in ROLE_NAMES:
            name = user.get("full_name") or user.get("username") or "User"
            initials = "".join(part[0].upper() for part in name.split()[:2]) or "U"
            st.markdown(
                '<div class="account-card">'
                f'<span class="account-avatar" aria-hidden="true">{escape(initials)}</span>'
                '<div class="account-details">'
                f'<div class="account-name">{escape(name)}</div>'
                f'<div class="account-handle">@{escape(user["username"])}</div>'
                f'<span class="account-role">{ROLE_NAMES[role]}</span>'
                '</div></div>',
                unsafe_allow_html=True,
            )
            with st.container(key="sidebar_sign_out"):
                if st.button("Sign out", icon=":material/logout:", width="stretch"):
                    do_logout()
                    st.rerun()

    if not user:
        page_login()
    elif role == ROLE_ATTENDEE:
        page_attendee()
    elif role == ROLE_GATE:
        page_gate()
    elif role == ROLE_ADMIN:
        page_admin()
    else:
        st.error("This account has an unrecognized role.")


if __name__ == "__main__":
    main()
