import base64
import calendar
import datetime
import hashlib
import hmac
import html
import json
import math
from pathlib import Path
import re
import uuid
import streamlit as st
import streamlit.components.v1 as components
from supabase import create_client


def get_logo_html(filename="LOGO.png", size=46):
  img_path = Path(__file__).parent / filename
  if not img_path.exists():
    return ""
  b64 = base64.b64encode(img_path.read_bytes()).decode("utf-8")
  return (
      f'<img src="data:image/png;base64,{b64}" alt="Logo" '
      f'style="width:{size}px;height:{size}px;object-fit:contain;border-radius:12px;flex-shrink:0;" />'
  )


def brand_logo_html(size=46):
  logo = get_logo_html("LOGO.png", size)
  if logo:
    return logo
  return (
      f'<span style="font-size:{int(size * 0.85)}px;font-weight:900;'
      "color:#ffffff;letter-spacing:-1px;line-height:1;"
      'font-family:Poppins,sans-serif;">et</span>'
  )


@st.cache_resource
def init_supabase():
  url = st.secrets["SUPABASE_URL"]
  key = st.secrets["SUPABASE_KEY"]
  return create_client(url, key)


supabase = init_supabase()


def hash_password(password):
  return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain_password, stored_hash):
  if not stored_hash:
    return False
  return hmac.compare_digest(hash_password(plain_password), str(stored_hash))


def round_money(val):
  return round(float(val or 0.0), 2)


def serialize_tracker_data():
  saved_weeks_serializable = []
  for w in st.session_state.saved_weeks or []:
    w_copy = dict(w)
    if isinstance(w_copy.get("start_date"), datetime.date):
      w_copy["start_date"] = w_copy["start_date"].isoformat()
    saved_weeks_serializable.append(w_copy)

  return {
      "user_name": st.session_state.user_name,
      "profile_complete": bool(st.session_state.get("profile_complete", False)),
      "monthly_budget": round_money(st.session_state.monthly_budget),
      "weekly_budget": round_money(st.session_state.weekly_budget),
      "weekly_budget_set": st.session_state.weekly_budget_set,
      "week_start_date": st.session_state.week_start_date.isoformat(),
      "week_counter": st.session_state.week_counter,
      "active_cat_vectors": st.session_state.active_cat_vectors,
      "active_entries": st.session_state.active_entries,
      "saved_weeks": saved_weeks_serializable,
      "cat_names": st.session_state.get("cat_names") or dict(DEFAULT_CAT_NAMES),
      "tour_done": bool(st.session_state.get("tour_done", False)),
  }


def load_tracker_data(data):
  data = data or {}
  st.session_state.user_name = data.get("user_name") or ""
  # Accounts saved before this flag existed already finished profile setup.
  st.session_state.profile_complete = bool(data.get("profile_complete", True))
  st.session_state.tour_done = bool(data.get("tour_done", False))
  st.session_state.tour_active = (not st.session_state.tour_done) and not (
      st.session_state.get("tour_guest_skipped", False)
  )
  raw_monthly = float(data.get("monthly_budget") or 20000.0)
  st.session_state.monthly_budget = (
      round_money(raw_monthly) if raw_monthly >= 0 else 20000.0
  )
  raw_weekly = float(data.get("weekly_budget") or 0.0)
  st.session_state.weekly_budget = (
      round_money(raw_weekly) if raw_weekly >= 0 else 0.0
  )
  st.session_state.weekly_budget_set = (
      bool(data.get("weekly_budget_set") or False)
      and st.session_state.weekly_budget > 0
  )
  start_str = data.get("week_start_date") or "2026-11-23"
  st.session_state.week_start_date = datetime.date.fromisoformat(start_str)
  st.session_state.week_counter = max(1, int(data.get("week_counter") or 1))

  raw_names = data.get("cat_names") or {}
  st.session_state.cat_names = {
      c: ((raw_names.get(c) or c).strip() or c) for c in CATEGORIES
  }
  st.session_state.cat_names["Others"] = "Others"

  raw_vecs = data.get("active_cat_vectors") or {}
  st.session_state.active_cat_vectors = {
      c: [round_money(x) for x in (raw_vecs.get(c) or [])] for c in CATEGORIES
  }

  cleaned_entries = []
  for e in data.get("active_entries") or []:
    e_copy = dict(e or {})
    if not e_copy.get("id"):
      e_copy["id"] = str(uuid.uuid4())
    e_copy["price"] = round_money(e_copy.get("price") or 0.0)
    cleaned_entries.append(e_copy)
  st.session_state.active_entries = cleaned_entries

  loaded_weeks = []
  for w in data.get("saved_weeks") or []:
    w_copy = dict(w or {})
    if isinstance(w_copy.get("start_date"), str):
      w_copy["start_date"] = datetime.date.fromisoformat(w_copy["start_date"])
    w_copy["vector"] = [
        round_money(x) for x in (w_copy.get("vector") or [0.0, 0.0, 0.0, 0.0])
    ]
    w_copy["entries"] = list(w_copy.get("entries") or [])
    w_copy["total"] = round_money(w_copy.get("total") or 0.0)
    w_copy["days"] = int(w_copy.get("days") or 7)
    loaded_weeks.append(w_copy)
  st.session_state.saved_weeks = loaded_weeks


def sync_to_db():
  if st.session_state.get("logged_in") and st.session_state.get("auth_username"):
    try:
      payload = serialize_tracker_data()
      supabase.table("users").update({"tracker_data": payload}).eq(
          "username", st.session_state.auth_username
      ).execute()
    except Exception as e:
      st.session_state.carryover_notice = f"Could not save to cloud right now: {e}"


def dot_product(v1, v2):
  return sum(a * b for a, b in zip(v1, v2))


def category_dot_product_total(cat_vector):
  if not cat_vector:
    return 0.0
  ones_vector = [1.0] * len(cat_vector)
  return round_money(dot_product(cat_vector, ones_vector))


def add_vectors(v1, v2):
  return [round_money(a + b) for a, b in zip(v1, v2)]


def subtract_vectors(v1, v2):
  return [round_money(a - b) for a, b in zip(v1, v2)]


def scalar_multiply(vec, scalar):
  return [round_money(x * scalar) for x in vec]


# ---------------------------------------------------------------------------
# Category naming + period (5-week) helpers
# ---------------------------------------------------------------------------


def compute_cat_codes(names):
  codes = {"Others": "O"}
  used = {"O"}
  for key in CATEGORIES[:-1]:
    name = names.get(key) or key
    letters = [ch.upper() for ch in name if ch.isalpha()]
    letters += [ch for ch in key.upper() if ch.isalpha()]
    pick = next((ch for ch in letters if ch not in used), None)
    if pick is None:
      pick = next(ch for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if ch not in used)
    codes[key] = pick
    used.add(pick)
  return codes


def refresh_category_display():
  names = st.session_state.get("cat_names") or {}
  for c in CATEGORIES:
    CAT_LABELS[c] = (names.get(c) or c).strip() or c
  CAT_LABELS["Others"] = "Others"
  CAT_CODES.update(compute_cat_codes(CAT_LABELS))


def cat_label(c):
  return CAT_LABELS.get(c, c)


def code_vec_str():
  return "[" + ", ".join(CAT_CODES[c] for c in CATEGORIES) + "]"


def period_length_days(period_start):
  # A period lasts 31 days if it starts in a 31-day month, otherwise 30.
  # e.g. start Nov 15 (Nov = 30 days) -> ends Dec 14
  #      start Dec 15 (Dec = 31 days) -> ends Jan 14
  dim = calendar.monthrange(period_start.year, period_start.month)[1]
  return 31 if dim >= 31 else 30


def week_span_days(pos, period_start):
  if pos < WEEKS_PER_PERIOD - 1:
    return 7
  return period_length_days(period_start) - 7 * (WEEKS_PER_PERIOD - 1)


def get_current_period_start():
  idx = (
      (st.session_state.week_counter - 1) // WEEKS_PER_PERIOD
  ) * WEEKS_PER_PERIOD
  if idx < len(st.session_state.saved_weeks):
    s = st.session_state.saved_weeks[idx].get("start_date")
    if isinstance(s, str):
      s = datetime.date.fromisoformat(s)
    if isinstance(s, datetime.date):
      return s
  return st.session_state.week_start_date


def get_current_week_span():
  pos = (st.session_state.week_counter - 1) % WEEKS_PER_PERIOD
  return week_span_days(pos, get_current_period_start())


st.set_page_config(page_title="E.T - Expense Tracker", layout="centered")

st.markdown(
    """
    <style>
    :root {
        color-scheme: dark !important;
    }
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: #000000 !important;
        color: #ffffff !important;
    }
    .block-container {
        padding-top: 2.2rem !important;
        max-width: 760px !important;
    }
    .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp span, .stApp div {
        color: #f5f5f7;
    }
    .stApp h1, .stApp h2, .stApp h3 {
        font-weight: 800 !important;
        letter-spacing: -0.3px;
        color: #ffffff !important;
    }
    .stApp [data-testid="stCaptionContainer"],
    .stApp [data-testid="stCaptionContainer"] p {
        color: #8e8e93 !important;
    }
    .stApp hr {
        border-color: rgba(255, 255, 255, 0.08) !important;
    }
    section[data-testid="stSidebar"] {
        background-color: #0a0a0b !important;
        border-right: 1px solid rgba(255, 255, 255, 0.06);
    }

    input, textarea, select,
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"],
    div[data-baseweb="select"] > div {
        background-color: #1c1c1e !important;
        color: #f5f5f7 !important;
        border-color: rgba(255, 255, 255, 0.1) !important;
        border-radius: 12px !important;
    }
    div[data-testid="stTextInput"] button {
        display: none !important;
    }
    div[data-baseweb="popover"] ul,
    div[data-baseweb="popover"] li,
    div[role="listbox"] {
        background-color: #1c1c1e !important;
        color: #f5f5f7 !important;
    }
    div[data-testid="stNumberInput"] button {
        background-color: #2c2c2e !important;
        color: #f5f5f7 !important;
    }
    div[data-baseweb="select"] input {
        opacity: 0 !important;
        width: 0 !important;
        position: absolute !important;
    }

    div[role="dialog"] {
        background-color: #1c1c1e !important;
        color: #f5f5f7 !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 22px !important;
    }
    div[data-testid="stExpander"] {
        background-color: #18181a !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 16px;
        margin-bottom: 6px;
    }
    div[data-testid="stAlert"] {
        border-radius: 16px !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
    }
    button[data-baseweb="tab"] {
        color: #8e8e93 !important;
        font-weight: 700 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #30d158 !important;
    }
    div[data-baseweb="tab-highlight"] {
        background-color: #30d158 !important;
    }
    div[data-baseweb="tab-border"] {
        background-color: rgba(255, 255, 255, 0.08) !important;
    }

    .stApp div.stButton > button p,
    .stApp div.stButton > button div {
        color: inherit !important;
    }

    div.stButton > button,
    div.stButton > button[kind="primary"],
    .st-key-btn_add_expense button,
    .st-key-btn_set_budget button,
    .st-key-btn_finish_week button {
        background: linear-gradient(135deg, #30d158, #21c354) !important;
        color: #000000 !important;
        border: none !important;
        border-radius: 999px !important;
        padding: 0.58rem 1.05rem !important;
        font-weight: 800 !important;
        letter-spacing: 0.2px !important;
        width: 100%;
        box-shadow: 0 2px 10px rgba(48, 209, 88, 0.18) !important;
        transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1),
                    box-shadow 0.2s ease,
                    filter 0.16s ease !important;
    }
    div.stButton > button:hover:not(:disabled),
    div.stButton > button[kind="primary"]:hover:not(:disabled),
    .st-key-btn_add_expense button:hover:not(:disabled),
    .st-key-btn_set_budget button:hover:not(:disabled),
    .st-key-btn_finish_week button:hover:not(:disabled) {
        background: linear-gradient(135deg, #3fe068, #2ad460) !important;
        color: #000000 !important;
        transform: translateY(-2px) scale(1.02) !important;
        box-shadow: 0 8px 22px rgba(48, 209, 88, 0.38) !important;
        filter: brightness(1.05) !important;
    }
    div.stButton > button:active:not(:disabled),
    div.stButton > button[kind="primary"]:active:not(:disabled),
    .st-key-btn_add_expense button:active:not(:disabled),
    .st-key-btn_set_budget button:active:not(:disabled),
    .st-key-btn_finish_week button:active:not(:disabled) {
        transform: translateY(1px) scale(0.96) !important;
        box-shadow: 0 2px 8px rgba(48, 209, 88, 0.22) !important;
        filter: brightness(0.95) !important;
    }
    div.stButton > button:disabled,
    div.stButton > button[kind="primary"]:disabled,
    .st-key-btn_add_expense button:disabled,
    .st-key-btn_set_budget button:disabled,
    .st-key-btn_finish_week button:disabled {
        background: rgba(48, 209, 88, 0.16) !important;
        color: #7c877f !important;
        border: 1px solid rgba(48, 209, 88, 0.14) !important;
        box-shadow: none !important;
        transform: none !important;
        opacity: 0.65 !important;
    }

    div[data-testid="stElementContainer"]:has(.profile-btn-marker),
    div.element-container:has(.profile-btn-marker) {
        display: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) div.stButton {
        display: flex !important;
        justify-content: flex-end !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) div.stButton > button {
        width: 48px !important;
        height: 48px !important;
        min-height: 48px !important;
        padding: 0 !important;
        border-radius: 50% !important;
        background: linear-gradient(135deg, #30d158, #21c354) !important;
        color: #000000 !important;
        font-size: 1.15rem !important;
        font-weight: 800 !important;
    }
    .app-kicker {
        font-size: 0.78rem;
        font-weight: 800;
        letter-spacing: 1.6px;
        color: #30d158 !important;
        margin-bottom: 2px;
    }
    .app-title {
        font-size: 3.1rem;
        font-weight: 800;
        letter-spacing: -1.2px;
        line-height: 1.05;
        color: #ffffff !important;
    }

    div[data-testid="stElementContainer"]:has(.sidebar-profile-marker),
    div.element-container:has(.sidebar-profile-marker) {
        display: none !important;
    }
    .st-key-btn_sidebar_profile button,
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sidebar-profile-marker) + div div.stButton > button,
    .st-key-btn_sidebar_profile button:focus,
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sidebar-profile-marker) + div div.stButton > button:focus,
    .st-key-btn_sidebar_profile button:focus-visible,
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sidebar-profile-marker) + div div.stButton > button:focus-visible,
    .st-key-btn_sidebar_profile button:active,
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sidebar-profile-marker) + div div.stButton > button:active {
        width: auto !important;
        min-width: 88px !important;
        height: 32px !important;
        min-height: 32px !important;
        padding: 0 14px !important;
        border-radius: 999px !important;
        background: linear-gradient(135deg, #30d158, #21c354) !important;
        color: #000000 !important;
        font-size: 0.8rem !important;
        font-weight: 800 !important;
        outline: none !important;
    }
    .st-key-btn_sidebar_profile button p,
    .st-key-btn_sidebar_profile button div {
        color: #000000 !important;
        font-size: 0.8rem !important;
        font-weight: 800 !important;
    }

    div[data-testid="stElementContainer"]:has(.op-box-marker),
    div.element-container:has(.op-box-marker) {
        display: none !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.op-box-marker):not(:has(div[data-testid="stVerticalBlockBorderWrapper"] .op-box-marker)) {
        background: #1c1c1e !important;
        border: 1px solid rgba(255, 255, 255, 0.07) !important;
        border-radius: 28px !important;
        padding: 14px 16px 10px 16px !important;
        margin-bottom: 14px !important;
    }

    @keyframes ringFillAnim {
        from {
            stroke-dashoffset: var(--ring-circ);
        }
        to {
            stroke-dashoffset: var(--ring-offset);
        }
    }
    @keyframes ringCapAnim {
        from {
            transform: rotate(0deg) translate(0px, -52px);
        }
        to {
            transform: rotate(var(--cap-deg)) translate(0px, -52px);
        }
    }
    @keyframes ringPulseRed {
        0%, 100% {
            filter: drop-shadow(0 0 2px rgba(255, 55, 95, 0.4));
        }
        50% {
            filter: drop-shadow(0 0 8px rgba(255, 55, 95, 0.8));
        }
    }
    .ring-progress {
        animation: ringFillAnim 0.85s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        transition: stroke 0.35s ease;
    }
    .ring-cap {
        animation: ringCapAnim 0.85s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .ring-full-red .ring-progress {
        animation: ringFillAnim 0.85s cubic-bezier(0.22, 1, 0.36, 1) forwards,
                   ringPulseRed 1.8s ease-in-out infinite 0.85s;
    }

    .ring-card {
        background: #1c1c1e;
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 28px;
        padding: 20px 22px 18px 22px;
        margin: 12px 0 14px 0;
        transition: border-color 0.35s ease, box-shadow 0.35s ease;
    }
    .ring-card.ring-card-full {
        border-color: rgba(255, 55, 95, 0.45);
        box-shadow: 0 0 16px rgba(255, 55, 95, 0.12);
    }
    .ring-head {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 4px 10px;
        margin-bottom: 8px;
    }
    .ring-week {
        font-size: 1.2rem;
        font-weight: 800;
        color: #ffffff !important;
    }
    .ring-dates {
        font-size: 0.8rem;
        font-weight: 600;
        color: #8e8e93 !important;
    }
    .ring-body {
        display: flex;
        align-items: center;
        gap: 22px;
        padding: 6px 0 16px 0;
    }
    .ring-wrap {
        flex: 0 0 auto;
        display: flex;
    }
    .ring-main {
        flex: 1 1 auto;
        min-width: 0;
    }
    .ring-main-label {
        font-size: 1.02rem;
        font-weight: 500;
        color: #f5f5f7 !important;
    }
    .ring-main-val {
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -0.5px;
        line-height: 1.15;
        word-break: break-word;
        transition: color 0.35s ease;
    }
    .ring-main-sub {
        font-size: 0.8rem;
        color: #8e8e93 !important;
        margin-top: 4px;
    }
    .ring-foot {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
        gap: 12px 16px;
        border-top: 1px solid rgba(255, 255, 255, 0.07);
        padding-top: 14px;
    }
    .stat-label {
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.9px;
        text-transform: uppercase;
        color: #8e8e93 !important;
        margin-bottom: 2px;
    }
    .stat-val {
        font-size: 1.05rem;
        font-weight: 800;
        color: #ffffff !important;
        word-break: break-word;
    }

    .cat-card {
        background: #1c1c1e;
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 26px;
        padding: 16px 16px 14px 16px;
        margin-bottom: 10px;
    }
    .cat-card-title {
        font-weight: 800;
        font-size: 1.05rem;
        color: #ffffff !important;
    }
    .cat-card-sub {
        font-size: 0.82rem;
        font-weight: 500;
        color: #8e8e93 !important;
        margin-top: 2px;
    }
    .cat-card-val {
        font-size: 1.6rem;
        font-weight: 800;
        letter-spacing: -0.5px;
        margin-top: 2px;
    }
    .cat-bars {
        display: flex;
        align-items: flex-end;
        gap: 3px;
        height: 38px;
        margin-top: 10px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    .cat-bar {
        width: 5px;
        min-height: 4px;
        border-radius: 3px 3px 0 0;
        display: inline-block;
    }
    .cat-card-vec {
        font-size: 0.72rem;
        color: #8e8e93 !important;
        word-break: break-word;
        margin-top: 6px;
    }

    div[data-testid="stHorizontalBlock"]:has(.week-box-marker) div.stButton > button {
        border-radius: 18px !important;
        padding: 0.75rem 0.5rem !important;
        line-height: 1.4 !important;
    }

    .op-desc {
        text-align: justify;
        color: #8e8e93 !important;
        font-size: 0.88rem;
        background: #18181a;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 12px 14px;
        margin-top: 2px;
        margin-bottom: 14px;
    }
    .op-desc strong {
        color: #f5f5f7 !important;
    }

    div[data-testid="stElementContainer"]:has(.op-header-marker),
    div.element-container:has(.op-header-marker) {
        display: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) {
        align-items: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button {
        border-radius: 999px !important;
        font-size: 0.85rem !important;
        padding: 0.38rem 0.75rem !important;
    }

    div[role="dialog"] div[data-testid="stHorizontalBlock"] div.stButton > button {
        border-radius: 999px !important;
        font-size: 0.9rem !important;
    }

    section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] div.stButton > button {
        border-radius: 12px !important;
        padding: 0.25rem 0.35rem !important;
        font-size: 0.85rem !important;
    }

    @media (max-width: 768px) {
        .block-container {
            padding-top: 2.8rem !important;
            padding-left: 0.9rem !important;
            padding-right: 0.9rem !important;
            padding-bottom: 2rem !important;
        }
        h1 {
            font-size: 1.55rem !important;
            line-height: 1.2 !important;
        }
        h2, h3 {
            font-size: 1.2rem !important;
        }
        .app-title {
            font-size: 2.1rem;
        }
        div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) {
            flex-direction: row !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) > div:first-child {
            flex: 1 1 auto !important;
            width: auto !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) > div:last-child {
            flex: 0 0 56px !important;
            width: 56px !important;
            min-width: 56px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) {
            flex-direction: row !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:first-child {
            width: 34% !important;
            flex: 1 1 34% !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:not(:first-child) {
            width: 33% !important;
            flex: 1 1 33% !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button {
            font-size: 0.72rem !important;
            padding: 0.38rem 0.3rem !important;
        }
        .ring-card {
            padding: 16px 16px 14px 16px;
        }
        .ring-body {
            gap: 14px;
        }
        .ring-main-val {
            font-size: 1.55rem;
        }
        .ring-foot {
            grid-template-columns: repeat(2, 1fr);
        }
        .cat-card-val {
            font-size: 1.35rem;
        }
        div[data-testid="stHorizontalBlock"]:has(.cat-card),
        div[data-testid="stHorizontalBlock"]:has(.week-box-marker) {
            flex-wrap: wrap !important;
            gap: 6px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.cat-card) > div,
        div[data-testid="stHorizontalBlock"]:has(.week-box-marker) > div {
            width: calc(50% - 4px) !important;
            flex: 1 1 calc(50% - 4px) !important;
            min-width: calc(50% - 4px) !important;
        }
        div.stButton > button {
            padding: 0.55rem 0.6rem !important;
            font-size: 0.88rem !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.profile-btn-marker) div.stButton > button {
            padding: 0 !important;
            font-size: 1.15rem !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Internal category keys never change; the user can rename the first three
# (display labels only) while the 4th always stays "Others".
CATEGORIES = ["Food", "Transportation", "Bills", "Others"]
DEFAULT_CAT_NAMES = {c: c for c in CATEGORIES}
CAT_CODES = {
    "Food": "F",
    "Transportation": "T",
    "Bills": "B",
    "Others": "O",
}
CAT_LABELS = dict(DEFAULT_CAT_NAMES)
CAT_COLORS = {
    "Food": "#30d158",
    "Transportation": "#0a84ff",
    "Bills": "#bf5af2",
    "Others": "#ff375f",
}

# 4 full weeks (28 days) + a partial week 5 that covers the leftover 2-3 days.
WEEKS_PER_PERIOD = 5

if "logged_in" not in st.session_state:
  st.session_state.logged_in = False
if "auth_username" not in st.session_state:
  st.session_state.auth_username = ""
if "auth_view" not in st.session_state:
  st.session_state.auth_view = "landing"
if "page" not in st.session_state:
  st.session_state.page = "profile"
if "user_name" not in st.session_state:
  st.session_state.user_name = ""
if "profile_complete" not in st.session_state:
  st.session_state.profile_complete = False
if "monthly_budget" not in st.session_state:
  st.session_state.monthly_budget = 20000.0
if "weekly_budget" not in st.session_state:
  st.session_state.weekly_budget = 0.0
if "weekly_budget_set" not in st.session_state:
  st.session_state.weekly_budget_set = False
if "week_start_date" not in st.session_state:
  st.session_state.week_start_date = datetime.date(2026, 11, 23)
if "week_counter" not in st.session_state:
  st.session_state.week_counter = 1
if "cat_names" not in st.session_state:
  st.session_state.cat_names = dict(DEFAULT_CAT_NAMES)

if "active_cat_vectors" not in st.session_state:
  st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
if "active_entries" not in st.session_state:
  st.session_state.active_entries = []
if "saved_weeks" not in st.session_state:
  st.session_state.saved_weeks = []
if "carryover_notice" not in st.session_state:
  st.session_state.carryover_notice = ""
if "profile_view" not in st.session_state:
  st.session_state.profile_view = "Info"
if "calc_month_label" not in st.session_state:
  st.session_state.calc_month_label = None
if "profile_msg" not in st.session_state:
  st.session_state.profile_msg = None
if "editing_expense_id" not in st.session_state:
  st.session_state.editing_expense_id = None
if "sidebar_tab" not in st.session_state:
  st.session_state.sidebar_tab = "week"
if "show_actions" not in st.session_state:
  st.session_state.show_actions = False
if "tour_active" not in st.session_state:
  st.session_state.tour_active = True
if "tour_step" not in st.session_state:
  st.session_state.tour_step = 0
if "tour_done" not in st.session_state:
  st.session_state.tour_done = False
if "tour_guest_skipped" not in st.session_state:
  st.session_state.tour_guest_skipped = False
if "tour_scrolled" not in st.session_state:
  st.session_state.tour_scrolled = None


def set_sidebar_tab(tab):
  st.session_state.sidebar_tab = tab


def toggle_actions():
  st.session_state.show_actions = not st.session_state.show_actions


def sb_vector_grid(v):
  vals = list(v or [0, 0, 0, 0])
  head = "".join(
      f'<div style="font-weight: 800; color: {CAT_COLORS[c]};">{html.escape(CAT_CODES[c])}</div>'
      for c in CATEGORIES
  )
  body = "".join(f'<div style="color: #f5f5f7;">{x}</div>' for x in vals)
  return (
      '<div style="display: grid; grid-template-columns: repeat(4, 1fr);'
      " text-align: center; background: #1c1c1e; border: 1px solid"
      " rgba(255, 255, 255, 0.08); border-radius: 10px; padding: 6px 2px;"
      ' margin-top: 4px; font-size: 0.8rem;">'
      + head
      + body
      + "</div>"
  )


def rebuild_active_cat_vectors():
  vecs = {c: [] for c in CATEGORIES}
  for e in st.session_state.active_entries or []:
    cat = e.get("category")
    if cat in vecs:
      vecs[cat].append(round_money(e.get("price") or 0.0))
  st.session_state.active_cat_vectors = vecs


def compute_weekly_vector(cat_vectors_dict):
  return [
      category_dot_product_total(cat_vectors_dict.get(cat) or [])
      for cat in CATEGORIES
  ]


def delete_active_expense(entry_idx):
  if 0 <= entry_idx < len(st.session_state.active_entries):
    removed = st.session_state.active_entries.pop(entry_idx)
    if st.session_state.editing_expense_id == removed.get("id"):
      st.session_state.editing_expense_id = None
    rebuild_active_cat_vectors()
    sync_to_db()


def update_active_expense(
    entry_idx, new_name, new_price, new_cat, new_day_idx, new_day_label
):
  if 0 <= entry_idx < len(st.session_state.active_entries):
    existing = st.session_state.active_entries[entry_idx]
    st.session_state.active_entries[entry_idx] = {
        "id": existing.get("id") or str(uuid.uuid4()),
        "name": new_name.strip(),
        "price": round_money(new_price),
        "category": new_cat,
        "day_idx": new_day_idx,
        "day_label": new_day_label,
    }
    st.session_state.editing_expense_id = None
    rebuild_active_cat_vectors()
    sync_to_db()


def delete_saved_week(week_idx):
  if 0 <= week_idx < len(st.session_state.saved_weeks):
    deleted_week = st.session_state.saved_weeks.pop(week_idx)
    deleted_start = deleted_week.get("start_date")
    first_start = (
        deleted_start
        if week_idx == 0 or not st.session_state.saved_weeks
        else st.session_state.saved_weeks[0].get("start_date")
    )
    if isinstance(first_start, str):
      first_start = datetime.date.fromisoformat(first_start)

    if isinstance(first_start, datetime.date):
      cur = first_start
      period_start = cur
      for i, w in enumerate(st.session_state.saved_weeks):
        pos = i % WEEKS_PER_PERIOD
        if pos == 0:
          period_start = cur
        span = week_span_days(pos, period_start)
        end_d = cur + datetime.timedelta(days=span - 1)
        w["start_date"] = cur
        w["days"] = span
        w["date_range"] = (
            f"{cur.strftime('%b %d')} - {end_d.strftime('%b %d, %Y')}"
        )
        cur = cur + datetime.timedelta(days=span)
      st.session_state.week_start_date = cur

    for i, w in enumerate(st.session_state.saved_weeks, start=1):
      w["week_num"] = i

    st.session_state.week_counter = len(st.session_state.saved_weeks) + 1
    st.session_state.carryover_notice = (
        "Deleted a recorded week and updated week dates and period spent"
        " total."
    )
    sync_to_db()


def get_current_cycle_finished_spent():
  cycle_start_idx = (
      (st.session_state.week_counter - 1) // WEEKS_PER_PERIOD
  ) * WEEKS_PER_PERIOD
  finished_in_cycle = st.session_state.saved_weeks[cycle_start_idx:]
  return round_money(
      sum(round_money(w.get("total") or 0.0) for w in finished_in_cycle)
  )


@st.dialog("Confirm Delete Expense")
def hud_confirm_delete_expense(entry_idx, entry_id):
  if entry_id:
    found_idx = next(
        (
            i
            for i, e in enumerate(st.session_state.active_entries)
            if e.get("id") == entry_id
        ),
        None,
    )
    if found_idx is None:
      st.warning("This expense was already removed.")
      if st.button("Close", key="close_missing_exp_dlg"):
        st.rerun()
      return
    entry_idx = found_idx

  if not (0 <= entry_idx < len(st.session_state.active_entries)):
    st.warning("This expense was already removed.")
    if st.button("Close", key="close_invalid_exp_dlg"):
      st.rerun()
    return

  item = st.session_state.active_entries[entry_idx]
  st.write(
      f"Delete **{item['name']}** (₱{item['price']:,.2f},"
      f" {cat_label(item['category'])})?"
  )
  st.caption("This removes it from your current week and updates your totals.")

  c1, c2 = st.columns(2)
  with c1:
    if st.button("Yes, Delete", key="dlg_confirm_exp_yes", type="primary"):
      delete_active_expense(entry_idx)
      st.rerun()
  with c2:
    if st.button("Cancel", key="dlg_confirm_exp_no"):
      st.rerun()


@st.dialog("Confirm Delete Week")
def hud_confirm_delete_week(week_idx):
  if not (0 <= week_idx < len(st.session_state.saved_weeks)):
    st.warning("This week was already removed.")
    if st.button("Close", key="close_missing_wk_dlg"):
      st.rerun()
    return

  rec = st.session_state.saved_weeks[week_idx]
  st.write(
      f"Delete **Week {rec['week_num']}** ({rec['date_range']}) with total"
      f" **₱{rec['total']:,.2f}**?"
  )
  st.caption(
      "Remaining weeks will renumber and shift their dates to stay in order."
  )

  c1, c2 = st.columns(2)
  with c1:
    if st.button("Yes, Delete", key="dlg_confirm_wk_yes", type="primary"):
      delete_saved_week(week_idx)
      st.rerun()
  with c2:
    if st.button("Cancel", key="dlg_confirm_wk_no"):
      st.rerun()


@st.dialog("Linear Algebra Formula")
def hud_show_formula(action_num):
  codes = [CAT_CODES[c] for c in CATEGORIES]
  legend = "\n".join(
      f"- **{CAT_CODES[c]}** = {cat_label(c)}" for c in CATEGORIES
  )
  st.info(f"**Category Vector Legend {code_vec_str()}:**\n{legend}")

  w_sym = ",\\; ".join(codes)
  p_sym = ",\\; ".join(f"{c}_P" for c in codes)
  w_sum = " + ".join(codes)
  p_sum = " + ".join(f"{c}_P" for c in codes)
  period_vec = (
      r"\vec{P} = \vec{w}_1 + \vec{w}_2 + \vec{w}_3 + \vec{w}_4 + \vec{w}_5 = ["
      + p_sym
      + "]"
  )
  period_total = (
      r"\text{Total Period Expense} = \vec{P} \cdot [1, 1, 1, 1] = " + p_sum
  )

  if action_num == 1:
    st.subheader("1. View Total Expense per Period")
    st.write("**Dot Product per Category & Weekly Total:**")
    st.latex(
        r"\text{Category Total} = \vec{c} \cdot \vec{1} = \sum_{i=1}^{n} c_i"
        r" \times 1"
    )
    st.latex(r"\vec{w} = [" + w_sym + "]")
    st.latex(r"\text{Weekly Total} = \vec{w} \cdot [1, 1, 1, 1] = " + w_sum)
    st.write("**Total Period Expense (5 Weeks Combined):**")
    st.latex(period_vec)
    st.latex(period_total)
    st.caption(
        "Week 5 only covers the last 2-3 days of the period; unused days"
        " count as 0."
    )
  elif action_num == 2:
    st.subheader("2. Total Expense Per Period")
    st.write(
        "**Vector Addition of 5 Weekly Vectors (Total Period Expense):**"
    )
    st.latex(period_vec)
    st.latex(period_total)
  elif action_num == 3:
    st.subheader("2. Spend INC/DEC")
    st.write("**1. Difference Vector (Vector Subtraction):**")
    st.caption(
        "Where $\\vec{P}_B$ is the newer period and $\\vec{P}_A$ is the"
        " previous/older period."
    )
    st.latex(r"\vec{R} = \vec{P}_B - \vec{P}_A")
    st.write("**2. Percentage Change (Total-Period) (Scalar Multiplication):**")
    st.caption(
        "Under the 100 in the denominator, a dot product ($\\vec{P}_A \\cdot"
        " [1, 1, 1, 1]$) is applied to get a decimal value as a scalar"
        " multiplier."
    )
    st.latex(
        r"\vec{P} = \left(\frac{100}{\vec{P}_A \cdot [1, 1, 1, 1]}\right)"
        r" \cdot \vec{R}"
    )
    st.write("**3. Peso Difference (Dot Product with All-Ones Vector):**")
    st.caption(
        "Each period vector is multiplied elementwise by an all-ones vector"
        " $\\vec{1} = [1, 1, 1, 1]$ and summed to get a scalar total, then"
        " Period A is subtracted from Period B."
    )
    st.latex(
        r"\text{Dot}_A = \vec{P}_A \cdot [1, 1, 1, 1], \quad \text{Dot}_B ="
        r" \vec{P}_B \cdot [1, 1, 1, 1]"
    )
    st.latex(r"\text{Peso Difference} = \text{Dot}_B - \text{Dot}_A")


@st.dialog("Add Expense")
def hud_add_expense():
  if not st.session_state.weekly_budget_set or st.session_state.weekly_budget <= 0:
    st.error("Please set a weekly budget first before adding expenses.")
    return

  start_date = st.session_state.week_start_date
  day_options = {}
  for idx in range(get_current_week_span()):
    d = start_date + datetime.timedelta(days=idx)
    label = f"{d.strftime('%A')} ({d.strftime('%b %d, %Y')})"
    day_options[label] = idx

  current_spent = category_dot_product_total(
      compute_weekly_vector(st.session_state.active_cat_vectors)
  )
  finished_spent = get_current_cycle_finished_spent()
  remaining_monthly = max(
      0.0,
      round_money(
          st.session_state.monthly_budget - (finished_spent + current_spent)
      ),
  )
  remaining_week = round_money(st.session_state.weekly_budget - current_spent)

  st.caption(
      f"Weekly Budget: ₱{st.session_state.weekly_budget:,.2f} (Remaining:"
      f" ₱{remaining_week:,.2f}) | Remaining Period Budget:"
      f" ₱{remaining_monthly:,.2f}"
  )

  exp_name = st.text_input("Name Expense", placeholder="e.g., Lunch, Jeepney")
  exp_price = st.number_input(
      "Add Price (₱)",
      min_value=0.0,
      max_value=remaining_monthly if remaining_monthly > 0 else 0.0,
      value=0.0,
      step=10.0,
  )

  clean_preview_price = round_money(exp_price)
  if clean_preview_price > 0 and clean_preview_price > remaining_week:
    over_week_amt = round_money(clean_preview_price - remaining_week)
    st.warning(
        f"This expense is ₱{over_week_amt:,.2f} over your remaining weekly"
        f" budget (₱{remaining_week:,.2f} left this week). Saving it will"
        " push your weekly ring full or over."
    )

  exp_cat = st.selectbox(
      "Select its Category", CATEGORIES, format_func=cat_label
  )
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense", type="primary"):
    clean_price = round_money(exp_price)
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif clean_price <= 0:
      st.warning("Enter a price greater than 0.")
    elif clean_price > remaining_monthly:
      st.error(
          "Cannot exceed remaining period budget of"
          f" ₱{remaining_monthly:,.2f}!"
      )
    else:
      day_idx = day_options[exp_day_label]
      st.session_state.active_entries.append({
          "id": str(uuid.uuid4()),
          "name": exp_name.strip(),
          "price": clean_price,
          "category": exp_cat,
          "day_idx": day_idx,
          "day_label": exp_day_label,
      })
      rebuild_active_cat_vectors()
      sync_to_db()
      st.rerun()


@st.dialog("Set Budget Per Week")
def hud_set_budget():
  monthly_cap = round_money(st.session_state.monthly_budget)
  finished_spent = get_current_cycle_finished_spent()
  max_allowed_weekly = max(0.0, round_money(monthly_cap - finished_spent))

  st.info(
      f"**Period Budget:** ₱{monthly_cap:,.2f}  |  **Already Spent This"
      f" Period:** ₱{finished_spent:,.2f}\n\n"
      f"**Maximum Weekly Budget Allowed:** ₱{max_allowed_weekly:,.2f}"
  )

  current_b = min(round_money(st.session_state.weekly_budget), max_allowed_weekly)
  if max_allowed_weekly > 0:
    slider_val = st.slider(
        f"Weekly Budget Slider (Max: ₱{max_allowed_weekly:,.2f})",
        min_value=0.0,
        max_value=max_allowed_weekly,
        value=current_b,
        step=50.0 if max_allowed_weekly >= 50 else 1.0,
    )
    use_custom = st.checkbox("Type exact amount instead", value=False)
    if use_custom:
      final_budget = st.number_input(
          f"Custom Weekly Budget (Max ₱{max_allowed_weekly:,.2f})",
          min_value=0.0,
          max_value=max_allowed_weekly,
          value=current_b,
          step=50.0,
      )
    else:
      final_budget = slider_val
  else:
    final_budget = 0.0
    st.warning("Your period budget has been fully used up.")

  if st.button("Save Weekly Budget", type="primary"):
    clean_budget = round_money(final_budget)
    if clean_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    elif clean_budget > max_allowed_weekly:
      st.error(
          "Cannot exceed remaining period budget of"
          f" ₱{max_allowed_weekly:,.2f}!"
      )
    else:
      st.session_state.weekly_budget = clean_budget
      st.session_state.weekly_budget_set = True
      sync_to_db()
      st.rerun()


@st.dialog("Week Daily Breakdown")
def hud_week_details(week_record):
  st.subheader(f"Week {week_record['week_num']} ({week_record['date_range']})")
  start_d = week_record["start_date"]
  if isinstance(start_d, str):
    start_d = datetime.date.fromisoformat(start_d)
  entries = week_record["entries"] or []
  span = int(week_record.get("days") or 7)

  for idx in range(7):
    day_items = [e for e in entries if e["day_idx"] == idx]
    if idx >= span and not day_items:
      st.write(f"**Day {idx + 1}:** not in this period (₱0.00)")
      continue
    d = start_d + datetime.timedelta(days=idx)
    day_vec = [e["price"] for e in day_items]
    day_total = category_dot_product_total(day_vec)
    st.write(
        f"**{d.strftime('%A')} ({d.strftime('%b %d')}):** ₱{day_total:,.2f}"
    )
    if day_items:
      details = ", ".join(
          f"{e['name']} ({CAT_CODES[e['category']]}: ₱{e['price']:,.2f})"
          for e in day_items
      )
      st.caption(f"   ↳ {details}")

  st.divider()
  st.write(f"**Category Vector {code_vec_str()}:** {week_record['vector']}")
  st.success(f"Week Total: ₱{week_record['total']:,.2f}")


def guide_chip(label):
  return (
      '<span style="display:inline-block;background:linear-gradient(135deg,'
      "#30d158,#21c354);color:#000000;font-weight:800;font-size:0.76rem;"
      'padding:1px 10px;border-radius:999px;margin:0 1px;">'
      f"{html.escape(label)}</span>"
  )


def build_guide_steps():
  c = guide_chip
  return [
      (
          "Landing Page",
          "Start by saying hello",
          "Welcome in! This is the first screen you will see. When you are"
          f" ready to begin, press {c('GET STARTED')} and it will take you to"
          " the sign up card.",
      ),
      (
          "Sign Up",
          "Create your account",
          "Enter your first name, last name, a username and a password, then"
          f" press {c('Create account')}. Usernames can use letters, numbers,"
          " dots, dashes and underscores. If you already have an account,"
          f" just tap {c('Log in')} under the heading instead.",
      ),
      (
          "Log In",
          "Come back anytime",
          "Returning? Type your username and password, then press"
          f" {c('Log In')}. New here? The {c('Create an account')} link under"
          " the form takes you back to sign up. Your data is saved to the"
          " cloud, so everything will be waiting for you.",
      ),
      (
          "Profile Setup",
          "Make the tracker yours",
          "Before tracking, set up a few details: your display name, names for"
          " your first three categories (the fourth is always Others), your"
          " <b>Period Budget</b>, and the <b>Week 1 Start Date</b>. A period"
          " follows a month's time of 30 or 31 days, so if you start on"
          " Nov 15, your period ends on Dec 14. When everything looks right,"
          f" press {c('Save & Continue to Tracker')}.",
      ),
      (
          "Main Page",
          "Meet your budget card",
          "This is your home base. The ring shows how much of this week's"
          " budget you have used, and the card shows what is left for the"
          " week and for the whole period. Tap the round"
          f" {c('+')} on the card to reveal your action buttons (it turns"
          f" into {c('×')} so you can hide them again).",
      ),
      (
          "Main Page",
          "Give your week a budget",
          f"Press {c('Set Budget Per Week')} and choose how much you want to"
          " spend this week. Use the slider for a quick pick, or tick"
          " <b>Type exact amount instead</b> if you have a specific number in"
          " mind. You can't go past what is left of your period budget, and"
          " you need this before adding expenses.",
      ),
      (
          "Main Page",
          "Log what you spend",
          f"Press {c('+ Add Expense')}, name the expense, enter the price,"
          " pick a category and the day it happened, then confirm with"
          f" {c('Save Expense')}. If it would push you past your weekly"
          " budget, you will get a friendly heads-up first.",
      ),
      (
          "Main Page",
          "Read your category cards",
          "Below the budget card, four cards show this week's total for each"
          " category, a few mini bars for your latest entries, and the"
          f" category vector underneath. Together they form your weekly vector"
          f" {c(code_vec_str())}, in the same order as the cards.",
      ),
      (
          "Main Page",
          "Fix or remove an entry",
          "Open <b>Logged Expenses This Week</b> to search or filter your"
          f" entries. Use {c('✏️ Edit')} to change the details or"
          f" {c('🗑️ Del')} to remove one. Totals update right away.",
      ),
      (
          "Main Page",
          "Wrap up the week",
          f"When the week is done, press {c('Finish Week')}. The week gets"
          " saved, any unspent budget carries over to the next week, and a"
          " new week begins. After Week 5, a brand new period starts and"
          " you set a fresh weekly budget.",
      ),
      (
          "Main Page",
          "Review your periods",
          "Scroll down to <b>1. View Total Expense per Period</b>. Tap a"
          " week box to see its daily breakdown, choose a period, then press"
          f" {c('Calculate Total Period Expense')} to see the total."
          " In <b>2. Spend INC/DEC</b>, pick Period A and Period B and press"
          f" {c('Compare Period A and Period B')} to see if you spent more or"
          f" less. Curious how it works? {c('Show Description')} and"
          f" {c('Show Formula')} explain each feature.",
      ),
      (
          "Main Page",
          "Sidebar shortcuts",
          f"The sidebar has two tabs: {c('Current Week')} lists this week's"
          f" expenses, and {c('Period')} shows every period with its weeks."
          f" At the bottom, the {c('⚙')} button opens your profile, where you"
          " can edit your info, update your account settings, reopen this"
          " guide, or log out.",
      ),
  ]


def render_guide():
  st.caption(
      "A quick walkthrough from the landing page to your main page. Take your"
      " time, there is no rush."
  )
  if st.session_state.get("logged_in"):
    if st.button("Start UI Tour", key="btn_start_tour", use_container_width=True):
      start_tour()
      st.rerun()
  cards = ""
  for n, (stage, title, body) in enumerate(build_guide_steps(), start=1):
    cards += (
        '<div style="display:flex;gap:12px;background:#18181a;border:1px solid'
        " rgba(255,255,255,0.08);border-radius:14px;padding:10px 12px;"
        'margin-bottom:8px;">'
        '<div style="flex:0 0 28px;height:28px;border-radius:50%;background:'
        "#30d158;color:#000;font-weight:800;display:flex;align-items:center;"
        f'justify-content:center;font-size:0.85rem;">{n}</div>'
        '<div style="min-width:0;">'
        '<div style="font-size:0.66rem;font-weight:700;letter-spacing:0.9px;'
        f'text-transform:uppercase;color:#8e8e93;">{html.escape(stage)}</div>'
        f'<div style="font-weight:800;color:#ffffff;">{html.escape(title)}</div>'
        '<div style="font-size:0.86rem;color:#a8b2a8;line-height:1.55;'
        f'margin-top:2px;">{body}</div>'
        "</div></div>"
    )
  st.markdown(cards, unsafe_allow_html=True)


@st.dialog("Info")
def hud_user_profile():
  btn_col1, btn_col2, btn_col3, btn_col4 = st.columns(4)
  with btn_col1:
    if st.button("Info", key="btn_profile_info", use_container_width=True):
      st.session_state.profile_view = "Info"
      st.session_state.profile_msg = None
  with btn_col2:
    if st.button(
        "Settings", key="btn_profile_settings", use_container_width=True
    ):
      st.session_state.profile_view = "Settings"
      st.session_state.profile_msg = None
  with btn_col3:
    if st.button("Guide", key="btn_profile_guide", use_container_width=True):
      st.session_state.profile_view = "Guide"
      st.session_state.profile_msg = None
  with btn_col4:
    if st.button("About", key="btn_profile_about", use_container_width=True):
      st.session_state.profile_view = "About"
      st.session_state.profile_msg = None

  st.divider()

  if st.session_state.profile_msg:
    kind, msg = st.session_state.profile_msg
    if kind == "success":
      st.success(msg)
    elif kind == "error":
      st.error(msg)
    elif kind == "warning":
      st.warning(msg)
    else:
      st.info(msg)

  if st.session_state.profile_view == "Info":
    st.write(f"**Name:** {st.session_state.user_name}")
    st.write(f"**Username:** @{st.session_state.auth_username}")
    st.write(f"**Period Budget:** ₱{st.session_state.monthly_budget:,.2f}")
    st.write(
        "**Weekly Budget:**"
        f" ₱{st.session_state.weekly_budget:,.2f}"
        if st.session_state.weekly_budget_set
        else "**Weekly Budget:** Not Set"
    )
    st.write(
        f"**Active Week:** Week {st.session_state.week_counter}"
        f" (Starts {st.session_state.week_start_date.strftime('%b %d, %Y')})"
    )
    st.write(
        "**Categories:** "
        + ", ".join(f"{cat_label(c)} ({CAT_CODES[c]})" for c in CATEGORIES)
    )
    st.write("")
    if st.button("Edit Profile Details", use_container_width=True):
      st.session_state.profile_msg = None
      st.session_state.page = "profile"
      st.rerun()

  elif st.session_state.profile_view == "Settings":
    st.write("**Change Name**")
    new_display_name = st.text_input(
        "New Name",
        value=st.session_state.user_name,
        key="settings_new_name",
    ).strip()
    if st.button("Update Name", key="btn_update_name"):
      if not new_display_name:
        st.session_state.profile_msg = ("warning", "Name cannot be empty.")
      elif new_display_name == st.session_state.user_name:
        st.session_state.profile_msg = ("info", "That is already your name.")
      else:
        st.session_state.user_name = new_display_name
        sync_to_db()
        st.session_state.profile_msg = ("success", "Name updated.")

    st.divider()

    st.write("**Change Username**")
    new_username = st.text_input(
        "New Username",
        value=st.session_state.auth_username,
        key="settings_new_user",
    ).strip()
    if st.button("Update Username", key="btn_update_user"):
      if not new_username:
        st.session_state.profile_msg = ("warning", "Username cannot be empty.")
      elif new_username == st.session_state.auth_username:
        st.session_state.profile_msg = ("info", "That is already your username.")
      else:
        try:
          existing = (
              supabase.table("users")
              .select("username")
              .eq("username", new_username)
              .execute()
          )
          exact_existing = [
              row
              for row in (existing.data or [])
              if row.get("username") == new_username
          ]
          if exact_existing:
            st.session_state.profile_msg = ("error", "Username already taken.")
          else:
            old_username = st.session_state.auth_username
            supabase.table("users").update({
                "username": new_username,
                "tracker_data": serialize_tracker_data(),
            }).eq("username", old_username).execute()
            st.session_state.auth_username = new_username
            st.session_state.profile_msg = ("success", "Username updated.")
        except Exception as e:
          st.session_state.profile_msg = (
              "error",
              f"Could not update username: {e}",
          )

    st.divider()

    st.write("**Change Password**")
    show_settings_pass = st.checkbox(
        "Show password", key="chk_show_settings_pass"
    )
    settings_pass_type = "default" if show_settings_pass else "password"
    curr_pass = st.text_input(
        "Current Password", type=settings_pass_type, key="settings_curr_pass"
    )
    new_pass = st.text_input(
        "New Password", type=settings_pass_type, key="settings_new_pass"
    )
    conf_pass = st.text_input(
        "Confirm New Password",
        type=settings_pass_type,
        key="settings_conf_pass",
    )
    if st.button("Update Password", key="btn_update_pass"):
      if not curr_pass or not new_pass or not conf_pass:
        st.session_state.profile_msg = ("warning", "Fill out all password fields.")
      elif len(new_pass) < 4:
        st.session_state.profile_msg = (
            "warning",
            "New password must be at least 4 characters.",
        )
      elif new_pass != conf_pass:
        st.session_state.profile_msg = ("error", "New passwords do not match.")
      else:
        try:
          res = (
              supabase.table("users")
              .select("password_hash")
              .eq("username", st.session_state.auth_username)
              .execute()
          )
          if not res.data or not verify_password(
              curr_pass, res.data[0]["password_hash"]
          ):
            st.session_state.profile_msg = (
                "error",
                "Current password is incorrect.",
            )
          else:
            supabase.table("users").update(
                {"password_hash": hash_password(new_pass)}
            ).eq("username", st.session_state.auth_username).execute()
            st.session_state.profile_msg = ("success", "Password updated.")
        except Exception as e:
          st.session_state.profile_msg = (
              "error",
              f"Could not update password: {e}",
          )

    st.divider()

    st.markdown(
        '<div class="logout-btn-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if st.button("Log Out", key="btn_settings_logout", use_container_width=True):
      for k in list(st.session_state.keys()):
        del st.session_state[k]
      st.rerun()

  elif st.session_state.profile_view == "Guide":
    render_guide()

  elif st.session_state.profile_view == "About":
    st.write("**Expense Tracker**")
    st.write("Version 1.9")
    st.write("")
    st.write("**Description:**")
    st.write(
        "E.T helps you track every peso, set weekly budgets, and see exactly"
        " where your money goes. Expenses are grouped by **Period**: a Period"
        " follows a month's time of either 30 or 31 days, depending on the"
        " month it starts in. For example, a Period that starts on Nov 15"
        " ends on Dec 14, and the next one starts on Dec 15."
    )
    st.write("")
    st.write("**Credits:**")

    members = [
        ("Adan, Cecilia", ""),
        ("Tañoco, Avril", ""),
        ("Salazar, Nash", ""),
        ("Reyes, Juanis", ""),
        (
            "Taperla, Kurt Aron",
            "https://ph.linkedin.com/in/kurt-aron-taperla-3b3744452",
        ),
        ("Rivera, Shan Allen", "https://www.linkedin.com/in/shanallenrivera/"),
    ]

    linkedin_svg = """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="#0a66c2"><path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z"/></svg>"""

    cards_html = ""
    for name, url in members:
      if url:
        btn_html = f"""<a href="{url}" target="_blank" style="display: inline-flex; align-items: center; justify-content: center; background: rgba(255, 255, 255, 0.08); border: 1px solid rgba(255, 255, 255, 0.15); border-radius: 6px; padding: 4px 6px; text-decoration: none; flex-shrink: 0;" title="View LinkedIn">{linkedin_svg}</a>"""
      else:
        btn_html = f"""<span style="display: inline-flex; align-items: center; justify-content: center; background: rgba(255, 255, 255, 0.03); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 6px; padding: 4px 6px; opacity: 0.35; flex-shrink: 0;" title="No LinkedIn link added yet">{linkedin_svg}</span>"""

      cards_html += f"""<div style="display: flex; align-items: center; justify-content: space-between; gap: 6px; background: #18181a; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 12px; padding: 8px 10px;"><span style="font-size: 0.88rem;">{name}</span>{btn_html}</div>"""

    st.markdown(
        f"""<div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 4px; margin-bottom: 10px;">{cards_html}</div>""",
        unsafe_allow_html=True,
    )

    st.write("**Submitted to:**")
    st.write("Lauren Gillianne Closas")


@st.dialog("Week Options")
def hud_card_menu(week_num, date_label, status_text, remaining_monthly):
  st.write(f"**Week {week_num}** ({date_label})")
  st.info(status_text)
  st.write(f"**Left this period:** ₱{remaining_monthly:,.2f}")
  st.caption(f"Account: @{st.session_state.auth_username}")
  if st.button(
      "Edit Profile Details",
      key="dlg_card_edit_profile",
      use_container_width=True,
  ):
    st.session_state.page = "profile"
    st.rerun()
  if st.button(
      "Start UI Tour",
      key="dlg_card_start_tour",
      use_container_width=True,
  ):
    start_tour()
    st.rerun()


@st.dialog("Description")
def hud_show_description(title, desc_html):
  st.subheader(title)
  st.markdown(desc_html, unsafe_allow_html=True)


TRACKER_CSS = """
.stApp {
    background: #2b2e2b !important;
}
.stApp [data-testid="stAppViewContainer"],
.stApp [data-testid="stHeader"] {
    background: transparent !important;
}
.stApp section[data-testid="stSidebar"] {
    background: #141815 !important;
    border-right: 1px solid rgba(255, 255, 255, 0.05) !important;
}
.stApp section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    background: transparent !important;
}
div[data-testid="stElementContainer"]:has(.budget-card-marker),
div[data-testid="stElementContainer"]:has(.sb-footer-marker),
div.element-container:has(.budget-card-marker),
div.element-container:has(.sb-footer-marker) {
    display: none !important;
}

.hello-title {
    font-size: 2.3rem;
    font-weight: 800;
    letter-spacing: -0.8px;
    line-height: 1.1;
    color: #ffffff !important;
    margin-bottom: 2px;
}

/* ---- budget card ---- */
div[data-testid="stHorizontalBlock"]:has(.budget-card-marker) {
    position: relative !important;
    background: #1b211c !important;
    border: 1px solid rgba(255, 255, 255, 0.07) !important;
    border-radius: 26px !important;
    padding: 22px 26px !important;
    margin: 8px 0 14px 0 !important;
    gap: 0 !important;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
}
div[data-testid="stHorizontalBlock"]:has(.budget-card-full-marker) {
    border-color: rgba(255, 55, 95, 0.45) !important;
    box-shadow: 0 0 16px rgba(255, 55, 95, 0.12) !important;
}
div[data-testid="stHorizontalBlock"]:has(.budget-card-marker) .ring-foot {
    padding-right: 54px;
}
.bc-head {
    padding-right: 44px;
    margin-bottom: 2px;
}
@media (min-width: 769px) {
    div[data-testid="stHorizontalBlock"]:has(.budget-card-marker) .ring-foot {
        grid-template-columns: repeat(4, 1fr);
    }
}

.stApp .st-key-btn_card_menu {
    position: absolute !important;
    top: 10px;
    right: 18px;
    width: auto !important;
    z-index: 3;
}
.stApp .st-key-btn_card_menu div.stButton > button,
.stApp .st-key-btn_card_menu div.stButton > button:hover:not(:disabled),
.stApp .st-key-btn_card_menu div.stButton > button:active:not(:disabled) {
    background: transparent !important;
    color: #8e978e !important;
    border: none !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
    width: auto !important;
    min-height: 0 !important;
    height: 30px !important;
    padding: 0 10px !important;
    font-size: 1.3rem !important;
    font-weight: 700 !important;
    line-height: 1 !important;
    letter-spacing: 0 !important;
}
.stApp .st-key-btn_card_menu div.stButton > button:hover:not(:disabled) {
    color: #ffffff !important;
}
.stApp .st-key-btn_card_plus {
    position: absolute !important;
    right: 20px;
    bottom: 18px;
    width: auto !important;
    z-index: 3;
}
.stApp .st-key-btn_card_plus div.stButton > button {
    width: 40px !important;
    height: 40px !important;
    min-height: 40px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}
.stApp .st-key-btn_card_plus div.stButton > button p {
    font-size: 1.5rem !important;
    line-height: 1 !important;
    margin: 0 !important;
}

@media (max-width: 768px) {
    div[data-testid="stHorizontalBlock"]:has(.budget-card-marker) {
        padding: 18px 16px 64px 16px !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.budget-card-marker) .ring-foot {
        padding-right: 0;
    }
    .hello-title {
        font-size: 1.8rem;
    }
}

/* ---- sidebar ---- */
.sb-logo {
    line-height: 0;
    padding: 2px 0 6px 2px;
}
/* keep the logo pinned to the top of the sidebar while the list scrolls */
.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sb-logo) {
    position: sticky !important;
    top: 0;
    z-index: 6;
    background: #141815;
    padding: 6px 0 8px 0;
}
.sb-heading {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.9px;
    text-transform: uppercase;
    color: #8e978e !important;
    margin: 10px 0 2px 0;
}
.stApp .st-key-tab_week_active div.stButton > button,
.stApp .st-key-tab_month_active div.stButton > button,
.stApp .st-key-tab_week_idle div.stButton > button,
.stApp .st-key-tab_month_idle div.stButton > button {
    border-radius: 12px !important;
    padding: 0.45rem 0.3rem !important;
    font-size: 0.8rem !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-tab_week_idle div.stButton > button,
.stApp .st-key-tab_month_idle div.stButton > button {
    background: #1f231f !important;
    color: #9aa39a !important;
    border: 1px solid rgba(255, 255, 255, 0.06) !important;
    font-weight: 600 !important;
}
.stApp .st-key-tab_week_active div.stButton > button:hover:not(:disabled),
.stApp .st-key-tab_month_active div.stButton > button:hover:not(:disabled) {
    transform: none !important;
    box-shadow: none !important;
    filter: brightness(1.05) !important;
}
.stApp .st-key-tab_week_idle div.stButton > button:hover:not(:disabled),
.stApp .st-key-tab_month_idle div.stButton > button:hover:not(:disabled) {
    background: #282d28 !important;
    color: #ffffff !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.sb-month {
    background: #1b1f1b;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 12px;
    padding: 8px 10px;
    margin-top: 10px;
}
.sb-month-top {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    font-size: 0.88rem;
    font-weight: 700;
    color: #f5f5f7 !important;
}
.sb-week {
    font-size: 0.8rem;
    color: #8e978e !important;
    margin-bottom: 6px;
}
.sb-week-title strong,
.sb-week-total strong {
    color: #ffffff !important;
}

.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"]:has(.sb-logo):has(.sb-footer-marker) {
    flex: 1 1 0 !important;
    height: 100% !important;
    min-height: 0 !important;
    display: flex !important;
    flex-direction: column !important;
}
/* lock the whole sidebar to the screen so only the records list can scroll */
.stApp section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    height: 100% !important;
    overflow: hidden !important;
    display: flex !important;
    flex-direction: column !important;
}
.stApp section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
    flex: 0 0 auto !important;
    height: 2.4rem !important;
    min-height: 0 !important;
    padding-top: 0.4rem !important;
    padding-bottom: 0 !important;
    margin-bottom: 0 !important;
}
.stApp section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    flex: 1 1 0 !important;
    min-height: 0 !important;
    overflow: hidden !important;
    display: flex !important;
    flex-direction: column !important;
    padding-top: 0 !important;
    padding-bottom: 1rem !important;
}
.stApp section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div {
    flex: 1 1 0 !important;
    min-height: 0 !important;
}
/* only the records list scrolls; logo, tabs and the profile footer stay put */
.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > .st-key-sb_records,
.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(> .st-key-sb_records) {
    flex: 1 1 0 !important;
    min-height: 0 !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    padding-right: 4px;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sb-footer-marker) {
    flex-shrink: 0 !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.sb-footer-marker) {
    margin-top: auto !important;
    position: sticky !important;
    bottom: 0;
    z-index: 5;
    background: #141815;
    padding: 8px 0 8px 0;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-footer-marker) {
    background: #1d201d;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 16px;
    padding: 10px 12px;
    align-items: center !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-footer-marker) > div:first-child {
    flex: 1 1 auto !important;
    width: auto !important;
    min-width: 0 !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-footer-marker) > div:last-child {
    flex: 0 0 36px !important;
    width: 36px !important;
    min-width: 36px !important;
}
.sb-user {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
}
.sb-avatar {
    position: relative;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: #3a3f3a;
    color: #ffffff !important;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}
.sb-dot {
    position: absolute;
    right: 0;
    bottom: 0;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #30d158;
    border: 2px solid #1d201d;
}
.sb-user-text {
    min-width: 0;
}
.sb-user-name {
    font-size: 0.85rem;
    font-weight: 700;
    color: #ffffff !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.sb-user-handle {
    font-size: 0.7rem;
    color: #8e978e !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.stApp section[data-testid="stSidebar"] .st-key-btn_sidebar_settings div.stButton > button,
.stApp section[data-testid="stSidebar"] .st-key-btn_sidebar_settings div.stButton > button:hover:not(:disabled) {
    width: 34px !important;
    height: 34px !important;
    min-height: 34px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    background: #2a2e2a !important;
    color: #cfd6cf !important;
    font-size: 1rem !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp section[data-testid="stSidebar"] .st-key-btn_sidebar_settings div.stButton > button:hover:not(:disabled) {
    background: #353a35 !important;
    color: #ffffff !important;
}

/* ---- sidebar week rows: delete button vertically centered on the week card ---- */
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) {
    position: relative !important;
    display: block !important;
    gap: 0 !important;
    margin-top: 6px !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) > div:first-child {
    width: 100% !important;
    min-width: 0 !important;
    flex: none !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) .sb-week-title,
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) .sb-week-total {
    padding-right: 46px;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) > div:last-child {
    position: static !important;
    width: 0 !important;
    min-width: 0 !important;
    height: 0 !important;
    padding: 0 !important;
    flex: none !important;
    overflow: visible !important;
}
.stApp section[data-testid="stSidebar"] div[class*="st-key-saved_week_del_"] {
    position: absolute !important;
    top: 0 !important;
    right: 0 !important;
    transform: none !important;
    width: 38px !important;
    z-index: 3;
}
.stApp section[data-testid="stSidebar"] div[class*="st-key-saved_week_del_"] div.stButton {
    width: 38px !important;
    display: flex !important;
    justify-content: center !important;
}
.stApp section[data-testid="stSidebar"] div[class*="st-key-saved_week_del_"] div.stButton > button {
    width: 38px !important;
    min-width: 38px !important;
    height: 38px !important;
    min-height: 38px !important;
    padding: 0 !important;
    border-radius: 10px !important;
}
.stApp section[data-testid="stSidebar"] div[class*="st-key-saved_week_del_"] div.stButton > button p {
    font-size: 1rem !important;
    line-height: 1 !important;
    margin: 0 !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]:has(.sb-week-row-marker) .sb-week {
    margin-bottom: 4px;
}
"""


# ---------------------------------------------------------------------------
# Landing page + split-card Sign Up / Log In views
# ---------------------------------------------------------------------------

# Shared "login page" look for the Profile and Tracker pages: soft green-grey
# backdrop, one dark card holding the content, Poppins, rounded green-tinted
# inputs. (Must be injected first in its <style> tag because of the @import.)
THEME_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700;800&display=swap');
.stApp {
    background: #2b2e2b !important;
    min-height: 100vh;
}
.stApp [data-testid="stAppViewContainer"],
.stApp [data-testid="stHeader"] {
    background: transparent !important;
}
.stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stHeading"],
.stApp h1, .stApp h2, .stApp h3,
.stApp label, .stApp label p,
.stApp input, .stApp textarea,
.stApp button, .stApp button p {
    font-family: 'Poppins', sans-serif !important;
}

/* ---- the content card ---- */
.stApp [data-testid="stMainBlockContainer"],
.stApp .block-container {
    background: #141815 !important;
    border: 1px solid rgba(255, 255, 255, 0.06) !important;
    border-radius: 18px !important;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45) !important;
    max-width: 760px !important;
    width: calc(100% - 32px) !important;
    padding: 2.2rem 2.4rem 2.4rem 2.4rem !important;
    margin: 2.2rem auto 2.4rem auto !important;
}

/* ---- inputs (same tint as the login form) ---- */
input, textarea, select {
    background-color: transparent !important;
}
div[data-baseweb="input"],
div[data-baseweb="select"] > div:first-child {
    border: 1px solid transparent !important;
}
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"],
div[data-baseweb="select"] > div {
    background-color: #242a24 !important;
    border-color: transparent !important;
    border-radius: 8px !important;
}
div[data-baseweb="input"],
div[data-baseweb="select"] > div:first-child {
    border-radius: 8px !important;
}
div[data-baseweb="input"]:focus-within {
    border-color: rgba(120, 190, 110, 0.55) !important;
}
div[data-testid="stNumberInput"] button {
    background-color: #2d352d !important;
}
div[data-baseweb="popover"] ul,
div[data-baseweb="popover"] li,
div[role="listbox"] {
    background-color: #242a24 !important;
}
div[role="dialog"] {
    background-color: #181d19 !important;
    border: 1px solid rgba(255, 255, 255, 0.08) !important;
    border-radius: 18px !important;
}

/* ---- inner panels: a touch lighter than the card so they stay visible ---- */
div[data-testid="stExpander"] {
    background-color: #1a201b !important;
    border-color: rgba(255, 255, 255, 0.07) !important;
}
.stApp .cat-card {
    background: #1a201b;
}
.stApp div[data-testid="stVerticalBlockBorderWrapper"]:has(.op-box-marker):not(:has(div[data-testid="stVerticalBlockBorderWrapper"] .op-box-marker)) {
    background: #1a201b !important;
    border-color: rgba(255, 255, 255, 0.07) !important;
}

@media (max-width: 768px) {
    .stApp [data-testid="stMainBlockContainer"],
    .stApp .block-container {
        padding: 1.4rem 1rem 1.6rem 1rem !important;
        margin: 1rem auto 1.2rem auto !important;
        width: calc(100% - 20px) !important;
    }
}
"""

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")

SIGNUP_ART_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="420" height="620" viewBox="0 0 420 620">
<defs>
<linearGradient id="g1" x1="0" y1="1" x2="1" y2="0">
<stop offset="0" stop-color="#0c3517"/>
<stop offset="0.5" stop-color="#2b6a38"/>
<stop offset="1" stop-color="#5f9b63"/>
</linearGradient>
<linearGradient id="g2" x1="0.1" y1="1" x2="0.9" y2="0">
<stop offset="0" stop-color="#0d3a1a"/>
<stop offset="0.4" stop-color="#4f9456"/>
<stop offset="1" stop-color="#bcdca0"/>
</linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#000" stop-opacity="0"/>
<stop offset="1" stop-color="#000" stop-opacity="0.55"/>
</linearGradient>
<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="5"/></filter>
</defs>
<rect width="420" height="620" fill="#000"/>
<path d="M0 570 C110 530 190 400 250 250 S360 40 420 10 L420 620 L0 620 Z" fill="url(#g1)"/>
<path d="M70 620 C120 500 230 430 290 290 S372 110 420 62 L420 620 Z" fill="url(#g2)"/>
<path d="M70 620 C120 500 230 430 290 290 S372 110 420 62" fill="none" stroke="#e4f5cf" stroke-opacity="0.45" stroke-width="3" filter="url(#soft)"/>
<rect y="380" width="420" height="240" fill="url(#fade)"/>
</svg>"""

LOGIN_ART_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="420" height="620" viewBox="0 0 420 620">
<defs>
<filter id="b1" x="-50%" y="-80%" width="200%" height="260%"><feGaussianBlur stdDeviation="16"/></filter>
<filter id="b2" x="-50%" y="-80%" width="200%" height="260%"><feGaussianBlur stdDeviation="7"/></filter>
<linearGradient id="lime" x1="0" y1="0" x2="1" y2="0">
<stop offset="0" stop-color="#2f9e44" stop-opacity="0"/>
<stop offset="0.3" stop-color="#8fcf4f"/>
<stop offset="0.55" stop-color="#e3f58a"/>
<stop offset="0.8" stop-color="#6cc44a"/>
<stop offset="1" stop-color="#2f9e44" stop-opacity="0"/>
</linearGradient>
<radialGradient id="vig" cx="0.5" cy="0.5" r="0.75">
<stop offset="0.55" stop-color="#000" stop-opacity="0"/>
<stop offset="1" stop-color="#000" stop-opacity="0.65"/>
</radialGradient>
</defs>
<rect width="420" height="620" fill="#000"/>
<g transform="rotate(-42 210 310)">
<rect x="-220" y="110" width="860" height="46" fill="#1d7a33" opacity="0.85" filter="url(#b1)"/>
<rect x="-220" y="190" width="860" height="26" fill="#3fbf5a" opacity="0.6" filter="url(#b2)"/>
<rect x="-220" y="250" width="860" height="150" fill="url(#lime)" filter="url(#b1)"/>
<rect x="-220" y="292" width="860" height="46" fill="#f6ffbd" opacity="0.85" filter="url(#b2)"/>
<rect x="-220" y="430" width="860" height="38" fill="#2fbf6a" opacity="0.75" filter="url(#b1)"/>
<rect x="-220" y="500" width="860" height="22" fill="#47e08a" opacity="0.5" filter="url(#b2)"/>
</g>
<rect width="420" height="620" fill="url(#vig)"/>
</svg>"""

FULL_BLEED_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700;800&display=swap');
header[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
footer,
#MainMenu {
    display: none !important;
}
.stApp .block-container,
.stApp [data-testid="stMainBlockContainer"] {
    max-width: 100% !important;
    padding: 0 !important;
}
.stApp [data-testid="stMarkdownContainer"],
.stApp input,
.stApp button,
.stApp button p {
    font-family: 'Poppins', sans-serif !important;
}
div[data-testid="stElementContainer"]:has(.auth-card-marker),
div[data-testid="stElementContainer"]:has(.auth-right-marker),
div.element-container:has(.auth-card-marker),
div.element-container:has(.auth-right-marker) {
    display: none !important;
}
"""

LANDING_CSS = """
.stApp {
    background: linear-gradient(180deg, #101511 0%, #101511 26%, #182319 66%, #203121 100%) no-repeat fixed !important;
    min-height: 100vh;
}
.stApp [data-testid="stAppViewContainer"],
.stApp [data-testid="stHeader"] {
    background: transparent !important;
}
.landing-logo {
    padding: 38px 0 0 52px;
    line-height: 0;
}
.landing-hero {
    margin-top: 21vh;
    text-align: center;
    padding: 0 20px;
}
.landing-title {
    font-size: clamp(1.9rem, 5vw, 3.2rem);
    font-weight: 700;
    color: #f4f6f1 !important;
    letter-spacing: -0.5px;
    line-height: 1.1;
    text-transform: uppercase;
    margin: 0 0 18px 0;
}
.landing-sub {
    max-width: 440px;
    margin: 0 auto 6px auto;
    color: #98a698 !important;
    font-size: 0.82rem;
    line-height: 1.65;
}
.stApp .st-key-btn_get_started {
    align-self: center !important;
    width: auto !important;
    margin: 0 auto !important;
    display: flex !important;
    justify-content: center !important;
}
.stApp .st-key-btn_get_started div.stButton {
    display: flex !important;
    justify-content: center !important;
    width: auto !important;
}
.stApp .st-key-btn_get_started div.stButton > button {
    background: #2f3b2e !important;
    color: #ffffff !important;
    border: 1px solid rgba(255, 255, 255, 0.05) !important;
    border-radius: 22px !important;
    width: 240px !important;
    max-width: 88% !important;
    height: 58px !important;
    padding: 0 20px !important;
    font-size: 0.95rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.4px !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-btn_get_started div.stButton > button:hover:not(:disabled) {
    background: #3a4839 !important;
    color: #ffffff !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
    filter: none !important;
    transform: translateY(-2px) !important;
}
.stApp .st-key-btn_get_started div.stButton > button:active:not(:disabled) {
    background: #2a352a !important;
    transform: translateY(1px) scale(0.98) !important;
}
@media (max-width: 640px) {
    .landing-logo {
        padding: 24px 0 0 22px;
    }
    .landing-hero {
        margin-top: 18vh;
    }
}
"""

AUTH_CSS = """
.stApp {
    background: #2b2e2b !important;
    min-height: 100vh;
}
.stApp [data-testid="stAppViewContainer"],
.stApp [data-testid="stHeader"] {
    background: transparent !important;
}

/* ---- split card ---- */
div[data-testid="stHorizontalBlock"]:has(.auth-card-marker) {
    background: #141815 !important;
    border: 1px solid rgba(255, 255, 255, 0.06) !important;
    border-radius: 18px !important;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45) !important;
    padding: 10px !important;
    gap: 0 !important;
    max-width: 1000px !important;
    width: calc(100% - 32px) !important;
    margin: 9vh auto 0 auto !important;
    align-items: stretch !important;
}
:is(div[data-testid="stColumn"], div[data-testid="column"]):has(.auth-left-marker) {
    position: relative !important;
    min-height: 470px;
    border-radius: 14px;
    overflow: hidden;
    padding: 20px 22px !important;
    background: #000 url("__ART__") center / cover no-repeat !important;
}
:is(div[data-testid="stColumn"], div[data-testid="column"]):has(.auth-right-marker) {
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    padding: 28px 40px !important;
}
.auth-logo {
    line-height: 0;
}
.auth-heading {
    font-size: 2rem;
    font-weight: 400;
    color: #ffffff !important;
    line-height: 1.15;
    letter-spacing: -0.2px;
    margin: 0 0 2px 0;
}
.auth-heading-center {
    text-align: center;
    margin-bottom: 14px;
}
.inline-text {
    font-size: 0.78rem;
    color: #a8b2a8 !important;
    white-space: nowrap;
}
.stApp div[data-testid="stMarkdownContainer"]:has(.inline-text) p {
    margin: 0 !important;
}

/* ---- Back pill ---- */
.stApp .st-key-btn_auth_back {
    position: absolute !important;
    top: 20px;
    right: 20px;
    width: auto !important;
    z-index: 3;
}
.stApp .st-key-btn_auth_back div.stButton > button {
    background: #000000 !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 999px !important;
    padding: 3px 14px !important;
    height: auto !important;
    min-height: 0 !important;
    width: auto !important;
    font-size: 0.66rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.2px !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
    backdrop-filter: blur(4px);
}
.stApp .st-key-btn_auth_back div.stButton > button p {
    font-size: 0.66rem !important;
    margin: 0 !important;
}
.stApp .st-key-btn_auth_back div.stButton > button:hover:not(:disabled) {
    background: #1c1c1e !important;
    color: #ffffff !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}

/* ---- inputs ---- */
.stApp [data-testid="stTextInput"] div[data-baseweb="input"],
.stApp [data-testid="stTextInput"] div[data-baseweb="input"] > div,
.stApp [data-testid="stTextInput"] div[data-baseweb="base-input"] {
    background: #242a24 !important;
    border-radius: 8px !important;
    border-color: transparent !important;
}
.stApp [data-testid="stTextInput"] div[data-baseweb="input"] {
    border: 1px solid transparent !important;
}
.stApp [data-testid="stTextInput"] div[data-baseweb="input"]:focus-within {
    border-color: rgba(120, 190, 110, 0.55) !important;
}
.stApp [data-testid="stTextInput"] input {
    background: transparent !important;
    color: #e8ede8 !important;
    font-size: 0.82rem !important;
    padding: 12px 14px !important;
    height: 44px !important;
}
.stApp [data-testid="stTextInput"] input::placeholder {
    color: #6d776d !important;
    opacity: 1 !important;
}

/* ---- primary auth buttons ---- */
.stApp .st-key-btn_signup_submit,
.stApp .st-key-btn_login_submit {
    margin-top: 18px;
}
.stApp .st-key-btn_signup_submit div.stButton > button,
.stApp .st-key-btn_login_submit div.stButton > button {
    background: #273425 !important;
    color: #f2f5f0 !important;
    border: 1px solid rgba(255, 255, 255, 0.04) !important;
    border-radius: 8px !important;
    height: 46px !important;
    width: 100% !important;
    padding: 0 16px !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.2px !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-btn_signup_submit div.stButton > button:hover:not(:disabled),
.stApp .st-key-btn_login_submit div.stButton > button:hover:not(:disabled) {
    background: #304030 !important;
    color: #ffffff !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-btn_signup_submit div.stButton > button:active:not(:disabled),
.stApp .st-key-btn_login_submit div.stButton > button:active:not(:disabled) {
    background: #223020 !important;
    transform: scale(0.99) !important;
}

/* ---- inline text + link rows ---- */
div[data-testid="stHorizontalBlock"]:has(.inline-link-marker):not(:has(div[data-testid="stHorizontalBlock"] .inline-link-marker)) {
    flex-wrap: nowrap !important;
    align-items: center !important;
    justify-content: flex-start !important;
    gap: 6px !important;
}
div[data-testid="stHorizontalBlock"]:has(.inline-link-marker):not(:has(div[data-testid="stHorizontalBlock"] .inline-link-marker)) > div {
    width: auto !important;
    flex: 0 0 auto !important;
    min-width: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.inline-link-marker):not(:has(div[data-testid="stHorizontalBlock"] .inline-link-marker)) [data-testid="stVerticalBlock"] {
    gap: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.inline-link-marker):not(:has(div[data-testid="stHorizontalBlock"] .inline-link-marker)) p {
    margin: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.inline-center-marker):not(:has(div[data-testid="stHorizontalBlock"] .inline-link-marker)) {
    justify-content: center !important;
}
.stApp .st-key-btn_goto_login div.stButton > button,
.stApp .st-key-btn_goto_signup div.stButton > button,
.stApp .st-key-btn_goto_login div.stButton > button:hover:not(:disabled),
.stApp .st-key-btn_goto_signup div.stButton > button:hover:not(:disabled),
.stApp .st-key-btn_goto_login div.stButton > button:active:not(:disabled),
.stApp .st-key-btn_goto_signup div.stButton > button:active:not(:disabled) {
    background: transparent !important;
    color: #1ea7e1 !important;
    border: none !important;
    border-radius: 0 !important;
    padding: 0 !important;
    min-height: 0 !important;
    height: 1.5rem !important;
    line-height: 1.5rem !important;
    width: auto !important;
    font-size: 0.78rem !important;
    font-weight: 500 !important;
    letter-spacing: 0 !important;
    text-decoration: underline !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-btn_goto_login div.stButton > button:hover:not(:disabled),
.stApp .st-key-btn_goto_signup div.stButton > button:hover:not(:disabled) {
    color: #6fd0f5 !important;
}
.stApp .st-key-btn_goto_login div.stButton > button p,
.stApp .st-key-btn_goto_signup div.stButton > button p,
.stApp .st-key-btn_goto_login div.stButton > button div,
.stApp .st-key-btn_goto_signup div.stButton > button div {
    font-size: 0.78rem !important;
    line-height: 1.5rem !important;
    margin: 0 !important;
    color: #1ea7e1 !important;
}
.stApp .st-key-btn_goto_login,
.stApp .st-key-btn_goto_signup {
    height: 1.5rem !important;
    display: flex !important;
    align-items: center !important;
}
.stApp .inline-text {
    display: inline-block;
    line-height: 1.5rem !important;
    position: relative;
    top: -6px;
}

@media (max-width: 640px) {
    div[data-testid="stHorizontalBlock"]:has(.auth-card-marker) {
        margin-top: 4vh !important;
    }
    :is(div[data-testid="stColumn"], div[data-testid="column"]):has(.auth-left-marker) {
        min-height: 170px !important;
    }
    :is(div[data-testid="stColumn"], div[data-testid="column"]):has(.auth-right-marker) {
        padding: 22px 14px !important;
    }
    .auth-heading {
        font-size: 1.6rem;
    }
}
"""


def set_auth_view(view):
  st.session_state.auth_view = view


def svg_data_uri(svg):
  return "data:image/svg+xml;base64," + base64.b64encode(
      svg.encode("utf-8")
  ).decode("ascii")


def fetch_user_row(username):
  res = (
      supabase.table("users").select("*").eq("username", username).execute()
  )
  for row in res.data or []:
    if row.get("username") == username:
      return row
  return None


def complete_login(user_row):
  st.session_state.logged_in = True
  st.session_state.auth_username = user_row.get("username")
  saved_data = user_row.get("tracker_data") or {}
  if saved_data.get("user_name"):
    load_tracker_data(saved_data)
    st.session_state.page = (
        "tracker" if st.session_state.profile_complete else "profile"
    )
  else:
    st.session_state.page = "profile"
  st.rerun()


def render_landing():
  st.markdown(
      "<style>" + FULL_BLEED_CSS + LANDING_CSS + "</style>",
      unsafe_allow_html=True,
  )
  st.markdown(
      f'<div class="landing-logo">{brand_logo_html(46)}</div>',
      unsafe_allow_html=True,
  )
  st.markdown(
      '<div class="landing-hero">'
      '<div class="landing-title">Save some extra today!</div>'
      '<div class="landing-sub">Track every peso, set weekly budgets, and see'
      " exactly where your money goes, all in one simple dashboard.</div>"
      "</div>",
      unsafe_allow_html=True,
  )
  st.button(
      "GET STARTED",
      key="btn_get_started",
      on_click=set_auth_view,
      args=("signup",),
  )


def render_signup_form():
  st.markdown(
      '<div class="auth-heading">Create an account</div>',
      unsafe_allow_html=True,
  )
  link_text_col, link_btn_col = st.columns(2)
  with link_text_col:
    st.markdown(
        '<span class="inline-link-marker"></span>'
        '<span class="inline-text">Already have an account?</span>',
        unsafe_allow_html=True,
    )
  with link_btn_col:
    st.button(
        "Log in",
        key="btn_goto_login",
        on_click=set_auth_view,
        args=("login",),
    )

  fn_col, ln_col = st.columns(2)
  with fn_col:
    first_name = st.text_input(
        "First Name",
        key="signup_first",
        placeholder="First Name",
        label_visibility="collapsed",
    )
  with ln_col:
    last_name = st.text_input(
        "Last Name",
        key="signup_last",
        placeholder="Last Name",
        label_visibility="collapsed",
    )
  username = st.text_input(
      "Username",
      key="signup_username",
      placeholder="Username",
      label_visibility="collapsed",
  )
  password = st.text_input(
      "Password",
      type="password",
      key="signup_pass",
      placeholder="Enter your password",
      label_visibility="collapsed",
  )

  if st.button("Create account", key="btn_signup_submit"):
    first_name = first_name.strip()
    last_name = last_name.strip()
    username = username.strip()
    if not first_name or not last_name or not username or not password:
      st.warning("Fill out all fields.")
    elif not USERNAME_RE.match(username):
      st.warning(
          "Username must be 3-30 characters: letters, numbers, dots,"
          " dashes or underscores only."
      )
    elif len(password) < 4:
      st.warning("Password must be at least 4 characters.")
    else:
      try:
        if fetch_user_row(username) is not None:
          st.error("That username is already taken. Try logging in.")
        else:
          st.session_state.user_name = f"{first_name} {last_name}".strip()
          st.session_state.profile_complete = False
          st.session_state.monthly_budget = 20000.0
          st.session_state.weekly_budget = 0.0
          st.session_state.weekly_budget_set = False
          st.session_state.week_start_date = datetime.date(2026, 11, 23)
          st.session_state.week_counter = 1
          st.session_state.cat_names = dict(DEFAULT_CAT_NAMES)
          st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
          st.session_state.active_entries = []
          st.session_state.saved_weeks = []

          supabase.table("users").insert({
              "username": username,
              "password_hash": hash_password(password),
              "tracker_data": serialize_tracker_data(),
          }).execute()

          st.session_state.logged_in = True
          st.session_state.auth_username = username
          st.session_state.page = "profile"
          st.rerun()
      except Exception as e:
        st.error(f"Sign up failed: {e}")


def render_login_form():
  st.markdown(
      '<div class="auth-heading auth-heading-center">Welcome Back!</div>',
      unsafe_allow_html=True,
  )
  username = st.text_input(
      "Username",
      key="login_username",
      placeholder="Username",
      label_visibility="collapsed",
  )
  password = st.text_input(
      "Password",
      type="password",
      key="login_pass",
      placeholder="Enter your password",
      label_visibility="collapsed",
  )

  if st.button("Log In", key="btn_login_submit"):
    login_user = username.strip()
    if not login_user or not password:
      st.warning("Enter both username and password.")
    else:
      try:
        user_row = fetch_user_row(login_user)
        if user_row is None:
          st.error("Account not found.")
        elif not verify_password(password, user_row.get("password_hash")):
          st.error("Wrong password.")
        else:
          complete_login(user_row)
      except Exception as e:
        err_text = str(e)
        if "10060" in err_text or "timed out" in err_text.lower():
          st.error(
              "Login timed out reaching Supabase. Check if your Supabase"
              " project is paused or if your network/VPN is blocking the"
              " connection."
          )
        else:
          st.error(f"Login failed: {e}")

  link_text_col, link_btn_col = st.columns(2)
  with link_text_col:
    st.markdown(
        '<span class="inline-link-marker inline-center-marker"></span>'
        '<span class="inline-text">New here?</span>',
        unsafe_allow_html=True,
    )
  with link_btn_col:
    st.button(
        "Create an account",
        key="btn_goto_signup",
        on_click=set_auth_view,
        args=("signup",),
    )


def render_auth_card(view):
  art_uri = svg_data_uri(SIGNUP_ART_SVG if view == "signup" else LOGIN_ART_SVG)
  st.markdown(
      "<style>"
      + FULL_BLEED_CSS
      + AUTH_CSS.replace("__ART__", art_uri)
      + "</style>",
      unsafe_allow_html=True,
  )

  left, right = st.columns([0.9, 1.1])
  with left:
    st.markdown(
        '<span class="auth-card-marker auth-left-marker"></span>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="auth-logo">{brand_logo_html(44)}</div>',
        unsafe_allow_html=True,
    )
    st.button(
        "Back",
        key="btn_auth_back",
        on_click=set_auth_view,
        args=("landing",),
    )
  with right:
    st.markdown(
        '<span class="auth-right-marker"></span>', unsafe_allow_html=True
    )
    if view == "signup":
      render_signup_form()
    else:
      render_login_form()


# ---------------------------------------------------------------------------
# UI tour: dims the page, spotlights one real element, and shows a step card
# ---------------------------------------------------------------------------

AUTH_PAGES = ("landing", "signup", "login")

SIDEBAR_HINT = (
    " On a phone (or if you collapsed the sidebar), tap the arrow at the top"
    " left to open it first."
)


def tour_category_text():
  legend = ", ".join(f"{CAT_CODES[c]} = {cat_label(c)}" for c in CATEGORIES)
  return (
      "These four cards show this week's total for each category, with tiny"
      " bars for your latest entries and the category's own vector underneath."
      " Together they make your weekly vector "
      f"{code_vec_str()}, where {legend}. You can rename the first three"
      " categories from your profile."
  )


# page: where the step lives (landing / signup / login / profile / tracker)
# sel: CSS selector of the element to spotlight (must exist on that page)
# actions: True = make sure the "+" action buttons are showing for this step
# sidebar: True = the target lives in the sidebar (the main area gets dimmed too)
# radius: optional border-radius for non-button spotlight targets
# text: a string, or a function returning a string (for dynamic category labels)
TOUR_STEPS = [
    {
        "page": "landing",
        "kicker": "WELCOME",
        "title": "GET STARTED",
        "text": (
            "Welcome in! Whenever you feel ready, press GET STARTED and we'll"
            " open the sign up card together."
        ),
        "sel": ".st-key-btn_get_started button",
        "next": "NEXT",
    },
    {
        "page": "signup",
        "kicker": "SIGN UP",
        "title": "CREATE ACCOUNT",
        "text": (
            "Fill in your first and last name, choose a username and a"
            " password, then press Create account. Everything is saved to the"
            " cloud, so it will be waiting for you next time."
        ),
        "sel": ".st-key-btn_signup_submit button",
        "next": "NEXT",
    },
    {
        "page": "signup",
        "kicker": "SIGN UP",
        "title": "ALREADY HAVE AN ACCOUNT?",
        "text": (
            "If you have been here before, this Log in link takes you to the"
            " login card instead. Let's take a quick look."
        ),
        "sel": ".st-key-btn_goto_login button",
        "next": "NEXT",
    },
    {
        "page": "login",
        "kicker": "LOG IN",
        "title": "WELCOME BACK",
        "text": (
            "Type your username and password, then press Log In to pick up"
            " right where you left off. New here? The Create an account link"
            " below sends you back to sign up."
        ),
        "sel": ".st-key-btn_login_submit button",
        "next": "GOT IT",
    },
    {
        "page": "profile",
        "kicker": "PROFILE",
        "title": "PERIOD BUDGET",
        "text": (
            "Decide how much you'd like to spend in one Period. A Period"
            " follows a month's time of either 30 or 31 days, so this is your"
            " budget for that whole stretch."
        ),
        "sel": ".st-key-prof_period_budget",
        "next": "NEXT",
    },
    {
        "page": "profile",
        "kicker": "PROFILE",
        "title": "WEEK 1 START DATE",
        "text": (
            "Pick the day your first Period begins. If you start on Nov 15,"
            " that Period wraps up on Dec 14, and the next one starts on"
            " Dec 15."
        ),
        "sel": ".st-key-prof_start_date",
        "next": "NEXT",
    },
    {
        "page": "profile",
        "kicker": "PROFILE",
        "title": "SAVE & CONTINUE",
        "text": (
            "All set? Press Save & Continue to Tracker to head to your main"
            " page. Don't worry, you can change these details later from your"
            " profile."
        ),
        "sel": ".st-key-btn_save_profile button",
        "next": "GOT IT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "BUDGET CARD",
        "text": (
            "This card shows what's left for the week and for the whole"
            " Period. Tap the + button to reveal your action buttons, and tap"
            " it again whenever you want to tuck them away. The ⋯ menu at the"
            " top right of the card lets you replay this tour anytime."
        ),
        "sel": ".st-key-btn_card_plus button",
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "SET BUDGET PER WEEK",
        "text": (
            "Start each week by choosing how much you want to spend. Use the"
            " slider for a quick pick, or type an exact amount. You'll need"
            " this before adding any expenses."
        ),
        "sel": ".st-key-btn_set_budget button",
        "actions": True,
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "ADD EXPENSE",
        "text": (
            "Spent something? Press + Add Expense, name it, enter the price,"
            " then choose its category and the day it happened. We'll give you"
            " a gentle heads-up if it goes past your weekly budget."
        ),
        "sel": ".st-key-btn_add_expense button",
        "actions": True,
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "FINISH WEEK",
        "text": (
            "When the week is done, press Finish Week. It gets saved, any"
            " unspent budget carries over, and a new week begins. After Week"
            " 5, a fresh Period starts."
        ),
        "sel": ".st-key-btn_finish_week button",
        "actions": True,
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "CATEGORY CARDS & VECTORS",
        "text": tour_category_text,
        "sel": ".st-key-tour_cat_cards",
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "LOGGED EXPENSES THIS WEEK",
        "text": (
            "Open this section to see every entry for the week. Use Filter by"
            " Category and Search Expense Name to narrow the list, press"
            " ✏️ Edit to change an entry's name, price, category or day, or"
            " press 🗑️ Del to remove it (you'll be asked to confirm). Your"
            " totals and vectors update right away."
        ),
        "sel": ".st-key-tour_logged_expenses",
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "SIDEBAR",
        "title": "CURRENT WEEK & PERIOD TABS",
        "text": (
            "Switch between two views here. Current Week lists this week's"
            " expenses (🗑️ removes one), while Period shows every period with"
            " each week's total and category vector (🗑️ deletes a recorded"
            " week)." + SIDEBAR_HINT
        ),
        "sel": ".st-key-tour_sidebar_tabs",
        "sidebar": True,
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "SIDEBAR",
        "title": "PROFILE & SETTINGS",
        "text": (
            "The ⚙ button at the bottom of the sidebar opens your profile."
            " There you can view your info, change your name, username or"
            " password, reopen the Guide (and replay this tour), read About,"
            " or log out." + SIDEBAR_HINT
        ),
        "sel": ".st-key-btn_sidebar_settings",
        "sidebar": True,
        "radius": "50%",
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "TOTAL PER PERIOD",
        "text": (
            "Down here you can review your Periods. Pick one from the list and"
            " press Calculate Total Period Expense to see everything you spent"
            " in it."
        ),
        "sel": ".st-key-btn_calc_period button",
        "next": "NEXT",
    },
    {
        "page": "tracker",
        "kicker": "MAIN PAGE",
        "title": "COMPARE PERIODS",
        "text": (
            "Curious if you spent more or less than before? Choose Period A"
            " and Period B, then press Compare Period A and Period B. You can"
            " reopen this tour anytime from the Guide tab in your profile or"
            " the ⋯ menu on the budget card."
        ),
        "sel": ".st-key-btn_compare_periods button",
        "next": "FINISH",
    },
]


def current_page_key():
  if not st.session_state.get("logged_in"):
    return st.session_state.get("auth_view", "landing")
  return st.session_state.get("page", "profile")


def tour_prepare():
  """Works out which step to show on this page (or None to stay hidden)."""
  if not st.session_state.get("tour_active"):
    return None
  cur = current_page_key()
  steps = TOUR_STEPS
  i = max(0, min(int(st.session_state.get("tour_step", 0)), len(steps) - 1))
  if steps[i]["page"] != cur:
    j = next((k for k in range(i, len(steps)) if steps[k]["page"] == cur), None)
    if j is None and steps[i]["page"] in AUTH_PAGES and cur in AUTH_PAGES:
      j = next((k for k, s in enumerate(steps) if s["page"] == cur), None)
    if j is None:
      return None  # tour waits until the user reaches the next page
    i = j
    st.session_state.tour_step = i
  if steps[i].get("actions") and cur == "tracker":
    st.session_state.show_actions = True
  return i


def tour_can_back(i):
  if i <= 0:
    return False
  prev_page = TOUR_STEPS[i - 1]["page"]
  cur = current_page_key()
  if prev_page == cur:
    return True
  return (not st.session_state.get("logged_in")) and (
      prev_page in AUTH_PAGES and cur in AUTH_PAGES
  )


def tour_back():
  i = int(st.session_state.get("tour_step", 0))
  if tour_can_back(i):
    st.session_state.tour_step = i - 1
    prev_page = TOUR_STEPS[i - 1]["page"]
    if not st.session_state.get("logged_in") and prev_page in AUTH_PAGES:
      st.session_state.auth_view = prev_page


def tour_finish():
  st.session_state.tour_active = False
  st.session_state.tour_done = True
  st.session_state.tour_scrolled = None
  if st.session_state.get("logged_in"):
    sync_to_db()
  else:
    st.session_state.tour_guest_skipped = True


def tour_next():
  i = int(st.session_state.get("tour_step", 0))
  if i >= len(TOUR_STEPS) - 1:
    tour_finish()
    return
  st.session_state.tour_step = i + 1
  nxt_page = TOUR_STEPS[i + 1]["page"]
  if not st.session_state.get("logged_in") and nxt_page in AUTH_PAGES:
    st.session_state.auth_view = nxt_page


def start_tour():
  cur = current_page_key()
  st.session_state.tour_active = True
  st.session_state.tour_done = False
  st.session_state.tour_scrolled = None
  st.session_state.tour_step = next(
      (k for k, s in enumerate(TOUR_STEPS) if s["page"] == cur), 0
  )


TOUR_CSS = """
div[data-testid="stElementContainer"]:has(.tour-card-marker),
div.element-container:has(.tour-card-marker) {
    display: none !important;
}
div[data-testid="stVerticalBlock"]:has(.tour-card-marker):not(:has(div[data-testid="stVerticalBlock"] .tour-card-marker)) {
    position: fixed !important;
    left: 50% !important;
    bottom: 22px !important;
    transform: translateX(-50%) !important;
    width: min(440px, calc(100vw - 24px)) !important;
    z-index: 999992 !important;
    background: #141915 !important;
    border: 1px solid rgba(255, 255, 255, 0.1) !important;
    border-radius: 26px !important;
    padding: 20px 22px 16px 22px !important;
    gap: 0.45rem !important;
    box-shadow: 0 18px 50px rgba(0, 0, 0, 0.6),
                0 0 0 1px rgba(48, 209, 88, 0.08),
                0 -6px 30px rgba(48, 209, 88, 0.08) !important;
}
.tour-progress {
    height: 4px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
    margin-bottom: 12px;
}
.tour-progress-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #30d158, #6fe08a);
    transition: width 0.4s cubic-bezier(0.22, 1, 0.36, 1);
}
.tour-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
}
.tour-kicker {
    font-size: 0.7rem;
    font-weight: 800;
    letter-spacing: 1.6px;
    text-transform: uppercase;
    color: #30d158 !important;
}
.tour-count {
    font-size: 0.74rem;
    font-weight: 600;
    color: #8e8e93 !important;
}
.tour-title {
    font-size: 1.35rem;
    font-weight: 800;
    letter-spacing: -0.4px;
    color: #ffffff !important;
    margin-top: 2px;
    line-height: 1.2;
}
.tour-text {
    font-size: 0.87rem;
    line-height: 1.6;
    color: #a8b2a8 !important;
    padding: 2px 0 6px 0;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-tour_next) {
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 8px !important;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    padding-top: 12px;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-tour_next) > div {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-tour_next) > div:nth-child(2) {
    flex: 1 1 auto !important;
}
.stApp .st-key-tour_skip div.stButton > button,
.stApp .st-key-tour_skip div.stButton > button:hover:not(:disabled),
.stApp .st-key-tour_skip div.stButton > button:active:not(:disabled) {
    width: auto !important;
    min-height: 0 !important;
    height: 36px !important;
    padding: 0 6px !important;
    background: transparent !important;
    color: #8e8e93 !important;
    border: none !important;
    border-radius: 999px !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    letter-spacing: 0 !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-tour_skip div.stButton > button:hover:not(:disabled) {
    color: #ffffff !important;
    text-decoration: underline !important;
}
.stApp .st-key-tour_back div.stButton > button,
.stApp .st-key-tour_back div.stButton > button:hover:not(:disabled),
.stApp .st-key-tour_back div.stButton > button:active:not(:disabled) {
    width: auto !important;
    min-height: 0 !important;
    height: 36px !important;
    padding: 0 18px !important;
    background: transparent !important;
    color: #f5f5f7 !important;
    border: 1px solid rgba(255, 255, 255, 0.16) !important;
    border-radius: 999px !important;
    font-size: 0.82rem !important;
    font-weight: 700 !important;
    letter-spacing: 0 !important;
    box-shadow: none !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-tour_back div.stButton > button:hover:not(:disabled) {
    background: rgba(255, 255, 255, 0.07) !important;
    border-color: rgba(255, 255, 255, 0.3) !important;
}
.stApp .st-key-tour_back div.stButton > button:disabled {
    opacity: 0.3 !important;
}
.stApp .st-key-tour_next div.stButton > button,
.stApp .st-key-tour_next div.stButton > button:hover:not(:disabled),
.stApp .st-key-tour_next div.stButton > button:active:not(:disabled) {
    width: auto !important;
    min-height: 0 !important;
    height: 36px !important;
    padding: 0 20px !important;
    background: linear-gradient(135deg, #30d158, #21c354) !important;
    color: #000000 !important;
    border: none !important;
    border-radius: 999px !important;
    font-size: 0.82rem !important;
    font-weight: 800 !important;
    letter-spacing: 0.2px !important;
    box-shadow: 0 2px 10px rgba(48, 209, 88, 0.22) !important;
    filter: none !important;
    transform: none !important;
}
.stApp .st-key-tour_next div.stButton > button:hover:not(:disabled) {
    background: linear-gradient(135deg, #3fe068, #2ad460) !important;
    box-shadow: 0 6px 18px rgba(48, 209, 88, 0.38) !important;
}
"""


def tour_spotlight_css(sel, radius=None, dim_main=False):
  prefix = "html body .stApp.stApp"
  shadow = (
      "0 0 0 3px #30d158, 0 0 0 9px rgba(48, 209, 88, 0.28),"
      " 0 0 30px 10px rgba(48, 209, 88, 0.22),"
      " 0 0 0 200vmax rgba(0, 0, 0, 0.74)"
  )
  is_button = sel.endswith("button")
  targets = [f"{prefix} {sel}"]
  if is_button:
    for state in (":hover:not(:disabled)", ":active:not(:disabled)", ":disabled"):
      targets.append(f"{prefix} {sel}{state}")
  css = (
      ",\n".join(targets)
      + " {\n    position: relative !important;\n    z-index: 9990 !important;\n"
      + f"    box-shadow: {shadow} !important;\n"
      + (
          ""
          if is_button
          else f"    border-radius: {radius or '16px'} !important;\n"
      )
      + "    transform: none !important;\n    filter: none !important;\n}\n"
  )
  if dim_main:
    # Sidebar targets sit above the main area, so dim the main area separately
    # (the spotlight shadow only dims inside the sidebar itself).
    css += (
        f"{prefix}::after {{\n    content: \"\";\n    position: fixed;\n"
        "    top: 0;\n    right: 0;\n    bottom: 0;\n    left: 0;\n"
        "    background: rgba(0, 0, 0, 0.74);\n    z-index: 9980;\n"
        "    pointer-events: none;\n}\n"
    )
  return css


def render_tour(idx):
  if idx is None:
    return
  step = TOUR_STEPS[idx]
  total = len(TOUR_STEPS)
  step_text = step["text"]() if callable(step["text"]) else step["text"]
  with st.container():
    st.markdown(
        '<span class="tour-card-marker"></span>', unsafe_allow_html=True
    )
    st.markdown(
        "<style>"
        + TOUR_CSS
        + tour_spotlight_css(
            step["sel"],
            radius=step.get("radius"),
            dim_main=bool(step.get("sidebar")),
        )
        + "</style>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="tour-progress"><div class="tour-progress-fill"'
        f' style="width:{(idx + 1) / total * 100:.0f}%"></div></div>'
        '<div class="tour-head">'
        f'<span class="tour-kicker">{html.escape(step["kicker"])}</span>'
        f'<span class="tour-count">Step {idx + 1} of {total}</span>'
        "</div>"
        f'<div class="tour-title">{html.escape(step["title"].title())}</div>'
        f'<div class="tour-text">{html.escape(step_text)}</div>',
        unsafe_allow_html=True,
    )
    c_skip, _c_gap, c_back, c_next = st.columns([1, 2, 1, 1])
    with c_skip:
      st.button("Skip tour", key="tour_skip", on_click=tour_finish)
    with c_back:
      st.button(
          "Back",
          key="tour_back",
          on_click=tour_back,
          disabled=not tour_can_back(idx),
      )
    with c_next:
      st.button(
          f"{step.get('next', 'NEXT').capitalize()} →",
          key="tour_next",
          on_click=tour_next,
      )

    # Smoothly scroll the spotlighted element into view once per step. The
    # script retries for a moment in case the element is still rendering.
    if st.session_state.get("tour_scrolled") != idx:
      st.session_state.tour_scrolled = idx
      try:
        components.html(
            "<script>(function(){var sel="
            + json.dumps(step["sel"])
            + ";var tries=0;function go(){try{var el=window.parent.document"
            ".querySelector(sel);if(el){el.scrollIntoView({block:'center',"
            "behavior:'smooth'});return;}}catch(e){}"
            "if(++tries<15){setTimeout(go,150);}}"
            "setTimeout(go,250);})();</script>",
            height=0,
        )
      except Exception:
        pass


# Apply the user's custom category names/codes before anything renders.
refresh_category_display()
tour_idx = tour_prepare()

if not st.session_state.logged_in:
  if st.session_state.auth_view == "signup":
    render_auth_card("signup")
  elif st.session_state.auth_view == "login":
    render_auth_card("login")
  else:
    render_landing()

elif st.session_state.page == "profile":
  logo_html = get_logo_html("LOGO.png", size=54)
  profile_kicker_html = (
      f'<div style="display: flex; align-items: center; gap: 14px; margin-bottom: 4px;">'
      f"{logo_html}"
      f'<div class="app-kicker" style="font-size: 1.05rem; letter-spacing: 2px; margin-bottom: 0;">E.T • EXPENSE TRACKER</div>'
      f"</div>"
  )
  st.markdown("<style>" + THEME_CSS + "</style>", unsafe_allow_html=True)
  st.markdown(profile_kicker_html, unsafe_allow_html=True)
  st.title("Create Your Profile")
  st.write(
      f"Signed in as **{st.session_state.auth_username}**. Set up your details"
      " before tracking your expenses."
  )

  name_input = st.text_input(
      "Display Name",
      value=st.session_state.user_name,
      placeholder="Enter your name",
  )

  st.write("**Category Names**")
  st.caption("Name your first 3 categories. The 4th is always 'Others'.")
  cn1, cn2, cn3, cn4 = st.columns(4)
  with cn1:
    cat_in_1 = st.text_input(
        "Category 1",
        value=st.session_state.cat_names.get("Food", "Food"),
        max_chars=20,
        key="prof_cat_1",
    )
  with cn2:
    cat_in_2 = st.text_input(
        "Category 2",
        value=st.session_state.cat_names.get("Transportation", "Transportation"),
        max_chars=20,
        key="prof_cat_2",
    )
  with cn3:
    cat_in_3 = st.text_input(
        "Category 3",
        value=st.session_state.cat_names.get("Bills", "Bills"),
        max_chars=20,
        key="prof_cat_3",
    )
  with cn4:
    st.text_input(
        "Category 4", value="Others", disabled=True, key="prof_cat_4"
    )

  new_cat_names = {
      "Food": cat_in_1.strip(),
      "Transportation": cat_in_2.strip(),
      "Bills": cat_in_3.strip(),
      "Others": "Others",
  }
  preview_codes = compute_cat_codes(new_cat_names)
  st.caption(
      "Vector order: ["
      + ", ".join(
          f"{preview_codes[c]} = {new_cat_names[c] or c}" for c in CATEGORIES
      )
      + "]"
  )

  monthly_budget_input = st.number_input(
      "Period Budget (₱)",
      min_value=0.0,
      value=float(st.session_state.monthly_budget),
      step=500.0,
      key="prof_period_budget",
  )

  start_date_input = st.date_input(
      "Week 1 Start Date",
      value=st.session_state.week_start_date,
      key="prof_start_date",
  )

  st.write("")
  if st.button(
      "Save & Continue to Tracker", type="primary", key="btn_save_profile"
  ):
    if not name_input.strip():
      st.warning("Please enter your name first.")
    elif monthly_budget_input <= 0:
      st.error("Invalid budget: Period budget must be greater than ₱0.")
    elif not all(new_cat_names.values()):
      st.warning("Category names cannot be empty.")
    elif len({n.lower() for n in new_cat_names.values()}) < 4:
      st.error(
          "Category names must be different from each other (and from"
          " 'Others')."
      )
    else:
      st.session_state.user_name = name_input.strip()
      st.session_state.cat_names = new_cat_names
      st.session_state.monthly_budget = round_money(monthly_budget_input)
      if st.session_state.weekly_budget > st.session_state.monthly_budget:
        st.session_state.weekly_budget = st.session_state.monthly_budget
        st.session_state.weekly_budget_set = st.session_state.weekly_budget > 0
      st.session_state.week_start_date = start_date_input
      st.session_state.profile_complete = True
      st.session_state.page = "tracker"
      sync_to_db()
      st.rerun()

elif st.session_state.page == "tracker":
  total_monthly_budget = round_money(st.session_state.monthly_budget)
  finished_spent_this_month = get_current_cycle_finished_spent()
  max_weekly_from_month = max(
      0.0, round_money(total_monthly_budget - finished_spent_this_month)
  )
  has_weekly_budget = (
      st.session_state.weekly_budget_set
      and st.session_state.weekly_budget > 0
      and max_weekly_from_month > 0
  )
  total_weekly_budget = (
      min(round_money(st.session_state.weekly_budget), max_weekly_from_month)
      if has_weekly_budget
      else 0.0
  )
  st.session_state.weekly_budget = total_weekly_budget
  if not has_weekly_budget:
    st.session_state.weekly_budget_set = False

  start_date = st.session_state.week_start_date
  current_span = get_current_week_span()
  end_date = start_date + datetime.timedelta(days=current_span - 1)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  all_weeks = list(st.session_state.saved_weeks or [])
  all_weeks.append({
      "week_num": current_week_num,
      "date_range": (
          f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
          " (Active)"
      ),
      "start_date": start_date,
      "days": current_span,
      "vector": current_week_vec,
      "total": total_weekly_spent,
      "entries": list(st.session_state.active_entries or []),
  })

  # A "period" = up to 5 weekly vectors (4 full weeks + a partial week 5).
  months_list = []
  for m_idx in range(0, len(all_weeks), WEEKS_PER_PERIOD):
    chunk = all_weeks[m_idx : m_idx + WEEKS_PER_PERIOD]
    m_vec = [0.0, 0.0, 0.0, 0.0]
    for w in chunk:
      m_vec = add_vectors(m_vec, w.get("vector") or [0.0, 0.0, 0.0, 0.0])
    m_total = category_dot_product_total(m_vec)
    months_list.append({
        "month_num": (m_idx // WEEKS_PER_PERIOD) + 1,
        "weeks": chunk,
        "vector": m_vec,
        "total": m_total,
    })


  with st.sidebar:
    st.markdown(
        f'<div class="sb-logo">{brand_logo_html(60)}</div>',
        unsafe_allow_html=True,
    )

    active_tab = st.session_state.sidebar_tab
    # Keyed container so the UI tour can spotlight the two sidebar tabs.
    with st.container(key="tour_sidebar_tabs"):
      tab_week_col, tab_month_col = st.columns(2)
      with tab_week_col:
        st.button(
            "Current Week",
            key="tab_week_active" if active_tab == "week" else "tab_week_idle",
            on_click=set_sidebar_tab,
            args=("week",),
            use_container_width=True,
        )
      with tab_month_col:
        st.button(
            "Period",
            key="tab_month_active" if active_tab == "month" else "tab_month_idle",
            on_click=set_sidebar_tab,
            args=("month",),
            use_container_width=True,
        )

    # Only the records scroll; logo, tabs and the profile footer stay put.
    with st.container(key="sb_records"):
      if active_tab == "week":
        st.markdown(
            f'<div class="sb-heading">Week {st.session_state.week_counter}'
            " (Current)</div>",
            unsafe_allow_html=True,
        )
        if not st.session_state.active_entries:
          st.caption("No expenses logged this week yet.")
        else:
          for idx, item in enumerate(st.session_state.active_entries):
            rec_col, del_col = st.columns([4, 1])
            with rec_col:
              st.write(
                  f"**{item['name']}** - ₱{item['price']:,.2f}"
                  f" [{CAT_CODES[item['category']]}]"
              )
            with del_col:
              if st.button("🗑️", key=f"sidebar_del_{idx}", help="Delete expense"):
                hud_confirm_delete_expense(idx, item.get("id"))
      else:
        st.markdown(
            '<div class="sb-heading">Period Breakdown</div>',
            unsafe_allow_html=True,
        )
        for m_data in months_list:
          st.markdown(
              '<div class="sb-month">'
              '<div class="sb-month-top">'
              f'<span>Period {m_data["month_num"]}</span>'
              f'<strong>₱{m_data["total"]:,.2f}</strong>'
              "</div>"
              + sb_vector_grid(m_data["vector"])
              + "</div>",
              unsafe_allow_html=True,
          )
          for w_pos, w_rec in enumerate(m_data["weeks"]):
            g_idx = (m_data["month_num"] - 1) * WEEKS_PER_PERIOD + w_pos
            is_active_week = g_idx >= len(st.session_state.saved_weeks)
            w_col, w_del_col = st.columns([4, 1])
            with w_col:
              st.markdown(
                  '<span class="sb-week-row-marker"></span>'
                  '<div class="sb-week">'
                  '<div class="sb-week-title">'
                  f'<strong>Week {w_rec["week_num"]}</strong>'
                  f' - {w_rec["date_range"]}</div>'
                  f'<div class="sb-week-total">Total: <strong>₱{w_rec["total"]:,.2f}</strong></div>'
                  + sb_vector_grid(w_rec.get("vector"))
                  + "</div>",
                  unsafe_allow_html=True,
              )
            with w_del_col:
              if not is_active_week:
                if st.button(
                    "🗑️",
                    key=f"saved_week_del_{g_idx}",
                    help="Delete recorded week",
                ):
                  hud_confirm_delete_week(g_idx)

    foot_name = (st.session_state.user_name or "").strip() or (
        st.session_state.auth_username or ""
    )
    foot_initial = (foot_name[:1] or "?").upper()
    foot_left, foot_right = st.columns([5, 1])
    with foot_left:
      st.markdown(
          '<div class="sb-user">'
          f'<div class="sb-avatar">{html.escape(foot_initial)}'
          '<span class="sb-dot"></span></div>'
          '<div class="sb-user-text">'
          f'<div class="sb-user-name">{html.escape(foot_name)}</div>'
          f'<div class="sb-user-handle">@{html.escape(st.session_state.auth_username or "")}</div>'
          "</div></div>",
          unsafe_allow_html=True,
      )
    with foot_right:
      st.markdown(
          '<span class="sb-footer-marker"></span>', unsafe_allow_html=True
      )
      if st.button(
          "⚙", key="btn_sidebar_settings", help="Profile & settings"
      ):
        st.session_state.profile_view = "Info"
        st.session_state.profile_msg = None
        hud_user_profile()

  remaining = round_money(total_weekly_budget - total_weekly_spent)
  remaining_monthly_now = max(
      0.0,
      round_money(
          total_monthly_budget - (finished_spent_this_month + total_weekly_spent)
      ),
  )
  spent_ratio = (
      (total_weekly_spent / total_weekly_budget)
      if total_weekly_budget > 0
      else 0.0
  )
  fill_pct = max(0.0, min(spent_ratio * 100, 100.0))
  is_full_or_over = has_weekly_budget and spent_ratio >= 1.0

  if not has_weekly_budget:
    bar_color = "rgba(255,255,255,0.2)"
    track_color = "rgba(255,255,255,0.08)"
  elif is_full_or_over or spent_ratio >= 0.80:
    bar_color = "#ff375f"
    track_color = "rgba(255,55,95,0.20)"
  elif spent_ratio >= 0.50:
    bar_color = "#ff9f0a"
    track_color = "rgba(255,159,10,0.20)"
  else:
    bar_color = "#30d158"
    track_color = "rgba(48,209,88,0.20)"

  radius = 52
  circumference = 2 * math.pi * radius
  dash_offset = circumference * (1 - (fill_pct / 100.0))
  progress_opacity = 1 if fill_pct > 0 else 0
  cap_deg = (fill_pct / 100.0) * 360

  st.markdown(
      "<style>" + THEME_CSS + TRACKER_CSS + "</style>", unsafe_allow_html=True
  )

  raw_user_name = (st.session_state.user_name or "").strip()
  if raw_user_name:
    greet_name = raw_user_name.split()[0]
  else:
    greet_name = (st.session_state.auth_username or "") or "there"
  st.markdown(
      f'<div class="hello-title">Hello, {html.escape(greet_name)}!</div>',
      unsafe_allow_html=True,
  )

  date_range_label = (
      f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
  )
  weekly_label = (
      f"₱{total_weekly_budget:,.2f}" if has_weekly_budget else "Not Set"
  )
  spent_color = "#ff375f" if is_full_or_over else "#ffffff"
  remaining_label = f"₱{remaining:,.2f}" if has_weekly_budget else "₱0.00"
  remaining_color = bar_color if has_weekly_budget else "#8e8e93"

  ring_sub = (
      f"₱{total_weekly_spent:,.2f} spent of {weekly_label}"
      f" ({fill_pct:.0f}% used)"
      if has_weekly_budget
      else "Set a weekly budget to start"
  )
  svg_extra_cls = " ring-full-red" if is_full_or_over else ""

  if not has_weekly_budget:
    status_text = (
        "No weekly budget set yet. Use 'Set Budget Per Week' to start."
    )
  elif total_weekly_spent > total_weekly_budget:
    status_text = (
        "Overspent this week by"
        f" ₱{round_money(total_weekly_spent - total_weekly_budget):,.2f}."
    )
  elif total_weekly_spent == total_weekly_budget:
    status_text = "Weekly budget 100% used."
  else:
    status_text = (
        f"₱{remaining:,.2f} left of ₱{total_weekly_budget:,.2f}"
        f" ({fill_pct:.0f}% used)."
    )

  card_body_html = (
      '<div class="bc-head">'
      f'<span class="ring-dates">Week {current_week_num} • {date_range_label}</span>'
      "</div>"
      '<div class="ring-body">'
      '<div class="ring-wrap">'
      f'<svg class="{svg_extra_cls}" width="150" height="150" viewBox="0 0 150 150"'
      f' style="--ring-circ: {circumference:.2f}; --ring-offset: {dash_offset:.2f}; --cap-deg: {cap_deg:.2f}deg;">'
      f'<circle cx="75" cy="75" r="{radius}" fill="none"'
      f' stroke="{track_color}" stroke-width="24" />'
      f'<circle class="ring-progress" cx="75" cy="75" r="{radius}" fill="none" stroke="{bar_color}"'
      ' stroke-width="24"'
      f' stroke-dasharray="{circumference:.2f}"'
      f' stroke-dashoffset="{dash_offset:.2f}"'
      f' stroke-opacity="{progress_opacity}"'
      ' stroke-linecap="round" transform="rotate(-90 75 75)" />'
      '<g transform="translate(75 75)">'
      '<g class="ring-cap">'
      f'<circle r="14" fill="{bar_color}" />'
      '<path d="M-6 0 H6 M1.5 -5.5 L6.5 0 L1.5 5.5" stroke="#000000"'
      ' stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"'
      ' fill="none" />'
      "</g></g></svg>"
      "</div>"
      '<div class="ring-main">'
      '<div class="ring-main-label">Remaining</div>'
      f'<div class="ring-main-val" style="color:{remaining_color} !important;">{remaining_label}</div>'
      f'<div class="ring-main-sub">{ring_sub}</div>'
      "</div>"
      "</div>"
      '<div class="ring-foot">'
      '<div><div class="stat-label">Weekly Budget</div>'
      f'<div class="stat-val" style="color:#30d158 !important;">{weekly_label}</div></div>'
      '<div><div class="stat-label">Spent</div>'
      f'<div class="stat-val" style="color:{spent_color} !important;">₱{total_weekly_spent:,.2f}</div></div>'
      '<div><div class="stat-label">Period Cap</div>'
      f'<div class="stat-val">₱{total_monthly_budget:,.2f}</div></div>'
      '<div><div class="stat-label">Remaining This Period</div>'
      f'<div class="stat-val" style="color:#30d158 !important;">₱{remaining_monthly_now:,.2f}</div></div>'
      "</div>"
  )

  (card_col,) = st.columns(1)
  with card_col:
    card_marker_cls = "budget-card-marker" + (
        " budget-card-full-marker" if is_full_or_over else ""
    )
    st.markdown(
        f'<span class="{card_marker_cls}"></span>', unsafe_allow_html=True
    )
    if st.button("⋯", key="btn_card_menu", help="Week options"):
      hud_card_menu(
          current_week_num,
          date_range_label,
          status_text,
          remaining_monthly_now,
      )
    st.markdown(card_body_html, unsafe_allow_html=True)
    st.button(
        "×" if st.session_state.show_actions else "+",
        key="btn_card_plus",
        on_click=toggle_actions,
        help="Show or hide actions",
    )

  if st.session_state.carryover_notice:
    st.info(st.session_state.carryover_notice)
    st.session_state.carryover_notice = ""

  if not has_weekly_budget:
    st.warning(
        "Set your weekly budget first using 'Set Budget Per Week' before adding"
        " expenses."
    )
  elif total_weekly_spent > total_weekly_budget:
    over_amt = round_money(total_weekly_spent - total_weekly_budget)
    st.error(
        f"Overspent this week by ₱{over_amt:,.2f}! (₱{total_weekly_spent:,.2f}"
        f" / ₱{total_weekly_budget:,.2f}) - The ₱{over_amt:,.2f} excess is"
        " deducted from your remaining period budget"
        f" (₱{remaining_monthly_now:,.2f} left this period)."
    )
  elif total_weekly_spent == total_weekly_budget:
    st.error(
        f"Weekly budget 100% used! (₱{total_weekly_spent:,.2f} /"
        f" ₱{total_weekly_budget:,.2f}) - Any additional spending will deduct"
        f" from your remaining period budget (₱{remaining_monthly_now:,.2f}"
        " left this period)."
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

  if st.session_state.show_actions:
    act_col1, act_col2, act_col3 = st.columns(3)
    with act_col1:
      if st.button(
          "+ Add Expense",
          key="btn_add_expense",
          use_container_width=True,
          disabled=(not has_weekly_budget or remaining_monthly_now <= 0),
      ):
        hud_add_expense()
    with act_col2:
      if st.button(
          "Set Budget Per Week",
          key="btn_set_budget",
          use_container_width=True,
      ):
        hud_set_budget()
    with act_col3:
      if st.button(
          "Finish Week",
          key="btn_finish_week",
          use_container_width=True,
      ):
        date_str = (
            f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
        )
        st.session_state.saved_weeks.append({
            "week_num": current_week_num,
            "date_range": date_str,
            "start_date": start_date,
            "days": current_span,
            "vector": current_week_vec,
            "total": total_weekly_spent,
            "entries": list(st.session_state.active_entries),
        })

        if current_week_num % WEEKS_PER_PERIOD == 0:
          st.session_state.weekly_budget = 0.0
          st.session_state.weekly_budget_set = False
          st.session_state.carryover_notice = (
              f"Period complete! Week {current_week_num + 1} starts a"
              f" fresh period with a period budget of ₱{total_monthly_budget:,.2f}."
              " Click 'Set Budget Per Week' before adding expenses."
          )
        else:
          spent_in_month = get_current_cycle_finished_spent()
          rem_monthly = max(
              0.0, round_money(total_monthly_budget - spent_in_month)
          )
          over_amt = max(
              0.0, round_money(total_weekly_spent - total_weekly_budget)
          )
          rem_portion = max(
              0.0, round_money(total_weekly_budget - total_weekly_spent)
          )
          next_budget = min(rem_portion, rem_monthly)
          st.session_state.weekly_budget = next_budget
          st.session_state.weekly_budget_set = next_budget > 0

          if over_amt > 0:
            st.session_state.carryover_notice = (
                f"Week {current_week_num} finished over budget by"
                f" ₱{over_amt:,.2f}! That excess was deducted from your"
                f" period budget (₱{rem_monthly:,.2f} left this period)."
            )
          elif next_budget > 0:
            st.session_state.carryover_notice = (
                f"Week {current_week_num} finished! Remaining"
                f" ₱{next_budget:,.2f} transferred to Week"
                f" {current_week_num + 1} (Period remaining cap:"
                f" ₱{rem_monthly:,.2f})."
            )
          else:
            st.session_state.carryover_notice = (
                f"Week {current_week_num} finished with ₱0.00 weekly"
                " carryover. Click 'Set Budget Per Week' (up to"
                f" ₱{rem_monthly:,.2f} remaining this period)."
            )

        st.session_state.week_counter += 1
        # Week 5 only spans the leftover 2-3 days, so advance by its real length.
        st.session_state.week_start_date = start_date + datetime.timedelta(
            days=current_span
        )
        st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
        st.session_state.active_entries = []
        st.session_state.editing_expense_id = None
        st.session_state.show_actions = False
        sync_to_db()
        st.rerun()

  # Keyed container so the UI tour can spotlight the 2x2 category cards.
  with st.container(key="tour_cat_cards"):
    st.subheader(f"Week {current_week_num} Category Vectors")
    for row_start in range(0, len(CATEGORIES), 2):
      v_cols = st.columns(2)
      for j in range(2):
        i = row_start + j
        cat = CATEGORIES[i]
        cat_vec = st.session_state.active_cat_vectors.get(cat) or []
        cat_sum = current_week_vec[i]
        vec_str = str(cat_vec) if cat_vec else "[0]"
        cat_color = CAT_COLORS[cat]
        max_v = max(cat_vec) if cat_vec else 0.0
        bars_html = "".join(
            f'<span class="cat-bar" style="height: '
            f'{(max(10.0, (v / max_v) * 100.0) if max_v > 0 else 10.0):.0f}%;'
            f' background: {cat_color};"></span>'
            for v in cat_vec[-16:]
        )
        with v_cols[j]:
          st.markdown(
              '<div class="cat-card">'
              f'<div class="cat-card-title">{html.escape(cat_label(cat))} ({html.escape(CAT_CODES[cat])})</div>'
              '<div class="cat-card-sub">This week</div>'
              f'<div class="cat-card-val" style="color: {cat_color} !important;">₱{cat_sum:,.2f}</div>'
              f'<div class="cat-bars">{bars_html}</div>'
              f'<div class="cat-card-vec">Vec: {vec_str}</div>'
              "</div>",
              unsafe_allow_html=True,
          )

  # The expander is always rendered (even with no entries) inside a keyed
  # container, so the UI tour always has a real element to spotlight.
  with st.container(key="tour_logged_expenses"):
    logged_expander = st.expander("Logged Expenses This Week", expanded=False)

  if not st.session_state.active_entries:
    with logged_expander:
      st.caption(
          "No expenses logged this week yet. Use '+ Add Expense' to log one,"
          " then come back here to search, edit or delete it."
      )
  else:
    with logged_expander:
      filter_cat = st.selectbox(
          "Filter by Category",
          ["All"] + CATEGORIES,
          key="exp_filter_cat",
          format_func=lambda c: c if c == "All" else cat_label(c),
      )
      search_q = (
          st.text_input(
              "Search Expense Name",
              placeholder="Type to filter...",
              key="exp_search_q",
          )
          .strip()
          .lower()
      )

      for idx, item in enumerate(st.session_state.active_entries):
        if filter_cat != "All" and item["category"] != filter_cat:
          continue
        if search_q and search_q not in item["name"].lower():
          continue

        entry_id = item.get("id")
        exp_col, edit_col, btn_col = st.columns([4, 1, 1])
        with exp_col:
          st.write(
              f"• **{item['name']}** - ₱{item['price']:,.2f}"
              f" [{cat_label(item['category'])}] ({item['day_label']})"
          )
        with edit_col:
          if st.button("✏️ Edit", key=f"main_edit_{entry_id or idx}"):
            st.session_state.editing_expense_id = entry_id
            st.rerun()
        with btn_col:
          if st.button("🗑️ Del", key=f"main_del_{entry_id or idx}"):
            hud_confirm_delete_expense(idx, entry_id)

        if st.session_state.editing_expense_id == entry_id:
          day_opts = {}
          for d_i in range(current_span):
            d_obj = start_date + datetime.timedelta(days=d_i)
            lbl = f"{d_obj.strftime('%A')} ({d_obj.strftime('%b %d, %Y')})"
            day_opts[lbl] = d_i

          edit_name = st.text_input(
              "Edit Name",
              value=item["name"],
              key=f"edit_name_{entry_id or idx}",
          )
          other_spent = round_money(
              total_weekly_spent - float(item["price"])
          )
          max_edit_price = max(
              0.0,
              round_money(
                  total_monthly_budget
                  - (finished_spent_this_month + other_spent)
              ),
          )
          edit_price = st.number_input(
              "Edit Price (₱)",
              min_value=0.0,
              max_value=max_edit_price,
              value=min(float(item["price"]), max_edit_price),
              step=10.0,
              key=f"edit_price_{entry_id or idx}",
          )
          if has_weekly_budget and round_money(edit_price) > 0:
            projected_week_spent = round_money(
                other_spent + round_money(edit_price)
            )
            if projected_week_spent > total_weekly_budget:
              over_edit_amt = round_money(
                  projected_week_spent - total_weekly_budget
              )
              st.warning(
                  f"This price puts weekly spending ₱{over_edit_amt:,.2f} over"
                  f" your ₱{total_weekly_budget:,.2f} weekly budget."
              )

          edit_cat = st.selectbox(
              "Edit Category",
              CATEGORIES,
              index=(
                  CATEGORIES.index(item["category"])
                  if item["category"] in CATEGORIES
                  else 0
              ),
              format_func=cat_label,
              key=f"edit_cat_{entry_id or idx}",
          )
          day_keys = list(day_opts.keys())
          default_d_idx = (
              item["day_idx"]
              if isinstance(item.get("day_idx"), int)
              and 0 <= item["day_idx"] < len(day_keys)
              else 0
          )
          edit_day_lbl = st.selectbox(
              "Edit Day",
              day_keys,
              index=default_d_idx,
              key=f"edit_day_{entry_id or idx}",
          )

          s_col, c_col = st.columns(2)
          with s_col:
            if st.button(
                "Save Changes",
                key=f"save_edit_{entry_id or idx}",
                type="primary",
            ):
              if not edit_name.strip():
                st.warning("Expense name cannot be empty.")
              elif round_money(edit_price) <= 0:
                st.warning("Price must be greater than 0.")
              else:
                update_active_expense(
                    idx,
                    edit_name,
                    edit_price,
                    edit_cat,
                    day_opts[edit_day_lbl],
                    edit_day_lbl,
                )
                st.rerun()
          with c_col:
            if st.button("Cancel", key=f"cancel_edit_{entry_id or idx}"):
              st.session_state.editing_expense_id = None
              st.rerun()

  st.divider()


  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    desc_op1_html = (
        '<p class="op-desc">This feature allows users to'
        " monitor and review their overall expenses per period. A period"
        " lasts 30 or 31 days depending on the month it starts in, and runs"
        " from its start date to the day before the same date in the next"
        " month (for example, Nov 15 to Dec 14). Each period is made of five"
        " weekly vectors: four full weeks plus a shorter Week 5 that covers"
        " the leftover 2-3 days (unused days count as 0). Pick a period below"
        " to combine its five weekly <strong>vectors</strong> using"
        " <strong>vector addition</strong> into one period vector across all"
        " four categories, then apply a <strong>Dot Product</strong> to get"
        " that period's total expense as a single number.</p>"
    )
    op_left, op_desc, op_right = st.columns([5, 2, 2])
    with op_left:
      st.subheader("1. View Total Expense per Period")
    with op_desc:
      if st.button("Show Description", key="desc_op1"):
        hud_show_description("1. View Total Expense per Period", desc_op1_html)
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op1"):
        hud_show_formula(1)

    for idx, m_data in enumerate(months_list):
      st.markdown(f"### Period {m_data['month_num']}")
      w_cols = st.columns(WEEKS_PER_PERIOD)
      for w_pos in range(WEEKS_PER_PERIOD):
        with w_cols[w_pos]:
          st.markdown(
              '<span class="week-box-marker"></span>', unsafe_allow_html=True
          )
          if w_pos < len(m_data["weeks"]):
            w_rec = m_data["weeks"][w_pos]
            if st.button(
                f"Week {w_pos + 1}\n₱{w_rec['total']:,.2f}",
                key=f"view_m{m_data['month_num']}_w{w_pos + 1}",
            ):
              hud_week_details(w_rec)
          else:
            st.button(
                f"Week {w_pos + 1}\n(Empty)",
                disabled=True,
                key=f"empty_m{m_data['month_num']}_w{w_pos}",
            )

      if idx < len(months_list) - 1:
        st.markdown("---")

    st.divider()
    month_names = [f"Period {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Period", month_names)

    if st.button(
        "Calculate Total Period Expense",
        type="primary",
        key="btn_calc_period",
    ):
      st.session_state.calc_month_label = chosen_m_label
      st.rerun()

    if (
        st.session_state.calc_month_label == chosen_m_label
        and chosen_m_label in month_names
    ):
      calc_m = months_list[month_names.index(chosen_m_label)]
      st.divider()
      st.write(f"**{chosen_m_label} Vector {code_vec_str()}:** {calc_m['vector']}")
      for cat, val in zip(CATEGORIES, calc_m["vector"]):
        st.write(f"• **{cat_label(cat)} ({CAT_CODES[cat]}):** ₱{val:,.2f}")
      st.success(
          f"Total Period Expense ({chosen_m_label}):"
          f" ₱{calc_m['total']:,.2f}"
      )

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    desc_op2_html = (
        '<p class="op-desc">This feature compares period'
        " expenses across the four categories."
        " It uses <strong>vector subtraction</strong> to calculate"
        " spending differences, <strong>scalar multiplication</strong> to"
        " determine percentage changes, and <strong>dot product</strong> with an"
        " all-ones vector to find the peso difference. This helps users"
        " monitor their spending habits and identify increases or decreases in"
        " period expenses.</p>"
        '<p class="op-desc"><strong>Result = Period B - Period A:</strong>'
        " positive means Period B spent more, negative means Period A spent"
        " more, zero means the same.</p>"
    )
    op_left, op_desc, op_right = st.columns([5, 2, 2])
    with op_left:
      st.subheader("2. Spend INC/DEC")
    with op_desc:
      if st.button("Show Description", key="desc_op2"):
        hud_show_description("2. Spend INC/DEC", desc_op2_html)
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op3"):
        hud_show_formula(3)

    input_source = st.radio(
        "Select source for Period A and Period B",
        [
            "Use Recorded Periods",
            "Enter Period A & Period B Vectors Manually",
        ],
    )

    if input_source == "Use Recorded Periods":
      if len(months_list) < 2:
        st.info(
            "You currently have 1 recorded period. Period A and Period B"
            " default to Period 1 until you finish 5+ weeks, or switch to"
            " manual entry above."
        )
      m_labels = [
          f"Period {m['month_num']} (₱{m['total']:,.2f})" for m in months_list
      ]
      idx_a = st.selectbox(
          "Period A (Old Period)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=0,
      )
      idx_b = st.selectbox(
          "Period B (New Period)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=len(m_labels) - 1,
      )
      month_a_vec = months_list[idx_a]["vector"]
      month_b_vec = months_list[idx_b]["vector"]
    else:
      st.write(f"**Period A (Old Period) {code_vec_str()}**")
      cols_a = st.columns(4)
      month_a_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_a[i]:
          month_a_vec.append(
              st.number_input(
                  f"A - {cat_label(cat)}",
                  min_value=0.0,
                  value=0.0,
                  step=50.0,
                  key=f"ma_{i}",
              )
          )

      st.write(f"**Period B (New Period) {code_vec_str()}**")
      cols_b = st.columns(4)
      month_b_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_b[i]:
          month_b_vec.append(
              st.number_input(
                  f"B - {cat_label(cat)}",
                  min_value=0.0,
                  value=0.0,
                  step=50.0,
                  key=f"mb_{i}",
              )
          )

    if st.button(
        "Compare Period A and Period B",
        type="primary",
        key="btn_compare_periods",
    ):
      result_vec = subtract_vectors(month_b_vec, month_a_vec)

      ones_a = [1.0] * len(month_a_vec)
      ones_b = [1.0] * len(month_b_vec)
      dot_a = round_money(dot_product(month_a_vec, ones_a))
      dot_b = round_money(dot_product(month_b_vec, ones_b))
      peso_diff = round_money(dot_b - dot_a)

      if dot_a > 0:
        decimal_result = 100.0 / dot_a
        pct_vec = scalar_multiply(result_vec, decimal_result)
        overall_pct = round_money((dot_b - dot_a) * decimal_result)
      else:
        pct_vec = [0.0, 0.0, 0.0, 0.0]
        overall_pct = 0.0

      st.write("### Comparison Results")
      st.write(f"**Period A Vector {code_vec_str()}:** {month_a_vec}")
      st.write(f"**Period B Vector {code_vec_str()}:** {month_b_vec}")
      st.write(f"**Result Vector (Period B - Period A):** {result_vec}")

      if peso_diff > 0:
        st.error(f"**Peso Difference:** +₱{peso_diff:,.2f} Increase")
      elif peso_diff < 0:
        st.success(f"**Peso Difference:** -₱{abs(peso_diff):,.2f} Decrease")
      else:
        st.info("**Peso Difference:** ₱0.00 (No Change)")

      sign_overall = "+" if overall_pct > 0 else ""
      st.info(
          "**Overall Percentage Change (Period B vs Period A):**"
          f" {sign_overall}{overall_pct}%"
      )


# Draw the UI tour overlay + step card last so it sits on top of every page.
render_tour(tour_idx)
