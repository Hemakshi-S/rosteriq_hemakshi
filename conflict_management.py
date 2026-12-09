import calendar
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from modules.database import get_connection


WORKDAY_START = "09:00"
WORK_STATUSES = {"work", "working", "scheduled"}


# ============================================================
# DATABASE HELPER
# ============================================================

def fetch_all(query, params=()):
    with get_connection() as connection:
        return connection.execute(query, params).fetchall()


# ============================================================
# FETCH LATEST ROSTER
# ============================================================

def get_latest_roster():
    return fetch_all("""
        SELECT id, month, year, version, status
        FROM roster_periods
        ORDER BY year DESC, month DESC, version DESC
        LIMIT 1
    """)


# ============================================================
# FETCH ROSTER ENTRIES
# ============================================================

def get_roster_data(roster_id):
    return fetch_all("""
        SELECT
            r.id AS roster_entry_id,
            r.employee_id,
            r.brand_id,
            r.process_id,
            r.roster_date,
            r.start_time,
            r.end_time,
            r.duration_hours,
            r.status,
            e.employee_code,
            e.full_name,
            e.daily_capacity,
            b.brand_name,
            p.process_name,
            p.minimum_staff,
            p.duration_hours AS process_duration
        FROM roster_entries r
        LEFT JOIN employees e ON r.employee_id = e.id
        LEFT JOIN brands b ON r.brand_id = b.id
        LEFT JOIN processes p ON r.process_id = p.id
        WHERE r.roster_period_id = ?
        ORDER BY r.roster_date, r.start_time
    """, (roster_id,))


# ============================================================
# FETCH ACTIVE PROCESSES
# ============================================================

def get_active_processes():
    return fetch_all("""
        SELECT
            p.id,
            p.brand_id,
            p.process_name,
            p.minimum_staff,
            p.duration_hours,
            p.operating_rule,
            b.brand_name
        FROM processes p
        JOIN brands b ON b.id = p.brand_id
        WHERE p.is_active = 1
          AND b.is_active = 1
        ORDER BY b.brand_name, p.process_name
    """)


# ============================================================
# FETCH PROCESS CALENDAR
# ============================================================

def get_process_calendar(start_date, end_date):
    return fetch_all("""
        SELECT
            process_id,
            calendar_date,
            is_operating,
            minimum_staff,
            holiday_name
        FROM process_calendar
        WHERE calendar_date BETWEEN ? AND ?
    """, (start_date, end_date))


# ============================================================
# FETCH EMPLOYEE RULES
# ============================================================

def get_unavailable_employees():
    return fetch_all("""
        SELECT
            employee_id,
            availability_date,
            availability_status,
            start_time,
            end_time
        FROM employee_availability
    """)


def get_approved_leaves():
    return fetch_all("""
        SELECT employee_id, start_date, end_date
        FROM leave_requests
        WHERE LOWER(status) = 'approved'
    """)


def get_approved_comp_offs():
    return fetch_all("""
        SELECT employee_id, comp_off_date
        FROM comp_off_requests
        WHERE LOWER(status) = 'approved'
    """)


def get_weekly_off_rules():
    return fetch_all("""
        SELECT
            employee_id,
            day_of_week,
            effective_from,
            effective_to
        FROM weekly_off_rules
        WHERE is_active = 1
    """)


def get_active_assignments():
    return fetch_all("""
        SELECT
            employee_id,
            brand_id,
            process_id,
            assignment_type,
            effective_from,
            effective_to
        FROM employee_assignments
        WHERE is_active = 1
    """)


# ============================================================
# PROCESS OPERATING CALENDAR
# ============================================================

def process_operates(process, current_date, calendar_record):

    if calendar_record is not None:
        return bool(calendar_record["is_operating"])

    rule = str(
        process["operating_rule"] or "daily"
    ).lower().strip()

    if rule in ("all_days", "daily", "except_holidays"):
        return True

    if rule in ("sunday_holiday_off", "monday_saturday"):
        return current_date.weekday() != 6

    if rule == "monday_friday":
        return current_date.weekday() < 5

    if rule == "weekends":
        return current_date.weekday() >= 5

    if rule == "custom":
        return False

    return True


# ============================================================
# TIME HELPERS
# ============================================================

def times_overlap(start1, end1, start2, end2):

    if not all([start1, end1, start2, end2]):
        return False

    return start1 < end2 and end1 > start2


def get_duration(row):

    if row["duration_hours"] is not None:
        return float(row["duration_hours"])

    if not row["start_time"] or not row["end_time"]:
        return 0.0

    start = datetime.strptime(row["start_time"], "%H:%M")
    end = datetime.strptime(row["end_time"], "%H:%M")

    return max(
        0.0,
        (end - start).total_seconds() / 3600
    )


def is_assignment_effective(assignment, roster_date):

    if (
        assignment["effective_from"]
        and roster_date < assignment["effective_from"]
    ):
        return False

    if (
        assignment["effective_to"]
        and roster_date > assignment["effective_to"]
    ):
        return False

    return True


# ============================================================
# EMPLOYEE UNAVAILABILITY
# ============================================================

def get_employee_unavailability_reasons(
    employee_id,
    roster_date,
    start_time,
    end_time,
    unavailable,
    leaves,
    comp_offs,
    weekly_offs
):

    reasons = []

    for leave in leaves:
        if (
            leave["employee_id"] == employee_id
            and leave["start_date"] <= roster_date <= leave["end_date"]
        ):
            reasons.append("Approved Leave")

    for comp_off in comp_offs:
        if (
            comp_off["employee_id"] == employee_id
            and comp_off["comp_off_date"] == roster_date
        ):
            reasons.append("Approved Comp-Off")

    for availability in unavailable:

        if (
            availability["employee_id"] != employee_id
            or availability["availability_date"] != roster_date
        ):
            continue

        status = str(
            availability["availability_status"] or ""
        ).lower().strip()

        if status in ("unavailable", "not_available", "off"):
            reasons.append("Marked Unavailable")

        elif status == "partial":

            if times_overlap(
                start_time,
                end_time,
                availability["start_time"],
                availability["end_time"]
            ):
                reasons.append("Partial Availability")

    current_date = date.fromisoformat(roster_date)

    for rule in weekly_offs:

        if rule["employee_id"] != employee_id:
            continue

        if current_date.weekday() != int(rule["day_of_week"]):
            continue

        if (
            rule["effective_from"]
            and roster_date < rule["effective_from"]
        ):
            continue

        if (
            rule["effective_to"]
            and roster_date > rule["effective_to"]
        ):
            continue

        reasons.append("Weekly Off")

    return list(dict.fromkeys(reasons))


# ============================================================
# CONFLICT DETECTION
# ============================================================

def detect_conflicts(roster_id):

    periods = fetch_all("""
        SELECT month, year
        FROM roster_periods
        WHERE id = ?
    """, (roster_id,))

    if not periods:
        return []

    month = int(periods[0]["month"])
    year = int(periods[0]["year"])

    last_day = calendar.monthrange(year, month)[1]

    start_date = date(year, month, 1).isoformat()
    end_date = date(year, month, last_day).isoformat()

    roster = get_roster_data(roster_id)
    processes = get_active_processes()
    calendar_records = get_process_calendar(start_date, end_date)

    unavailable = get_unavailable_employees()
    leaves = get_approved_leaves()
    comp_offs = get_approved_comp_offs()
    weekly_offs = get_weekly_off_rules()
    assignments = get_active_assignments()

    conflicts = []

    calendar_lookup = {
        (row["process_id"], row["calendar_date"]): row
        for row in calendar_records
    }

    process_lookup = {
        process["id"]: process
        for process in processes
    }

    # --------------------------------------------------------
    # 1. SCHEDULING OVERLAPS
    # --------------------------------------------------------

    employee_days = {}

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        if not row["start_time"] or not row["end_time"]:
            continue

        key = (row["employee_id"], row["roster_date"])

        employee_days.setdefault(key, []).append(row)

    for key, entries in employee_days.items():

        entries = sorted(
            entries,
            key=lambda item: item["start_time"]
        )

        # Compare every potentially overlapping pair.
        for index, current in enumerate(entries):

            for previous in entries[:index]:

                if previous["end_time"] <= current["start_time"]:
                    continue

                if times_overlap(
                    previous["start_time"],
                    previous["end_time"],
                    current["start_time"],
                    current["end_time"]
                ):

                    conflicts.append({
                        "Type": "Scheduling Overlap",
                        "Date": current["roster_date"],
                        "Employee": current["full_name"],
                        "Brand": current["brand_name"],
                        "Process": current["process_name"],
                        "Details": (
                            f"{previous['start_time']}-{previous['end_time']} "
                            f"overlaps with {current['start_time']}-"
                            f"{current['end_time']}."
                        ),
                        "Severity": "High"
                    })

    # --------------------------------------------------------
    # 2. DAILY CAPACITY
    # --------------------------------------------------------

    employee_hours = {}

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        key = (row["employee_id"], row["roster_date"])

        employee_hours.setdefault(key, {
            "employee": row["full_name"],
            "capacity": float(row["daily_capacity"] or 0),
            "hours": 0.0
        })

        employee_hours[key]["hours"] += get_duration(row)

    for key, data in employee_hours.items():

        if data["hours"] > data["capacity"]:

            conflicts.append({
                "Type": "Daily Capacity Violation",
                "Date": key[1],
                "Employee": data["employee"],
                "Brand": "Multiple",
                "Process": "Multiple",
                "Details": (
                    f"Scheduled {data['hours']} hours against "
                    f"capacity of {data['capacity']} hours."
                ),
                "Severity": "High"
            })

    # --------------------------------------------------------
    # 3. APPROVED LEAVE
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        for leave in leaves:

            if (
                leave["employee_id"] == row["employee_id"]
                and leave["start_date"] <= row["roster_date"]
                <= leave["end_date"]
            ):

                conflicts.append({
                    "Type": "Approved Leave Conflict",
                    "Date": row["roster_date"],
                    "Employee": row["full_name"],
                    "Brand": row["brand_name"],
                    "Process": row["process_name"],
                    "Details": "Employee is scheduled during approved leave.",
                    "Severity": "High"
                })

    # --------------------------------------------------------
    # 4. APPROVED COMP-OFF
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        for comp_off in comp_offs:

            if (
                comp_off["employee_id"] == row["employee_id"]
                and comp_off["comp_off_date"] == row["roster_date"]
            ):

                conflicts.append({
                    "Type": "Approved Comp-Off Conflict",
                    "Date": row["roster_date"],
                    "Employee": row["full_name"],
                    "Brand": row["brand_name"],
                    "Process": row["process_name"],
                    "Details": "Employee is scheduled on an approved comp-off date.",
                    "Severity": "High"
                })

    # --------------------------------------------------------
    # 5. EMPLOYEE AVAILABILITY
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        for availability in unavailable:

            if (
                availability["employee_id"] != row["employee_id"]
                or availability["availability_date"] != row["roster_date"]
            ):
                continue

            status = str(
                availability["availability_status"] or ""
            ).lower().strip()

            if status in ("unavailable", "not_available", "off"):

                conflicts.append({
                    "Type": "Unavailability Conflict",
                    "Date": row["roster_date"],
                    "Employee": row["full_name"],
                    "Brand": row["brand_name"],
                    "Process": row["process_name"],
                    "Details": "Employee marked unavailable on this date.",
                    "Severity": "High"
                })

            elif status == "partial":

                if times_overlap(
                    row["start_time"],
                    row["end_time"],
                    availability["start_time"],
                    availability["end_time"]
                ):

                    conflicts.append({
                        "Type": "Partial Availability Conflict",
                        "Date": row["roster_date"],
                        "Employee": row["full_name"],
                        "Brand": row["brand_name"],
                        "Process": row["process_name"],
                        "Details": (
                            "Scheduled work overlaps with unavailable "
                            f"time {availability['start_time']}-"
                            f"{availability['end_time']}."
                        ),
                        "Severity": "High"
                    })

    # --------------------------------------------------------
    # 6. WEEKLY OFF
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        current_date = date.fromisoformat(row["roster_date"])

        for rule in weekly_offs:

            if rule["employee_id"] != row["employee_id"]:
                continue

            if current_date.weekday() != int(rule["day_of_week"]):
                continue

            if (
                rule["effective_from"]
                and row["roster_date"] < rule["effective_from"]
            ):
                continue

            if (
                rule["effective_to"]
                and row["roster_date"] > rule["effective_to"]
            ):
                continue

            conflicts.append({
                "Type": "Weekly Off Conflict",
                "Date": row["roster_date"],
                "Employee": row["full_name"],
                "Brand": row["brand_name"],
                "Process": row["process_name"],
                "Details": "Employee is scheduled on their weekly off.",
                "Severity": "High"
            })

    # --------------------------------------------------------
    # 7. ASSIGNMENT MISMATCH
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        valid = any(
            assignment["employee_id"] == row["employee_id"]
            and assignment["brand_id"] == row["brand_id"]
            and assignment["process_id"] == row["process_id"]
            and is_assignment_effective(
                assignment, row["roster_date"]
            )
            for assignment in assignments
        )

        if not valid:

            conflicts.append({
                "Type": "Assignment Mismatch",
                "Date": row["roster_date"],
                "Employee": row["full_name"],
                "Brand": row["brand_name"],
                "Process": row["process_name"],
                "Details": "Employee is not actively assigned to this process.",
                "Severity": "High"
            })

    # --------------------------------------------------------
    # 8. PROCESS CLOSED DATE
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        process = process_lookup.get(row["process_id"])

        if process is None:
            continue

        calendar_record = calendar_lookup.get(
            (row["process_id"], row["roster_date"])
        )

        current_date = date.fromisoformat(row["roster_date"])

        if not process_operates(
            process, current_date, calendar_record
        ):

            conflicts.append({
                "Type": "Process Closed Date Conflict",
                "Date": row["roster_date"],
                "Employee": row["full_name"],
                "Brand": row["brand_name"],
                "Process": row["process_name"],
                "Details": "Employee is scheduled on a non-operating process date.",
                "Severity": "High"
            })

    # --------------------------------------------------------
    # 9. COMPLETE PROCESS COVERAGE
    # --------------------------------------------------------

    coverage = {}

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        if row["process_id"] is None:
            continue

        key = (row["roster_date"], row["process_id"])

        coverage.setdefault(key, set())
        coverage[key].add(row["employee_id"])

    for process in processes:

        for day_number in range(1, last_day + 1):

            current_date = date(year, month, day_number)
            date_text = current_date.isoformat()

            calendar_record = calendar_lookup.get(
                (process["id"], date_text)
            )

            if not process_operates(
                process, current_date, calendar_record
            ):
                continue

            if (
                calendar_record is not None
                and calendar_record["minimum_staff"] is not None
            ):
                required_staff = int(
                    calendar_record["minimum_staff"]
                )
            else:
                required_staff = int(
                    process["minimum_staff"] or 1
                )

            required_staff = max(1, required_staff)

            scheduled_count = len(
                coverage.get((date_text, process["id"]), set())
            )

            if scheduled_count < required_staff:

                conflicts.append({
                    "Type": "Insufficient Process Coverage",
                    "Date": date_text,
                    "Employee": "Multiple / Missing",
                    "Brand": process["brand_name"],
                    "Process": process["process_name"],
                    "Details": (
                        f"Required {required_staff} employees, "
                        f"scheduled {scheduled_count}. "
                        f"Shortage: {required_staff - scheduled_count}."
                    ),
                    "Severity": "High"
                })

    return conflicts


# ============================================================
# BACKUP ASSIGNMENT DATA
# ============================================================

def get_backup_assignment_data():

    return fetch_all("""
        SELECT
            a.employee_id,
            a.brand_id,
            a.process_id,
            a.assignment_type,
            a.effective_from,
            a.effective_to,
            e.employee_code,
            e.full_name,
            e.daily_capacity
        FROM employee_assignments a
        JOIN employees e ON e.id = a.employee_id
        WHERE a.is_active = 1
          AND LOWER(a.assignment_type) = 'backup'
          AND e.is_active = 1
        ORDER BY e.full_name
    """)


# ============================================================
# CHECK BACKUP ELIGIBILITY
# ============================================================

def check_backup_eligibility(
    candidate,
    affected_row,
    roster,
    unavailable,
    leaves,
    comp_offs,
    weekly_offs,
    reserved_recommendations
):

    employee_id = candidate["employee_id"]
    roster_date = affected_row["roster_date"]

    start_time = affected_row["start_time"]
    end_time = affected_row["end_time"]

    reasons = []

    reasons.extend(
        get_employee_unavailability_reasons(
            employee_id,
            roster_date,
            start_time,
            end_time,
            unavailable,
            leaves,
            comp_offs,
            weekly_offs
        )
    )

    existing_hours = 0.0
    capacity = float(candidate["daily_capacity"] or 0)

    for row in roster:

        if (
            row["employee_id"] != employee_id
            or row["roster_date"] != roster_date
            or str(row["status"]).lower() not in WORK_STATUSES
        ):
            continue

        existing_hours += get_duration(row)

        if times_overlap(
            start_time,
            end_time,
            row["start_time"],
            row["end_time"]
        ):
            reasons.append("Existing Schedule Overlap")

    reserved_hours = 0.0

    for reserved in reserved_recommendations:

        if (
            reserved["employee_id"] != employee_id
            or reserved["roster_date"] != roster_date
        ):
            continue

        reserved_hours += reserved["duration_hours"]

        if times_overlap(
            start_time,
            end_time,
            reserved["start_time"],
            reserved["end_time"]
        ):
            reasons.append("Already Recommended for Overlapping Shift")

    required_hours = get_duration(affected_row)

    if existing_hours + reserved_hours + required_hours > capacity:
        reasons.append("Daily Capacity Exceeded")

    if reasons:
        return False, list(dict.fromkeys(reasons))

    return True, []


# ============================================================
# GENERATE BACKUP RECOMMENDATIONS
# ============================================================

def generate_backup_recommendations(roster_id):

    roster = get_roster_data(roster_id)
    backup_assignments = get_backup_assignment_data()

    unavailable = get_unavailable_employees()
    leaves = get_approved_leaves()
    comp_offs = get_approved_comp_offs()
    weekly_offs = get_weekly_off_rules()

    periods = fetch_all("""
        SELECT month, year
        FROM roster_periods
        WHERE id = ?
    """, (roster_id,))

    if not periods:
        return []

    month = int(periods[0]["month"])
    year = int(periods[0]["year"])
    last_day = calendar.monthrange(year, month)[1]

    processes = get_active_processes()

    calendar_records = get_process_calendar(
        date(year, month, 1).isoformat(),
        date(year, month, last_day).isoformat()
    )

    calendar_lookup = {
        (row["process_id"], row["calendar_date"]): row
        for row in calendar_records
    }

    # Count brands assigned to each backup employee.
    employee_brand_counts = {}

    for assignment in backup_assignments:

        employee_brand_counts.setdefault(
            assignment["employee_id"], set()
        ).add(assignment["brand_id"])

    affected_rows = []

    # --------------------------------------------------------
    # 1. IDENTIFY UNAVAILABLE SCHEDULED EMPLOYEES
    # --------------------------------------------------------

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        reasons = get_employee_unavailability_reasons(
            row["employee_id"],
            row["roster_date"],
            row["start_time"],
            row["end_time"],
            unavailable,
            leaves,
            comp_offs,
            weekly_offs
        )

        if reasons:
            affected_rows.append({
                "row": row,
                "reasons": reasons
            })

    # --------------------------------------------------------
    # 2. CALCULATE PROCESS COVERAGE
    # --------------------------------------------------------

    coverage = {}

    for row in roster:

        if str(row["status"]).lower() not in WORK_STATUSES:
            continue

        if row["process_id"] is None:
            continue

        key = (row["roster_date"], row["process_id"])

        coverage.setdefault(key, set())
        coverage[key].add(row["employee_id"])

    # --------------------------------------------------------
    # 3. IDENTIFY COVERAGE GAPS
    # --------------------------------------------------------

    for process in processes:

        for day_number in range(1, last_day + 1):

            current_date = date(year, month, day_number)
            date_text = current_date.isoformat()

            calendar_record = calendar_lookup.get(
                (process["id"], date_text)
            )

            if not process_operates(
                process, current_date, calendar_record
            ):
                continue

            if (
                calendar_record is not None
                and calendar_record["minimum_staff"] is not None
            ):
                required_staff = int(
                    calendar_record["minimum_staff"]
                )
            else:
                required_staff = int(
                    process["minimum_staff"] or 1
                )

            required_staff = max(1, required_staff)

            scheduled_count = len(
                coverage.get((date_text, process["id"]), set())
            )

            shortage = max(
                0,
                required_staff - scheduled_count
            )

            if shortage == 0:
                continue

            process_rows = [
                row for row in roster
                if row["roster_date"] == date_text
                and row["process_id"] == process["id"]
                and str(row["status"]).lower() in WORK_STATUSES
            ]

            if process_rows:

                reference = process_rows[0]

                start_time = (
                    reference["start_time"] or WORKDAY_START
                )

                duration = get_duration(reference)

                end_time = reference["end_time"]

            else:

                duration = float(
                    process["duration_hours"] or 4
                )

                start_time = WORKDAY_START

                start_dt = datetime.strptime(
                    start_time, "%H:%M"
                )

                end_dt = start_dt + timedelta(
                    hours=duration
                )

                end_time = end_dt.strftime("%H:%M")

            if not end_time:

                start_dt = datetime.strptime(
                    start_time, "%H:%M"
                )

                end_dt = start_dt + timedelta(
                    hours=duration
                )

                end_time = end_dt.strftime("%H:%M")

            for _ in range(shortage):

                synthetic_row = {
                    "employee_id": None,
                    "employee_code": "-",
                    "full_name": "Unfilled Coverage",
                    "brand_id": process["brand_id"],
                    "process_id": process["id"],
                    "roster_date": date_text,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration_hours": duration,
                    "status": "coverage_gap",
                    "brand_name": process["brand_name"],
                    "process_name": process["process_name"]
                }

                affected_rows.append({
                    "row": synthetic_row,
                    "reasons": ["Insufficient Process Coverage"]
                })

    # --------------------------------------------------------
    # 4. RECOMMEND BACKUPS
    # --------------------------------------------------------

    recommendations = []
    reserved_recommendations = []

    for affected in affected_rows:

        row = affected["row"]
        eligible_candidates = []

        for candidate in backup_assignments:

            # IMPORTANT FIX:
            # A backup can support another process in the SAME brand.
            # Exact-process backup assignments receive higher priority.

            if candidate["brand_id"] != row["brand_id"]:
                continue

            if (
                row["employee_id"] is not None
                and candidate["employee_id"] == row["employee_id"]
            ):
                continue

            if not is_assignment_effective(
                candidate,
                row["roster_date"]
            ):
                continue

            brand_count = len(
                employee_brand_counts.get(
                    candidate["employee_id"], set()
                )
            )

            backup_type = (
                "Dedicated Backup"
                if brand_count <= 1
                else "Floating Backup"
            )

            exact_process_match = (
                candidate["process_id"] == row["process_id"]
            )

            eligible, rejection_reasons = check_backup_eligibility(
                candidate,
                row,
                roster,
                unavailable,
                leaves,
                comp_offs,
                weekly_offs,
                reserved_recommendations
            )

            if not eligible:
                continue

            # Priority:
            # 1. Exact process + dedicated backup
            # 2. Same brand + dedicated backup
            # 3. Exact process + floating backup
            # 4. Same brand + floating backup

            if backup_type == "Dedicated Backup":
                priority = 0 if exact_process_match else 1
            else:
                priority = 2 if exact_process_match else 3

            eligible_candidates.append({
                "candidate": candidate,
                "backup_type": backup_type,
                "priority": priority,
                "brand_count": brand_count,
                "exact_process_match": exact_process_match
            })

        eligible_candidates.sort(
            key=lambda item: (
                item["priority"],
                item["brand_count"],
                item["candidate"]["full_name"]
            )
        )

        if eligible_candidates:

            selected = eligible_candidates[0]
            candidate = selected["candidate"]

            match_description = (
                "Exact Process Match"
                if selected["exact_process_match"]
                else "Same Brand Backup"
            )

            recommendations.append({
                "Date": row["roster_date"],
                "Brand": row["brand_name"],
                "Process": row["process_name"],
                "Unavailable Employee": row["full_name"],
                "Reason": ", ".join(affected["reasons"]),
                "Recommended Backup": candidate["full_name"],
                "Employee Code": candidate["employee_code"],
                "Backup Type": selected["backup_type"],
                "Assignment Match": match_description,
                "Shift": (
                    f"{row['start_time']} - {row['end_time']}"
                ),
                "Status": "Eligible - Review Required"
            })

            reserved_recommendations.append({
                "employee_id": candidate["employee_id"],
                "roster_date": row["roster_date"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "duration_hours": get_duration(row)
            })

        else:

            recommendations.append({
                "Date": row["roster_date"],
                "Brand": row["brand_name"],
                "Process": row["process_name"],
                "Unavailable Employee": row["full_name"],
                "Reason": ", ".join(affected["reasons"]),
                "Recommended Backup": "No eligible backup",
                "Employee Code": "-",
                "Backup Type": "-",
                "Assignment Match": "-",
                "Shift": (
                    f"{row['start_time']} - {row['end_time']}"
                ),
                "Status": "Manual Intervention Required"
            })

    return recommendations


# ============================================================
# STREAMLIT PAGE
# ============================================================

def render_conflict_management():

    st.title("Conflict Detection and Resolution")

    st.write(
        "Identify scheduling overlaps, capacity violations, "
        "leave conflicts, comp-off conflicts, weekly-off conflicts, "
        "assignment issues, coverage shortages and backup options."
    )

    periods = get_latest_roster()

    if not periods:
        st.warning(
            "No generated roster found. Generate a monthly roster first."
        )
        return

    selected_period = periods[0]

    st.subheader(
        f"Latest Roster: {selected_period['month']}/"
        f"{selected_period['year']} - Version {selected_period['version']}"
    )

    st.divider()

    # ========================================================
    # CONFLICT DETECTION
    # ========================================================

    st.subheader("1. Scheduling Conflict Detection")

    if st.button(
        "Detect Scheduling Conflicts",
        type="primary"
    ):

        with st.spinner("Checking roster and process coverage..."):

            conflicts = detect_conflicts(
                selected_period["id"]
            )

            st.session_state["detected_conflicts"] = conflicts

            st.session_state["conflict_roster_id"] = (
                selected_period["id"]
            )

    if (
        "detected_conflicts" not in st.session_state
        or st.session_state.get("conflict_roster_id")
        != selected_period["id"]
    ):

        st.info(
            "Click Detect Scheduling Conflicts to begin."
        )

    else:

        conflicts = st.session_state["detected_conflicts"]

        if conflicts:

            conflict_df = pd.DataFrame(conflicts)

            st.error(
                f"{len(conflicts)} scheduling conflicts detected."
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "High Severity",
                len(
                    conflict_df[
                        conflict_df["Severity"] == "High"
                    ]
                )
            )

            col2.metric(
                "Conflict Types",
                conflict_df["Type"].nunique()
            )

            col3.metric(
                "Coverage Shortages",
                len(
                    conflict_df[
                        conflict_df["Type"]
                        == "Insufficient Process Coverage"
                    ]
                )
            )

            st.subheader("Conflict Summary")

            summary = (
                conflict_df.groupby("Type")
                .size()
                .reset_index(name="Count")
                .sort_values("Count", ascending=False)
            )

            st.dataframe(
                summary,
                use_container_width=True,
                hide_index=True
            )

            st.subheader("Conflict Details")

            st.dataframe(
                conflict_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Conflict Report",
                data=conflict_df.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="roster_conflict_report.csv",
                mime="text/csv"
            )

        else:

            st.success(
                "No conflicts detected. The roster passed all "
                "implemented scheduling, employee-rule and "
                "process-coverage checks."
            )

    # ========================================================
    # BACKUP RECOMMENDATIONS
    # ========================================================

    st.divider()

    st.subheader("2. Backup Resource Recommendations")

    st.write(
        "Find eligible backup employees when a scheduled employee "
        "has approved leave, approved comp-off, unavailability, "
        "weekly off or when a process has a coverage shortage."
    )

    st.info(
        "Dedicated backups are prioritised. Floating backups are "
        "considered when no dedicated backup is available. "
        "Backups assigned to another process in the same brand "
        "can also be considered. Recommendations do not "
        "automatically change the roster."
    )

    if st.button(
        "Generate Backup Recommendations",
        type="primary"
    ):

        with st.spinner(
            "Checking backup assignments and availability..."
        ):

            recommendations = generate_backup_recommendations(
                selected_period["id"]
            )

            st.session_state["backup_recommendations"] = (
                recommendations
            )

            st.session_state["backup_recommendation_roster_id"] = (
                selected_period["id"]
            )

    if (
        st.session_state.get("backup_recommendation_roster_id")
        == selected_period["id"]
        and "backup_recommendations" in st.session_state
    ):

        recommendations = st.session_state[
            "backup_recommendations"
        ]

        if not recommendations:

            st.success(
                "No coverage gaps or affected roster assignments found. "
                "No backup recommendations are currently required."
            )

        else:

            recommendation_df = pd.DataFrame(
                recommendations
            )

            successful = len(
                recommendation_df[
                    recommendation_df["Recommended Backup"]
                    != "No eligible backup"
                ]
            )

            unsuccessful = (
                len(recommendations) - successful
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Affected Assignments",
                len(recommendations)
            )

            col2.metric(
                "Backup Suggestions",
                successful
            )

            col3.metric(
                "No Eligible Backup",
                unsuccessful
            )

            if unsuccessful:

                st.warning(
                    "Some assignments have no eligible backup. "
                    "These require manual intervention."
                )

            else:

                st.success(
                    "An eligible backup was found for every affected "
                    "assignment or coverage gap."
                )

            st.subheader("Recommendation Details")

            st.dataframe(
                recommendation_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Backup Recommendation Report",
                data=recommendation_df.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="roster_backup_recommendations.csv",
                mime="text/csv"
            )