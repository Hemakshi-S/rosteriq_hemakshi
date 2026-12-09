import calendar
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from modules.database import get_connection


WORKDAY_START = "09:00"

FULL_TIME_TASK_HOURS = 4
PART_TIME_TASK_HOURS = 3

FULL_TIME_DAILY_CAPACITY = 8
PART_TIME_DAILY_CAPACITY = 6

MAX_TASKS_PER_EMPLOYEE_PER_DAY = 2


# ============================================================
# DATABASE HELPERS
# ============================================================

def fetch_all(query, params=()):
    with get_connection() as connection:
        return connection.execute(query, params).fetchall()


# ============================================================
# EMPLOYEE AND PROCESS DATA
# ============================================================

def get_active_employees():
    return fetch_all("""
        SELECT
            id,
            employee_code,
            full_name,
            pod_id,
            daily_capacity,
            employment_type,
            is_active
        FROM employees
        WHERE is_active = 1
        ORDER BY full_name
    """)


def get_active_processes():
    return fetch_all("""
        SELECT
            p.id AS process_id,
            p.process_name,
            p.brand_id,
            b.brand_name,
            p.minimum_staff,
            p.duration_hours,
            p.operating_rule
        FROM processes p
        JOIN brands b ON p.brand_id = b.id
        WHERE p.is_active = 1
          AND b.is_active = 1
        ORDER BY b.brand_name, p.process_name
    """)


def get_assignments():
    return fetch_all("""
        SELECT
            ea.employee_id,
            ea.brand_id,
            ea.process_id,
            ea.shift_id,
            ea.assignment_type,
            ea.effective_from,
            ea.effective_to,
            e.full_name,
            s.start_time AS shift_start,
            s.end_time AS shift_end,
            s.duration_hours AS shift_duration
        FROM employee_assignments ea
        JOIN employees e ON ea.employee_id = e.id
        LEFT JOIN shifts s ON ea.shift_id = s.id
        WHERE ea.is_active = 1
          AND e.is_active = 1
        ORDER BY
            CASE
                WHEN LOWER(ea.assignment_type) = 'primary'
                THEN 0
                ELSE 1
            END
    """)


# ============================================================
# EMPLOYEE WORKING RULES
# ============================================================

def is_part_time(employee):
    employment_type = str(
        employee["employment_type"] or ""
    ).lower().replace("-", "").replace(" ", "")

    return "part" in employment_type


def get_employee_task_hours(employee):
    if is_part_time(employee):
        return PART_TIME_TASK_HOURS
    return FULL_TIME_TASK_HOURS


def get_employee_daily_capacity(employee):
    if is_part_time(employee):
        return PART_TIME_DAILY_CAPACITY
    return FULL_TIME_DAILY_CAPACITY


# ============================================================
# DATE AND TIME HELPERS
# ============================================================

def time_to_minutes(value):
    parsed = datetime.strptime(str(value), "%H:%M")
    return parsed.hour * 60 + parsed.minute


def minutes_to_time(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def assignment_is_effective(assignment, current_date):

    if assignment["effective_from"]:
        if current_date < date.fromisoformat(
            assignment["effective_from"]
        ):
            return False

    if assignment["effective_to"]:
        if current_date > date.fromisoformat(
            assignment["effective_to"]
        ):
            return False

    return True


# ============================================================
# WEEKLY OFFS
# ============================================================

def get_weekly_offs(start_date, end_date):

    rows = fetch_all("""
        SELECT
            employee_id,
            day_of_week,
            effective_from,
            effective_to
        FROM weekly_off_rules
        WHERE is_active = 1
    """)

    result = {}

    for row in rows:
        employee_id = row["employee_id"]

        for offset in range(
            (end_date - start_date).days + 1
        ):
            current = start_date + timedelta(days=offset)

            if row["effective_from"]:
                if current < date.fromisoformat(
                    row["effective_from"]
                ):
                    continue

            if row["effective_to"]:
                if current > date.fromisoformat(
                    row["effective_to"]
                ):
                    continue

            if current.weekday() == row["day_of_week"]:
                result.setdefault(
                    employee_id, set()
                ).add(current.isoformat())

    return result


# ============================================================
# LEAVE, COMP-OFF AND AVAILABILITY
# ============================================================

def get_employee_unavailability(start_date, end_date):

    full_day_unavailable = {}
    partial_unavailable = {}

    availability_rows = fetch_all("""
        SELECT
            employee_id,
            availability_date,
            availability_status,
            start_time,
            end_time,
            reason
        FROM employee_availability
        WHERE availability_date BETWEEN ? AND ?
    """, (
        start_date.isoformat(),
        end_date.isoformat()
    ))

    for row in availability_rows:

        employee_id = row["employee_id"]
        date_text = row["availability_date"]

        status = str(
            row["availability_status"] or ""
        ).lower().strip()

        if status in (
            "unavailable",
            "not_available",
            "off"
        ):
            full_day_unavailable.setdefault(
                employee_id, set()
            ).add(date_text)

        elif status == "partial":

            if row["start_time"] and row["end_time"]:
                partial_unavailable.setdefault(
                    (date_text, employee_id), []
                ).append({
                    "start": time_to_minutes(
                        row["start_time"]
                    ),
                    "end": time_to_minutes(
                        row["end_time"]
                    ),
                    "reason": (
                        row["reason"]
                        or "Partial unavailability"
                    )
                })
            else:
                full_day_unavailable.setdefault(
                    employee_id, set()
                ).add(date_text)

    leave_rows = fetch_all("""
        SELECT employee_id, start_date, end_date
        FROM leave_requests
        WHERE LOWER(status) = 'approved'
          AND start_date <= ?
          AND end_date >= ?
    """, (
        end_date.isoformat(),
        start_date.isoformat()
    ))

    for row in leave_rows:

        current = max(
            start_date,
            date.fromisoformat(row["start_date"])
        )

        last = min(
            end_date,
            date.fromisoformat(row["end_date"])
        )

        while current <= last:
            full_day_unavailable.setdefault(
                row["employee_id"], set()
            ).add(current.isoformat())

            current += timedelta(days=1)

    comp_rows = fetch_all("""
        SELECT employee_id, comp_off_date
        FROM comp_off_requests
        WHERE LOWER(status) = 'approved'
          AND comp_off_date BETWEEN ? AND ?
    """, (
        start_date.isoformat(),
        end_date.isoformat()
    ))

    for row in comp_rows:
        full_day_unavailable.setdefault(
            row["employee_id"], set()
        ).add(row["comp_off_date"])

    return full_day_unavailable, partial_unavailable


# ============================================================
# PROCESS CALENDAR
# ============================================================

def get_process_calendar(start_date, end_date):

    rows = fetch_all("""
        SELECT
            process_id,
            calendar_date,
            is_operating,
            minimum_staff,
            holiday_name
        FROM process_calendar
        WHERE calendar_date BETWEEN ? AND ?
    """, (
        start_date.isoformat(),
        end_date.isoformat()
    ))

    return {
        (
            row["process_id"],
            row["calendar_date"]
        ): row
        for row in rows
    }


def process_operates(process, current_date, calendar_record):

    if calendar_record is not None:
        return bool(calendar_record["is_operating"])

    rule = str(
        process["operating_rule"] or "daily"
    ).lower().strip()

    rule = rule.replace("-", "_").replace(" ", "_")
    weekday = current_date.weekday()

    if rule in ("daily", "all_days", "everyday"):
        return True

    if rule == "except_holidays":
        return True

    if rule in (
        "sunday_holiday_off",
        "monday_saturday"
    ):
        return weekday != 6

    if rule in (
        "monday_friday",
        "weekdays",
        "weekday"
    ):
        return weekday < 5

    if rule in ("weekends", "weekend"):
        return weekday >= 5

    if rule == "custom":
        return False

    if "sunday" in rule and "off" in rule:
        return weekday != 6

    if "weekday" in rule:
        return weekday < 5

    if "weekend" in rule:
        return weekday >= 5

    return True


# ============================================================
# EMPLOYEE SLOT ALLOCATION
# ============================================================

def find_available_slot(
    employee_id,
    duration_hours,
    employee,
    assignment,
    date_text,
    daily_schedule,
    partial_unavailable
):

    duration = int(round(duration_hours * 60))
    capacity = get_employee_daily_capacity(employee)

    if duration <= 0 or capacity <= 0:
        return None

    key = (date_text, employee_id)
    existing = list(daily_schedule.get(key, []))

    if len(existing) >= MAX_TASKS_PER_EMPLOYEE_PER_DAY:
        return None

    existing_hours = sum(
        item["duration"] for item in existing
    )

    if existing_hours + duration > capacity * 60:
        return None

    shift_start = (
        assignment["shift_start"] or WORKDAY_START
    )

    day_start = time_to_minutes(shift_start)

    if assignment["shift_end"]:
        day_end = time_to_minutes(
            assignment["shift_end"]
        )
    else:
        day_end = day_start + capacity * 60

    day_end = min(
        day_end,
        day_start + capacity * 60
    )

    if day_end <= day_start:
        return None

    blocked = list(partial_unavailable)

    intervals = sorted(
        existing + blocked,
        key=lambda item: item["start"]
    )

    current_start = day_start

    for interval in intervals:

        if current_start + duration <= interval["start"]:
            break

        if current_start < interval["end"]:
            current_start = interval["end"]

    if current_start + duration > day_end:
        return None

    return {
        "start": current_start,
        "end": current_start + duration,
        "start_time": minutes_to_time(current_start),
        "end_time": minutes_to_time(
            current_start + duration
        ),
        "duration": duration
    }


def reserve_employee_slot(
    employee_id,
    slot,
    date_text,
    daily_schedule
):

    key = (date_text, employee_id)

    daily_schedule.setdefault(key, []).append({
        "start": slot["start"],
        "end": slot["end"],
        "duration": slot["duration"]
    })

    daily_schedule[key].sort(
        key=lambda item: item["start"]
    )


# ============================================================
# BACKUP PRIORITY
# ============================================================

def get_candidate_priority(assignment, backup_brands):

    assignment_type = str(
        assignment["assignment_type"] or ""
    ).lower().strip()

    if assignment_type == "primary":
        return 0

    if assignment_type == "backup":

        brand_count = len(
            backup_brands.get(
                assignment["employee_id"], set()
            )
        )

        if brand_count <= 1:
            return 1

        return 2

    return 3


# ============================================================
# MONTHLY ROSTER GENERATION
# ============================================================

def generate_monthly_roster(month, year):

    start_date = date(year, month, 1)

    last_day = calendar.monthrange(
        year, month
    )[1]

    end_date = date(year, month, last_day)

    employees = get_active_employees()
    processes = get_active_processes()
    assignments = get_assignments()

    if not employees:
        return False, "No active employees found.", None, []

    if not processes:
        return False, "No active processes found.", None, []

    if not assignments:
        return (
            False,
            "No active employee assignments found.",
            None,
            []
        )

    weekly_offs = get_weekly_offs(
        start_date, end_date
    )

    full_day_unavailable, partial_unavailable = (
        get_employee_unavailability(
            start_date, end_date
        )
    )

    process_calendar = get_process_calendar(
        start_date, end_date
    )

    employee_map = {
        employee["id"]: employee
        for employee in employees
    }

    process_assignments = {}
    backup_brands_by_employee = {}

    for assignment in assignments:

        process_assignments.setdefault(
            assignment["process_id"], []
        ).append(assignment)

        if str(
            assignment["assignment_type"]
        ).lower().strip() == "backup":

            backup_brands_by_employee.setdefault(
                assignment["employee_id"], set()
            ).add(assignment["brand_id"])

    roster_rows = []
    shortages = []

    monthly_workload = {
        employee["id"]: 0
        for employee in employees
    }

    for day_number in range(1, last_day + 1):

        current_date = date(
            year, month, day_number
        )

        date_text = current_date.isoformat()

        daily_schedule = {}
        daily_processes = []

        for process in processes:

            process_id = process["process_id"]

            calendar_record = process_calendar.get(
                (process_id, date_text)
            )

            if not process_operates(
                process,
                current_date,
                calendar_record
            ):
                continue

            minimum_staff = (
                calendar_record["minimum_staff"]
                if calendar_record
                and calendar_record["minimum_staff"] is not None
                else process["minimum_staff"]
            )

            minimum_staff = max(
                0, int(minimum_staff or 0)
            )

            if minimum_staff == 0:
                continue

            daily_processes.append({
                "process": process,
                "minimum_staff": minimum_staff
            })

        daily_processes.sort(
            key=lambda item: (
                sum(
                    1 for assignment in process_assignments.get(
                        item["process"]["process_id"], []
                    )
                    if assignment["employee_id"] in employee_map
                    and assignment_is_effective(
                        assignment, current_date
                    )
                ),
                -item["minimum_staff"]
            )
        )

        for item in daily_processes:

            process = item["process"]
            process_id = process["process_id"]
            minimum_staff = item["minimum_staff"]

            all_assigned = [
                assignment
                for assignment in process_assignments.get(
                    process_id, []
                )
                if assignment["employee_id"] in employee_map
                and assignment_is_effective(
                    assignment, current_date
                )
            ]

            candidates = sorted(
                all_assigned,
                key=lambda assignment: (
                    get_candidate_priority(
                        assignment,
                        backup_brands_by_employee
                    ),
                    monthly_workload.get(
                        assignment["employee_id"], 0
                    )
                )
            )

            selected = []
            considered = set()

            primary_selected = 0
            dedicated_backup_selected = 0
            floating_backup_selected = 0

            for assignment in candidates:

                employee_id = assignment["employee_id"]

                if employee_id in considered:
                    continue

                considered.add(employee_id)

                if date_text in weekly_offs.get(
                    employee_id, set()
                ):
                    continue

                if date_text in full_day_unavailable.get(
                    employee_id, set()
                ):
                    continue

                employee = employee_map[employee_id]

                task_hours = get_employee_task_hours(
                    employee
                )

                partial_blocks = partial_unavailable.get(
                    (date_text, employee_id), []
                )

                slot = find_available_slot(
                    employee_id,
                    task_hours,
                    employee,
                    assignment,
                    date_text,
                    daily_schedule,
                    partial_blocks
                )

                if slot is None:
                    continue

                assignment_type = str(
                    assignment["assignment_type"] or ""
                ).lower().strip()

                if assignment_type == "backup":

                    if len(selected) >= minimum_staff:
                        break

                    priority = get_candidate_priority(
                        assignment,
                        backup_brands_by_employee
                    )

                    if priority == 1:
                        dedicated_backup_selected += 1
                    elif priority == 2:
                        floating_backup_selected += 1

                else:
                    primary_selected += 1

                selected.append({
                    "assignment": assignment,
                    "employee": employee,
                    "slot": slot
                })

                if len(selected) >= minimum_staff:
                    break

            for selected_item in selected:

                assignment = selected_item["assignment"]
                employee = selected_item["employee"]
                slot = selected_item["slot"]
                employee_id = assignment["employee_id"]

                reserve_employee_slot(
                    employee_id,
                    slot,
                    date_text,
                    daily_schedule
                )

                assignment_type = str(
                    assignment["assignment_type"]
                ).lower().strip()

                roster_rows.append((
                    employee_id,
                    process["brand_id"],
                    process_id,
                    assignment["shift_id"],
                    date_text,
                    slot["start_time"],
                    slot["end_time"],
                    slot["duration"] / 60,
                    "work",
                    0,
                    (
                        "Automatically generated: "
                        + assignment_type
                        + " | "
                        + str(slot["duration"] / 60)
                        + " hours"
                    )
                ))

                monthly_workload[employee_id] += (
                    slot["duration"] / 60
                )

            if len(selected) < minimum_staff:

                shortage = minimum_staff - len(selected)

                if not all_assigned:
                    reason = (
                        "No employee is assigned to this process."
                    )
                else:
                    reason = (
                        "Not enough eligible employees after "
                        "checking availability, shifts, task "
                        "limits and daily capacity."
                    )

                shortages.append({
                    "Date": date_text,
                    "Brand": process["brand_name"],
                    "Process": process["process_name"],
                    "Required Staff": minimum_staff,
                    "Assigned Staff": len(selected),
                    "Shortage": shortage,
                    "Primary Assigned": primary_selected,
                    "Dedicated Backups Used": (
                        dedicated_backup_selected
                    ),
                    "Floating Backups Used": (
                        floating_backup_selected
                    ),
                    "Reason": reason
                })

    # Save a new roster version without deleting old versions.
    with get_connection() as connection:

        existing = connection.execute("""
            SELECT COALESCE(MAX(version), 0)
            FROM roster_periods
            WHERE month = ? AND year = ?
        """, (month, year)).fetchone()[0]

        version = existing + 1

        cursor = connection.execute("""
            INSERT INTO roster_periods (
                month,
                year,
                version,
                status,
                generated_by,
                notes
            )
            VALUES (
                ?, ?, ?, 'generated', 'Admin', ?
            )
        """, (
            month,
            year,
            version,
            (
                "Primary-first scheduling; dedicated and "
                "floating backups used only for required "
                "coverage. Full-time 4h tasks and "
                "part-time 3h tasks."
            )
        ))

        roster_period_id = cursor.lastrowid

        if roster_rows:
            connection.executemany("""
                INSERT INTO roster_entries (
                    roster_period_id,
                    employee_id,
                    brand_id,
                    process_id,
                    shift_id,
                    roster_date,
                    start_time,
                    end_time,
                    duration_hours,
                    status,
                    is_manual_edit,
                    notes
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, [
                (roster_period_id, *row)
                for row in roster_rows
            ])

    return (
        True,
        f"Roster version {version} generated successfully.",
        roster_period_id,
        shortages
    )


# ============================================================
# FETCH GENERATED ROSTER
# ============================================================

def get_roster_entries(roster_period_id):

    with get_connection() as connection:

        return pd.read_sql_query("""
            SELECT
                r.roster_date AS 'Date',
                e.employee_code AS 'Employee Code',
                e.full_name AS 'Employee',
                e.employment_type AS 'Employment Type',
                b.brand_name AS 'Brand',
                p.process_name AS 'Process',
                r.start_time AS 'Start Time',
                r.end_time AS 'End Time',
                r.duration_hours AS 'Duration (Hours)',
                r.status AS 'Status',
                r.notes AS 'Notes'
            FROM roster_entries r
            LEFT JOIN employees e
                ON r.employee_id = e.id
            LEFT JOIN brands b
                ON r.brand_id = b.id
            LEFT JOIN processes p
                ON r.process_id = p.id
            WHERE r.roster_period_id = ?
            ORDER BY
                r.roster_date,
                e.full_name,
                r.start_time
        """, connection, params=(roster_period_id,))


def get_latest_roster_period(current_date):

    with get_connection() as connection:

        return connection.execute("""
            SELECT id, version, status
            FROM roster_periods
            WHERE month = ? AND year = ?
            ORDER BY version DESC
            LIMIT 1
        """, (
            current_date.month,
            current_date.year
        )).fetchone()


# ============================================================
# ONE-DAY EMPLOYEE DEBUGGING
# ============================================================

def get_debug_data(date_text, process_id):

    current_date = date.fromisoformat(date_text)

    employees = get_active_employees()
    assignments = get_assignments()
    processes = get_active_processes()

    employee_map = {
        employee["id"]: employee
        for employee in employees
    }

    process = next(
        (
            item for item in processes
            if item["process_id"] == process_id
        ),
        None
    )

    if not process:
        return pd.DataFrame(), "Process not found."

    assigned = [
        assignment
        for assignment in assignments
        if assignment["process_id"] == process_id
        and assignment["employee_id"] in employee_map
        and assignment_is_effective(
            assignment, current_date
        )
    ]

    if not assigned:
        return (
            pd.DataFrame(),
            "No active employees are assigned to this process."
        )

    weekly_offs = get_weekly_offs(
        current_date, current_date
    )

    full_day_unavailable, partial_unavailable = (
        get_employee_unavailability(
            current_date, current_date
        )
    )

    roster_period = get_latest_roster_period(
        current_date
    )

    actual_entries = []

    if roster_period:

        with get_connection() as connection:

            actual_entries = connection.execute("""
                SELECT
                    r.employee_id,
                    r.start_time,
                    r.end_time,
                    r.duration_hours,
                    r.status,
                    b.brand_name,
                    p.process_name
                FROM roster_entries r
                LEFT JOIN brands b
                    ON r.brand_id = b.id
                LEFT JOIN processes p
                    ON r.process_id = p.id
                WHERE r.roster_period_id = ?
                  AND r.roster_date = ?
                  AND LOWER(r.status) = 'work'
                ORDER BY r.start_time
            """, (
                roster_period["id"],
                date_text
            )).fetchall()

    employee_schedule = {}

    for entry in actual_entries:
        employee_schedule.setdefault(
            entry["employee_id"], []
        ).append(entry)

    diagnostics = []
    seen_employees = set()

    for assignment in assigned:

        employee_id = assignment["employee_id"]

        if employee_id in seen_employees:
            continue

        seen_employees.add(employee_id)

        employee = employee_map[employee_id]

        on_weekly_off = (
            date_text in weekly_offs.get(
                employee_id, set()
            )
        )

        on_leave = (
            date_text in full_day_unavailable.get(
                employee_id, set()
            )
        )

        partial = partial_unavailable.get(
            (date_text, employee_id), []
        )

        employee_entries = employee_schedule.get(
            employee_id, []
        )

        assigned_hours = sum(
            float(entry["duration_hours"] or 0)
            for entry in employee_entries
        )

        capacity = get_employee_daily_capacity(employee)
        task_hours = get_employee_task_hours(employee)

        scheduled_tasks = [
            (
                f"{entry['brand_name']} - "
                f"{entry['process_name']} "
                f"({entry['start_time']}-"
                f"{entry['end_time']}, "
                f"{entry['duration_hours']}h)"
            )
            for entry in employee_entries
        ]

        if on_weekly_off:
            employee_status = "Weekly Off"
        elif on_leave:
            employee_status = "Leave / Unavailable"
        elif assigned_hours >= capacity:
            employee_status = "Daily Capacity Full"
        elif employee_entries:
            employee_status = "Scheduled"
        else:
            employee_status = "Available"

        diagnostics.append({
            "Employee": employee["full_name"],
            "Employee Code": employee["employee_code"],
            "Employment Type": employee["employment_type"],
            "Assignment Type": assignment["assignment_type"],
            "Status": employee_status,
            "Weekly Off": on_weekly_off,
            "On Leave / Unavailable": on_leave,
            "Assigned Hours": round(assigned_hours, 2),
            "Daily Capacity": capacity,
            "Task Duration": task_hours,
            "Task Count": len(employee_entries),
            "Remaining Hours": round(
                max(0, capacity - assigned_hours), 2
            ),
            "Shift Start": (
                assignment["shift_start"] or WORKDAY_START
            ),
            "Shift End": (
                assignment["shift_end"] or "Capacity-based"
            ),
            "Scheduled Tasks": (
                " | ".join(scheduled_tasks)
                if scheduled_tasks
                else "No tasks in generated roster"
            ),
            "Partial Unavailability": (
                str(partial) if partial else "None"
            )
        })

    if roster_period:
        message = (
            f"Actual schedule loaded from roster "
            f"version {roster_period['version']}."
        )
    else:
        message = (
            "No generated roster exists for this month. "
            "Generate the monthly roster first."
        )

    return pd.DataFrame(diagnostics), message


# ============================================================
# STREAMLIT PAGE
# ============================================================

def render_roster_generator():

    # No custom CSS or chart styling.
    # Uses the normal Streamlit appearance.

    st.title("Monthly Roster Generation")

    st.caption(
        "Generate, review and analyse monthly employee schedules."
    )

    st.subheader("Employee Working Rules")

    st.write(
        "Full-time employees: two tasks of four hours each. "
        "Part-time employees: two tasks of three hours each. "
        "Primary employees are scheduled first, followed by "
        "dedicated backups and then floating backups only "
        "when additional coverage is required."
    )

    col1, col2 = st.columns(2)

    with col1:
        selected_month = st.selectbox(
            "Select Month",
            list(range(1, 13)),
            index=0,
            format_func=lambda value: calendar.month_name[value]
        )

    with col2:
        selected_year = st.selectbox(
            "Select Year",
            [2026, 2027, 2028],
            index=1
        )

    if st.button(
        "Generate Monthly Roster",
        type="primary",
        use_container_width=True
    ):

        try:
            with st.spinner("Generating roster..."):

                success, message, roster_id, conflicts = (
                    generate_monthly_roster(
                        selected_month,
                        selected_year
                    )
                )

            if success:
                st.success(message)

                st.session_state[
                    "generated_roster_id"
                ] = roster_id

                st.session_state[
                    "roster_conflicts"
                ] = conflicts

            else:
                st.error(message)

        except Exception as error:
            st.error(
                f"Roster generation failed: {error}"
            )

    if "generated_roster_id" in st.session_state:

        roster_id = st.session_state[
            "generated_roster_id"
        ]

        st.divider()
        st.subheader("Generated Monthly Roster")

        roster_df = get_roster_entries(roster_id)

        if not roster_df.empty:

            total_entries = len(roster_df)

            total_hours = float(
                roster_df["Duration (Hours)"].sum()
            )

            employees_scheduled = (
                roster_df["Employee Code"].nunique()
            )

            metric1, metric2, metric3 = st.columns(3)

            metric1.metric(
                "Total Scheduled Tasks",
                f"{total_entries:,}"
            )

            metric2.metric(
                "Employees Scheduled",
                f"{employees_scheduled:,}"
            )

            metric3.metric(
                "Total Scheduled Hours",
                f"{total_hours:,.1f} hrs"
            )

            st.dataframe(
                roster_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Roster CSV",
                data=roster_df.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="monthly_roster.csv",
                mime="text/csv"
            )

            st.divider()
            st.subheader("Daily Employee Workload")

            workload_df = (
                roster_df.groupby(
                    [
                        "Date",
                        "Employee",
                        "Employee Code",
                        "Employment Type"
                    ],
                    as_index=False
                )
                .agg(
                    **{
                        "Total Hours": (
                            "Duration (Hours)", "sum"
                        ),
                        "Tasks": (
                            "Duration (Hours)", "count"
                        )
                    }
                )
            )

            workload_df["Daily Capacity"] = (
                workload_df["Employment Type"].apply(
                    lambda value:
                    PART_TIME_DAILY_CAPACITY
                    if "part" in str(value).lower()
                    else FULL_TIME_DAILY_CAPACITY
                )
            )

            workload_df["Capacity Exceeded"] = (
                workload_df["Total Hours"]
                > workload_df["Daily Capacity"]
            )

            workload_df["More Than 2 Tasks"] = (
                workload_df["Tasks"]
                > MAX_TASKS_PER_EMPLOYEE_PER_DAY
            )

            st.dataframe(
                workload_df,
                use_container_width=True,
                hide_index=True
            )

            violations = workload_df[
                workload_df["Capacity Exceeded"]
                | workload_df["More Than 2 Tasks"]
            ]

            if not violations.empty:
                st.error(
                    "Daily workload violations detected."
                )

                st.dataframe(
                    violations,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.success(
                    "All scheduled employees are within "
                    "their daily capacity and task limits."
                )

        else:
            st.warning(
                "No employee roster entries were generated."
            )

        st.divider()
        st.subheader("Coverage and Shortage Report")

        conflicts = st.session_state.get(
            "roster_conflicts", []
        )

        if conflicts:

            st.warning(
                f"{len(conflicts)} process-date coverage "
                "shortages found."
            )

            conflict_df = pd.DataFrame(conflicts)

            st.dataframe(
                conflict_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Conflict Report CSV",
                data=conflict_df.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="roster_conflict_report.csv",
                mime="text/csv"
            )

        else:
            st.success(
                "All scheduled process-days meet minimum staffing."
            )

    # ========================================================
    # ONE-DAY DEBUGGING
    # ========================================================

    st.divider()
    st.subheader("One-Day Employee Debugging")

    st.caption(
        "Check actual employee hours, task counts, "
        "assignments and availability for one date."
    )

    debug_col1, debug_col2 = st.columns(2)

    with debug_col1:
        debug_date = st.date_input(
            "Debug Date",
            value=date(
                selected_year,
                selected_month,
                1
            ),
            key="roster_debug_date"
        )

    processes = get_active_processes()

    with debug_col2:

        process_options = {
            (
                f"{process['brand_name']} - "
                f"{process['process_name']}"
            ): process["process_id"]
            for process in processes
        }

        if process_options:
            selected_process_label = st.selectbox(
                "Debug Process",
                list(process_options.keys()),
                key="roster_debug_process"
            )
        else:
            selected_process_label = None

    if st.button(
        "Inspect Employee Status",
        type="primary"
    ):

        if not selected_process_label:
            st.warning(
                "No active processes available."
            )
        else:

            debug_df, debug_message = get_debug_data(
                debug_date.isoformat(),
                process_options[selected_process_label]
            )

            st.info(debug_message)

            if debug_df.empty:
                st.warning(
                    "No active employee assignments found."
                )
            else:

                st.dataframe(
                    debug_df,
                    use_container_width=True,
                    hide_index=True
                )

                st.download_button(
                    "Download Employee Debug CSV",
                    data=debug_df.to_csv(
                        index=False
                    ).encode("utf-8"),
                    file_name="one_day_employee_debug.csv",
                    mime="text/csv"
                )

                st.success(
                    "Employee schedule debugging completed."
                )