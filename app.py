import base64
import datetime
import hashlib
import hmac
import math
from pathlib import Path
import uuid
import streamlit as st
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
      "monthly_budget": round_money(st.session_state.monthly_budget),
      "weekly_budget": round_money(st.session_state.weekly_budget),
      "weekly_budget_set": st.session_state.weekly_budget_set,
      "week_start_date": st.session_state.week_start_date.isoformat(),
      "week_counter": st.session_state.week_counter,
      "active_cat_vectors": st.session_state.active_cat_vectors,
      "active_entries": st.session_state.active_entries,
      "saved_weeks": saved_weeks_serializable,
  }


def load_tracker_data(data):
  data = data or {}
  st.session_state.user_name = data.get("user_name") or ""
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
            width: 65% !important;
            flex: 1 1 65% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:last-child {
            width: 35% !important;
            flex: 1 1 35% !important;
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

CATEGORIES = ["Food", "Transportation", "Bills", "Others"]
CAT_CODES = {
    "Food": "F",
    "Transportation": "T",
    "Bills": "B",
    "Others": "O",
}
CAT_COLORS = {
    "Food": "#30d158",
    "Transportation": "#0a84ff",
    "Bills": "#bf5af2",
    "Others": "#ff375f",
}

if "logged_in" not in st.session_state:
  st.session_state.logged_in = False
if "auth_username" not in st.session_state:
  st.session_state.auth_username = ""
if "page" not in st.session_state:
  st.session_state.page = "profile"
if "user_name" not in st.session_state:
  st.session_state.user_name = ""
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
    if isinstance(deleted_start, str):
      deleted_start = datetime.date.fromisoformat(deleted_start)

    if isinstance(deleted_start, datetime.date):
      cur_start = deleted_start
      for w in st.session_state.saved_weeks[week_idx:]:
        w["start_date"] = cur_start
        end_d = cur_start + datetime.timedelta(days=6)
        w["date_range"] = (
            f"{cur_start.strftime('%b %d')} - {end_d.strftime('%b %d, %Y')}"
        )
        cur_start = cur_start + datetime.timedelta(days=7)
      st.session_state.week_start_date = cur_start

    for i, w in enumerate(st.session_state.saved_weeks, start=1):
      w["week_num"] = i

    st.session_state.week_counter = len(st.session_state.saved_weeks) + 1
    st.session_state.carryover_notice = (
        "Deleted a recorded week and updated week dates and monthly spent"
        " total."
    )
    sync_to_db()


def get_current_cycle_finished_spent():
  cycle_start_idx = ((st.session_state.week_counter - 1) // 4) * 4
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
      f" {item['category']})?"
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
  st.info(
      "**Category Vector Legend [F, T, B, O]:**\n"
      "- **F** = Food\n"
      "- **T** = Transportation\n"
      "- **B** = Bills\n"
      "- **O** = Others"
  )

  if action_num == 1:
    st.subheader("1. View Total Expense")
    st.write("**Dot Product per Category & Weekly Total:**")
    st.latex(
        r"\text{Category Total} = \vec{c} \cdot \vec{1} = \sum_{i=1}^{n} c_i"
        r" \times 1"
    )
    st.latex(r"\vec{w} = [F,\; T,\; B,\; O]")
    st.latex(
        r"\text{Weekly Total} = \vec{w} \cdot [1, 1, 1, 1] = F + T + B + O"
    )
    st.write("**1-Month Total (4 Weeks Combined):**")
    st.latex(
        r"\vec{M} = \vec{w}_1 + \vec{w}_2 + \vec{w}_3 + \vec{w}_4 = [F_M,\;"
        r" T_M,\; B_M,\; O_M]"
    )
    st.latex(
        r"\text{1-Month Total} = \vec{M} \cdot [1, 1, 1, 1] = F_M + T_M + B_M"
        r" + O_M"
    )
  elif action_num == 2:
    st.subheader("2. Total Expense Per Month")
    st.write("**Vector Addition of 4 Weekly Vectors (1-Month Total):**")
    st.latex(
        r"\vec{M} = \vec{w}_1 + \vec{w}_2 + \vec{w}_3 + \vec{w}_4 = [F_M,\;"
        r" T_M,\; B_M,\; O_M]"
    )
    st.latex(
        r"\text{1-Month Total} = \vec{M} \cdot [1, 1, 1, 1] = F_M + T_M + B_M"
        r" + O_M"
    )
  elif action_num == 3:
    st.subheader("3. Spend INC/DEC")
    st.write("**1. Difference Vector (Vector Subtraction):**")
    st.caption(
        "Where $\\vec{M}_B$ is the newer month and $\\vec{M}_A$ is the"
        " previous/older month."
    )
    st.latex(r"\vec{R} = \vec{M}_B - \vec{M}_A")
    st.write("**2. Percentage Change (Total-Month) (Scalar Multiplication):**")
    st.caption(
        "Under the 100 in the denominator, a dot product ($\\vec{M}_A \\cdot"
        " [1, 1, 1, 1]$) is applied to get a decimal value as a scalar"
        " multiplier."
    )
    st.latex(
        r"\vec{P} = \left(\frac{100}{\vec{M}_A \cdot [1, 1, 1, 1]}\right)"
        r" \cdot \vec{R}"
    )
    st.write("**3. Peso Difference (Dot Product with All-Ones Vector):**")
    st.caption(
        "Each month vector is multiplied elementwise by an all-ones vector"
        " $\\vec{1} = [1, 1, 1, 1]$ and summed to get a scalar total, then"
        " Month A is subtracted from Month B."
    )
    st.latex(
        r"\text{Dot}_A = \vec{M}_A \cdot [1, 1, 1, 1], \quad \text{Dot}_B ="
        r" \vec{M}_B \cdot [1, 1, 1, 1]"
    )
    st.latex(r"\text{Peso Difference} = \text{Dot}_B - \text{Dot}_A")


@st.dialog("Add Expense")
def hud_add_expense():
  if not st.session_state.weekly_budget_set or st.session_state.weekly_budget <= 0:
    st.error("Please set a weekly budget first before adding expenses.")
    return

  start_date = st.session_state.week_start_date
  day_options = {}
  for idx in range(7):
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
      f" ₱{remaining_week:,.2f}) | Remaining Monthly Budget:"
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

  exp_cat = st.selectbox("Select its Category", CATEGORIES)
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense", type="primary"):
    clean_price = round_money(exp_price)
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif clean_price <= 0:
      st.warning("Enter a price greater than 0.")
    elif clean_price > remaining_monthly:
      st.error(
          "Cannot exceed remaining monthly budget of"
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
      f"**Monthly Budget:** ₱{monthly_cap:,.2f}  |  **Already Spent This"
      f" Month:** ₱{finished_spent:,.2f}\n\n"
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
    st.warning("Your monthly budget has been fully used up.")

  if st.button("Save Weekly Budget", type="primary"):
    clean_budget = round_money(final_budget)
    if clean_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    elif clean_budget > max_allowed_weekly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{max_allowed_weekly:,.2f}!"
      )
    else:
      st.session_state.weekly_budget = clean_budget
      st.session_state.weekly_budget_set = True
      sync_to_db()
      st.rerun()


@st.dialog("Week Daily Breakdown (Mon - Sun)")
def hud_week_details(week_record):
  st.subheader(f"Week {week_record['week_num']} ({week_record['date_range']})")
  start_d = week_record["start_date"]
  if isinstance(start_d, str):
    start_d = datetime.date.fromisoformat(start_d)
  entries = week_record["entries"] or []

  for idx in range(7):
    d = start_d + datetime.timedelta(days=idx)
    day_items = [e for e in entries if e["day_idx"] == idx]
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
  st.write(f"**Category Vector [F, T, B, O]:** {week_record['vector']}")
  st.success(f"Week Total: ₱{week_record['total']:,.2f}")


@st.dialog("Info")
def hud_user_profile():
  btn_col1, btn_col2, btn_col3 = st.columns(3)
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
    st.write(f"**Monthly Budget:** ₱{st.session_state.monthly_budget:,.2f}")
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

  elif st.session_state.profile_view == "About":
    st.write("**Expense Tracker**")
    st.write("Version 1.7")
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


if not st.session_state.logged_in:
  logo_html = get_logo_html("LOGO.png", size=72)
  login_header_html = (
      f'<div style="display: flex; align-items: center; gap: 16px; margin-bottom: 8px;">'
      f"{logo_html}"
      f'<div><span style="font-size: 3.6rem; font-weight: 900; color: #30d158; letter-spacing: 1px; line-height: 1;">E.T</span>'
      f'<span style="font-size: 1.55rem; font-weight: 700; color: #8e8e93; margin-left: 10px;">Expense Tracker</span></div>'
      f"</div>"
  )
  st.markdown(login_header_html, unsafe_allow_html=True)
  st.write("Log in or create an account to save your records across sessions.")

  tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

  with tab_login:
    login_user = st.text_input("Username", key="login_user").strip()
    show_login_pass = st.checkbox("Show password", key="chk_show_login_pass")
    login_pass = st.text_input(
        "Password",
        type="default" if show_login_pass else "password",
        key="login_pass",
    )

    if st.button("Log In", key="btn_login", type="primary"):
      if not login_user or not login_pass:
        st.warning("Enter both username and password.")
      else:
        try:
          res = (
              supabase.table("users")
              .select("*")
              .eq("username", login_user)
              .execute()
          )
          matched_rows = [
              row
              for row in (res.data or [])
              if row.get("username") == login_user
          ]
          if not matched_rows:
            st.error("Account not found.")
          else:
            user_row = matched_rows[0]
            if not verify_password(login_pass, user_row.get("password_hash")):
              st.error("Wrong password.")
            else:
              st.session_state.logged_in = True
              st.session_state.auth_username = login_user
              saved_data = user_row.get("tracker_data") or {}
              if saved_data.get("user_name"):
                load_tracker_data(saved_data)
                st.session_state.page = "tracker"
              else:
                st.session_state.page = "profile"
              st.rerun()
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

  with tab_signup:
    new_user = st.text_input("Choose a Username", key="signup_user").strip()
    show_signup_pass = st.checkbox("Show password", key="chk_show_signup_pass")
    signup_pass_type = "default" if show_signup_pass else "password"
    new_pass = st.text_input(
        "Choose a Password", type=signup_pass_type, key="signup_pass"
    )
    confirm_pass = st.text_input(
        "Confirm Password", type=signup_pass_type, key="signup_confirm"
    )

    if st.button("Create Account", key="btn_signup", type="primary"):
      if not new_user or not new_pass:
        st.warning("Fill out all fields.")
      elif len(new_pass) < 4:
        st.warning("Password must be at least 4 characters.")
      elif new_pass != confirm_pass:
        st.error("Passwords do not match.")
      else:
        try:
          existing = (
              supabase.table("users")
              .select("username")
              .eq("username", new_user)
              .execute()
          )
          exact_existing = [
              row
              for row in (existing.data or [])
              if row.get("username") == new_user
          ]
          if exact_existing:
            st.error("Username already taken. Pick another one.")
          else:
            st.session_state.logged_in = True
            st.session_state.auth_username = new_user
            st.session_state.user_name = ""
            st.session_state.monthly_budget = 20000.0
            st.session_state.weekly_budget = 0.0
            st.session_state.weekly_budget_set = False
            st.session_state.week_start_date = datetime.date(2026, 11, 23)
            st.session_state.week_counter = 1
            st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
            st.session_state.active_entries = []
            st.session_state.saved_weeks = []
            st.session_state.page = "profile"

            supabase.table("users").insert({
                "username": new_user,
                "password_hash": hash_password(new_pass),
                "tracker_data": serialize_tracker_data(),
            }).execute()
            st.rerun()
        except Exception as e:
          st.error(f"Sign up failed: {e}")

elif st.session_state.page == "profile":
  logo_html = get_logo_html("LOGO.png", size=54)
  profile_kicker_html = (
      f'<div style="display: flex; align-items: center; gap: 14px; margin-bottom: 4px;">'
      f"{logo_html}"
      f'<div class="app-kicker" style="font-size: 1.05rem; letter-spacing: 2px; margin-bottom: 0;">E.T • EXPENSE TRACKER</div>'
      f"</div>"
  )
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
  st.caption(
      "Fixed Expense Categories: Food (F), Transportation (T), Bills (B),"
      " Others (O)"
  )

  monthly_budget_input = st.number_input(
      "Monthly Budget (₱)",
      min_value=0.0,
      value=float(st.session_state.monthly_budget),
      step=500.0,
  )

  start_date_input = st.date_input(
      "Week 1 Start Date",
      value=st.session_state.week_start_date,
  )

  st.write("")
  if st.button("Save & Continue to Tracker", type="primary"):
    if not name_input.strip():
      st.warning("Please enter your name first.")
    elif monthly_budget_input <= 0:
      st.error("Invalid budget: Monthly budget must be greater than ₱0.")
    else:
      st.session_state.user_name = name_input.strip()
      st.session_state.monthly_budget = round_money(monthly_budget_input)
      if st.session_state.weekly_budget > st.session_state.monthly_budget:
        st.session_state.weekly_budget = st.session_state.monthly_budget
        st.session_state.weekly_budget_set = st.session_state.weekly_budget > 0
      st.session_state.week_start_date = start_date_input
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
  end_date = start_date + datetime.timedelta(days=6)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  with st.sidebar:
    sidebar_logo = get_logo_html("LOGO.png", size=56)
    sidebar_header_html = (
        f'<div style="display: flex; align-items: center; gap: 12px; margin-top: 4px; margin-bottom: 4px;">'
        f"{sidebar_logo}"
        f'<span style="font-size: 1.65rem; font-weight: 900; color: #30d158; letter-spacing: 0.3px; line-height: 1.08;">E.T • Expense Record</span>'
        f"</div>"
    )
    st.markdown(sidebar_header_html, unsafe_allow_html=True)
    st.caption(f"Account: @{st.session_state.auth_username}")

    st.markdown(
        '<div class="sidebar-profile-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if st.button(
        "Profile",
        key="btn_sidebar_profile",
        help="Profile",
    ):
      st.session_state.profile_view = "Info"
      st.session_state.profile_msg = None
      hud_user_profile()

    st.divider()

    st.subheader(f"Week {st.session_state.week_counter} (Current)")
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

    st.divider()
    st.subheader("Finished Weeks")
    if not st.session_state.saved_weeks:
      st.caption("No finished weeks yet. Finish a week to record it here.")
    else:
      for w_idx, rec in enumerate(st.session_state.saved_weeks):
        w_col, w_del_col = st.columns([4, 1])
        with w_col:
          st.write(f"**Week {rec['week_num']}** - {rec['date_range']}")
          v = rec.get("vector") or [0, 0, 0, 0]
          w_total = rec["total"]
          food_color = CAT_COLORS["Food"]
          trans_color = CAT_COLORS["Transportation"]
          bills_color = CAT_COLORS["Bills"]
          others_color = CAT_COLORS["Others"]
          saved_week_card_html = (
              '<div style="font-size: 0.84rem; color: #8e8e93; margin-bottom: 6px;">'
              f'<div>Total: <strong style="color: #ffffff;">₱{w_total:,.2f}</strong></div>'
              '<div style="display: grid; grid-template-columns: repeat(4, 1fr); text-align: center; background: #1c1c1e; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 10px; padding: 6px 2px; margin-top: 4px;">'
              f'<div style="font-weight: 800; color: {food_color};">F</div>'
              f'<div style="font-weight: 800; color: {trans_color};">T</div>'
              f'<div style="font-weight: 800; color: {bills_color};">B</div>'
              f'<div style="font-weight: 800; color: {others_color};">O</div>'
              f'<div style="color: #f5f5f7;">{v[0]}</div>'
              f'<div style="color: #f5f5f7;">{v[1]}</div>'
              f'<div style="color: #f5f5f7;">{v[2]}</div>'
              f'<div style="color: #f5f5f7;">{v[3]}</div>'
              "</div></div>"
          )
          st.markdown(saved_week_card_html, unsafe_allow_html=True)
        with w_del_col:
          if st.button(
              "🗑️", key=f"saved_week_del_{w_idx}", help="Delete recorded week"
          ):
            hud_confirm_delete_week(w_idx)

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
      '<div class="app-title">Summary</div>',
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
  card_extra_cls = " ring-card-full" if is_full_or_over else ""
  svg_extra_cls = " ring-full-red" if is_full_or_over else ""

  ring_card_html = (
      f'<div class="ring-card{card_extra_cls}">'
      '<div class="ring-head">'
      '<span class="ring-week">Budget Ring</span>'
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
      '<div><div class="stat-label">Monthly Cap</div>'
      f'<div class="stat-val">₱{total_monthly_budget:,.2f}</div></div>'
      '<div><div class="stat-label">Left This Month</div>'
      f'<div class="stat-val" style="color:#30d158 !important;">₱{remaining_monthly_now:,.2f}</div></div>'
      "</div>"
      "</div>"
  )
  st.markdown(ring_card_html, unsafe_allow_html=True)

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
        " deducted from your remaining monthly budget"
        f" (₱{remaining_monthly_now:,.2f} left this month)."
    )
  elif total_weekly_spent == total_weekly_budget:
    st.error(
        f"Weekly budget 100% used! (₱{total_weekly_spent:,.2f} /"
        f" ₱{total_weekly_budget:,.2f}) - Any additional spending will deduct"
        f" from your remaining monthly budget (₱{remaining_monthly_now:,.2f}"
        " left this month)."
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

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
          "vector": current_week_vec,
          "total": total_weekly_spent,
          "entries": list(st.session_state.active_entries),
      })

      if current_week_num % 4 == 0:
        st.session_state.weekly_budget = 0.0
        st.session_state.weekly_budget_set = False
        st.session_state.carryover_notice = (
            f"Month cycle complete! Week {current_week_num + 1} starts a fresh"
            f" monthly budget of ₱{total_monthly_budget:,.2f}. Click 'Set"
            " Budget Per Week' before adding expenses."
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
              f" ₱{over_amt:,.2f}! That excess was deducted from your monthly"
              f" budget (₱{rem_monthly:,.2f} left this month)."
          )
        elif next_budget > 0:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished! Remaining ₱{next_budget:,.2f}"
              f" transferred to Week {current_week_num + 1} (Monthly remaining"
              f" cap: ₱{rem_monthly:,.2f})."
          )
        else:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished with ₱0.00 weekly carryover."
              f" Click 'Set Budget Per Week' (up to ₱{rem_monthly:,.2f}"
              " remaining this month)."
          )

      st.session_state.week_counter += 1
      st.session_state.week_start_date = start_date + datetime.timedelta(days=7)
      st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
      st.session_state.active_entries = []
      st.session_state.editing_expense_id = None
      sync_to_db()
      st.rerun()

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
            f'<div class="cat-card-title">{cat} ({CAT_CODES[cat]})</div>'
            '<div class="cat-card-sub">This week</div>'
            f'<div class="cat-card-val" style="color: {cat_color} !important;">₱{cat_sum:,.2f}</div>'
            f'<div class="cat-bars">{bars_html}</div>'
            f'<div class="cat-card-vec">Vec: {vec_str}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

  if st.session_state.active_entries:
    with st.expander("Logged Expenses This Week", expanded=False):
      filter_cat = st.selectbox(
          "Filter by Category", ["All"] + CATEGORIES, key="exp_filter_cat"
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
              f" [{item['category']}] ({item['day_label']})"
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
          for d_i in range(7):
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

  all_weeks = list(st.session_state.saved_weeks or [])
  all_weeks.append({
      "week_num": current_week_num,
      "date_range": (
          f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
          " (Active)"
      ),
      "start_date": start_date,
      "vector": current_week_vec,
      "total": total_weekly_spent,
      "entries": list(st.session_state.active_entries or []),
  })

  months_list = []
  for m_idx in range(0, len(all_weeks), 4):
    chunk = all_weeks[m_idx : m_idx + 4]
    m_vec = [0.0, 0.0, 0.0, 0.0]
    for w in chunk:
      m_vec = add_vectors(m_vec, w.get("vector") or [0.0, 0.0, 0.0, 0.0])
    m_total = category_dot_product_total(m_vec)
    months_list.append({
        "month_num": (m_idx // 4) + 1,
        "weeks": chunk,
        "vector": m_vec,
        "total": m_total,
    })

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("1. View Total Expense")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op1"):
        hud_show_formula(1)

    st.markdown(
        '<p class="op-desc">This feature allows users to'
        " monitor and review their overall expenses. It provides a summary of"
        " recorded expenses, making it easier to track spending, view expense"
        " totals, and understand the distribution of expenses through a visual"
        " breakdown. This section also uses <strong>Dot Product</strong> to"
        " calculate the total expenses by category and weekly total.</p>",
        unsafe_allow_html=True,
    )

    for idx, m_data in enumerate(months_list):
      st.markdown(f"### Month {m_data['month_num']}")
      w_cols = st.columns(4)
      for w_pos in range(4):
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

      st.success(
          f"**TOTAL (Month {m_data['month_num']}):** ₱{m_data['total']:,.2f} "
          f" |  Monthly Vector [F, T, B, O]: {m_data['vector']}"
      )
      if idx < len(months_list) - 1:
        st.markdown("---")

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("2. Total Expense Per Month")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op2"):
        hud_show_formula(2)

    st.markdown(
        '<p class="op-desc">This feature calculates the'
        " overall monthly expenses by combining the four weekly expense"
        " <strong>vectors</strong> using <strong>vector addition</strong>. It"
        " provides the total amount spent across all four categories: Food,"
        " Transportation, Bills, and Others, giving users a clear summary of"
        " their monthly spending.</p>",
        unsafe_allow_html=True,
    )

    month_names = [f"Month {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Month to Calculate", month_names)

    if st.button("Calculate Monthly Vector", type="primary"):
      st.session_state.calc_month_label = chosen_m_label
      st.rerun()

    if (
        st.session_state.calc_month_label == chosen_m_label
        and chosen_m_label in month_names
    ):
      calc_m = months_list[month_names.index(chosen_m_label)]
      for w in calc_m["weeks"]:
        st.write(
            f"**Week {w['week_num']} ({w['date_range']}):** Vector ="
            f" {w['vector']} | Total = ₱{w['total']:,.2f}"
        )
      st.divider()
      st.write("**Total Expense Per Month Vector [F, T, B, O]:**")
      for cat, val in zip(CATEGORIES, calc_m["vector"]):
        st.write(f"• **{cat} ({CAT_CODES[cat]}):** ₱{val:,.2f}")
      st.success(
          f"Total Monthly Expense ({chosen_m_label}):"
          f" ₱{calc_m['total']:,.2f}"
      )

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("3. Spend INC/DEC")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op3"):
        hud_show_formula(3)

    st.markdown(
        '<p class="op-desc">This feature compares monthly'
        " expenses in four categories: Food, Transportation, Bills, and"
        " Others. It uses <strong>vector subtraction</strong> to calculate"
        " spending differences, <strong>scalar multiplication</strong> to"
        " determine percentage changes, and <strong>dot product</strong> with an"
        " all-ones vector to find the peso difference. This helps users"
        " monitor their spending habits and identify increases or decreases in"
        " monthly expenses.</p>",
        unsafe_allow_html=True,
    )

    input_source = st.radio(
        "Select source for Month A and Month B",
        [
            "Use Recorded Months",
            "Enter Month A & Month B Vectors Manually",
        ],
    )

    if input_source == "Use Recorded Months":
      if len(months_list) < 2:
        st.info(
            "You currently have 1 recorded month. Month A and Month B default"
            " to Month 1 until you finish 4+ weeks, or switch to manual entry"
            " above."
        )
      st.write(
          "Month B (New) is Compared Against Month A (Old).\n\n"
          "Where if the result is:\n"
          "Positive -> Month B spent more than Month A\n"
          ", Month B spent more\n\n"
          "Negative -> Month B spent less than Month A\n"
          ", Month A spent more\n\n"
          "Zero -> Both Month spent the same"
      )
      m_labels = [
          f"Month {m['month_num']} (₱{m['total']:,.2f})" for m in months_list
      ]
      idx_a = st.selectbox(
          "Month A (Old Month)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=0,
      )
      idx_b = st.selectbox(
          "Month B (New Month)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=len(m_labels) - 1,
      )
      month_a_vec = months_list[idx_a]["vector"]
      month_b_vec = months_list[idx_b]["vector"]
    else:
      st.write("**Month A (Old Month) [F, T, B, O]**")
      cols_a = st.columns(4)
      month_a_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_a[i]:
          month_a_vec.append(
              st.number_input(
                  f"A - {cat}", min_value=0.0, value=0.0, step=50.0, key=f"ma_{i}"
              )
          )

      st.write("**Month B (New Month) [F, T, B, O]**")
      cols_b = st.columns(4)
      month_b_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_b[i]:
          month_b_vec.append(
              st.number_input(
                  f"B - {cat}", min_value=0.0, value=0.0, step=50.0, key=f"mb_{i}"
              )
          )

    if st.button("Compare Month A and Month B", type="primary"):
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
      st.write(f"**Month A Vector [F, T, B, O]:** {month_a_vec}")
      st.write(f"**Month B Vector [F, T, B, O]:** {month_b_vec}")
      st.write(f"**Result Vector (Month B - Month A):** {result_vec}")

      if peso_diff > 0:
        st.error(f"**Peso Difference:** +₱{peso_diff:,.2f} Increase")
      elif peso_diff < 0:
        st.success(f"**Peso Difference:** -₱{abs(peso_diff):,.2f} Decrease")
      else:
        st.info("**Peso Difference:** ₱0.00 (No Change)")

      sign_overall = "+" if overall_pct > 0 else ""
      st.info(
          "**Overall Percentage Change (Month B vs Month A):**"
          f" {sign_overall}{overall_pct}%"
      )

      st.write("**Percentage Increase / Decrease per Category:**")
      for cat, pct, diff_val in zip(CATEGORIES, pct_vec, result_vec):
        sign = "+" if pct > 0 else ""
        st.write(
            f"• **{cat} ({CAT_CODES[cat]}):** {sign}{pct}%"
            f" ({sign}₱{diff_val:,.2f})"
        )import base64
import datetime
import hashlib
import hmac
import math
from pathlib import Path
import uuid
import streamlit as st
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
      "monthly_budget": round_money(st.session_state.monthly_budget),
      "weekly_budget": round_money(st.session_state.weekly_budget),
      "weekly_budget_set": st.session_state.weekly_budget_set,
      "week_start_date": st.session_state.week_start_date.isoformat(),
      "week_counter": st.session_state.week_counter,
      "active_cat_vectors": st.session_state.active_cat_vectors,
      "active_entries": st.session_state.active_entries,
      "saved_weeks": saved_weeks_serializable,
  }


def load_tracker_data(data):
  data = data or {}
  st.session_state.user_name = data.get("user_name") or ""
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
            width: 65% !important;
            flex: 1 1 65% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:last-child {
            width: 35% !important;
            flex: 1 1 35% !important;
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

CATEGORIES = ["Food", "Transportation", "Bills", "Others"]
CAT_CODES = {
    "Food": "F",
    "Transportation": "T",
    "Bills": "B",
    "Others": "O",
}
CAT_COLORS = {
    "Food": "#30d158",
    "Transportation": "#0a84ff",
    "Bills": "#bf5af2",
    "Others": "#ff375f",
}

if "logged_in" not in st.session_state:
  st.session_state.logged_in = False
if "auth_username" not in st.session_state:
  st.session_state.auth_username = ""
if "page" not in st.session_state:
  st.session_state.page = "profile"
if "user_name" not in st.session_state:
  st.session_state.user_name = ""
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
if "confirm_delete_expense_key" not in st.session_state:
  st.session_state.confirm_delete_expense_key = None
if "confirm_delete_week_idx" not in st.session_state:
  st.session_state.confirm_delete_week_idx = None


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
    st.session_state.confirm_delete_expense_key = None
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
    if isinstance(deleted_start, str):
      deleted_start = datetime.date.fromisoformat(deleted_start)

    if isinstance(deleted_start, datetime.date):
      cur_start = deleted_start
      for w in st.session_state.saved_weeks[week_idx:]:
        w["start_date"] = cur_start
        end_d = cur_start + datetime.timedelta(days=6)
        w["date_range"] = (
            f"{cur_start.strftime('%b %d')} - {end_d.strftime('%b %d, %Y')}"
        )
        cur_start = cur_start + datetime.timedelta(days=7)
      st.session_state.week_start_date = cur_start

    for i, w in enumerate(st.session_state.saved_weeks, start=1):
      w["week_num"] = i

    st.session_state.week_counter = len(st.session_state.saved_weeks) + 1
    st.session_state.confirm_delete_week_idx = None
    st.session_state.carryover_notice = (
        "Deleted a recorded week and updated week dates and monthly spent"
        " total."
    )
    sync_to_db()


def get_current_cycle_finished_spent():
  cycle_start_idx = ((st.session_state.week_counter - 1) // 4) * 4
  finished_in_cycle = st.session_state.saved_weeks[cycle_start_idx:]
  return round_money(
      sum(round_money(w.get("total") or 0.0) for w in finished_in_cycle)
  )


@st.dialog("Linear Algebra Formula")
def hud_show_formula(action_num):
  st.info(
      "**Category Vector Legend [F, T, B, O]:**\n"
      "- **F** = Food\n"
      "- **T** = Transportation\n"
      "- **B** = Bills\n"
      "- **O** = Others"
  )

  if action_num == 1:
    st.subheader("1. View Total Expense")
    st.write("**Dot Product per Category & Weekly Total:**")
    st.latex(
        r"\text{Category Total} = \vec{c} \cdot \vec{1} = \sum_{i=1}^{n} c_i"
        r" \times 1"
    )
    st.latex(r"\vec{w} = [F,\; T,\; B,\; O]")
    st.latex(
        r"\text{Weekly Total} = \vec{w} \cdot [1, 1, 1, 1] = F + T + B + O"
    )
    st.write("**1-Month Total (4 Weeks Combined):**")
    st.latex(
        r"\vec{M} = \vec{w}_1 + \vec{w}_2 + \vec{w}_3 + \vec{w}_4 = [F_M,\;"
        r" T_M,\; B_M,\; O_M]"
    )
    st.latex(
        r"\text{1-Month Total} = \vec{M} \cdot [1, 1, 1, 1] = F_M + T_M + B_M"
        r" + O_M"
    )
  elif action_num == 2:
    st.subheader("2. Total Expense Per Month")
    st.write("**Vector Addition of 4 Weekly Vectors (1-Month Total):**")
    st.latex(
        r"\vec{M} = \vec{w}_1 + \vec{w}_2 + \vec{w}_3 + \vec{w}_4 = [F_M,\;"
        r" T_M,\; B_M,\; O_M]"
    )
    st.latex(
        r"\text{1-Month Total} = \vec{M} \cdot [1, 1, 1, 1] = F_M + T_M + B_M"
        r" + O_M"
    )
  elif action_num == 3:
    st.subheader("3. Spend INC/DEC")
    st.write("**1. Difference Vector (Vector Subtraction):**")
    st.caption(
        "Where $\\vec{M}_B$ is the newer month and $\\vec{M}_A$ is the"
        " previous/older month."
    )
    st.latex(r"\vec{R} = \vec{M}_B - \vec{M}_A")
    st.write("**2. Percentage Change (Total-Month) (Scalar Multiplication):**")
    st.caption(
        "Under the 100 in the denominator, a dot product ($\\vec{M}_A \\cdot"
        " [1, 1, 1, 1]$) is applied to get a decimal value as a scalar"
        " multiplier."
    )
    st.latex(
        r"\vec{P} = \left(\frac{100}{\vec{M}_A \cdot [1, 1, 1, 1]}\right)"
        r" \cdot \vec{R}"
    )
    st.write("**3. Peso Difference (Dot Product with All-Ones Vector):**")
    st.caption(
        "Each month vector is multiplied elementwise by an all-ones vector"
        " $\\vec{1} = [1, 1, 1, 1]$ and summed to get a scalar total, then"
        " Month A is subtracted from Month B."
    )
    st.latex(
        r"\text{Dot}_A = \vec{M}_A \cdot [1, 1, 1, 1], \quad \text{Dot}_B ="
        r" \vec{M}_B \cdot [1, 1, 1, 1]"
    )
    st.latex(r"\text{Peso Difference} = \text{Dot}_B - \text{Dot}_A")


@st.dialog("Add Expense")
def hud_add_expense():
  if not st.session_state.weekly_budget_set or st.session_state.weekly_budget <= 0:
    st.error("Please set a weekly budget first before adding expenses.")
    return

  start_date = st.session_state.week_start_date
  day_options = {}
  for idx in range(7):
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
      f" ₱{remaining_week:,.2f}) | Remaining Monthly Budget:"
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

  exp_cat = st.selectbox("Select its Category", CATEGORIES)
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense", type="primary"):
    clean_price = round_money(exp_price)
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif clean_price <= 0:
      st.warning("Enter a price greater than 0.")
    elif clean_price > remaining_monthly:
      st.error(
          "Cannot exceed remaining monthly budget of"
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
      f"**Monthly Budget:** ₱{monthly_cap:,.2f}  |  **Already Spent This"
      f" Month:** ₱{finished_spent:,.2f}\n\n"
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
    st.warning("Your monthly budget has been fully used up.")

  if st.button("Save Weekly Budget", type="primary"):
    clean_budget = round_money(final_budget)
    if clean_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    elif clean_budget > max_allowed_weekly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{max_allowed_weekly:,.2f}!"
      )
    else:
      st.session_state.weekly_budget = clean_budget
      st.session_state.weekly_budget_set = True
      sync_to_db()
      st.rerun()


@st.dialog("Week Daily Breakdown (Mon - Sun)")
def hud_week_details(week_record):
  st.subheader(f"Week {week_record['week_num']} ({week_record['date_range']})")
  start_d = week_record["start_date"]
  if isinstance(start_d, str):
    start_d = datetime.date.fromisoformat(start_d)
  entries = week_record["entries"] or []

  for idx in range(7):
    d = start_d + datetime.timedelta(days=idx)
    day_items = [e for e in entries if e["day_idx"] == idx]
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
  st.write(f"**Category Vector [F, T, B, O]:** {week_record['vector']}")
  st.success(f"Week Total: ₱{week_record['total']:,.2f}")


@st.dialog("Info")
def hud_user_profile():
  btn_col1, btn_col2, btn_col3 = st.columns(3)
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
    st.write(f"**Monthly Budget:** ₱{st.session_state.monthly_budget:,.2f}")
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

  elif st.session_state.profile_view == "About":
    st.write("**Expense Tracker**")
    st.write("Version 1.7")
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


if not st.session_state.logged_in:
  logo_html = get_logo_html("LOGO.png", size=72)
  login_header_html = (
      f'<div style="display: flex; align-items: center; gap: 16px; margin-bottom: 8px;">'
      f"{logo_html}"
      f'<div><span style="font-size: 3.6rem; font-weight: 900; color: #30d158; letter-spacing: 1px; line-height: 1;">E.T</span>'
      f'<span style="font-size: 1.55rem; font-weight: 700; color: #8e8e93; margin-left: 10px;">Expense Tracker</span></div>'
      f"</div>"
  )
  st.markdown(login_header_html, unsafe_allow_html=True)
  st.write("Log in or create an account to save your records across sessions.")

  tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

  with tab_login:
    login_user = st.text_input("Username", key="login_user").strip()
    show_login_pass = st.checkbox("Show password", key="chk_show_login_pass")
    login_pass = st.text_input(
        "Password",
        type="default" if show_login_pass else "password",
        key="login_pass",
    )

    if st.button("Log In", key="btn_login", type="primary"):
      if not login_user or not login_pass:
        st.warning("Enter both username and password.")
      else:
        try:
          res = (
              supabase.table("users")
              .select("*")
              .eq("username", login_user)
              .execute()
          )
          matched_rows = [
              row
              for row in (res.data or [])
              if row.get("username") == login_user
          ]
          if not matched_rows:
            st.error("Account not found.")
          else:
            user_row = matched_rows[0]
            if not verify_password(login_pass, user_row.get("password_hash")):
              st.error("Wrong password.")
            else:
              st.session_state.logged_in = True
              st.session_state.auth_username = login_user
              saved_data = user_row.get("tracker_data") or {}
              if saved_data.get("user_name"):
                load_tracker_data(saved_data)
                st.session_state.page = "tracker"
              else:
                st.session_state.page = "profile"
              st.rerun()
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

  with tab_signup:
    new_user = st.text_input("Choose a Username", key="signup_user").strip()
    show_signup_pass = st.checkbox("Show password", key="chk_show_signup_pass")
    signup_pass_type = "default" if show_signup_pass else "password"
    new_pass = st.text_input(
        "Choose a Password", type=signup_pass_type, key="signup_pass"
    )
    confirm_pass = st.text_input(
        "Confirm Password", type=signup_pass_type, key="signup_confirm"
    )

    if st.button("Create Account", key="btn_signup", type="primary"):
      if not new_user or not new_pass:
        st.warning("Fill out all fields.")
      elif len(new_pass) < 4:
        st.warning("Password must be at least 4 characters.")
      elif new_pass != confirm_pass:
        st.error("Passwords do not match.")
      else:
        try:
          existing = (
              supabase.table("users")
              .select("username")
              .eq("username", new_user)
              .execute()
          )
          exact_existing = [
              row
              for row in (existing.data or [])
              if row.get("username") == new_user
          ]
          if exact_existing:
            st.error("Username already taken. Pick another one.")
          else:
            st.session_state.logged_in = True
            st.session_state.auth_username = new_user
            st.session_state.user_name = ""
            st.session_state.monthly_budget = 20000.0
            st.session_state.weekly_budget = 0.0
            st.session_state.weekly_budget_set = False
            st.session_state.week_start_date = datetime.date(2026, 11, 23)
            st.session_state.week_counter = 1
            st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
            st.session_state.active_entries = []
            st.session_state.saved_weeks = []
            st.session_state.page = "profile"

            supabase.table("users").insert({
                "username": new_user,
                "password_hash": hash_password(new_pass),
                "tracker_data": serialize_tracker_data(),
            }).execute()
            st.rerun()
        except Exception as e:
          st.error(f"Sign up failed: {e}")

elif st.session_state.page == "profile":
  logo_html = get_logo_html("LOGO.png", size=54)
  profile_kicker_html = (
      f'<div style="display: flex; align-items: center; gap: 14px; margin-bottom: 4px;">'
      f"{logo_html}"
      f'<div class="app-kicker" style="font-size: 1.05rem; letter-spacing: 2px; margin-bottom: 0;">E.T • EXPENSE TRACKER</div>'
      f"</div>"
  )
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
  st.caption(
      "Fixed Expense Categories: Food (F), Transportation (T), Bills (B),"
      " Others (O)"
  )

  monthly_budget_input = st.number_input(
      "Monthly Budget (₱)",
      min_value=0.0,
      value=float(st.session_state.monthly_budget),
      step=500.0,
  )

  start_date_input = st.date_input(
      "Week 1 Start Date",
      value=st.session_state.week_start_date,
  )

  st.write("")
  if st.button("Save & Continue to Tracker", type="primary"):
    if not name_input.strip():
      st.warning("Please enter your name first.")
    elif monthly_budget_input <= 0:
      st.error("Invalid budget: Monthly budget must be greater than ₱0.")
    else:
      st.session_state.user_name = name_input.strip()
      st.session_state.monthly_budget = round_money(monthly_budget_input)
      if st.session_state.weekly_budget > st.session_state.monthly_budget:
        st.session_state.weekly_budget = st.session_state.monthly_budget
        st.session_state.weekly_budget_set = st.session_state.weekly_budget > 0
      st.session_state.week_start_date = start_date_input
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
  end_date = start_date + datetime.timedelta(days=6)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  with st.sidebar:
    sidebar_logo = get_logo_html("LOGO.png", size=56)
    sidebar_header_html = (
        f'<div style="display: flex; align-items: center; gap: 12px; margin-top: 4px; margin-bottom: 4px;">'
        f"{sidebar_logo}"
        f'<span style="font-size: 1.65rem; font-weight: 900; color: #30d158; letter-spacing: 0.3px; line-height: 1.08;">E.T • Expense Record</span>'
        f"</div>"
    )
    st.markdown(sidebar_header_html, unsafe_allow_html=True)
    st.caption(f"Account: @{st.session_state.auth_username}")

    st.markdown(
        '<div class="sidebar-profile-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if st.button(
        "Profile",
        key="btn_sidebar_profile",
        help="Profile",
    ):
      st.session_state.profile_view = "Info"
      st.session_state.profile_msg = None
      hud_user_profile()

    st.divider()

    st.subheader(f"Week {st.session_state.week_counter} (Current)")
    if not st.session_state.active_entries:
      st.caption("No expenses logged this week yet.")
    else:
      for idx, item in enumerate(st.session_state.active_entries):
        confirm_key = f"sidebar_{item.get('id') or idx}"
        rec_col, del_col = st.columns([4, 1])
        with rec_col:
          st.write(
              f"**{item['name']}** - ₱{item['price']:,.2f}"
              f" [{CAT_CODES[item['category']]}]"
          )
        with del_col:
          if st.button("🗑️", key=f"sidebar_del_{idx}", help="Delete expense"):
            st.session_state.confirm_delete_expense_key = confirm_key
            st.rerun()

        if st.session_state.confirm_delete_expense_key == confirm_key:
          st.caption(f"Delete '{item['name']}'?")
          c_yes, c_no = st.columns(2)
          with c_yes:
            if st.button("Yes", key=f"sidebar_del_yes_{idx}"):
              delete_active_expense(idx)
              st.rerun()
          with c_no:
            if st.button("No", key=f"sidebar_del_no_{idx}"):
              st.session_state.confirm_delete_expense_key = None
              st.rerun()

    st.divider()
    st.subheader("Finished Weeks")
    if not st.session_state.saved_weeks:
      st.caption("No finished weeks yet. Finish a week to record it here.")
    else:
      for w_idx, rec in enumerate(st.session_state.saved_weeks):
        w_col, w_del_col = st.columns([4, 1])
        with w_col:
          st.write(f"**Week {rec['week_num']}** - {rec['date_range']}")
          v = rec.get("vector") or [0, 0, 0, 0]
          w_total = rec["total"]
          food_color = CAT_COLORS["Food"]
          trans_color = CAT_COLORS["Transportation"]
          bills_color = CAT_COLORS["Bills"]
          others_color = CAT_COLORS["Others"]
          saved_week_card_html = (
              '<div style="font-size: 0.84rem; color: #8e8e93; margin-bottom: 6px;">'
              f'<div>Total: <strong style="color: #ffffff;">₱{w_total:,.2f}</strong></div>'
              '<div style="display: grid; grid-template-columns: repeat(4, 1fr); text-align: center; background: #1c1c1e; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 10px; padding: 6px 2px; margin-top: 4px;">'
              f'<div style="font-weight: 800; color: {food_color};">F</div>'
              f'<div style="font-weight: 800; color: {trans_color};">T</div>'
              f'<div style="font-weight: 800; color: {bills_color};">B</div>'
              f'<div style="font-weight: 800; color: {others_color};">O</div>'
              f'<div style="color: #f5f5f7;">{v[0]}</div>'
              f'<div style="color: #f5f5f7;">{v[1]}</div>'
              f'<div style="color: #f5f5f7;">{v[2]}</div>'
              f'<div style="color: #f5f5f7;">{v[3]}</div>'
              "</div></div>"
          )
          st.markdown(saved_week_card_html, unsafe_allow_html=True)
        with w_del_col:
          if st.button(
              "🗑️", key=f"saved_week_del_{w_idx}", help="Delete recorded week"
          ):
            st.session_state.confirm_delete_week_idx = w_idx
            st.rerun()

        if st.session_state.confirm_delete_week_idx == w_idx:
          st.caption(f"Delete Week {rec['week_num']}?")
          c_yes, c_no = st.columns(2)
          with c_yes:
            if st.button("Yes", key=f"confirm_del_yes_{w_idx}"):
              delete_saved_week(w_idx)
              st.rerun()
          with c_no:
            if st.button("No", key=f"confirm_del_no_{w_idx}"):
              st.session_state.confirm_delete_week_idx = None
              st.rerun()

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
      '<div class="app-title">Summary</div>',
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
  card_extra_cls = " ring-card-full" if is_full_or_over else ""
  svg_extra_cls = " ring-full-red" if is_full_or_over else ""

  ring_card_html = (
      f'<div class="ring-card{card_extra_cls}">'
      '<div class="ring-head">'
      '<span class="ring-week">Budget Ring</span>'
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
      '<div><div class="stat-label">Monthly Cap</div>'
      f'<div class="stat-val">₱{total_monthly_budget:,.2f}</div></div>'
      '<div><div class="stat-label">Left This Month</div>'
      f'<div class="stat-val" style="color:#30d158 !important;">₱{remaining_monthly_now:,.2f}</div></div>'
      "</div>"
      "</div>"
  )
  st.markdown(ring_card_html, unsafe_allow_html=True)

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
        " deducted from your remaining monthly budget"
        f" (₱{remaining_monthly_now:,.2f} left this month)."
    )
  elif total_weekly_spent == total_weekly_budget:
    st.error(
        f"Weekly budget 100% used! (₱{total_weekly_spent:,.2f} /"
        f" ₱{total_weekly_budget:,.2f}) - Any additional spending will deduct"
        f" from your remaining monthly budget (₱{remaining_monthly_now:,.2f}"
        " left this month)."
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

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
          "vector": current_week_vec,
          "total": total_weekly_spent,
          "entries": list(st.session_state.active_entries),
      })

      if current_week_num % 4 == 0:
        st.session_state.weekly_budget = 0.0
        st.session_state.weekly_budget_set = False
        st.session_state.carryover_notice = (
            f"Month cycle complete! Week {current_week_num + 1} starts a fresh"
            f" monthly budget of ₱{total_monthly_budget:,.2f}. Click 'Set"
            " Budget Per Week' before adding expenses."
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
              f" ₱{over_amt:,.2f}! That excess was deducted from your monthly"
              f" budget (₱{rem_monthly:,.2f} left this month)."
          )
        elif next_budget > 0:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished! Remaining ₱{next_budget:,.2f}"
              f" transferred to Week {current_week_num + 1} (Monthly remaining"
              f" cap: ₱{rem_monthly:,.2f})."
          )
        else:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished with ₱0.00 weekly carryover."
              f" Click 'Set Budget Per Week' (up to ₱{rem_monthly:,.2f}"
              " remaining this month)."
          )

      st.session_state.week_counter += 1
      st.session_state.week_start_date = start_date + datetime.timedelta(days=7)
      st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
      st.session_state.active_entries = []
      st.session_state.editing_expense_id = None
      st.session_state.confirm_delete_expense_key = None
      st.session_state.confirm_delete_week_idx = None
      sync_to_db()
      st.rerun()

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
            f'<div class="cat-card-title">{cat} ({CAT_CODES[cat]})</div>'
            '<div class="cat-card-sub">This week</div>'
            f'<div class="cat-card-val" style="color: {cat_color} !important;">₱{cat_sum:,.2f}</div>'
            f'<div class="cat-bars">{bars_html}</div>'
            f'<div class="cat-card-vec">Vec: {vec_str}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

  if st.session_state.active_entries:
    with st.expander("Logged Expenses This Week", expanded=False):
      filter_cat = st.selectbox(
          "Filter by Category", ["All"] + CATEGORIES, key="exp_filter_cat"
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
        confirm_main_key = f"main_{entry_id or idx}"
        exp_col, edit_col, btn_col = st.columns([4, 1, 1])
        with exp_col:
          st.write(
              f"• **{item['name']}** - ₱{item['price']:,.2f}"
              f" [{item['category']}] ({item['day_label']})"
          )
        with edit_col:
          if st.button("✏️ Edit", key=f"main_edit_{entry_id or idx}"):
            st.session_state.editing_expense_id = entry_id
            st.session_state.confirm_delete_expense_key = None
            st.rerun()
        with btn_col:
          if st.button("🗑️ Del", key=f"main_del_{entry_id or idx}"):
            st.session_state.confirm_delete_expense_key = confirm_main_key
            st.rerun()

        if st.session_state.confirm_delete_expense_key == confirm_main_key:
          st.caption(f"Delete '{item['name']}' (₱{item['price']:,.2f})?")
          d_yes, d_no = st.columns(2)
          with d_yes:
            if st.button("Yes, Delete", key=f"main_del_yes_{entry_id or idx}"):
              delete_active_expense(idx)
              st.rerun()
          with d_no:
            if st.button("Cancel", key=f"main_del_no_{entry_id or idx}"):
              st.session_state.confirm_delete_expense_key = None
              st.rerun()

        if st.session_state.editing_expense_id == entry_id:
          day_opts = {}
          for d_i in range(7):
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

  all_weeks = list(st.session_state.saved_weeks or [])
  all_weeks.append({
      "week_num": current_week_num,
      "date_range": (
          f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
          " (Active)"
      ),
      "start_date": start_date,
      "vector": current_week_vec,
      "total": total_weekly_spent,
      "entries": list(st.session_state.active_entries or []),
  })

  months_list = []
  for m_idx in range(0, len(all_weeks), 4):
    chunk = all_weeks[m_idx : m_idx + 4]
    m_vec = [0.0, 0.0, 0.0, 0.0]
    for w in chunk:
      m_vec = add_vectors(m_vec, w.get("vector") or [0.0, 0.0, 0.0, 0.0])
    m_total = category_dot_product_total(m_vec)
    months_list.append({
        "month_num": (m_idx // 4) + 1,
        "weeks": chunk,
        "vector": m_vec,
        "total": m_total,
    })

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("1. View Total Expense")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op1"):
        hud_show_formula(1)

    st.markdown(
        '<p class="op-desc">This feature allows users to'
        " monitor and review their overall expenses. It provides a summary of"
        " recorded expenses, making it easier to track spending, view expense"
        " totals, and understand the distribution of expenses through a visual"
        " breakdown. This section also uses <strong>Dot Product</strong> to"
        " calculate the total expenses by category and weekly total.</p>",
        unsafe_allow_html=True,
    )

    for idx, m_data in enumerate(months_list):
      st.markdown(f"### Month {m_data['month_num']}")
      w_cols = st.columns(4)
      for w_pos in range(4):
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

      st.success(
          f"**TOTAL (Month {m_data['month_num']}):** ₱{m_data['total']:,.2f} "
          f" |  Monthly Vector [F, T, B, O]: {m_data['vector']}"
      )
      if idx < len(months_list) - 1:
        st.markdown("---")

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("2. Total Expense Per Month")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op2"):
        hud_show_formula(2)

    st.markdown(
        '<p class="op-desc">This feature calculates the'
        " overall monthly expenses by combining the four weekly expense"
        " <strong>vectors</strong> using <strong>vector addition</strong>. It"
        " provides the total amount spent across all four categories: Food,"
        " Transportation, Bills, and Others, giving users a clear summary of"
        " their monthly spending.</p>",
        unsafe_allow_html=True,
    )

    month_names = [f"Month {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Month to Calculate", month_names)

    if st.button("Calculate Monthly Vector", type="primary"):
      st.session_state.calc_month_label = chosen_m_label
      st.rerun()

    if (
        st.session_state.calc_month_label == chosen_m_label
        and chosen_m_label in month_names
    ):
      calc_m = months_list[month_names.index(chosen_m_label)]
      for w in calc_m["weeks"]:
        st.write(
            f"**Week {w['week_num']} ({w['date_range']}):** Vector ="
            f" {w['vector']} | Total = ₱{w['total']:,.2f}"
        )
      st.divider()
      st.write("**Total Expense Per Month Vector [F, T, B, O]:**")
      for cat, val in zip(CATEGORIES, calc_m["vector"]):
        st.write(f"• **{cat} ({CAT_CODES[cat]}):** ₱{val:,.2f}")
      st.success(
          f"Total Monthly Expense ({chosen_m_label}):"
          f" ₱{calc_m['total']:,.2f}"
      )

  with st.container(border=True):
    st.markdown(
        '<span class="op-box-marker"></span>', unsafe_allow_html=True
    )
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("3. Spend INC/DEC")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op3"):
        hud_show_formula(3)

    st.markdown(
        '<p class="op-desc">This feature compares monthly'
        " expenses in four categories: Food, Transportation, Bills, and"
        " Others. It uses <strong>vector subtraction</strong> to calculate"
        " spending differences, <strong>scalar multiplication</strong> to"
        " determine percentage changes, and <strong>dot product</strong> with an"
        " all-ones vector to find the peso difference. This helps users"
        " monitor their spending habits and identify increases or decreases in"
        " monthly expenses.</p>",
        unsafe_allow_html=True,
    )

    input_source = st.radio(
        "Select source for Month A and Month B",
        [
            "Use Recorded Months",
            "Enter Month A & Month B Vectors Manually",
        ],
    )

    if input_source == "Use Recorded Months":
      if len(months_list) < 2:
        st.info(
            "You currently have 1 recorded month. Month A and Month B default"
            " to Month 1 until you finish 4+ weeks, or switch to manual entry"
            " above."
        )
      st.write(
          "Month B (New) is Compared Against Month A (Old).\n\n"
          "Where if the result is:\n"
          "Positive -> Month B spent more than Month A\n"
          ", Month B spent more\n\n"
          "Negative -> Month B spent less than Month A\n"
          ", Month A spent more\n\n"
          "Zero -> Both Month spent the same"
      )
      m_labels = [
          f"Month {m['month_num']} (₱{m['total']:,.2f})" for m in months_list
      ]
      idx_a = st.selectbox(
          "Month A (Old Month)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=0,
      )
      idx_b = st.selectbox(
          "Month B (New Month)",
          range(len(m_labels)),
          format_func=lambda i: m_labels[i],
          index=len(m_labels) - 1,
      )
      month_a_vec = months_list[idx_a]["vector"]
      month_b_vec = months_list[idx_b]["vector"]
    else:
      st.write("**Month A (Old Month) [F, T, B, O]**")
      cols_a = st.columns(4)
      month_a_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_a[i]:
          month_a_vec.append(
              st.number_input(
                  f"A - {cat}", min_value=0.0, value=0.0, step=50.0, key=f"ma_{i}"
              )
          )

      st.write("**Month B (New Month) [F, T, B, O]**")
      cols_b = st.columns(4)
      month_b_vec = []
      for i, cat in enumerate(CATEGORIES):
        with cols_b[i]:
          month_b_vec.append(
              st.number_input(
                  f"B - {cat}", min_value=0.0, value=0.0, step=50.0, key=f"mb_{i}"
              )
          )

    if st.button("Compare Month A and Month B", type="primary"):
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
      st.write(f"**Month A Vector [F, T, B, O]:** {month_a_vec}")
      st.write(f"**Month B Vector [F, T, B, O]:** {month_b_vec}")
      st.write(f"**Result Vector (Month B - Month A):** {result_vec}")

      if peso_diff > 0:
        st.error(f"**Peso Difference:** +₱{peso_diff:,.2f} Increase")
      elif peso_diff < 0:
        st.success(f"**Peso Difference:** -₱{abs(peso_diff):,.2f} Decrease")
      else:
        st.info("**Peso Difference:** ₱0.00 (No Change)")

      sign_overall = "+" if overall_pct > 0 else ""
      st.info(
          "**Overall Percentage Change (Month B vs Month A):**"
          f" {sign_overall}{overall_pct}%"
      )

      st.write("**Percentage Increase / Decrease per Category:**")
      for cat, pct, diff_val in zip(CATEGORIES, pct_vec, result_vec):
        sign = "+" if pct > 0 else ""
        st.write(
            f"• **{cat} ({CAT_CODES[cat]}):** {sign}{pct}%"
            f" ({sign}₱{diff_val:,.2f})"
        )
