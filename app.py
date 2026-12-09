import streamlit as st

from modules.database import initialize_database, check_database
from modules.employees import render_employee_management
from modules.pods import render_pod_management
from modules.brands import render_brand_management
from modules.processes import render_process_management
from modules.assignments import render_assignment_management
from modules.working_rules import render_working_rules_management
from modules.leave_management import render_leave_management
from modules.roster_generator import render_roster_generator


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="RosterIQ | Smart Roster Management",
    page_icon="📊",
    layout="wide"
)

initialize_database()


# =========================================================
# THEME AND UI STYLING
# =========================================================

st.markdown("""
<style>

.stApp {
    background-color: #f0f6f2;
    color: #244b3b;
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
    max-width: 1500px;
}

h1, h2, h3 {
    color: #174b36 !important;
    font-weight: 750 !important;
}

p, label, span {
    color: #536d60;
}

section[data-testid="stSidebar"] {
    background-color: #e3f1e6;
    border-right: 1px solid #b8cbbd;
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 2rem;
}

.rq-brand {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 20px 8px 28px 8px;
    border-bottom: 1px solid #cbdccf;
    margin-bottom: 28px;
}

.rq-logo {
    width: 68px;
    height: 68px;
    border-radius: 20px;
    background: linear-gradient(135deg, #16764e, #63b98b);
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 32px;
    font-weight: 800;
    box-shadow: 0 8px 18px #b9d8c4;
}

.rq-brand-name {
    font-size: 25px;
    font-weight: 800;
    color: #174b36;
}

.rq-brand-sub {
    font-size: 10px;
    letter-spacing: 2px;
    font-weight: 800;
    color: #718b7b;
    margin-top: 5px;
}

.sidebar-heading {
    color: #789181;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 2px;
    margin: 20px 0 15px 8px;
}

/* Sidebar navigation */

section[data-testid="stSidebar"] div[role="radiogroup"] {
    gap: 10px;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label {
    background: transparent;
    border-radius: 12px;
    padding: 12px 14px;
    transition: 0.2s;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
    background: #d3ead9;
}

/* Dashboard metric cards */

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #dce8df;
    border-radius: 20px;
    padding: 25px;
    box-shadow: 0 5px 15px rgba(32, 75, 52, 0.05);
}

div[data-testid="stMetricLabel"] {
    color: #718477;
    font-weight: 700;
}

div[data-testid="stMetricValue"] {
    color: #315d46;
    font-weight: 800;
}

/* Clickable workspace cards */

div.st-key-workspace_employee button,
div.st-key-workspace_brand button,
div.st-key-workspace_roster button,
div.st-key-workspace_leave button,
div.st-key-workspace_assignment button,
div.st-key-workspace_conflict button,
div.st-key-workspace_pod button,
div.st-key-workspace_process button,
div.st-key-workspace_rules button {
    width: 100%;
    height: 190px;
    min-height: 190px;
    white-space: pre-wrap;
    text-align: left;
    display: flex;
    align-items: flex-start;
    justify-content: flex-start;
    padding: 22px;
    border: 1px solid #d4e2d8;
    border-radius: 17px;
    background: #ffffff;
    color: #536d60;
    box-shadow: 0 4px 14px rgba(30, 70, 45, 0.05);
    transition: all 0.2s ease;
}

div.st-key-workspace_employee button:hover,
div.st-key-workspace_brand button:hover,
div.st-key-workspace_roster button:hover,
div.st-key-workspace_leave button:hover,
div.st-key-workspace_assignment button:hover,
div.st-key-workspace_conflict button:hover,
div.st-key-workspace_pod button:hover,
div.st-key-workspace_process button:hover,
div.st-key-workspace_rules button:hover {
    border: 1px solid #70b88c;
    background: #e4f4e9;
    color: #174b36;
    transform: translateY(-3px);
}

div[data-testid="stButton"] button p {
    white-space: pre-wrap;
    line-height: 1.6;
    text-align: left;
    font-size: 15px;
}

/* Normal action buttons */

.stButton > button[kind="primary"] {
    background: #218052;
    color: white;
    border: none;
    border-radius: 10px;
}

.stButton > button[kind="primary"]:hover {
    background: #176640;
    color: white;
}

hr {
    border-color: #d7e3da;
    margin-top: 25px;
    margin-bottom: 25px;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# NAVIGATION PAGES
# =========================================================

PAGES = [
    "Dashboard",
    "Pod Management",
    "Employee Management",
    "Brand Management",
    "Process Management",
    "Employee Assignments",
    "Working Rules & Calendar",
    "Leave & Comp-Off Management",
    "Monthly Roster Generation"
]

ICONS = {
    "Dashboard": "🏠",
    "Pod Management": "🏢",
    "Employee Management": "👥",
    "Brand Management": "🏷️",
    "Process Management": "⚙️",
    "Employee Assignments": "🔗",
    "Working Rules & Calendar": "🗓️",
    "Leave & Comp-Off Management": "📝",
    "Monthly Roster Generation": "📊"
}

DESCRIPTIONS = {
    "Employee Management": "Manage employee profiles, employment types and availability.",
    "Brand Management": "Maintain business brands and their configurations.",
    "Monthly Roster Generation": "Generate monthly schedules and monitor workforce coverage.",
    "Leave & Comp-Off Management": "Manage employee leave and compensatory-off requests.",
    "Employee Assignments": "Manage primary employees and dedicated backup resources.",
    "Conflict Detection": "Identify scheduling conflicts and coverage issues.",
    "Pod Management": "Organize employees into operational pods.",
    "Process Management": "Manage business processes and daily task requirements.",
    "Working Rules & Calendar": "Configure working hours, weekly offs and calendar rules."
}


# =========================================================
# SESSION STATE
# =========================================================

if "selected_page" not in st.session_state:
    st.session_state.selected_page = "Dashboard"


def open_workspace(workspace):
    st.session_state.selected_page = workspace


# =========================================================
# SIDEBAR
# =========================================================

with st.sidebar:

    st.markdown("""
    <div class="rq-brand">
        <div class="rq-logo">R.</div>
        <div>
            <div class="rq-brand-name">RosterIQ</div>
            <div class="rq-brand-sub">WORKFORCE MANAGEMENT</div>
        </div>
    </div>

    <div class="sidebar-heading">MAIN MENU</div>
    """, unsafe_allow_html=True)

    page = st.radio(
        "Navigation",
        PAGES,
        index=PAGES.index(st.session_state.selected_page),
        format_func=lambda x: f"{ICONS[x]}  {x}",
        label_visibility="collapsed"
    )

    st.session_state.selected_page = page


# =========================================================
# DASHBOARD
# =========================================================

if page == "Dashboard":

    st.title("Welcome to RosterIQ")
    st.write("Your centralized workforce management workspace.")

    tables = check_database()

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Database Tables", len(tables))

    with col2:
        st.metric("Scheduling Platform", "Active")

    with col3:
        st.metric("Database Status", "Connected")

    st.divider()

    st.subheader("Management Workspaces")
    st.write("Select a workspace below to open and manage it.")

    # First row
    row1 = st.columns(3)

    workspaces = [
        ("Employee Management", "👥", "workspace_employee"),
        ("Brand Management", "🏷️", "workspace_brand"),
        ("Monthly Roster Generation", "📊", "workspace_roster"),
        ("Leave & Comp-Off Management", "📝", "workspace_leave"),
        ("Employee Assignments", "🔗", "workspace_assignment"),
        ("Conflict Detection", "🛡️", "workspace_conflict"),
        ("Pod Management", "🏢", "workspace_pod"),
        ("Process Management", "⚙️", "workspace_process"),
        ("Working Rules & Calendar", "🗓️", "workspace_rules")
    ]

    for i, (name, icon, key) in enumerate(workspaces):

        col = row1[i % 3] if i < 3 else None

        if i == 3:
            row2 = st.columns(3)
            col = row2[0]
        elif i == 4:
            col = row2[1]
        elif i == 5:
            col = row2[2]
        elif i == 6:
            row3 = st.columns(3)
            col = row3[0]
        elif i == 7:
            col = row3[1]
        elif i == 8:
            col = row3[2]

        with col:
            description = DESCRIPTIONS[name]

            st.button(
                f"{icon}\n\n**{name}**\n\n{description}",
                key=key,
                use_container_width=True,
                on_click=open_workspace,
                args=(name,)
            )

    with st.expander("View Database Tables"):
        for table in tables:
            st.write(f"• {table}")


# =========================================================
# OTHER WORKSPACES
# =========================================================

elif page == "Pod Management":
    render_pod_management()

elif page == "Employee Management":
    render_employee_management()

elif page == "Brand Management":
    render_brand_management()

elif page == "Process Management":
    render_process_management()

elif page == "Employee Assignments":
    render_assignment_management()

elif page == "Working Rules & Calendar":
    render_working_rules_management()

elif page == "Leave & Comp-Off Management":
    render_leave_management()

elif page == "Monthly Roster Generation":
    render_roster_generator()