import datetime
import math
import streamlit as st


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
st.set_page_config(page_title="Expense Tracker", layout="centered")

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
    div[role="dialog"] {
        background-color: #131923 !important;
        color: #f0f2f6 !important;
        border: 1px solid rgba(255, 255, 255, 0.15) !important;
    }
    div[data-testid="stExpander"] {
        background-color: rgba(255, 255, 255, 0.03) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 10px;
        margin-bottom: 6px;
    }
    div.stButton > button {
        background: linear-gradient(90deg, #21c354, #179b40) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 8px;
        padding: 0.5rem 0.9rem;
        font-weight: 600;
        width: 100%;
        transition: transform 0.15s ease;
    }
    div.stButton > button:disabled {
        background: rgba(255, 255, 255, 0.08) !important;
        color: #7c8594 !important;
    }
    div.stButton > button:hover:not(:disabled) {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(33, 195, 84, 0.3);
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
    /* Make the right column flex-centered so the circle and Edit Profile are dead-even ("pantay") */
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
if "page" not in st.session_state:
  st.session_state.page = "profile"
if "user_name" not in st.session_state:
  st.session_state.user_name = ""
if "weekly_budget" not in st.session_state:
  st.session_state.weekly_budget = 5000.0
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


def compute_weekly_vector(cat_vectors_dict):
  return [
      category_dot_product_total(cat_vectors_dict[cat]) for cat in CATEGORIES
  ]


def delete_active_expense(entry_idx):
  entry = st.session_state.active_entries.pop(entry_idx)
  cat_list = st.session_state.active_cat_vectors[entry["category"]]
  if entry["price"] in cat_list:
    cat_list.remove(entry["price"])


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
    st.subheader("3. Change in Spending")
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
  start_date = st.session_state.week_start_date
  day_options = {}
  for idx in range(7):
    d = start_date + datetime.timedelta(days=idx)
    label = f"{d.strftime('%A')} ({d.strftime('%b %d, %Y')})"
    day_options[label] = idx

  exp_name = st.text_input("Name Expense", placeholder="e.g., Lunch, Jeepney")
  exp_price = st.number_input(
      "Add Price (₱)", min_value=0.0, value=0.0, step=10.0
  )
  exp_cat = st.selectbox("Select its Category", CATEGORIES)
  exp_day_label = st.selectbox("Day of Week", list(day_options.keys()))

  if st.button("Save Expense"):
    if not exp_name.strip():
      st.warning("Enter an expense name first.")
    elif exp_price <= 0:
      st.warning("Enter a price greater than 0.")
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
      st.rerun()


@st.dialog("Set Budget Per Week")
def hud_set_budget():
  current_b = float(st.session_state.weekly_budget)
  slider_default = min(current_b, 10000.0)
  slider_val = st.slider(
      "Weekly Budget Slider (up to ₱10,000)",
      min_value=0.0,
      max_value=10000.0,
      value=slider_default,
      step=100.0,
  )
  use_custom = st.checkbox(
      "Type custom budget instead", value=(current_b > 10000.0)
  )
  if use_custom:
    final_budget = st.number_input(
        "Custom Weekly Budget (₱)",
        min_value=0.0,
        value=current_b,
        step=50.0,
    )
  else:
    final_budget = slider_val

  if st.button("Save Weekly Budget"):
    if final_budget <= 0:
      st.error("Invalid budget: Weekly budget must be greater than ₱0.")
    else:
      st.session_state.weekly_budget = float(final_budget)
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


# ==========================================
# PAGE 1: PROFILE CREATION
# ==========================================
if st.session_state.page == "profile":
  st.title("Create Your Profile")
  st.write("Set up your details before tracking your expenses.")

  name_input = st.text_input(
      "Your Name",
      value=st.session_state.user_name,
      placeholder="Enter your name",
  )
  st.caption(
      "Fixed Expense Categories: Food (F), Transportation (T), Bills (B),"
      " Others (O)"
  )

  budget_input = st.number_input(
      "Initial Weekly Budget (₱)",
      min_value=0.0,
      value=float(st.session_state.weekly_budget),
      step=100.0,
  )

  start_date_input = st.date_input(
      "Week 1 Start Date",
      value=st.session_state.week_start_date,
  )

  st.write("")
  if st.button("Save & Continue to Tracker"):
    if not name_input.strip():
      st.warning("Please enter your name first.")
    elif budget_input <= 0:
      st.error("Invalid budget: Initial weekly budget must be greater than ₱0.")
    else:
      st.session_state.user_name = name_input.strip()
      st.session_state.weekly_budget = float(budget_input)
      st.session_state.week_start_date = start_date_input
      st.session_state.page = "tracker"
      st.rerun()

# ==========================================
# PAGE 2: MAIN EXPENSE TRACKER
# ==========================================
elif st.session_state.page == "tracker":
  with st.sidebar:
    st.title("Expense Record")
    st.divider()

    st.subheader(f"Week {st.session_state.week_counter} (Current)")
    if not st.session_state.active_entries:
      st.caption("No expenses logged this week yet.")
    else:
      for idx, item in enumerate(st.session_state.active_entries):
        rec_col, del_col = st.columns([4, 1])
        with rec_col:
          st.write(
              f"**{item['name']}** — ₱{item['price']:,.2f}"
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
      for rec in st.session_state.saved_weeks:
        st.write(f"**Week {rec['week_num']}** — {rec['date_range']}")
        st.caption(f"Total: ₱{rec['total']:,.2f} | Vector: {rec['vector']}")

  total_weekly_budget = st.session_state.weekly_budget
  start_date = st.session_state.week_start_date
  end_date = start_date + datetime.timedelta(days=6)
  current_week_num = st.session_state.week_counter

  current_week_vec = compute_weekly_vector(st.session_state.active_cat_vectors)
  total_weekly_spent = category_dot_product_total(current_week_vec)

  remaining = total_weekly_budget - total_weekly_spent
  remaining_ratio = (
      (remaining / total_weekly_budget) if total_weekly_budget > 0 else 0.0
  )
  fill_pct = max(0.0, min(remaining_ratio * 100, 100.0))

  if remaining_ratio <= 0.20:
    bar_color = "#ff4b4b"
  elif remaining_ratio <= 0.50:
    bar_color = "#ffa421"
  else:
    bar_color = "#21c354"

  radius = 50
  circumference = 2 * math.pi * radius
  dash_offset = circumference * (1 - (fill_pct / 100.0))
  rem_display = (
      f"₱{remaining:,.0f}" if remaining >= 0 else f"-₱{abs(remaining):,.0f}"
  )

  top_left, top_right = st.columns([3, 1])
  with top_left:
    st.title(f"{st.session_state.user_name}'s Tracker")
    st.caption(
        f"Week {current_week_num}: {start_date.strftime('%b %d')} -"
        f" {end_date.strftime('%b %d, %Y')}  |  Budget:"
        f" ₱{total_weekly_budget:,.2f}"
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

  if total_weekly_spent > total_weekly_budget:
    over_amt = total_weekly_spent - total_weekly_budget
    st.error(
        f"⚠️ Warning: Set weekly budget has been exceeded by ₱{over_amt:,.2f}!"
        f" (₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f})"
    )
  else:
    st.success(
        f"Spent: ₱{total_weekly_spent:,.2f} / ₱{total_weekly_budget:,.2f}  |"
        f"  Remaining: ₱{remaining:,.2f}"
    )

  st.divider()

  act_col1, act_col2, act_col3 = st.columns(3)
  with act_col1:
    if st.button("➕ Add Expense"):
      hud_add_expense()
  with act_col2:
    if st.button("💰 Set Budget Per Week"):
      hud_set_budget()
  with act_col3:
    if st.button("✅ Finish Week"):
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

      rem_portion = max(0.0, round(total_weekly_budget - total_weekly_spent, 2))
      st.session_state.weekly_budget = rem_portion
      if rem_portion > 0:
        st.session_state.carryover_notice = (
            f"Week {current_week_num} finished under budget! Remaining"
            f" ₱{rem_portion:,.2f} transferred as Week {current_week_num + 1}'s"
            " budget. Keep as is or click 'Set Budget Per Week' to add on top."
        )
      else:
        st.session_state.carryover_notice = (
            f"Week {current_week_num} finished with ₱0.00 remaining. Click 'Set"
            f" Budget Per Week' to set Week {current_week_num + 1}'s budget."
        )

      st.session_state.week_counter += 1
      st.session_state.week_start_date = start_date + datetime.timedelta(days=7)
      st.session_state.active_cat_vectors = {c: [] for c in CATEGORIES}
      st.session_state.active_entries = []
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
      for idx, item in enumerate(st.session_state.active_entries):
        exp_col, btn_col = st.columns([5, 1])
        with exp_col:
          st.write(
              f"• **{item['name']}** — ₱{item['price']:,.2f}"
              f" [{item['category']}] ({item['day_label']})"
          )
        with btn_col:
          if st.button("🗑️ Delete", key=f"main_del_{idx}"):
            delete_active_expense(idx)
            st.rerun()

  st.divider()

  menu = st.selectbox(
      "Choose an operation",
      [
          "1. View Total Expense",
          "2. Total Expense Per Month",
          "3. Change in Spending",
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

    month_names = [f"Month {m['month_num']}" for m in months_list]
    chosen_m_label = st.selectbox("Select Month to Calculate", month_names)
    chosen_m = months_list[month_names.index(chosen_m_label)]

    if st.button("Calculate Monthly Vector"):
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
  # OPERATION 3: CHANGE IN SPENDING
  # ==========================================
  elif menu.startswith("3."):
    op_left, op_right = st.columns([3, 1])
    with op_left:
      st.subheader("3. Change in Spending")
    with op_right:
      st.markdown(
          '<span class="op-header-marker"></span>', unsafe_allow_html=True
      )
      if st.button("Show Formula", key="formula_op3"):
        hud_show_formula(3)

    input_source = st.radio(
        "Select source for Month A and Month B",
        [
            "Use Recorded Months",
            "Enter Month A & Month B Vectors Manually",
        ],
    )

    comparison_guide = (
        "**Month B** is compared against **Month A**:\n"
        "- **Positive (+):** Month B spent more than Month A *(Month B spent"
        " more)*\n"
        "- **Negative (-):** Month B spent less than Month A *(Month A spent"
        " more)*\n"
        "- **Zero (0):** Both months spent the same"
    )

    if input_source == "Use Recorded Months":
      if len(months_list) < 2:
        st.info(
            "You currently have 1 recorded month. Month A and Month B default"
            " to Month 1 until you finish 4+ weeks, or switch to manual entry"
            f" above.\n\n---\n\n{comparison_guide}"
        )
      else:
        st.info(comparison_guide)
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
      st.info(comparison_guide)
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

    if st.button("Compare Month A and Month B"):
      result_vec = subtract_vectors(month_b_vec, month_a_vec)

      total_spent_a = category_dot_product_total(month_a_vec)
      if total_spent_a > 0:
        decimal_result = 100.0 / total_spent_a
        pct_vec = scalar_multiply(result_vec, decimal_result)
        overall_pct = round(
            (
                (category_dot_product_total(month_b_vec) - total_spent_a)
                * decimal_result
            ),
            2,
        )
      else:
        pct_vec = [0.0, 0.0, 0.0, 0.0]
        overall_pct = 0.0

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
