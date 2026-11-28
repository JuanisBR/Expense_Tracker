import datetime
import hashlib
import math
import os
import streamlit as st
from supabase import create_client


# --- SUPABASE CONNECTION ---
@st.cache_resource
def init_supabase():
  url = st.secrets["SUPABASE_URL"]
  key = st.secrets["SUPABASE_KEY"]
  return create_client(url, key)


supabase = init_supabase()


def hash_password(password: str, salt: str | None = None) -> str:
  if salt is None:
    salt = os.urandom(16).hex()
  dk = hashlib.pbkdf2_hmac(
      "sha256",
      password.encode("utf-8"),
      salt.encode("utf-8"),
      120_000,
  ).hex()
  return f"{salt}${dk}"


def verify_and_upgrade_password(password: str, stored_hash: str) -> tuple[bool, str | None]:
  """
  Returns (is_valid, upgraded_hash_or_none).
  Supports salted pbkdf2 format (`salt$hash`) and legacy unsalted sha256 hex.
  """
  if not stored_hash:
    return False, None
  if "$" in stored_hash:
    parts = stored_hash.split("$", 1)
    salt, expected_dk = parts[0], parts[1]
    candidate_dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return hashlib.compare_digest(candidate_dk, expected_dk), None
  else:
    legacy_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
    if hashlib.compare_digest(legacy_hash, stored_hash):
      return True, hash_password(password)
    return False, None


def serialize_tracker_data():
  saved_weeks_serializable = []
  for w in st.session_state.get("saved_weeks", []):
    w_copy = dict(w)
    if isinstance(w_copy.get("start_date"), datetime.date):
      w_copy["start_date"] = w_copy["start_date"].isoformat()
    saved_weeks_serializable.append(w_copy)

  week_start = st.session_state.get("week_start_date", datetime.date(2026, 11, 23))
  if isinstance(week_start, datetime.date):
    week_start_str = week_start.isoformat()
  else:
    week_start_str = str(week_start)

  return {
      "user_name": st.session_state.get("user_name", ""),
      "monthly_budget": float(st.session_state.get("monthly_budget", 20000.0)),
      "weekly_budget": float(st.session_state.get("weekly_budget", 0.0)),
      "weekly_budget_set": bool(st.session_state.get("weekly_budget_set", False)),
      "week_start_date": week_start_str,
      "week_counter": int(st.session_state.get("week_counter", 1)),
      "active_cat_vectors": st.session_state.get(
          "active_cat_vectors", {c: [] for c in ["Food", "Transportation", "Bills", "Others"]}
      ),
      "active_entries": st.session_state.get("active_entries", []),
      "saved_weeks": saved_weeks_serializable,
  }


def load_tracker_data(data):
  if not isinstance(data, dict):
    data = {}
  st.session_state.user_name = str(data.get("user_name", ""))
  st.session_state.monthly_budget = max(0.0, float(data.get("monthly_budget", 20000.0) or 0.0))
  st.session_state.weekly_budget = max(0.0, float(data.get("weekly_budget", 0.0) or 0.0))
  st.session_state.weekly_budget_set = bool(data.get("weekly_budget_set", False))

  start_str = data.get("week_start_date", "2026-11-23")
  try:
    st.session_state.week_start_date = datetime.date.fromisoformat(str(start_str))
  except ValueError:
    st.session_state.week_start_date = datetime.date(2026, 11, 23)

  st.session_state.week_counter = max(1, int(data.get("week_counter", 1) or 1))

  raw_vecs = data.get("active_cat_vectors") or {}
  clean_vecs = {}
  for c in ["Food", "Transportation", "Bills", "Others"]:
    vals = raw_vecs.get(c, [])
    clean_vecs[c] = [float(x) for x in vals] if isinstance(vals, list) else []
  st.session_state.active_cat_vectors = clean_vecs

  raw_entries = data.get("active_entries") or []
  st.session_state.active_entries = raw_entries if isinstance(raw_entries, list) else []

  loaded_weeks = []
  raw_weeks = data.get("saved_weeks") or []
  if isinstance(raw_weeks, list):
    for w in raw_weeks:
      if not isinstance(w, dict):
        continue
      w_copy = dict(w)
      if isinstance(w_copy.get("start_date"), str):
        try:
          w_copy["start_date"] = datetime.date.fromisoformat(w_copy["start_date"])
        except ValueError:
          w_copy["start_date"] = datetime.date(2026, 11, 23)
      loaded_weeks.append(w_copy)
  st.session_state.saved_weeks = loaded_weeks


def sync_to_db():
  if st.session_state.get("logged_in") and st.session_state.get("auth_username"):
    try:
      payload = serialize_tracker_data()
      supabase.table("users").update({"tracker_data": payload}).eq(
          "username", st.session_state.auth_username
      ).execute()
    except Exception as exc:
      st.error(f"Could not sync changes to database: {exc}")


# --- BACKEND LINEAR ALGEBRA FUNCTIONS ---
def dot_product(v1, v2):
  return sum(a * b for a, b in zip(v1, v2))


def category_dot_product_total(cat_vector):
  if not cat_vector:
    return 0.0
  ones_vector = [1.0] * len(cat_vector)
  return round(dot_product(cat_vector, ones_vector), 2)


def add_vectors(v1, v2):
  return [round(a + b, 2) for a, b in zip(v1, v2)]


def subtract_vectors(v1, v2):
  return [round(a - b, 2) for a, b in zip(v1, v2)]


def scalar_multiply(vec, scalar):
  return [round(x * scalar, 2) for x in vec]


def vector_norm(vec):
  return round(math.sqrt(sum(x**2 for x in vec)), 2)


# --- PAGE CONFIG & STYLING ---
st.set_page_config(page_title="E.T - Expense Tracker", layout="centered")

st.markdown(
    """
    <style>
    :root {
        color-scheme: dark !important;
    }
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: radial-gradient(circle at top right, #1b2838 0%, #0e1117 65%) !important;
        color: #f0f2f6 !important;
    }
    .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp span, .stApp div {
        color: #f0f2f6;
    }

    /* --- HIGH-CONTRAST DARK ALERTS (st.success, st.info, st.warning, st.error) --- */
    div[data-testid="stAlert"],
    div[data-testid="stAlert"] > div,
    div[data-testid="stNotification"] {
        background-color: #182334 !important;
        color: #f0f2f6 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 10px !important;
    }
    div[data-testid="stAlert"] p,
    div[data-testid="stAlert"] span,
    div[data-testid="stAlert"] div,
    div[data-testid="stAlert"] strong,
    div[data-testid="stNotification"] p,
    div[data-testid="stNotification"] span,
    div[data-testid="stNotification"] div {
        background-color: transparent !important;
        color: #f0f2f6 !important;
    }

    section[data-testid="stSidebar"] {
        background-color: #11161f !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08);
    }
    input, textarea, select,
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"],
    div[data-baseweb="select"] > div {
        background-color: #1a2230 !important;
        color: #f0f2f6 !important;
        border-color: rgba(255, 255, 255, 0.18) !important;
    }

    /* --- HIDE BROKEN NATIVE PASSWORD EYE BUTTON --- */
    div[data-testid="stTextInput"] button,
    div[data-baseweb="input"] button {
        display: none !important;
    }

    div[data-baseweb="popover"] ul,
    div[data-baseweb="popover"] li,
    div[role="listbox"] {
        background-color: #1a2230 !important;
        color: #f0f2f6 !important;
    }
    div[data-testid="stNumberInput"] button {
        background-color: #253042 !important;
        color: #f0f2f6 !important;
    }

    /* --- DIALOG / MODAL DARK THEME (LIGHT MODE SAFE) --- */
    div[data-testid="stDialog"],
    div[data-testid="stDialog"] > div,
    div[data-testid="stDialog"] > div > div,
    div[data-baseweb="modal"],
    div[data-baseweb="modal"] > div,
    div[role="dialog"] {
        background-color: #131923 !important;
        color: #f0f2f6 !important;
        border-color: rgba(255, 255, 255, 0.14) !important;
    }
    div[data-testid="stDialog"] p,
    div[data-testid="stDialog"] label,
    div[data-testid="stDialog"] h1,
    div[data-testid="stDialog"] h2,
    div[data-testid="stDialog"] h3,
    div[data-testid="stDialog"] span,
    div[data-testid="stDialog"] div,
    div[role="dialog"] p,
    div[role="dialog"] label,
    div[role="dialog"] h1,
    div[role="dialog"] h2,
    div[role="dialog"] h3,
    div[role="dialog"] span,
    div[role="dialog"] div {
        color: #f0f2f6 !important;
    }

    div[data-testid="stExpander"] {
        background-color: rgba(255, 255, 255, 0.03) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 10px;
        margin-bottom: 6px;
    }

    div.stButton {
        box-shadow: none !important;
        background: transparent !important;
    }

    /* --- DEFAULT / SUB-PAGE BUTTONS --- */
    div.stButton > button {
        background: #232d3f !important;
        color: #e6edf7 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 10px !important;
        padding: 0.48rem 0.85rem !important;
        font-weight: 600 !important;
        width: 100%;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div.stButton > button:hover:not(:disabled) {
        background: #2e3b52 !important;
        border-color: rgba(255, 255, 255, 0.32) !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35) !important;
    }
    div.stButton > button:not(:hover):not(:disabled) {
        box-shadow: none !important;
    }
    div.stButton > button:disabled {
        background: rgba(255, 255, 255, 0.05) !important;
        color: #6c7585 !important;
        border-color: rgba(255, 255, 255, 0.08) !important;
    }

    /* --- PRIMARY GREEN BUTTONS (Login, Signup, Save, Main Actions) --- */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #21c354, #158c3a) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 999px !important;
        padding: 0.56rem 1.05rem !important;
        font-weight: 700 !important;
        letter-spacing: 0.3px !important;
        box-shadow: 0 4px 14px rgba(33, 195, 84, 0.28) !important;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div.stButton > button[kind="primary"]:hover:not(:disabled) {
        box-shadow: 0 6px 20px rgba(33, 195, 84, 0.45) !important;
    }
    div.stButton > button[kind="primary"]:not(:hover):not(:disabled) {
        box-shadow: 0 4px 14px rgba(33, 195, 84, 0.28) !important;
    }
    div.stButton > button[kind="primary"]:disabled {
        background: rgba(33, 195, 84, 0.14) !important;
        color: #7c8594 !important;
        box-shadow: none !important;
    }

    /* --- WEEK BREAKDOWN CARDS IN VIEW TOTAL EXPENSE --- */
    div[data-testid="stHorizontalBlock"]:has(.week-box-marker) div.stButton > button {
        background: rgba(255, 255, 255, 0.04) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        padding: 0.65rem 0.5rem !important;
        font-weight: 600 !important;
        line-height: 1.35 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.week-box-marker) div.stButton > button:hover:not(:disabled) {
        background: rgba(33, 195, 84, 0.12) !important;
        border-color: #21c354 !important;
    }

    /* --- SHOW FORMULA OUTLINED PILL BUTTON --- */
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button {
        background: transparent !important;
        color: #21c354 !important;
        border: 1px solid #21c354 !important;
        border-radius: 999px !important;
        font-size: 0.85rem !important;
        padding: 0.38rem 0.75rem !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button:hover {
        background: rgba(33, 195, 84, 0.15) !important;
        color: #ffffff !important;
    }

    /* --- DIALOG BUTTONS: STABLE HOVER & FOCUS RING --- */
    div[data-testid="stDialog"] div.stButton > button,
    div[role="dialog"] div.stButton > button {
        background: #222c3d !important;
        color: #f0f2f6 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 8px !important;
        font-size: 0.9rem !important;
        transform: none !important;
        outline: none !important;
        box-shadow: none !important;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div[data-testid="stDialog"] div.stButton > button:hover:not(:disabled),
    div[role="dialog"] div.stButton > button:hover:not(:disabled) {
        background: #2c3950 !important;
        border-color: rgba(33, 195, 84, 0.55) !important;
        color: #ffffff !important;
        transform: none !important;
        outline: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stDialog"] div.stButton > button:focus,
    div[data-testid="stDialog"] div.stButton > button:focus-visible,
    div[role="dialog"] div.stButton > button:focus,
    div[role="dialog"] div.stButton > button:focus-visible {
        outline: none !important;
        box-shadow: 0 0 0 2px rgba(33, 195, 84, 0.45) !important;
    }
    div[data-testid="stDialog"] div.stButton > button[kind="primary"],
    div[role="dialog"] div.stButton > button[kind="primary"] {
        background: rgba(33, 195, 84, 0.22) !important;
        border: 1.5px solid #21c354 !important;
        color: #5ee687 !important;
    }
    div[data-testid="stDialog"] div:has(.logout-btn-marker) + div div.stButton > button,
    div[role="dialog"] div:has(.logout-btn-marker) + div div.stButton > button {
        background: rgba(255, 75, 75, 0.14) !important;
        color: #ff7b7b !important;
        border: 1px solid rgba(255, 75, 75, 0.45) !important;
        border-radius: 8px !important;
    }
    div[data-testid="stDialog"] div:has(.logout-btn-marker) + div div.stButton > button:hover,
    div[role="dialog"] div:has(.logout-btn-marker) + div div.stButton > button:hover {
        background: #ff4b4b !important;
        color: #ffffff !important;
        border-color: #ff4b4b !important;
    }

    /* --- SIDEBAR DELETE ICON BUTTONS --- */
    section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] div.stButton > button {
        background: rgba(255, 75, 75, 0.1) !important;
        border: 1px solid rgba(255, 75, 75, 0.25) !important;
        border-radius: 8px !important;
        padding: 0.25rem 0.35rem !important;
        font-size: 0.85rem !important;
    }
    section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] div.stButton > button:hover {
        background: rgba(255, 75, 75, 0.25) !important;
        border-color: #ff4b4b !important;
    }

    /* --- SIDEBAR PROFILE BUTTON WITH SILHOUETTE --- */
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.profile-btn-marker) + div div.stButton > button {
        background: rgba(255, 255, 255, 0.06) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        padding: 10px 14px 10px 48px !important;
        min-height: 48px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
        font-size: 1.05rem !important;
        font-weight: 700 !important;
        color: #f0f2f6 !important;
        position: relative !important;
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%2321c354'%3E%3Cpath d='M12 12c2.76 0 5-2.24 5-5s-2.24-5-5-5-5 2.24-5 5 2.24 5 5 5zm0 2c-3.33 0-10 1.67-10 5v3h20v-3c0-3.33-6.67-5-10-5z'/%3E%3C/svg%3E") !important;
        background-repeat: no-repeat !important;
        background-position: 14px center !important;
        background-size: 24px 24px !important;
    }
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.profile-btn-marker) + div div.stButton > button:hover {
        background-color: rgba(33, 195, 84, 0.14) !important;
        border-color: #21c354 !important;
        box-shadow: 0 6px 16px rgba(33, 195, 84, 0.25) !important;
    }

    div[data-baseweb="select"] input {
        opacity: 0 !important;
        width: 0 !important;
        position: absolute !important;
    }
    .cat-card {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 10px;
        padding: 10px 12px;
        margin-bottom: 4px;
    }
    .cat-card-title {
        font-weight: 700;
        font-size: 0.95rem;
        margin-bottom: 2px;
        color: #f0f2f6 !important;
    }
    .cat-card-val {
        font-size: 1.15rem;
        font-weight: 600;
        color: #21c354 !important;
    }
    .cat-card-vec {
        font-size: 0.78rem;
        color: #9aa4b2 !important;
        word-break: break-word;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div[data-testid="stVerticalBlock"] {
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div.stButton {
        width: 124px !important;
        display: flex !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div.stButton > button {
        width: 124px !important;
        border-radius: 999px !important;
        font-size: 0.85rem !important;
    }

    /* --- MOBILE RESPONSIVE LAYOUT --- */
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
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap),
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) {
            flex-direction: row !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:first-child,
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:first-child {
            width: 65% !important;
            flex: 1 1 65% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child,
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:last-child {
            width: 35% !important;
            flex: 1 1 35% !important;
        }
        .battery-wrap {
            margin-top: 0px !important;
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

# --- SESSION STATE INITIALIZATION ---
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
if "pending_delete_week_idx" not in st.session_state:
  st.session_state.pending_delete_week_idx = None
if "confirm_logout" not in st.session_state:
  st.session_state.confirm_logout = False


def compute_weekly_vector(cat_vectors_dict):
  return [
      category_dot_product_total(cat_vectors_dict[cat]) for cat in CATEGORIES
  ]


def delete_active_expense(entry_idx):
  if 0 <= entry_idx < len(st.session_state.active_entries):
    entry = st.session_state.active_entries.pop(entry_idx)
    cat_list = st.session_state.active_cat_vectors.get(entry["category"], [])
    if entry["price"] in cat_list:
      cat_list.remove(entry["price"])
    sync_to_db()


def delete_saved_week(week_idx):
  if 0 <= week_idx < len(st.session_state.saved_weeks):
    st.session_state.saved_weeks.pop(week_idx)
    for i, w in enumerate(st.session_state.saved_weeks, start=1):
      w["week_num"] = i

    if st.session_state.week_counter > 1:
      st.session_state.week_counter -= 1
      st.session_state.week_start_date = (
          st.session_state.week_start_date - datetime.timedelta(days=7)
      )

    st.session_state.pending_delete_week_idx = None
    st.session_state.carryover_notice = (
        "Deleted a recorded week and updated your monthly spent total."
    )
    sync_to_db()


def get_current_cycle_finished_spent():
  cycle_start_idx = ((st.session_state.week_counter - 1) // 4) * 4
  finished_in_cycle = st.session_state.saved_weeks[cycle_start_idx:]
  return round(sum(w.get("total", 0.0) for w in finished_in_cycle), 2)


# --- HUD DIALOGS ---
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
    st.write("**3. Actual Peso Difference (Euclidean Vector Norm):**")
    st.latex(r"\|\vec{M}\| = \sqrt{F^2 + T^2 + B^2 + O^2}")
    st.latex(r"\text{Actual Peso Shift} = \|\vec{M}_B\| - \|\vec{M}_A\|")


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
      round(
          st.session_state.monthly_budget - (finished_spent + current_spent), 2
      ),
  )
  remaining_week = round(st.session_state.weekly_budget - current_spent, 2)
  effective_limit = min(max(0.0, remaining_week), remaining_monthly)

  st.caption(
      f"Weekly Budget: ₱{st.session_state.weekly_budget:,.2f} (Week Left:"
      f" ₱{remaining_week:,.2f}) | Monthly Left: ₱{remaining_monthly:,.2f}"
  )

  exp_name = st.text_input("Name Expense", placeholder="e.g., Lunch, Jeepney")
  exp_price = st.number_input(
      "Add Price (₱)",
      min_value=0.0,
      max_value=remaining_monthly if remaining_monthly > 0 else 0.0,
      value=0.0,
      step=10.0,
  )
  if exp_price > effective_limit and effective_limit >= 0:
    st.caption(
        f"Note: This exceeds your remaining weekly allowance (₱{remaining_week:,.2f}) and will count as overspending against your monthly cap."
    )
  exp_cat = st.selectbox("Select its Category", CATEGORIES)
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense", type="primary"):
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif exp_price <= 0:
      st.warning("Enter a price greater than 0.")
    elif round(exp_price, 2) > remaining_monthly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{remaining_monthly:,.2f}!"
      )
    else:
      day_idx = day_options[exp_day_label]
      st.session_state.active_cat_vectors[exp_cat].append(float(exp_price))
      st.session_state.active_entries.append({
          "name": exp_name.strip(),
          "price": float(exp_price),
          "category": exp_cat,
          "day_idx": day_idx,
          "day_label": exp_day_label,
      })
      sync_to_db()
      st.rerun()


@st.dialog("Set Budget Per Week")
def hud_set_budget():
  monthly_cap = float(st.session_state.monthly_budget)
  finished_spent = get_current_cycle_finished_spent()
  max_allowed_weekly = max(0.0, round(monthly_cap - finished_spent, 2))

  st.info(
      f"**Monthly Budget:** ₱{monthly_cap:,.2f}  |  **Already Spent This"
      f" Month:** ₱{finished_spent:,.2f}\n\n"
      f"**Maximum Weekly Budget Allowed:** ₱{max_allowed_weekly:,.2f}"
  )

  if max_allowed_weekly <= 0:
    st.warning("Your remaining monthly budget for this month is ₱0.00.")
    want_add_extra = st.checkbox(
        "Do you want to add budget for the remaining days of the current month?",
        value=False,
        key="chk_add_extra_month_budget",
    )
    if want_add_extra:
      extra_budget = st.number_input(
          "Additional Budget Amount (₱)",
          min_value=0.0,
          value=0.0,
          step=100.0,
          key="inp_extra_month_budget",
      )
      projected_monthly = round(monthly_cap + float(extra_budget), 2)
      projected_remaining = max(0.0, round(projected_monthly - finished_spent, 2))
      st.caption(
          f"Updated Monthly Budget: ₱{projected_monthly:,.2f} | Available for Remaining Month: ₱{projected_remaining:,.2f}"
      )
      if st.button("Add Budget & Set Weekly Budget", type="primary"):
        if extra_budget <= 0:
          st.error("Please enter an amount greater than ₱0.")
        else:
          st.session_state.monthly_budget = projected_monthly
          st.session_state.weekly_budget = float(extra_budget)
          st.session_state.weekly_budget_set = True
          sync_to_db()
          st.rerun()
    return

  current_b = min(float(st.session_state.weekly_budget), max_allowed_weekly)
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

  if st.button("Save Weekly Budget", type="primary"):
    if final_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    elif final_budget > max_allowed_weekly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{max_allowed_weekly:,.2f}!"
      )
    else:
      st.session_state.weekly_budget = float(final_budget)
      st.session_state.weekly_budget_set = True
      sync_to_db()
      st.rerun()


@st.dialog("Week Daily Breakdown (Mon - Sun)")
def hud_week_details(week_record):
  st.subheader(f"Week {week_record['week_num']} ({week_record['date_range']})")
  start_d = week_record["start_date"]
  entries = week_record["entries"]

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
  st.write("**Category Vector [F, T, B, O]:**", week_record["vector"])
  st.success(f"Week Total: ₱{week_record['total']:,.2f}")


@st.dialog("Info")
def hud_user_profile():
  btn_col1, btn_col2, btn_col3 = st.columns(3)
  with btn_col1:
    if st.button(
        "Info",
        key="btn_profile_info",
        type="primary" if st.session_state.profile_view == "Info" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Info"
      st.session_state.confirm_logout = False
  with btn_col2:
    if st.button(
        "Settings",
        key="btn_profile_settings",
        type="primary" if st.session_state.profile_view == "Settings" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Settings"
      st.session_state.confirm_logout = False
  with btn_col3:
    if st.button(
        "About",
        key="btn_profile_about",
        type="primary" if st.session_state.profile_view == "About" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "About"
      st.session_state.confirm_logout = False

  st.divider()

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
        st.warning("Name cannot be empty.")
      elif new_display_name == st.session_state.user_name:
        st.info("That is already your name.")
      else:
        st.session_state.user_name = new_display_name
        sync_to_db()
        st.success("Name updated.")

    st.divider()

    st.write("**Change Username**")
    new_username = st.text_input(
        "New Username",
        value=st.session_state.auth_username,
        key="settings_new_user",
    ).strip()
    if st.button("Update Username", key="btn_update_user"):
      if not new_username:
        st.warning("Username cannot be empty.")
      elif new_username == st.session_state.auth_username:
        st.info("That is already your username.")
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
              if row.get("username", "").lower() == new_username.lower()
          ]
          if exact_existing:
            st.error("Username already taken.")
          else:
            supabase.table("users").update({"username": new_username}).eq(
                "username", st.session_state.auth_username
            ).execute()
            st.session_state.auth_username = new_username
            st.success("Username updated.")
        except Exception as exc:
          st.error(f"Could not update username: {exc}")

    st.divider()

    st.write("**Change Password**")
    show_settings_pw = st.checkbox("Show passwords", key="show_settings_pw")
    pw_type = "default" if show_settings_pw else "password"
    curr_pass = st.text_input(
        "Current Password", type=pw_type, key="settings_curr_pass"
    )
    new_pass = st.text_input(
        "New Password", type=pw_type, key="settings_new_pass"
    )
    conf_pass = st.text_input(
        "Confirm New Password", type=pw_type, key="settings_conf_pass"
    )
    if st.button("Update Password", key="btn_update_pass"):
      if not curr_pass or not new_pass or not conf_pass:
        st.warning("Fill out all password fields.")
      elif len(new_pass) < 4:
        st.warning("New password must be at least 4 characters.")
      elif new_pass != conf_pass:
        st.error("New passwords do not match.")
      else:
        try:
          res = (
              supabase.table("users")
              .select("password_hash")
              .eq("username", st.session_state.auth_username)
              .execute()
          )
          stored_pw = res.data[0]["password_hash"] if res.data else ""
          is_ok, _ = verify_and_upgrade_password(curr_pass, stored_pw)
          if not res.data or not is_ok:
            st.error("Current password is incorrect.")
          else:
            supabase.table("users").update(
                {"password_hash": hash_password(new_pass)}
            ).eq("username", st.session_state.auth_username).execute()
            st.success("Password updated.")
        except Exception as exc:
          st.error(f"Could not update password: {exc}")

    st.divider()

    st.markdown(
        '<div class="logout-btn-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if not st.session_state.confirm_logout:
      if st.button("Log Out", key="btn_settings_logout", use_container_width=True):
        st.session_state.confirm_logout = True
        st.rerun()
    else:
      st.warning("Are you sure you want to log out?")
      c1, c2 = st.columns(2)
      with c1:
        if st.button("Yes, Log Out", key="btn_confirm_logout", use_container_width=True):
          for k in list(st.session_state.keys()):
            del st.session_state[k]
          st.rerun()
      with c2:
        if st.button("Cancel", key="btn_cancel_logout", use_container_width=True):
          st.session_state.confirm_logout = False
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
        btn_html = f"""
          <a href="{url}" target="_blank" style="
              display: inline-flex;
              align-items: center;
              justify-content: center;
              background: rgba(255, 255, 255, 0.08);
              border: 1px solid rgba(255, 255, 255, 0.15);
              border-radius: 6px;
              padding: 4px 6px;
              text-decoration: none;
              flex-shrink: 0;
          " title="View LinkedIn">
              {linkedin_svg}
          </a>
        """
      else:
        btn_html = f"""
          <span style="
              display: inline-flex;
              align-items: center;
              justify-content: center;
              background: rgba(255, 255, 255, 0.03);
              border: 1px solid rgba(255, 255, 255, 0.08);
              border-radius: 6px;
              padding: 4px 6px;
              opacity: 0.35;
              flex-shrink: 0;
          " title="No LinkedIn link added yet">
              {linkedin_svg}
          </span>
        """

      cards_html += f"""
        <div style="
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 8px;
            padding: 8px 10px;
        ">
            <span style="font-size: 0.88rem;">{name}</span>
            {btn_html}
        </div>
      """

    st.markdown(
        f"""
        <div style="
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 8px;
            margin-top: 4px;
            margin-bottom: 10px;
        ">
            {cards_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("**Submitted to:**")
    st.write("Lauren Gillianne Closas")


# ==========================================
# PAGE 0: LOGIN / SIGN UP
# ==========================================
if not st.session_state.logged_in:
  st.markdown(
      """
      <div style="margin-bottom: 6px;">
          <span style="font-size: 2.6rem; font-weight: 900; color: #21c354; letter-spacing: 2px;">E.T</span>
          <span style="font-size: 1.3rem; font-weight: 600; color: #9aa4b2; margin-left: 8px;">Expense Tracker</span>
      </div>
      """,
      unsafe_allow_html=True,
  )
  st.write("Log in or create an account to save your records across sessions.")

  tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

  with tab_login:
    login_user = st.text_input("Username", key="login_user").strip()
    show_login_pw = st.checkbox("Show password", key="show_login_pw")
    login_pass = st.text_input(
        "Password",
        type="default" if show_login_pw else "password",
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
              row for row in (res.data or []) if row.get("username") == login_user
          ]
          if not matched_rows:
            st.error("Account not found.")
          else:
            user_row = matched_rows[0]
            stored_hash = user_row.get("password_hash", "")
            is_valid, upgraded_hash = verify_and_upgrade_password(
                login_pass, stored_hash
            )
            if not is_valid:
              st.error("Wrong password.")
            else:
              if upgraded_hash:
                supabase.table("users").update(
                    {"password_hash": upgraded_hash}
                ).eq("username", login_user).execute()

              st.session_state.logged_in = True
              st.session_state.auth_username = login_user
              saved_data = user_row.get("tracker_data") or {}
              if saved_data.get("user_name"):
                load_tracker_data(saved_data)
                st.session_state.page = "tracker"
              else:
                st.session_state.page = "profile"
              st.rerun()
        except Exception as exc:
          st.error(f"Login failed: {exc}")

  with tab_signup:
    new_user = st.text_input("Choose a Username", key="signup_user").strip()
    show_signup_pw = st.checkbox("Show passwords", key="show_signup_pw")
    signup_pw_type = "default" if show_signup_pw else "password"
    new_pass = st.text_input(
        "Choose a Password", type=signup_pw_type, key="signup_pass"
    )
    confirm_pass = st.text_input(
        "Confirm Password", type=signup_pw_type, key="signup_confirm"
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
              if row.get("username", "").lower() == new_user.lower()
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
        except Exception as exc:
          st.error(f"Could not create account: {exc}")

# ==========================================
# PAGE 1: PROFILE CREATION
# ==========================================
elif st.session_state.page == "profile":
  st.markdown(
      '<div style="font-size: 0.9rem; font-weight: 800; color: #21c354; letter-spacing: 1.5px;">E.T • EXPENSE TRACKER</div>',
      unsafe_allow_html=True,
  )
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
      st.session_state.monthly_budget = float(monthly_budget_input)
      if st.session_state.weekly_budget > float(monthly_budget_input):
        st.session_state.weekly_budget = float(monthly_budget_input)
      st.session_state.week_start_date = start_date_input
      st.session_state.page = "tracker"
      sync_to_db()
      st.rerun()

# ==========================================
# PAGE 2: MAIN EXPENSE TRACKER
# ==========================================
elif st.session_state.page == "tracker":
  with st.sidebar:
    st.markdown(
        '<div class="profile-btn-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if st.button(
        st.session_state.user_name,
        key="btn_sidebar_profile",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Info"
      st.session_state.confirm_logout = False
      hud_user_profile()

    st.markdown(
        '<div style="font-size: 1.05rem; font-weight: 700; color: #21c354;'
        ' margin-top: 8px; margin-bottom: 4px; letter-spacing: 0.5px;">E.T • Expense Record</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Account: @{st.session_state.auth_username}")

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
            delete_active_expense(idx)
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
          v = rec["vector"]
          st.markdown(
              f"""
              <div style="font-size: 0.84rem; color: #9aa4b2; margin-bottom: 6px;">
                  <div>Total: <strong style="color: #f0f2f6;">₱{rec['total']:,.2f}</strong></div>
                  <div style="
                      display: grid;
                      grid-template-columns: repeat(4, 1fr);
                      text-align: center;
                      background: rgba(255, 255, 255, 0.04);
                      border: 1px solid rgba(255, 255, 255, 0.1);
                      border-radius: 6px;
                      padding: 4px 2px;
                      margin-top: 4px;
                  ">
                      <div style="font-weight: 700; color: #21c354;">F</div>
                      <div style="font-weight: 700; color: #21c354;">T</div>
                      <div style="font-weight: 700; color: #21c354;">B</div>
                      <div style="font-weight: 700; color: #21c354;">O</div>
                      <div style="color: #f0f2f6;">{v[0]}</div>
                      <div style="color: #f0f2f6;">{v[1]}</div>
                      <div style="color: #f0f2f6;">{v[2]}</div>
                      <div style="color: #f0f2f6;">{v[3]}</div>
                  </div>
              </div>
              """,
              unsafe_allow_html=True,
          )
        with w_del_col:
          if st.button(
              "🗑️", key=f"saved_week_del_{w_idx}", help="Delete recorded week"
          ):
            st.session_state.pending_delete_week_idx = w_idx
            st.rerun()

        if st.session_state.pending_delete_week_idx == w_idx:
          st.caption(f"Delete Week {rec['week_num']}?")
          c_yes, c_no = st.columns(2)
          with c_yes:
            if st.button("Confirm", key=f"confirm_del_wk_{w_idx}"):
              delete_saved_week(w_idx)
              st.rerun()
          with c_no:
            if st.button("Keep", key=f"cancel_del_wk_{w_idx}"):
              st.session_state.pending_delete_week_idx = None
              st.rerun()

  total_monthly_budget = st.session_state.monthly_budget
  finished_spent_this_month = get_current_cycle_finished_spent()
  has_weekly_budget = (
      st.session_state.weekly_budget_set and st.session_state.weekly_budget > 0
  )
  total_weekly_budget = (
      min(st.session_state.weekly_budget, total_monthly_budget)
      if has_weekly_budget
      else 0.0
  )
  st.session_state.weekly_budget = total_weekly_budget

  start_date = st.session_state.week_start_date
  end_date = start_date + datetime.timedelta(days=6)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  remaining = round(total_weekly_budget - total_weekly_spent, 2)
  remaining_monthly_now = max(
      0.0,
      round(
          total_monthly_budget
          - (finished_spent_this_month + total_weekly_spent),
          2,
      ),
  )
  remaining_ratio = (
      (remaining / total_weekly_budget) if total_weekly_budget > 0 else 0.0
  )
  fill_pct = max(0.0, min(remaining_ratio * 100, 100.0))

  if not has_weekly_budget:
    bar_color = "rgba(255,255,255,0.2)"
  elif remaining_ratio <= 0.20:
    bar_color = "#ff4b4b"
  elif remaining_ratio <= 0.50:
    bar_color = "#ffa421"
  else:
    bar_color = "#21c354"

  radius = 50
  circumference = 2 * math.pi * radius
  dash_offset = circumference * (1 - (fill_pct / 100.0))
  if not has_weekly_budget:
    rem_display = "₱0"
  else:
    rem_display = (
        f"₱{remaining:,.0f}" if remaining >= 0 else f"-₱{abs(remaining):,.0f}"
    )

  top_left, top_right = st.columns([3, 1])
  with top_left:
    st.markdown(
        """
        <div style="display: flex; align-items: baseline; gap: 10px; margin-top: 6px; margin-bottom: 2px;">
            <span style="font-size: 2rem; font-weight: 900; color: #21c354; letter-spacing: 2px;">E.T</span>
            <span style="font-size: 0.95rem; font-weight: 600; color: #9aa4b2;">Expense Tracker</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<h3 style='margin-top: 2px; margin-bottom: 8px;'>Week {current_week_num}:"
        f" {start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}</h3>",
        unsafe_allow_html=True,
    )
    weekly_label = (
        f"₱{total_weekly_budget:,.2f}" if has_weekly_budget else "Not Set"
    )
    st.markdown(
        f"""
        <div style="
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 10px;
            padding: 10px 14px;
            margin-top: 4px;
            margin-bottom: 14px;
            display: inline-block;
        ">
            <div style="font-size: 0.92rem; color: #f0f2f6; margin-bottom: 4px;">
                <strong>Weekly Budget:</strong> <span style="color: #21c354; font-weight: 700;">{weekly_label}</span>
            </div>
            <div style="font-size: 0.92rem; color: #f0f2f6;">
                <strong>Monthly Cap:</strong> ₱{total_monthly_budget:,.2f} &nbsp;|&nbsp;
                <strong>Left This Month:</strong> <span style="color: #21c354; font-weight: 700;">₱{remaining_monthly_now:,.2f}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
  with top_right:
    st.markdown(
        f"""
        <div class="battery-wrap" style="display: flex; align-items: center; justify-content: center; width: 124px; margin: 0 auto 8px auto;">
            <svg width="124" height="124" viewBox="0 0 124 124">
                <circle cx="62" cy="62" r="{radius}" fill="rgba(0,0,0,0.35)" stroke="rgba(255,255,255,0.14)" stroke-width="9" />
                <circle cx="62" cy="62" r="{radius}" fill="none" stroke="{bar_color}" stroke-width="9"
                    stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}"
                    stroke-linecap="round" transform="rotate(-90 62 62)" />
                <text x="62" y="67" text-anchor="middle" fill="#f0f2f6" font-size="16" font-weight="700">{rem_display}</text>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Edit Profile"):
      st.session_state.page = "profile"
      st.rerun()

  if st.session_state.carryover_notice:
    st.info(st.session_state.carryover_notice)
    st.session_state.carryover_notice = ""

  if not has_weekly_budget:
    st.warning(
        "⚠️ Set your weekly budget first using 'Set Budget Per Week' before"
        " adding expenses."
    )
  elif total_weekly_spent > total_weekly_budget:
    over_amt = round(total_weekly_spent - total_weekly_budget, 2)
    st.error(
        f"⚠️ Overspent this week by ₱{over_amt:,.2f}! (₱{total_weekly_spent:,.2f}"
        f" / ₱{total_weekly_budget:,.2f}) - The ₱{over_amt:,.2f} excess is"
        " deducted from your remaining monthly budget"
        f" (₱{remaining_monthly_now:,.2f} left this month)."
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

  st.divider()

  act_col1, act_col2, act_col3 = st.columns(3)
  with act_col1:
    if st.button(
        "+ Add Expense",
        type="primary",
        use_container_width=True,
        disabled=(not has_weekly_budget or remaining_monthly_now <= 0),
    ):
      hud_add_expense()
  with act_col2:
    if st.button(
        "Set Budget Per Week",
        type="primary",
        use_container_width=True,
    ):
      hud_set_budget()
  with act_col3:
    if st.button(
        "Finish Week",
        type="primary",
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
        rem_monthly = max(0.0, round(total_monthly_budget - spent_in_month, 2))
        over_amt = max(0.0, round(total_weekly_spent - total_weekly_budget, 2))
        rem_portion = max(
            0.0, round(total_weekly_budget - total_weekly_spent, 2)
        )
        next_budget = min(rem_portion, rem_monthly)
        st.session_state.weekly_budget = next_budget
        st.session_state.weekly_budget_set = next_budget > 0

        if over_amt > 0:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished over budget by"
              f" ₱{over_amt:,.2f}! That excess was deducted from your monthly"
              f" budget (₱{rem_monthly:,.2f} left this month). Click 'Set"
              " Budget Per Week' to set your next budget."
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
      st.session_state.pending_delete_week_idx = None
      sync_to_db()
      st.rerun()

  st.subheader(f"Week {current_week_num} Category Vectors")
  v_cols = st.columns(4)
  for i, cat in enumerate(CATEGORIES):
    cat_vec = st.session_state.active_cat_vectors[cat]
    cat_sum = current_week_vec[i]
    vec_str = str(cat_vec) if cat_vec else "[0]"
    with v_cols[i]:
      st.markdown(
          f"""
          <div class="cat-card">
              <div class="cat-card-title">{cat} ({CAT_CODES[cat]})</div>
              <div class="cat-card-val">₱{cat_sum:,.2f}</div>
              <div class="cat-card-vec">Vec: {vec_str}</div>
          </div>
          """,
          unsafe_allow_html=True,
      )

  if st.session_state.active_entries:
    with st.expander("Logged Expenses This Week", expanded=False):
      sub_tab_list, sub_tab_days = st.tabs(["All Entries", "Daily Breakdown"])
      with sub_tab_list:
        for idx, item in enumerate(st.session_state.active_entries):
          exp_col, btn_col = st.columns([5, 1])
          with exp_col:
            st.write(
                f"• **{item['name']}** - ₱{item['price']:,.2f}"
                f" [{item['category']}] ({item['day_label']})"
            )
          with btn_col:
            if st.button("🗑️ Delete", key=f"main_del_{idx}"):
              delete_active_expense(idx)
              st.rerun()
      with sub_tab_days:
        for d_idx in range(7):
          d_date = start_date + datetime.timedelta(days=d_idx)
          d_items = [
              e for e in st.session_state.active_entries if e.get("day_idx") == d_idx
          ]
          d_total = category_dot_product_total([e["price"] for e in d_items])
          st.write(
              f"**{d_date.strftime('%A')} ({d_date.strftime('%b %d')}):** ₱{d_total:,.2f}"
          )
          if d_items:
            st.caption(
                "   ↳ "
                + ", ".join(
                    f"{e['name']} [{CAT_CODES[e['category']]}: ₱{e['price']:,.2f}]"
                    for e in d_items
                )
            )

  st.divider()

  menu = st.selectbox(
      "Choose an operation",
      [
          "1. View Total Expense",
          "2. Total Expense Per Month",
          "3. Spend INC/DEC",
      ],
  )

  st.divider()

  all_weeks = list(st.session_state.saved_weeks)
  all_weeks.append({
      "week_num": current_week_num,
      "date_range": (
          f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
          " (Active)"
      ),
      "start_date": start_date,
      "vector": current_week_vec,
      "total": total_weekly_spent,
      "entries": list(st.session_state.active_entries),
  })

  months_list = []
  for m_idx in range(0, len(all_weeks), 4):
    chunk = all_weeks[m_idx : m_idx + 4]
    m_vec = [0.0, 0.0, 0.0, 0.0]
    for w in chunk:
      m_vec = add_vectors(m_vec, w["vector"])
    m_total = category_dot_product_total(m_vec)
    months_list.append({
        "month_num": (m_idx // 4) + 1,
        "weeks": chunk,
        "vector": m_vec,
        "total": m_total,
    })

  # ==========================================
  # OPERATION 1: VIEW TOTAL EXPENSE
  # ==========================================
  if menu.startswith("1."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature allows users to'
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

  # ==========================================
  # OPERATION 2: TOTAL EXPENSE PER MONTH
  # ==========================================
  elif menu.startswith("2."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature calculates the'
        " overall monthly expenses by combining the four weekly expense"
        " <strong>vectors</strong> using <strong>vector addition</strong>. It"
        " provides the total amount spent across all four categories: Food,"
        " Transportation, Bills, and Others, giving users a clear summary of"
        " their monthly spending.</p>",
        unsafe_allow_html=True,
    )

    month_names = [f"Month {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Month to Calculate", month_names)
    chosen_m = months_list[month_names.index(chosen_m_label)]

    if st.button("Calculate Monthly Vector", type="primary"):
      for w in chosen_m["weeks"]:
        st.write(
            f"**Week {w['week_num']} ({w['date_range']}):** Vector ="
            f" {w['vector']} | Total = ₱{w['total']:,.2f}"
        )
      st.divider()
      st.write("**Total Expense Per Month Vector [F, T, B, O]:**")
      for cat, val in zip(CATEGORIES, chosen_m["vector"]):
        st.write(f"• **{cat} ({CAT_CODES[cat]}):** ₱{val:,.2f}")
      st.success(
          f"Total Monthly Expense ({chosen_m_label}):"
          f" ₱{chosen_m['total']:,.2f}"
      )

  # ==========================================
  # OPERATION 3: SPEND INC/DEC
  # ==========================================
  elif menu.startswith("3."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature compares monthly'
        " expenses in four categories: Food, Transportation, Bills, and"
        " Others. It uses <strong>vector subtraction</strong> to calculate"
        " spending differences, <strong>scalar multiplication</strong> to"
        " determine percentage changes, and the <strong>Euclidean vector"
        " norm</strong> to measure the actual peso shift. This helps users"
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
          "-- Month B spent more\n\n"
          "Negative -> Month B spent less than Month A\n"
          "-- Month A spent more\n\n"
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

      total_spent_a = category_dot_product_total(month_a_vec)
      total_spent_b = category_dot_product_total(month_b_vec)
      if total_spent_a > 0:
        decimal_result = 100.0 / total_spent_a
        pct_vec = scalar_multiply(result_vec, decimal_result)
        overall_pct_str = f"{'+' if (total_spent_b - total_spent_a) * decimal_result > 0 else ''}{round(((total_spent_b - total_spent_a) * decimal_result), 2)}%"
        has_base_a = True
      else:
        pct_vec = [0.0, 0.0, 0.0, 0.0]
        overall_pct_str = "N/A (Month A was ₱0.00)"
        has_base_a = False

      norm_b = vector_norm(month_b_vec)
      norm_a = vector_norm(month_a_vec)
      actual_peso_diff = round(norm_b - norm_a, 2)

      st.write("### Comparison Results")
      st.write(f"**Month A Vector [F, T, B, O]:** {month_a_vec}")
      st.write(f"**Month B Vector [F, T, B, O]:** {month_b_vec}")
      st.write(f"**Result Vector (Month B - Month A):** {result_vec}")

      if actual_peso_diff > 0:
        st.error(
            "**Actual Peso Difference (||Month B|| - ||Month A||):**"
            f" +₱{actual_peso_diff:,.2f} Increase"
        )
      elif actual_peso_diff < 0:
        st.success(
            "**Actual Peso Difference (||Month B|| - ||Month A||):**"
            f" -₱{abs(actual_peso_diff):,.2f} Decrease"
        )
      else:
        st.info(
            "**Actual Peso Difference (||Month B|| - ||Month A||):** ₱0.00 (No"
            " Change)"
        )

      st.info(
          "**Overall Percentage Change (Month B vs Month A):**"
          f" {overall_pct_str}"
      )

      st.write("**Percentage Increase / Decrease per Category:**")
      for cat, pct, diff_val in zip(CATEGORIES, pct_vec, result_vec):
        sign = "+" if diff_val > 0 else ""
        pct_label = f"{'+' if pct > 0 else ''}{pct}%" if has_base_a else "N/A"
        st.write(
            f"• **{cat} ({CAT_CODES[cat]}):** {pct_label}"
            f" ({sign}₱{diff_val:,.2f})"
        )import datetime
import hashlib
import math
import os
import streamlit as st
from supabase import create_client


# --- SUPABASE CONNECTION ---
@st.cache_resource
def init_supabase():
  url = st.secrets["SUPABASE_URL"]
  key = st.secrets["SUPABASE_KEY"]
  return create_client(url, key)


supabase = init_supabase()


def hash_password(password: str, salt: str | None = None) -> str:
  if salt is None:
    salt = os.urandom(16).hex()
  dk = hashlib.pbkdf2_hmac(
      "sha256",
      password.encode("utf-8"),
      salt.encode("utf-8"),
      120_000,
  ).hex()
  return f"{salt}${dk}"


def verify_and_upgrade_password(password: str, stored_hash: str) -> tuple[bool, str | None]:
  """
  Returns (is_valid, upgraded_hash_or_none).
  Supports salted pbkdf2 format (`salt$hash`) and legacy unsalted sha256 hex.
  """
  if not stored_hash:
    return False, None
  if "$" in stored_hash:
    parts = stored_hash.split("$", 1)
    salt, expected_dk = parts[0], parts[1]
    candidate_dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return hashlib.compare_digest(candidate_dk, expected_dk), None
  else:
    legacy_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
    if hashlib.compare_digest(legacy_hash, stored_hash):
      return True, hash_password(password)
    return False, None


def serialize_tracker_data():
  saved_weeks_serializable = []
  for w in st.session_state.get("saved_weeks", []):
    w_copy = dict(w)
    if isinstance(w_copy.get("start_date"), datetime.date):
      w_copy["start_date"] = w_copy["start_date"].isoformat()
    saved_weeks_serializable.append(w_copy)

  week_start = st.session_state.get("week_start_date", datetime.date(2026, 11, 23))
  if isinstance(week_start, datetime.date):
    week_start_str = week_start.isoformat()
  else:
    week_start_str = str(week_start)

  return {
      "user_name": st.session_state.get("user_name", ""),
      "monthly_budget": float(st.session_state.get("monthly_budget", 20000.0)),
      "weekly_budget": float(st.session_state.get("weekly_budget", 0.0)),
      "weekly_budget_set": bool(st.session_state.get("weekly_budget_set", False)),
      "week_start_date": week_start_str,
      "week_counter": int(st.session_state.get("week_counter", 1)),
      "active_cat_vectors": st.session_state.get(
          "active_cat_vectors", {c: [] for c in ["Food", "Transportation", "Bills", "Others"]}
      ),
      "active_entries": st.session_state.get("active_entries", []),
      "saved_weeks": saved_weeks_serializable,
  }


def load_tracker_data(data):
  if not isinstance(data, dict):
    data = {}
  st.session_state.user_name = str(data.get("user_name", ""))
  st.session_state.monthly_budget = max(0.0, float(data.get("monthly_budget", 20000.0) or 0.0))
  st.session_state.weekly_budget = max(0.0, float(data.get("weekly_budget", 0.0) or 0.0))
  st.session_state.weekly_budget_set = bool(data.get("weekly_budget_set", False))

  start_str = data.get("week_start_date", "2026-11-23")
  try:
    st.session_state.week_start_date = datetime.date.fromisoformat(str(start_str))
  except ValueError:
    st.session_state.week_start_date = datetime.date(2026, 11, 23)

  st.session_state.week_counter = max(1, int(data.get("week_counter", 1) or 1))

  raw_vecs = data.get("active_cat_vectors") or {}
  clean_vecs = {}
  for c in ["Food", "Transportation", "Bills", "Others"]:
    vals = raw_vecs.get(c, [])
    clean_vecs[c] = [float(x) for x in vals] if isinstance(vals, list) else []
  st.session_state.active_cat_vectors = clean_vecs

  raw_entries = data.get("active_entries") or []
  st.session_state.active_entries = raw_entries if isinstance(raw_entries, list) else []

  loaded_weeks = []
  raw_weeks = data.get("saved_weeks") or []
  if isinstance(raw_weeks, list):
    for w in raw_weeks:
      if not isinstance(w, dict):
        continue
      w_copy = dict(w)
      if isinstance(w_copy.get("start_date"), str):
        try:
          w_copy["start_date"] = datetime.date.fromisoformat(w_copy["start_date"])
        except ValueError:
          w_copy["start_date"] = datetime.date(2026, 11, 23)
      loaded_weeks.append(w_copy)
  st.session_state.saved_weeks = loaded_weeks


def sync_to_db():
  if st.session_state.get("logged_in") and st.session_state.get("auth_username"):
    try:
      payload = serialize_tracker_data()
      supabase.table("users").update({"tracker_data": payload}).eq(
          "username", st.session_state.auth_username
      ).execute()
    except Exception as exc:
      st.error(f"Could not sync changes to database: {exc}")


# --- BACKEND LINEAR ALGEBRA FUNCTIONS ---
def dot_product(v1, v2):
  return sum(a * b for a, b in zip(v1, v2))


def category_dot_product_total(cat_vector):
  if not cat_vector:
    return 0.0
  ones_vector = [1.0] * len(cat_vector)
  return round(dot_product(cat_vector, ones_vector), 2)


def add_vectors(v1, v2):
  return [round(a + b, 2) for a, b in zip(v1, v2)]


def subtract_vectors(v1, v2):
  return [round(a - b, 2) for a, b in zip(v1, v2)]


def scalar_multiply(vec, scalar):
  return [round(x * scalar, 2) for x in vec]


def vector_norm(vec):
  return round(math.sqrt(sum(x**2 for x in vec)), 2)


# --- PAGE CONFIG & STYLING ---
st.set_page_config(page_title="E.T - Expense Tracker", layout="centered")

st.markdown(
    """
    <style>
    :root {
        color-scheme: dark !important;
    }
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: radial-gradient(circle at top right, #1b2838 0%, #0e1117 65%) !important;
        color: #f0f2f6 !important;
    }
    .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp span, .stApp div {
        color: #f0f2f6;
    }

    /* --- HIGH-CONTRAST DARK ALERTS (st.success, st.info, st.warning, st.error) --- */
    div[data-testid="stAlert"],
    div[data-testid="stAlert"] > div,
    div[data-testid="stNotification"] {
        background-color: #182334 !important;
        color: #f0f2f6 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 10px !important;
    }
    div[data-testid="stAlert"] p,
    div[data-testid="stAlert"] span,
    div[data-testid="stAlert"] div,
    div[data-testid="stAlert"] strong,
    div[data-testid="stNotification"] p,
    div[data-testid="stNotification"] span,
    div[data-testid="stNotification"] div {
        background-color: transparent !important;
        color: #f0f2f6 !important;
    }

    section[data-testid="stSidebar"] {
        background-color: #11161f !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08);
    }
    input, textarea, select,
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"],
    div[data-baseweb="select"] > div {
        background-color: #1a2230 !important;
        color: #f0f2f6 !important;
        border-color: rgba(255, 255, 255, 0.18) !important;
    }

    /* --- HIDE BROKEN NATIVE PASSWORD EYE BUTTON --- */
    div[data-testid="stTextInput"] button,
    div[data-baseweb="input"] button {
        display: none !important;
    }

    div[data-baseweb="popover"] ul,
    div[data-baseweb="popover"] li,
    div[role="listbox"] {
        background-color: #1a2230 !important;
        color: #f0f2f6 !important;
    }
    div[data-testid="stNumberInput"] button {
        background-color: #253042 !important;
        color: #f0f2f6 !important;
    }

    /* --- DIALOG / MODAL DARK THEME (LIGHT MODE SAFE) --- */
    div[data-testid="stDialog"],
    div[data-testid="stDialog"] > div,
    div[data-testid="stDialog"] > div > div,
    div[data-baseweb="modal"],
    div[data-baseweb="modal"] > div,
    div[role="dialog"] {
        background-color: #131923 !important;
        color: #f0f2f6 !important;
        border-color: rgba(255, 255, 255, 0.14) !important;
    }
    div[data-testid="stDialog"] p,
    div[data-testid="stDialog"] label,
    div[data-testid="stDialog"] h1,
    div[data-testid="stDialog"] h2,
    div[data-testid="stDialog"] h3,
    div[data-testid="stDialog"] span,
    div[data-testid="stDialog"] div,
    div[role="dialog"] p,
    div[role="dialog"] label,
    div[role="dialog"] h1,
    div[role="dialog"] h2,
    div[role="dialog"] h3,
    div[role="dialog"] span,
    div[role="dialog"] div {
        color: #f0f2f6 !important;
    }

    div[data-testid="stExpander"] {
        background-color: rgba(255, 255, 255, 0.03) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 10px;
        margin-bottom: 6px;
    }

    div.stButton {
        box-shadow: none !important;
        background: transparent !important;
    }

    /* --- DEFAULT / SUB-PAGE BUTTONS --- */
    div.stButton > button {
        background: #232d3f !important;
        color: #e6edf7 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 10px !important;
        padding: 0.48rem 0.85rem !important;
        font-weight: 600 !important;
        width: 100%;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div.stButton > button:hover:not(:disabled) {
        background: #2e3b52 !important;
        border-color: rgba(255, 255, 255, 0.32) !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35) !important;
    }
    div.stButton > button:not(:hover):not(:disabled) {
        box-shadow: none !important;
    }
    div.stButton > button:disabled {
        background: rgba(255, 255, 255, 0.05) !important;
        color: #6c7585 !important;
        border-color: rgba(255, 255, 255, 0.08) !important;
    }

    /* --- PRIMARY GREEN BUTTONS (Login, Signup, Save, Main Actions) --- */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #21c354, #158c3a) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 999px !important;
        padding: 0.56rem 1.05rem !important;
        font-weight: 700 !important;
        letter-spacing: 0.3px !important;
        box-shadow: 0 4px 14px rgba(33, 195, 84, 0.28) !important;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div.stButton > button[kind="primary"]:hover:not(:disabled) {
        box-shadow: 0 6px 20px rgba(33, 195, 84, 0.45) !important;
    }
    div.stButton > button[kind="primary"]:not(:hover):not(:disabled) {
        box-shadow: 0 4px 14px rgba(33, 195, 84, 0.28) !important;
    }
    div.stButton > button[kind="primary"]:disabled {
        background: rgba(33, 195, 84, 0.14) !important;
        color: #7c8594 !important;
        box-shadow: none !important;
    }

    /* --- WEEK BREAKDOWN CARDS IN VIEW TOTAL EXPENSE --- */
    div[data-testid="stHorizontalBlock"]:has(.week-box-marker) div.stButton > button {
        background: rgba(255, 255, 255, 0.04) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        padding: 0.65rem 0.5rem !important;
        font-weight: 600 !important;
        line-height: 1.35 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.week-box-marker) div.stButton > button:hover:not(:disabled) {
        background: rgba(33, 195, 84, 0.12) !important;
        border-color: #21c354 !important;
    }

    /* --- SHOW FORMULA OUTLINED PILL BUTTON --- */
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button {
        background: transparent !important;
        color: #21c354 !important;
        border: 1px solid #21c354 !important;
        border-radius: 999px !important;
        font-size: 0.85rem !important;
        padding: 0.38rem 0.75rem !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.op-header-marker) div.stButton > button:hover {
        background: rgba(33, 195, 84, 0.15) !important;
        color: #ffffff !important;
    }

    /* --- DIALOG BUTTONS: STABLE HOVER & FOCUS RING --- */
    div[data-testid="stDialog"] div.stButton > button,
    div[role="dialog"] div.stButton > button {
        background: #222c3d !important;
        color: #f0f2f6 !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 8px !important;
        font-size: 0.9rem !important;
        transform: none !important;
        outline: none !important;
        box-shadow: none !important;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    div[data-testid="stDialog"] div.stButton > button:hover:not(:disabled),
    div[role="dialog"] div.stButton > button:hover:not(:disabled) {
        background: #2c3950 !important;
        border-color: rgba(33, 195, 84, 0.55) !important;
        color: #ffffff !important;
        transform: none !important;
        outline: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stDialog"] div.stButton > button:focus,
    div[data-testid="stDialog"] div.stButton > button:focus-visible,
    div[role="dialog"] div.stButton > button:focus,
    div[role="dialog"] div.stButton > button:focus-visible {
        outline: none !important;
        box-shadow: 0 0 0 2px rgba(33, 195, 84, 0.45) !important;
    }
    div[data-testid="stDialog"] div.stButton > button[kind="primary"],
    div[role="dialog"] div.stButton > button[kind="primary"] {
        background: rgba(33, 195, 84, 0.22) !important;
        border: 1.5px solid #21c354 !important;
        color: #5ee687 !important;
    }
    div[data-testid="stDialog"] div:has(.logout-btn-marker) + div div.stButton > button,
    div[role="dialog"] div:has(.logout-btn-marker) + div div.stButton > button {
        background: rgba(255, 75, 75, 0.14) !important;
        color: #ff7b7b !important;
        border: 1px solid rgba(255, 75, 75, 0.45) !important;
        border-radius: 8px !important;
    }
    div[data-testid="stDialog"] div:has(.logout-btn-marker) + div div.stButton > button:hover,
    div[role="dialog"] div:has(.logout-btn-marker) + div div.stButton > button:hover {
        background: #ff4b4b !important;
        color: #ffffff !important;
        border-color: #ff4b4b !important;
    }

    /* --- SIDEBAR DELETE ICON BUTTONS --- */
    section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] div.stButton > button {
        background: rgba(255, 75, 75, 0.1) !important;
        border: 1px solid rgba(255, 75, 75, 0.25) !important;
        border-radius: 8px !important;
        padding: 0.25rem 0.35rem !important;
        font-size: 0.85rem !important;
    }
    section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] div.stButton > button:hover {
        background: rgba(255, 75, 75, 0.25) !important;
        border-color: #ff4b4b !important;
    }

    /* --- SIDEBAR PROFILE BUTTON WITH SILHOUETTE --- */
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.profile-btn-marker) + div div.stButton > button {
        background: rgba(255, 255, 255, 0.06) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        padding: 10px 14px 10px 48px !important;
        min-height: 48px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
        font-size: 1.05rem !important;
        font-weight: 700 !important;
        color: #f0f2f6 !important;
        position: relative !important;
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%2321c354'%3E%3Cpath d='M12 12c2.76 0 5-2.24 5-5s-2.24-5-5-5-5 2.24-5 5 2.24 5 5 5zm0 2c-3.33 0-10 1.67-10 5v3h20v-3c0-3.33-6.67-5-10-5z'/%3E%3C/svg%3E") !important;
        background-repeat: no-repeat !important;
        background-position: 14px center !important;
        background-size: 24px 24px !important;
    }
    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] > div:has(.profile-btn-marker) + div div.stButton > button:hover {
        background-color: rgba(33, 195, 84, 0.14) !important;
        border-color: #21c354 !important;
        box-shadow: 0 6px 16px rgba(33, 195, 84, 0.25) !important;
    }

    div[data-baseweb="select"] input {
        opacity: 0 !important;
        width: 0 !important;
        position: absolute !important;
    }
    .cat-card {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 10px;
        padding: 10px 12px;
        margin-bottom: 4px;
    }
    .cat-card-title {
        font-weight: 700;
        font-size: 0.95rem;
        margin-bottom: 2px;
        color: #f0f2f6 !important;
    }
    .cat-card-val {
        font-size: 1.15rem;
        font-weight: 600;
        color: #21c354 !important;
    }
    .cat-card-vec {
        font-size: 0.78rem;
        color: #9aa4b2 !important;
        word-break: break-word;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div[data-testid="stVerticalBlock"] {
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div.stButton {
        width: 124px !important;
        display: flex !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child div.stButton > button {
        width: 124px !important;
        border-radius: 999px !important;
        font-size: 0.85rem !important;
    }

    /* --- MOBILE RESPONSIVE LAYOUT --- */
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
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap),
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) {
            flex-direction: row !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:first-child,
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:first-child {
            width: 65% !important;
            flex: 1 1 65% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.battery-wrap) > div:last-child,
        div[data-testid="stHorizontalBlock"]:has(.op-header-marker) > div:last-child {
            width: 35% !important;
            flex: 1 1 35% !important;
        }
        .battery-wrap {
            margin-top: 0px !important;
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

# --- SESSION STATE INITIALIZATION ---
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
if "pending_delete_week_idx" not in st.session_state:
  st.session_state.pending_delete_week_idx = None
if "confirm_logout" not in st.session_state:
  st.session_state.confirm_logout = False


def compute_weekly_vector(cat_vectors_dict):
  return [
      category_dot_product_total(cat_vectors_dict[cat]) for cat in CATEGORIES
  ]


def delete_active_expense(entry_idx):
  if 0 <= entry_idx < len(st.session_state.active_entries):
    entry = st.session_state.active_entries.pop(entry_idx)
    cat_list = st.session_state.active_cat_vectors.get(entry["category"], [])
    if entry["price"] in cat_list:
      cat_list.remove(entry["price"])
    sync_to_db()


def delete_saved_week(week_idx):
  if 0 <= week_idx < len(st.session_state.saved_weeks):
    st.session_state.saved_weeks.pop(week_idx)
    for i, w in enumerate(st.session_state.saved_weeks, start=1):
      w["week_num"] = i

    if st.session_state.week_counter > 1:
      st.session_state.week_counter -= 1
      st.session_state.week_start_date = (
          st.session_state.week_start_date - datetime.timedelta(days=7)
      )

    st.session_state.pending_delete_week_idx = None
    st.session_state.carryover_notice = (
        "Deleted a recorded week and updated your monthly spent total."
    )
    sync_to_db()


def get_current_cycle_finished_spent():
  cycle_start_idx = ((st.session_state.week_counter - 1) // 4) * 4
  finished_in_cycle = st.session_state.saved_weeks[cycle_start_idx:]
  return round(sum(w.get("total", 0.0) for w in finished_in_cycle), 2)


# --- HUD DIALOGS ---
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
    st.write("**3. Actual Peso Difference (Euclidean Vector Norm):**")
    st.latex(r"\|\vec{M}\| = \sqrt{F^2 + T^2 + B^2 + O^2}")
    st.latex(r"\text{Actual Peso Shift} = \|\vec{M}_B\| - \|\vec{M}_A\|")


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
      round(
          st.session_state.monthly_budget - (finished_spent + current_spent), 2
      ),
  )
  remaining_week = round(st.session_state.weekly_budget - current_spent, 2)
  effective_limit = min(max(0.0, remaining_week), remaining_monthly)

  st.caption(
      f"Weekly Budget: ₱{st.session_state.weekly_budget:,.2f} (Week Left:"
      f" ₱{remaining_week:,.2f}) | Monthly Left: ₱{remaining_monthly:,.2f}"
  )

  exp_name = st.text_input("Name Expense", placeholder="e.g., Lunch, Jeepney")
  exp_price = st.number_input(
      "Add Price (₱)",
      min_value=0.0,
      max_value=remaining_monthly if remaining_monthly > 0 else 0.0,
      value=0.0,
      step=10.0,
  )
  if exp_price > effective_limit and effective_limit >= 0:
    st.caption(
        f"Note: This exceeds your remaining weekly allowance (₱{remaining_week:,.2f}) and will count as overspending against your monthly cap."
    )
  exp_cat = st.selectbox("Select its Category", CATEGORIES)
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense", type="primary"):
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif exp_price <= 0:
      st.warning("Enter a price greater than 0.")
    elif round(exp_price, 2) > remaining_monthly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{remaining_monthly:,.2f}!"
      )
    else:
      day_idx = day_options[exp_day_label]
      st.session_state.active_cat_vectors[exp_cat].append(float(exp_price))
      st.session_state.active_entries.append({
          "name": exp_name.strip(),
          "price": float(exp_price),
          "category": exp_cat,
          "day_idx": day_idx,
          "day_label": exp_day_label,
      })
      sync_to_db()
      st.rerun()


@st.dialog("Set Budget Per Week")
def hud_set_budget():
  monthly_cap = float(st.session_state.monthly_budget)
  finished_spent = get_current_cycle_finished_spent()
  max_allowed_weekly = max(0.0, round(monthly_cap - finished_spent, 2))

  st.info(
      f"**Monthly Budget:** ₱{monthly_cap:,.2f}  |  **Already Spent This"
      f" Month:** ₱{finished_spent:,.2f}\n\n"
      f"**Maximum Weekly Budget Allowed:** ₱{max_allowed_weekly:,.2f}"
  )

  if max_allowed_weekly <= 0:
    st.warning("Your remaining monthly budget for this month is ₱0.00.")
    want_add_extra = st.checkbox(
        "Do you want to add budget for the remaining days of the current month?",
        value=False,
        key="chk_add_extra_month_budget",
    )
    if want_add_extra:
      extra_budget = st.number_input(
          "Additional Budget Amount (₱)",
          min_value=0.0,
          value=0.0,
          step=100.0,
          key="inp_extra_month_budget",
      )
      projected_monthly = round(monthly_cap + float(extra_budget), 2)
      projected_remaining = max(0.0, round(projected_monthly - finished_spent, 2))
      st.caption(
          f"Updated Monthly Budget: ₱{projected_monthly:,.2f} | Available for Remaining Month: ₱{projected_remaining:,.2f}"
      )
      if st.button("Add Budget & Set Weekly Budget", type="primary"):
        if extra_budget <= 0:
          st.error("Please enter an amount greater than ₱0.")
        else:
          st.session_state.monthly_budget = projected_monthly
          st.session_state.weekly_budget = float(extra_budget)
          st.session_state.weekly_budget_set = True
          sync_to_db()
          st.rerun()
    return

  current_b = min(float(st.session_state.weekly_budget), max_allowed_weekly)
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

  if st.button("Save Weekly Budget", type="primary"):
    if final_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    elif final_budget > max_allowed_weekly:
      st.error(
          "Cannot exceed remaining monthly budget of"
          f" ₱{max_allowed_weekly:,.2f}!"
      )
    else:
      st.session_state.weekly_budget = float(final_budget)
      st.session_state.weekly_budget_set = True
      sync_to_db()
      st.rerun()


@st.dialog("Week Daily Breakdown (Mon - Sun)")
def hud_week_details(week_record):
  st.subheader(f"Week {week_record['week_num']} ({week_record['date_range']})")
  start_d = week_record["start_date"]
  entries = week_record["entries"]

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
  st.write("**Category Vector [F, T, B, O]:**", week_record["vector"])
  st.success(f"Week Total: ₱{week_record['total']:,.2f}")


@st.dialog("Info")
def hud_user_profile():
  btn_col1, btn_col2, btn_col3 = st.columns(3)
  with btn_col1:
    if st.button(
        "Info",
        key="btn_profile_info",
        type="primary" if st.session_state.profile_view == "Info" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Info"
      st.session_state.confirm_logout = False
  with btn_col2:
    if st.button(
        "Settings",
        key="btn_profile_settings",
        type="primary" if st.session_state.profile_view == "Settings" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Settings"
      st.session_state.confirm_logout = False
  with btn_col3:
    if st.button(
        "About",
        key="btn_profile_about",
        type="primary" if st.session_state.profile_view == "About" else "secondary",
        use_container_width=True,
    ):
      st.session_state.profile_view = "About"
      st.session_state.confirm_logout = False

  st.divider()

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
        st.warning("Name cannot be empty.")
      elif new_display_name == st.session_state.user_name:
        st.info("That is already your name.")
      else:
        st.session_state.user_name = new_display_name
        sync_to_db()
        st.success("Name updated.")

    st.divider()

    st.write("**Change Username**")
    new_username = st.text_input(
        "New Username",
        value=st.session_state.auth_username,
        key="settings_new_user",
    ).strip()
    if st.button("Update Username", key="btn_update_user"):
      if not new_username:
        st.warning("Username cannot be empty.")
      elif new_username == st.session_state.auth_username:
        st.info("That is already your username.")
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
              if row.get("username", "").lower() == new_username.lower()
          ]
          if exact_existing:
            st.error("Username already taken.")
          else:
            supabase.table("users").update({"username": new_username}).eq(
                "username", st.session_state.auth_username
            ).execute()
            st.session_state.auth_username = new_username
            st.success("Username updated.")
        except Exception as exc:
          st.error(f"Could not update username: {exc}")

    st.divider()

    st.write("**Change Password**")
    show_settings_pw = st.checkbox("Show passwords", key="show_settings_pw")
    pw_type = "default" if show_settings_pw else "password"
    curr_pass = st.text_input(
        "Current Password", type=pw_type, key="settings_curr_pass"
    )
    new_pass = st.text_input(
        "New Password", type=pw_type, key="settings_new_pass"
    )
    conf_pass = st.text_input(
        "Confirm New Password", type=pw_type, key="settings_conf_pass"
    )
    if st.button("Update Password", key="btn_update_pass"):
      if not curr_pass or not new_pass or not conf_pass:
        st.warning("Fill out all password fields.")
      elif len(new_pass) < 4:
        st.warning("New password must be at least 4 characters.")
      elif new_pass != conf_pass:
        st.error("New passwords do not match.")
      else:
        try:
          res = (
              supabase.table("users")
              .select("password_hash")
              .eq("username", st.session_state.auth_username)
              .execute()
          )
          stored_pw = res.data[0]["password_hash"] if res.data else ""
          is_ok, _ = verify_and_upgrade_password(curr_pass, stored_pw)
          if not res.data or not is_ok:
            st.error("Current password is incorrect.")
          else:
            supabase.table("users").update(
                {"password_hash": hash_password(new_pass)}
            ).eq("username", st.session_state.auth_username).execute()
            st.success("Password updated.")
        except Exception as exc:
          st.error(f"Could not update password: {exc}")

    st.divider()

    st.markdown(
        '<div class="logout-btn-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if not st.session_state.confirm_logout:
      if st.button("Log Out", key="btn_settings_logout", use_container_width=True):
        st.session_state.confirm_logout = True
        st.rerun()
    else:
      st.warning("Are you sure you want to log out?")
      c1, c2 = st.columns(2)
      with c1:
        if st.button("Yes, Log Out", key="btn_confirm_logout", use_container_width=True):
          for k in list(st.session_state.keys()):
            del st.session_state[k]
          st.rerun()
      with c2:
        if st.button("Cancel", key="btn_cancel_logout", use_container_width=True):
          st.session_state.confirm_logout = False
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
        btn_html = f"""
          <a href="{url}" target="_blank" style="
              display: inline-flex;
              align-items: center;
              justify-content: center;
              background: rgba(255, 255, 255, 0.08);
              border: 1px solid rgba(255, 255, 255, 0.15);
              border-radius: 6px;
              padding: 4px 6px;
              text-decoration: none;
              flex-shrink: 0;
          " title="View LinkedIn">
              {linkedin_svg}
          </a>
        """
      else:
        btn_html = f"""
          <span style="
              display: inline-flex;
              align-items: center;
              justify-content: center;
              background: rgba(255, 255, 255, 0.03);
              border: 1px solid rgba(255, 255, 255, 0.08);
              border-radius: 6px;
              padding: 4px 6px;
              opacity: 0.35;
              flex-shrink: 0;
          " title="No LinkedIn link added yet">
              {linkedin_svg}
          </span>
        """

      cards_html += f"""
        <div style="
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 8px;
            padding: 8px 10px;
        ">
            <span style="font-size: 0.88rem;">{name}</span>
            {btn_html}
        </div>
      """

    st.markdown(
        f"""
        <div style="
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 8px;
            margin-top: 4px;
            margin-bottom: 10px;
        ">
            {cards_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("**Submitted to:**")
    st.write("Lauren Gillianne Closas")


# ==========================================
# PAGE 0: LOGIN / SIGN UP
# ==========================================
if not st.session_state.logged_in:
  st.markdown(
      """
      <div style="margin-bottom: 6px;">
          <span style="font-size: 2.6rem; font-weight: 900; color: #21c354; letter-spacing: 2px;">E.T</span>
          <span style="font-size: 1.3rem; font-weight: 600; color: #9aa4b2; margin-left: 8px;">Expense Tracker</span>
      </div>
      """,
      unsafe_allow_html=True,
  )
  st.write("Log in or create an account to save your records across sessions.")

  tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

  with tab_login:
    login_user = st.text_input("Username", key="login_user").strip()
    show_login_pw = st.checkbox("Show password", key="show_login_pw")
    login_pass = st.text_input(
        "Password",
        type="default" if show_login_pw else "password",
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
              row for row in (res.data or []) if row.get("username") == login_user
          ]
          if not matched_rows:
            st.error("Account not found.")
          else:
            user_row = matched_rows[0]
            stored_hash = user_row.get("password_hash", "")
            is_valid, upgraded_hash = verify_and_upgrade_password(
                login_pass, stored_hash
            )
            if not is_valid:
              st.error("Wrong password.")
            else:
              if upgraded_hash:
                supabase.table("users").update(
                    {"password_hash": upgraded_hash}
                ).eq("username", login_user).execute()

              st.session_state.logged_in = True
              st.session_state.auth_username = login_user
              saved_data = user_row.get("tracker_data") or {}
              if saved_data.get("user_name"):
                load_tracker_data(saved_data)
                st.session_state.page = "tracker"
              else:
                st.session_state.page = "profile"
              st.rerun()
        except Exception as exc:
          st.error(f"Login failed: {exc}")

  with tab_signup:
    new_user = st.text_input("Choose a Username", key="signup_user").strip()
    show_signup_pw = st.checkbox("Show passwords", key="show_signup_pw")
    signup_pw_type = "default" if show_signup_pw else "password"
    new_pass = st.text_input(
        "Choose a Password", type=signup_pw_type, key="signup_pass"
    )
    confirm_pass = st.text_input(
        "Confirm Password", type=signup_pw_type, key="signup_confirm"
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
              if row.get("username", "").lower() == new_user.lower()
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
        except Exception as exc:
          st.error(f"Could not create account: {exc}")

# ==========================================
# PAGE 1: PROFILE CREATION
# ==========================================
elif st.session_state.page == "profile":
  st.markdown(
      '<div style="font-size: 0.9rem; font-weight: 800; color: #21c354; letter-spacing: 1.5px;">E.T • EXPENSE TRACKER</div>',
      unsafe_allow_html=True,
  )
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
      st.session_state.monthly_budget = float(monthly_budget_input)
      if st.session_state.weekly_budget > float(monthly_budget_input):
        st.session_state.weekly_budget = float(monthly_budget_input)
      st.session_state.week_start_date = start_date_input
      st.session_state.page = "tracker"
      sync_to_db()
      st.rerun()

# ==========================================
# PAGE 2: MAIN EXPENSE TRACKER
# ==========================================
elif st.session_state.page == "tracker":
  with st.sidebar:
    st.markdown(
        '<div class="profile-btn-marker" style="display: none;"></div>',
        unsafe_allow_html=True,
    )
    if st.button(
        st.session_state.user_name,
        key="btn_sidebar_profile",
        use_container_width=True,
    ):
      st.session_state.profile_view = "Info"
      st.session_state.confirm_logout = False
      hud_user_profile()

    st.markdown(
        '<div style="font-size: 1.05rem; font-weight: 700; color: #21c354;'
        ' margin-top: 8px; margin-bottom: 4px; letter-spacing: 0.5px;">E.T • Expense Record</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Account: @{st.session_state.auth_username}")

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
            delete_active_expense(idx)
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
          v = rec["vector"]
          st.markdown(
              f"""
              <div style="font-size: 0.84rem; color: #9aa4b2; margin-bottom: 6px;">
                  <div>Total: <strong style="color: #f0f2f6;">₱{rec['total']:,.2f}</strong></div>
                  <div style="
                      display: grid;
                      grid-template-columns: repeat(4, 1fr);
                      text-align: center;
                      background: rgba(255, 255, 255, 0.04);
                      border: 1px solid rgba(255, 255, 255, 0.1);
                      border-radius: 6px;
                      padding: 4px 2px;
                      margin-top: 4px;
                  ">
                      <div style="font-weight: 700; color: #21c354;">F</div>
                      <div style="font-weight: 700; color: #21c354;">T</div>
                      <div style="font-weight: 700; color: #21c354;">B</div>
                      <div style="font-weight: 700; color: #21c354;">O</div>
                      <div style="color: #f0f2f6;">{v[0]}</div>
                      <div style="color: #f0f2f6;">{v[1]}</div>
                      <div style="color: #f0f2f6;">{v[2]}</div>
                      <div style="color: #f0f2f6;">{v[3]}</div>
                  </div>
              </div>
              """,
              unsafe_allow_html=True,
          )
        with w_del_col:
          if st.button(
              "🗑️", key=f"saved_week_del_{w_idx}", help="Delete recorded week"
          ):
            st.session_state.pending_delete_week_idx = w_idx
            st.rerun()

        if st.session_state.pending_delete_week_idx == w_idx:
          st.caption(f"Delete Week {rec['week_num']}?")
          c_yes, c_no = st.columns(2)
          with c_yes:
            if st.button("Confirm", key=f"confirm_del_wk_{w_idx}"):
              delete_saved_week(w_idx)
              st.rerun()
          with c_no:
            if st.button("Keep", key=f"cancel_del_wk_{w_idx}"):
              st.session_state.pending_delete_week_idx = None
              st.rerun()

  total_monthly_budget = st.session_state.monthly_budget
  finished_spent_this_month = get_current_cycle_finished_spent()
  has_weekly_budget = (
      st.session_state.weekly_budget_set and st.session_state.weekly_budget > 0
  )
  total_weekly_budget = (
      min(st.session_state.weekly_budget, total_monthly_budget)
      if has_weekly_budget
      else 0.0
  )
  st.session_state.weekly_budget = total_weekly_budget

  start_date = st.session_state.week_start_date
  end_date = start_date + datetime.timedelta(days=6)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  remaining = round(total_weekly_budget - total_weekly_spent, 2)
  remaining_monthly_now = max(
      0.0,
      round(
          total_monthly_budget
          - (finished_spent_this_month + total_weekly_spent),
          2,
      ),
  )
  remaining_ratio = (
      (remaining / total_weekly_budget) if total_weekly_budget > 0 else 0.0
  )
  fill_pct = max(0.0, min(remaining_ratio * 100, 100.0))

  if not has_weekly_budget:
    bar_color = "rgba(255,255,255,0.2)"
  elif remaining_ratio <= 0.20:
    bar_color = "#ff4b4b"
  elif remaining_ratio <= 0.50:
    bar_color = "#ffa421"
  else:
    bar_color = "#21c354"

  radius = 50
  circumference = 2 * math.pi * radius
  dash_offset = circumference * (1 - (fill_pct / 100.0))
  if not has_weekly_budget:
    rem_display = "₱0"
  else:
    rem_display = (
        f"₱{remaining:,.0f}" if remaining >= 0 else f"-₱{abs(remaining):,.0f}"
    )

  top_left, top_right = st.columns([3, 1])
  with top_left:
    st.markdown(
        """
        <div style="display: flex; align-items: baseline; gap: 10px; margin-top: 6px; margin-bottom: 2px;">
            <span style="font-size: 2rem; font-weight: 900; color: #21c354; letter-spacing: 2px;">E.T</span>
            <span style="font-size: 0.95rem; font-weight: 600; color: #9aa4b2;">Expense Tracker</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<h3 style='margin-top: 2px; margin-bottom: 8px;'>Week {current_week_num}:"
        f" {start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}</h3>",
        unsafe_allow_html=True,
    )
    weekly_label = (
        f"₱{total_weekly_budget:,.2f}" if has_weekly_budget else "Not Set"
    )
    st.markdown(
        f"""
        <div style="
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 10px;
            padding: 10px 14px;
            margin-top: 4px;
            margin-bottom: 14px;
            display: inline-block;
        ">
            <div style="font-size: 0.92rem; color: #f0f2f6; margin-bottom: 4px;">
                <strong>Weekly Budget:</strong> <span style="color: #21c354; font-weight: 700;">{weekly_label}</span>
            </div>
            <div style="font-size: 0.92rem; color: #f0f2f6;">
                <strong>Monthly Cap:</strong> ₱{total_monthly_budget:,.2f} &nbsp;|&nbsp;
                <strong>Left This Month:</strong> <span style="color: #21c354; font-weight: 700;">₱{remaining_monthly_now:,.2f}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
  with top_right:
    st.markdown(
        f"""
        <div class="battery-wrap" style="display: flex; align-items: center; justify-content: center; width: 124px; margin: 0 auto 8px auto;">
            <svg width="124" height="124" viewBox="0 0 124 124">
                <circle cx="62" cy="62" r="{radius}" fill="rgba(0,0,0,0.35)" stroke="rgba(255,255,255,0.14)" stroke-width="9" />
                <circle cx="62" cy="62" r="{radius}" fill="none" stroke="{bar_color}" stroke-width="9"
                    stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}"
                    stroke-linecap="round" transform="rotate(-90 62 62)" />
                <text x="62" y="67" text-anchor="middle" fill="#f0f2f6" font-size="16" font-weight="700">{rem_display}</text>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Edit Profile"):
      st.session_state.page = "profile"
      st.rerun()

  if st.session_state.carryover_notice:
    st.info(st.session_state.carryover_notice)
    st.session_state.carryover_notice = ""

  if not has_weekly_budget:
    st.warning(
        "⚠️ Set your weekly budget first using 'Set Budget Per Week' before"
        " adding expenses."
    )
  elif total_weekly_spent > total_weekly_budget:
    over_amt = round(total_weekly_spent - total_weekly_budget, 2)
    st.error(
        f"⚠️ Overspent this week by ₱{over_amt:,.2f}! (₱{total_weekly_spent:,.2f}"
        f" / ₱{total_weekly_budget:,.2f}) - The ₱{over_amt:,.2f} excess is"
        " deducted from your remaining monthly budget"
        f" (₱{remaining_monthly_now:,.2f} left this month)."
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

  st.divider()

  act_col1, act_col2, act_col3 = st.columns(3)
  with act_col1:
    if st.button(
        "+ Add Expense",
        type="primary",
        use_container_width=True,
        disabled=(not has_weekly_budget or remaining_monthly_now <= 0),
    ):
      hud_add_expense()
  with act_col2:
    if st.button(
        "Set Budget Per Week",
        type="primary",
        use_container_width=True,
    ):
      hud_set_budget()
  with act_col3:
    if st.button(
        "Finish Week",
        type="primary",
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
        rem_monthly = max(0.0, round(total_monthly_budget - spent_in_month, 2))
        over_amt = max(0.0, round(total_weekly_spent - total_weekly_budget, 2))
        rem_portion = max(
            0.0, round(total_weekly_budget - total_weekly_spent, 2)
        )
        next_budget = min(rem_portion, rem_monthly)
        st.session_state.weekly_budget = next_budget
        st.session_state.weekly_budget_set = next_budget > 0

        if over_amt > 0:
          st.session_state.carryover_notice = (
              f"Week {current_week_num} finished over budget by"
              f" ₱{over_amt:,.2f}! That excess was deducted from your monthly"
              f" budget (₱{rem_monthly:,.2f} left this month). Click 'Set"
              " Budget Per Week' to set your next budget."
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
      st.session_state.pending_delete_week_idx = None
      sync_to_db()
      st.rerun()

  st.subheader(f"Week {current_week_num} Category Vectors")
  v_cols = st.columns(4)
  for i, cat in enumerate(CATEGORIES):
    cat_vec = st.session_state.active_cat_vectors[cat]
    cat_sum = current_week_vec[i]
    vec_str = str(cat_vec) if cat_vec else "[0]"
    with v_cols[i]:
      st.markdown(
          f"""
          <div class="cat-card">
              <div class="cat-card-title">{cat} ({CAT_CODES[cat]})</div>
              <div class="cat-card-val">₱{cat_sum:,.2f}</div>
              <div class="cat-card-vec">Vec: {vec_str}</div>
          </div>
          """,
          unsafe_allow_html=True,
      )

  if st.session_state.active_entries:
    with st.expander("Logged Expenses This Week", expanded=False):
      sub_tab_list, sub_tab_days = st.tabs(["All Entries", "Daily Breakdown"])
      with sub_tab_list:
        for idx, item in enumerate(st.session_state.active_entries):
          exp_col, btn_col = st.columns([5, 1])
          with exp_col:
            st.write(
                f"• **{item['name']}** - ₱{item['price']:,.2f}"
                f" [{item['category']}] ({item['day_label']})"
            )
          with btn_col:
            if st.button("🗑️ Delete", key=f"main_del_{idx}"):
              delete_active_expense(idx)
              st.rerun()
      with sub_tab_days:
        for d_idx in range(7):
          d_date = start_date + datetime.timedelta(days=d_idx)
          d_items = [
              e for e in st.session_state.active_entries if e.get("day_idx") == d_idx
          ]
          d_total = category_dot_product_total([e["price"] for e in d_items])
          st.write(
              f"**{d_date.strftime('%A')} ({d_date.strftime('%b %d')}):** ₱{d_total:,.2f}"
          )
          if d_items:
            st.caption(
                "   ↳ "
                + ", ".join(
                    f"{e['name']} [{CAT_CODES[e['category']]}: ₱{e['price']:,.2f}]"
                    for e in d_items
                )
            )

  st.divider()

  menu = st.selectbox(
      "Choose an operation",
      [
          "1. View Total Expense",
          "2. Total Expense Per Month",
          "3. Spend INC/DEC",
      ],
  )

  st.divider()

  all_weeks = list(st.session_state.saved_weeks)
  all_weeks.append({
      "week_num": current_week_num,
      "date_range": (
          f"{start_date.strftime('%b %d')} - {end_date.strftime('%b %d, %Y')}"
          " (Active)"
      ),
      "start_date": start_date,
      "vector": current_week_vec,
      "total": total_weekly_spent,
      "entries": list(st.session_state.active_entries),
  })

  months_list = []
  for m_idx in range(0, len(all_weeks), 4):
    chunk = all_weeks[m_idx : m_idx + 4]
    m_vec = [0.0, 0.0, 0.0, 0.0]
    for w in chunk:
      m_vec = add_vectors(m_vec, w["vector"])
    m_total = category_dot_product_total(m_vec)
    months_list.append({
        "month_num": (m_idx // 4) + 1,
        "weeks": chunk,
        "vector": m_vec,
        "total": m_total,
    })

  # ==========================================
  # OPERATION 1: VIEW TOTAL EXPENSE
  # ==========================================
  if menu.startswith("1."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature allows users to'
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

  # ==========================================
  # OPERATION 2: TOTAL EXPENSE PER MONTH
  # ==========================================
  elif menu.startswith("2."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature calculates the'
        " overall monthly expenses by combining the four weekly expense"
        " <strong>vectors</strong> using <strong>vector addition</strong>. It"
        " provides the total amount spent across all four categories: Food,"
        " Transportation, Bills, and Others, giving users a clear summary of"
        " their monthly spending.</p>",
        unsafe_allow_html=True,
    )

    month_names = [f"Month {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Month to Calculate", month_names)
    chosen_m = months_list[month_names.index(chosen_m_label)]

    if st.button("Calculate Monthly Vector", type="primary"):
      for w in chosen_m["weeks"]:
        st.write(
            f"**Week {w['week_num']} ({w['date_range']}):** Vector ="
            f" {w['vector']} | Total = ₱{w['total']:,.2f}"
        )
      st.divider()
      st.write("**Total Expense Per Month Vector [F, T, B, O]:**")
      for cat, val in zip(CATEGORIES, chosen_m["vector"]):
        st.write(f"• **{cat} ({CAT_CODES[cat]}):** ₱{val:,.2f}")
      st.success(
          f"Total Monthly Expense ({chosen_m_label}):"
          f" ₱{chosen_m['total']:,.2f}"
      )

  # ==========================================
  # OPERATION 3: SPEND INC/DEC
  # ==========================================
  elif menu.startswith("3."):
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
        '<p style="text-align: justify; color: #9aa4b2; font-size: 0.92rem;'
        ' margin-top: 2px; margin-bottom: 12px;">This feature compares monthly'
        " expenses in four categories: Food, Transportation, Bills, and"
        " Others. It uses <strong>vector subtraction</strong> to calculate"
        " spending differences, <strong>scalar multiplication</strong> to"
        " determine percentage changes, and the <strong>Euclidean vector"
        " norm</strong> to measure the actual peso shift. This helps users"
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
          "-- Month B spent more\n\n"
          "Negative -> Month B spent less than Month A\n"
          "-- Month A spent more\n\n"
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

      total_spent_a = category_dot_product_total(month_a_vec)
      total_spent_b = category_dot_product_total(month_b_vec)
      if total_spent_a > 0:
        decimal_result = 100.0 / total_spent_a
        pct_vec = scalar_multiply(result_vec, decimal_result)
        overall_pct_str = f"{'+' if (total_spent_b - total_spent_a) * decimal_result > 0 else ''}{round(((total_spent_b - total_spent_a) * decimal_result), 2)}%"
        has_base_a = True
      else:
        pct_vec = [0.0, 0.0, 0.0, 0.0]
        overall_pct_str = "N/A (Month A was ₱0.00)"
        has_base_a = False

      norm_b = vector_norm(month_b_vec)
      norm_a = vector_norm(month_a_vec)
      actual_peso_diff = round(norm_b - norm_a, 2)

      st.write("### Comparison Results")
      st.write(f"**Month A Vector [F, T, B, O]:** {month_a_vec}")
      st.write(f"**Month B Vector [F, T, B, O]:** {month_b_vec}")
      st.write(f"**Result Vector (Month B - Month A):** {result_vec}")

      if actual_peso_diff > 0:
        st.error(
            "**Actual Peso Difference (||Month B|| - ||Month A||):**"
            f" +₱{actual_peso_diff:,.2f} Increase"
        )
      elif actual_peso_diff < 0:
        st.success(
            "**Actual Peso Difference (||Month B|| - ||Month A||):**"
            f" -₱{abs(actual_peso_diff):,.2f} Decrease"
        )
      else:
        st.info(
            "**Actual Peso Difference (||Month B|| - ||Month A||):** ₱0.00 (No"
            " Change)"
        )

      st.info(
          "**Overall Percentage Change (Month B vs Month A):**"
          f" {overall_pct_str}"
      )

      st.write("**Percentage Increase / Decrease per Category:**")
      for cat, pct, diff_val in zip(CATEGORIES, pct_vec, result_vec):
        sign = "+" if diff_val > 0 else ""
        pct_label = f"{'+' if pct > 0 else ''}{pct}%" if has_base_a else "N/A"
        st.write(
            f"• **{cat} ({CAT_CODES[cat]}):** {pct_label}"
            f" ({sign}₱{diff_val:,.2f})"
        )
