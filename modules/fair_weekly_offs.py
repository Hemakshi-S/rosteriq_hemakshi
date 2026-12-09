
import streamlit as st
import pandas as pd
from datetime import date

from modules.database import get_connection


DAYS = [
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday"
]

DAY_INDEX = {day: index for index, day in enumerate(DAYS)}


def create_fair_weekly_off_plan(effective_from):

    with get_connection() as connection:

        employees = connection.execute("""
            SELECT id, employee_code, full_name
            FROM employees
            WHERE is_active = 1
            ORDER BY full_name
        """).fetchall()

        existing_rules = connection.execute("""
            SELECT employee_id, day_of_week
            FROM weekly_off_rules
            WHERE is_active = 1
              AND effective_from <= ?
              AND (effective_to IS NULL OR effective_to >= ?)
        """, (effective_from, effective_from)).fetchall()

    assigned = {}
    counts = {i: 0 for i in range(7)}

    for rule in existing_rules:
        employee_id = rule["employee_id"]
        day = int(rule["day_of_week"])
        assigned[employee_id] = day
        counts[day] += 1

    plan = []

    for employee in employees:

        employee_id = employee["id"]

        if employee_id in assigned:
            day = assigned[employee_id]
            status = "Existing rule preserved"
        else:
            day = min(counts, key=lambda d: (counts[d], d))
            counts[day] += 1
            status = "New weekly off"

        plan.append({
            "Employee Code": employee["employee_code"],
            "Employee": employee["full_name"],
            "Weekly Off": DAYS[day],
            "Status": status,
            "employee_id": employee_id,
            "day_of_week": day
        })

    return plan


def save_fair_weekly_off_plan(plan, effective_from):

    saved = 0

    with get_connection() as connection:

        for item in plan:

            if item["Status"] != "New weekly off":
                continue

            connection.execute("""
                INSERT INTO weekly_off_rules (
                    employee_id,
                    day_of_week,
                    effective_from,
                    effective_to,
                    is_active
                )
                VALUES (?, ?, ?, NULL, 1)
            """, (
                item["employee_id"],
                item["day_of_week"],
                effective_from
            ))

            saved += 1

    return saved


def render_fair_weekly_offs():

    st.title("Fair Weekly-Off Distribution")

    st.write(
        "Automatically distribute weekly offs across all active "
        "employees while preserving existing weekly-off rules."
    )

    effective_date = st.date_input(
        "Effective From",
        value=date(2027, 1, 1)
    )

    date_text = effective_date.isoformat()

    plan = create_fair_weekly_off_plan(date_text)

    if not plan:
        st.warning("No active employees found.")
        return

    new_count = sum(
        1 for item in plan
        if item["Status"] == "New weekly off"
    )

    st.metric("Active Employees", len(plan))
    st.metric("New Rules to Create", new_count)

    st.subheader("Weekly-Off Distribution Preview")

    preview = pd.DataFrame(plan)

    st.dataframe(
        preview.drop(columns=["employee_id", "day_of_week"]),
        use_container_width=True,
        hide_index=True
    )

    counts = preview["Weekly Off"].value_counts()

    distribution = pd.DataFrame([
        {
            "Day": day,
            "Employees": int(counts.get(day, 0))
        }
        for day in DAYS
    ])

    st.subheader("Distribution Summary")

    st.dataframe(
        distribution,
        use_container_width=True,
        hide_index=True
    )

    if st.button(
        "Apply Fair Weekly-Off Distribution",
        type="primary",
        disabled=(new_count == 0)
    ):

        saved = save_fair_weekly_off_plan(
            plan,
            date_text
        )

        st.success(
            f"Successfully created {saved} new weekly-off rules. "
            "Existing rules were preserved."
        )

        st.rerun()
