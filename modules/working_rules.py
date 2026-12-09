
import calendar
import streamlit as st
import pandas as pd

from datetime import date

from modules.database import get_connection


# ============================================================
# AUTOMATIC ROSTER REGENERATION
# ============================================================

def regenerate_roster_months(months):
    """
    Regenerate existing roster months only.
    Previous roster versions are preserved.
    """

    from modules.roster_generator import generate_monthly_roster

    if not months:
        return 0, ["No existing roster months need regeneration."]

    regenerated = 0
    messages = []

    for month, year in months:
        try:
            generate_monthly_roster(month, year)
            regenerated += 1

            messages.append(
                f"{calendar.month_name[month]} {year}: regenerated successfully."
            )

        except Exception as error:
            messages.append(
                f"{calendar.month_name[month]} {year}: regeneration failed: {error}"
            )

    return regenerated, messages


def get_existing_roster_months():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT DISTINCT month, year
            FROM roster_periods
            ORDER BY year, month
        """).fetchall()

    return [(int(row["month"]), int(row["year"])) for row in rows]


def regenerate_rosters_for_date(selected_date):
    months = get_existing_roster_months()

    affected = [
        (month, year)
        for month, year in months
        if month == selected_date.month and year == selected_date.year
    ]

    return regenerate_roster_months(affected)


def regenerate_rosters_from_date(effective_from):
    months = get_existing_roster_months()

    affected = []

    for month, year in months:
        last_day = calendar.monthrange(year, month)[1]
        month_end = date(year, month, last_day)

        if month_end >= effective_from:
            affected.append((month, year))

    return regenerate_roster_months(affected)


def regenerate_all_existing_rosters():
    return regenerate_roster_months(
        get_existing_roster_months()
    )


def show_regeneration_result(regenerated, messages):
    if regenerated:
        st.success(
            f"Saved successfully. {regenerated} existing roster month(s) regenerated."
        )
    else:
        st.success("Saved successfully. No existing roster needed regeneration.")

    for message in messages:
        if "failed" in message.lower():
            st.warning(message)
        else:
            st.info(message)


# ============================================================
# DATABASE FUNCTIONS
# ============================================================

def get_active_processes():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                p.id,
                b.brand_name,
                p.process_name,
                p.minimum_staff,
                p.operating_rule
            FROM processes p
            JOIN brands b ON b.id = p.brand_id
            WHERE p.is_active = 1
              AND b.is_active = 1
            ORDER BY b.brand_name, p.process_name
        """, connection)


def get_active_employees():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT id, employee_code, full_name
            FROM employees
            WHERE is_active = 1
            ORDER BY full_name
        """, connection)


def save_process_rule(process_id, minimum_staff, operating_rule):
    with get_connection() as connection:
        connection.execute("""
            UPDATE processes
            SET minimum_staff = ?,
                operating_rule = ?
            WHERE id = ?
        """, (minimum_staff, operating_rule, process_id))


def save_calendar_date(
    process_id,
    selected_date,
    is_operating,
    minimum_staff,
    holiday_name,
    notes
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO process_calendar (
                process_id,
                calendar_date,
                is_operating,
                minimum_staff,
                holiday_name,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(process_id, calendar_date)
            DO UPDATE SET
                is_operating = excluded.is_operating,
                minimum_staff = excluded.minimum_staff,
                holiday_name = excluded.holiday_name,
                notes = excluded.notes
        """, (
            process_id,
            selected_date.isoformat(),
            is_operating,
            minimum_staff,
            holiday_name,
            notes
        ))


def get_calendar_records(process_id):
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                calendar_date AS Date,
                CASE
                    WHEN is_operating = 1 THEN 'Operating'
                    ELSE 'Closed'
                END AS Status,
                minimum_staff AS 'Minimum Staff',
                holiday_name AS Holiday,
                notes AS Notes
            FROM process_calendar
            WHERE process_id = ?
            ORDER BY calendar_date DESC
        """, connection, params=(process_id,))


# ============================================================
# WEEKLY OFF FUNCTIONS
# ============================================================

def save_weekly_off(employee_id, days, effective_from):
    with get_connection() as connection:
        connection.execute("""
            UPDATE weekly_off_rules
            SET is_active = 0
            WHERE employee_id = ?
        """, (employee_id,))

        for day in days:
            connection.execute("""
                INSERT INTO weekly_off_rules (
                    employee_id,
                    day_of_week,
                    effective_from,
                    is_active
                )
                VALUES (?, ?, ?, 1)
                ON CONFLICT(employee_id, day_of_week, effective_from)
                DO UPDATE SET
                    is_active = 1,
                    effective_to = NULL
            """, (
                employee_id,
                day,
                effective_from.isoformat()
            ))


def get_weekly_off_records():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                e.employee_code AS 'Employee Code',
                e.full_name AS Employee,
                CASE w.day_of_week
                    WHEN 0 THEN 'Monday'
                    WHEN 1 THEN 'Tuesday'
                    WHEN 2 THEN 'Wednesday'
                    WHEN 3 THEN 'Thursday'
                    WHEN 4 THEN 'Friday'
                    WHEN 5 THEN 'Saturday'
                    WHEN 6 THEN 'Sunday'
                END AS 'Weekly Off',
                w.effective_from AS 'Effective From'
            FROM weekly_off_rules w
            JOIN employees e ON e.id = w.employee_id
            WHERE w.is_active = 1
            ORDER BY e.full_name, w.day_of_week
        """, connection)


# ============================================================
# EMPLOYEE AVAILABILITY FUNCTIONS
# ============================================================

def save_availability(
    employee_id,
    selected_date,
    status,
    start_time,
    end_time,
    reason
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO employee_availability (
                employee_id,
                availability_date,
                availability_status,
                start_time,
                end_time,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, availability_date)
            DO UPDATE SET
                availability_status = excluded.availability_status,
                start_time = excluded.start_time,
                end_time = excluded.end_time,
                reason = excluded.reason
        """, (
            employee_id,
            selected_date.isoformat(),
            status,
            start_time,
            end_time,
            reason
        ))


def get_availability_records():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                e.employee_code AS 'Employee Code',
                e.full_name AS Employee,
                a.availability_date AS Date,
                a.availability_status AS Status,
                a.start_time AS 'Start Time',
                a.end_time AS 'End Time',
                a.reason AS Reason
            FROM employee_availability a
            JOIN employees e ON e.id = a.employee_id
            ORDER BY a.availability_date DESC
        """, connection)


# ============================================================
# USER INTERFACE
# ============================================================

def render_working_rules_management():

    st.title("Working Rules & Calendar Management")

    st.write(
        "Configure process operating rules, public holidays, "
        "employee weekly offs and employee availability."
    )

    processes = get_active_processes()
    employees = get_active_employees()

    if processes.empty:
        st.warning("Please add active brands and processes first.")
        return

    if employees.empty:
        st.warning("Please add active employees first.")
        return

    process_options = {
        f"{row['brand_name']} - {row['process_name']}": int(row["id"])
        for _, row in processes.iterrows()
    }

    employee_options = {
        f"{row['employee_code']} - {row['full_name']}": int(row["id"])
        for _, row in employees.iterrows()
    }

    tab1, tab2, tab3, tab4 = st.tabs([
        "Process Operating Rules",
        "Process Calendar & Holidays",
        "Employee Weekly Offs",
        "Employee Availability"
    ])

    # ========================================================
    # TAB 1: PROCESS OPERATING RULES
    # ========================================================

    with tab1:

        st.subheader("Configure Process Operating Rules")

        selected_process = st.selectbox(
            "Select Brand and Process",
            list(process_options.keys()),
            key="rule_process"
        )

        process_id = process_options[selected_process]
        current = processes[processes["id"] == process_id].iloc[0]

        operating_options = {
            "Every day (including Sundays and holidays)": "all_days",
            "Daily except public holidays": "except_holidays",
            "Sundays and public holidays off": "sunday_holiday_off",
            "Monday to Saturday": "monday_saturday",
            "Monday to Friday": "monday_friday",
            "Custom calendar": "custom"
        }

        current_rule = str(current["operating_rule"])
        rule_labels = list(operating_options.keys())
        rule_values = list(operating_options.values())

        default_index = (
            rule_values.index(current_rule)
            if current_rule in rule_values else 1
        )

        selected_rule_label = st.selectbox(
            "Operating Calendar",
            rule_labels,
            index=default_index
        )

        minimum_staff = st.number_input(
            "Default Minimum Staff Required",
            min_value=1,
            max_value=100,
            value=max(1, int(current["minimum_staff"] or 1))
        )

        if st.button("Save Process Rule", type="primary"):

            save_process_rule(
                process_id,
                minimum_staff,
                operating_options[selected_rule_label]
            )

            regenerated, messages = regenerate_all_existing_rosters()

            show_regeneration_result(regenerated, messages)

        st.info(
            "Changing a process rule can affect all existing roster months. "
            "Specific dates and holidays can be configured in the Process Calendar tab."
        )

    # ========================================================
    # TAB 2: PROCESS CALENDAR AND HOLIDAYS
    # ========================================================

    with tab2:

        st.subheader("Configure Process Calendar")

        calendar_process = st.selectbox(
            "Select Process",
            list(process_options.keys()),
            key="calendar_process"
        )

        calendar_process_id = process_options[calendar_process]

        selected_date = st.date_input(
            "Select Calendar Date",
            value=date.today(),
            key="calendar_date"
        )

        operating_status = st.radio(
            "Process Status",
            ["Operating", "Closed"],
            horizontal=True
        )

        calendar_minimum = st.number_input(
            "Minimum Staff for This Date (0 = use default)",
            min_value=0,
            max_value=100,
            value=0
        )

        holiday_name = st.text_input(
            "Holiday Name (optional)",
            placeholder="Example: Diwali"
        )

        notes = st.text_area(
            "Additional Notes (optional)"
        )

        if st.button("Save Calendar Date", type="primary"):

            save_calendar_date(
                calendar_process_id,
                selected_date,
                1 if operating_status == "Operating" else 0,
                calendar_minimum if calendar_minimum > 0 else None,
                holiday_name.strip(),
                notes.strip()
            )

            regenerated, messages = regenerate_rosters_for_date(
                selected_date
            )

            show_regeneration_result(regenerated, messages)

        st.divider()
        st.subheader("Existing Calendar Records")

        records = get_calendar_records(calendar_process_id)

        if records.empty:
            st.info("No special calendar dates configured yet.")

        else:
            st.dataframe(
                records,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Calendar CSV",
                data=records.to_csv(index=False).encode("utf-8"),
                file_name="process_calendar.csv",
                mime="text/csv"
            )

    # ========================================================
    # TAB 3: EMPLOYEE WEEKLY OFFS
    # ========================================================

    with tab3:

        st.subheader("Configure Employee Weekly Offs")

        selected_employee = st.selectbox(
            "Select Employee",
            list(employee_options.keys()),
            key="weekly_employee"
        )

        weekly_employee_id = employee_options[selected_employee]

        day_options = {
            "Monday": 0,
            "Tuesday": 1,
            "Wednesday": 2,
            "Thursday": 3,
            "Friday": 4,
            "Saturday": 5,
            "Sunday": 6
        }

        selected_days = st.multiselect(
            "Select Weekly Off Day(s)",
            list(day_options.keys()),
            default=["Sunday"]
        )

        effective_from = st.date_input(
            "Effective From",
            value=date(2027, 1, 1),
            key="weekly_effective_from"
        )

        if st.button("Save Weekly Off Rules", type="primary"):

            if not selected_days:
                st.error("Please select at least one weekly-off day.")

            else:
                save_weekly_off(
                    weekly_employee_id,
                    [day_options[day] for day in selected_days],
                    effective_from
                )

                regenerated, messages = regenerate_rosters_from_date(
                    effective_from
                )

                show_regeneration_result(regenerated, messages)

        st.divider()
        st.subheader("Current Weekly Off Rules")

        weekly_records = get_weekly_off_records()

        if weekly_records.empty:
            st.info("No weekly off rules configured yet.")

        else:
            st.dataframe(
                weekly_records,
                use_container_width=True,
                hide_index=True
            )

    # ========================================================
    # TAB 4: EMPLOYEE AVAILABILITY
    # ========================================================

    with tab4:

        st.subheader("Record Employee Availability")

        availability_employee = st.selectbox(
            "Select Employee",
            list(employee_options.keys()),
            key="availability_employee"
        )

        availability_employee_id = employee_options[availability_employee]

        availability_date = st.date_input(
            "Availability Date",
            value=date.today(),
            key="availability_date"
        )

        availability_status = st.selectbox(
            "Availability Status",
            ["available", "unavailable", "partial"]
        )

        col1, col2 = st.columns(2)

        with col1:
            start_time = st.time_input(
                "Available From",
                value=None
            )

        with col2:
            end_time = st.time_input(
                "Available Until",
                value=None
            )

        availability_reason = st.text_input(
            "Reason",
            placeholder="Example: Personal appointment"
        )

        if st.button("Save Availability", type="primary"):

            if (
                availability_status == "partial"
                and (
                    start_time is None
                    or end_time is None
                    or start_time >= end_time
                )
            ):
                st.error(
                    "Please enter a valid partial availability time range."
                )

            else:

                save_availability(
                    availability_employee_id,
                    availability_date,
                    availability_status,
                    start_time.strftime("%H:%M") if start_time else None,
                    end_time.strftime("%H:%M") if end_time else None,
                    availability_reason.strip()
                )

                regenerated, messages = regenerate_rosters_for_date(
                    availability_date
                )

                show_regeneration_result(regenerated, messages)

        st.divider()
        st.subheader("Employee Availability Records")

        availability_records = get_availability_records()

        if availability_records.empty:
            st.info("No employee availability records found.")

        else:
            st.dataframe(
                availability_records,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Availability CSV",
                data=availability_records.to_csv(index=False).encode("utf-8"),
                file_name="employee_availability.csv",
                mime="text/csv"
            )
