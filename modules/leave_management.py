import pandas as pd
import streamlit as st

from datetime import date, datetime
from modules.database import get_connection


# ============================================================
# DATABASE MIGRATION
# ============================================================

def ensure_review_comment_columns():
    with get_connection() as connection:
        for table in ["leave_requests", "comp_off_requests"]:
            columns = [
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            ]

            if "review_comments" not in columns:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN review_comments TEXT"
                )


# ============================================================
# AUTOMATIC ROSTER REGENERATION
# ============================================================

def regenerate_existing_rosters(start_date, end_date):
    """
    Regenerate only the roster months that already have
    a generated roster.

    Existing roster versions are preserved.
    """

    from modules.roster_generator import generate_monthly_roster

    start = date.fromisoformat(str(start_date))
    end = date.fromisoformat(str(end_date))

    current = date(start.year, start.month, 1)
    results = []
    regenerated = 0

    while current <= end:

        with get_connection() as connection:
            existing = connection.execute("""
                SELECT id
                FROM roster_periods
                WHERE month = ? AND year = ?
                LIMIT 1
            """, (current.month, current.year)).fetchone()

        if existing:

            try:
                generate_monthly_roster(
                    current.month,
                    current.year
                )

                regenerated += 1
                results.append(
                    f"Roster regenerated for "
                    f"{current.strftime('%B %Y')}."
                )

            except Exception as error:
                results.append(
                    f"Roster regeneration failed for "
                    f"{current.strftime('%B %Y')}: {error}"
                )

        else:
            results.append(
                f"No existing roster for "
                f"{current.strftime('%B %Y')}. "
                f"The approved request will be included "
                f"when a roster is generated."
            )

        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)

    return regenerated, results


# ============================================================
# EMPLOYEE DATA
# ============================================================

def get_active_employees():
    with get_connection() as connection:
        return connection.execute("""
            SELECT id, employee_code, full_name
            FROM employees
            WHERE is_active = 1
            ORDER BY full_name
        """).fetchall()


# ============================================================
# REQUEST HISTORY
# ============================================================

def get_leave_requests():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                l.id AS 'Request ID',
                e.employee_code AS 'Employee Code',
                e.full_name AS 'Employee',
                l.start_date AS 'Start Date',
                l.end_date AS 'End Date',
                l.leave_type AS 'Leave Type',
                l.reason AS 'Employee Reason',
                l.status AS 'Status',
                r.full_name AS 'Reviewed By',
                l.review_comments AS 'Manager Comments',
                l.reviewed_at AS 'Reviewed At'
            FROM leave_requests l
            JOIN employees e ON l.employee_id = e.id
            LEFT JOIN employees r ON l.reviewed_by = r.id
            ORDER BY l.created_at DESC
        """, connection)


def get_comp_off_requests():
    with get_connection() as connection:
        return pd.read_sql_query("""
            SELECT
                c.id AS 'Request ID',
                e.employee_code AS 'Employee Code',
                e.full_name AS 'Employee',
                c.comp_off_date AS 'Comp-Off Date',
                c.earned_date AS 'Earned Date',
                c.reason AS 'Employee Reason',
                c.status AS 'Status',
                r.full_name AS 'Reviewed By',
                c.review_comments AS 'Manager Comments',
                c.reviewed_at AS 'Reviewed At'
            FROM comp_off_requests c
            JOIN employees e ON c.employee_id = e.id
            LEFT JOIN employees r ON c.reviewed_by = r.id
            ORDER BY c.created_at DESC
        """, connection)


# ============================================================
# SUBMIT REQUESTS
# ============================================================

def submit_leave_request(
    employee_id,
    start_date,
    end_date,
    leave_type,
    reason
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO leave_requests (
                employee_id,
                start_date,
                end_date,
                leave_type,
                reason,
                status
            )
            VALUES (?, ?, ?, ?, ?, 'pending')
        """, (
            employee_id,
            start_date.isoformat(),
            end_date.isoformat(),
            leave_type,
            reason
        ))


def submit_comp_off_request(
    employee_id,
    comp_off_date,
    earned_date,
    reason
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO comp_off_requests (
                employee_id,
                comp_off_date,
                earned_date,
                reason,
                status
            )
            VALUES (?, ?, ?, ?, 'pending')
        """, (
            employee_id,
            comp_off_date.isoformat(),
            earned_date.isoformat() if earned_date else None,
            reason
        ))


# ============================================================
# REVIEW LEAVE REQUEST
# ============================================================

def review_leave_request(
    request_id,
    reviewer_id,
    decision,
    comments
):
    with get_connection() as connection:

        request = connection.execute("""
            SELECT start_date, end_date
            FROM leave_requests
            WHERE id = ? AND status = 'pending'
        """, (request_id,)).fetchone()

        if not request:
            return False, "Request not found or already reviewed."

        cursor = connection.execute("""
            UPDATE leave_requests
            SET status = ?,
                reviewed_by = ?,
                review_comments = ?,
                reviewed_at = ?
            WHERE id = ? AND status = 'pending'
        """, (
            decision,
            reviewer_id,
            comments,
            datetime.now().isoformat(timespec="seconds"),
            request_id
        ))

        if cursor.rowcount == 0:
            return False, "The request could not be updated."

    if decision.lower() == "approved":

        try:
            regenerated, messages = regenerate_existing_rosters(
                request["start_date"],
                request["end_date"]
            )

            if regenerated:
                return True, (
                    "Leave approved. "
                    + " ".join(messages)
                )

            return True, (
                "Leave approved. "
                + " ".join(messages)
            )

        except Exception as error:
            return True, (
                "Leave approved, but automatic roster regeneration "
                f"could not be completed: {error}"
            )

    return True, "Leave request rejected successfully."


# ============================================================
# REVIEW COMP-OFF REQUEST
# ============================================================

def review_comp_off_request(
    request_id,
    reviewer_id,
    decision,
    comments
):
    with get_connection() as connection:

        request = connection.execute("""
            SELECT comp_off_date
            FROM comp_off_requests
            WHERE id = ? AND status = 'pending'
        """, (request_id,)).fetchone()

        if not request:
            return False, "Request not found or already reviewed."

        cursor = connection.execute("""
            UPDATE comp_off_requests
            SET status = ?,
                reviewed_by = ?,
                review_comments = ?,
                reviewed_at = ?
            WHERE id = ? AND status = 'pending'
        """, (
            decision,
            reviewer_id,
            comments,
            datetime.now().isoformat(timespec="seconds"),
            request_id
        ))

        if cursor.rowcount == 0:
            return False, "The request could not be updated."

    if decision.lower() == "approved":

        try:
            regenerated, messages = regenerate_existing_rosters(
                request["comp_off_date"],
                request["comp_off_date"]
            )

            return True, (
                "Comp-off approved. "
                + " ".join(messages)
            )

        except Exception as error:
            return True, (
                "Comp-off approved, but automatic roster regeneration "
                f"could not be completed: {error}"
            )

    return True, "Comp-off request rejected successfully."


# ============================================================
# MAIN PAGE
# ============================================================

def render_leave_management():

    ensure_review_comment_columns()

    st.title("Leave & Comp-Off Management")

    st.write(
        "Submit, track, approve and reject employee leave "
        "and compensatory-off requests."
    )

    employees = get_active_employees()

    if not employees:
        st.warning("No active employees found. Add employees first.")
        return

    employee_options = {
        f"{row['employee_code']} - {row['full_name']}": row["id"]
        for row in employees
    }

    employee_labels = list(employee_options.keys())

    leave_df = get_leave_requests()
    comp_df = get_comp_off_requests()

    pending_leave = (
        int((leave_df["Status"] == "pending").sum())
        if not leave_df.empty else 0
    )

    approved_leave = (
        int((leave_df["Status"] == "approved").sum())
        if not leave_df.empty else 0
    )

    pending_comp = (
        int((comp_df["Status"] == "pending").sum())
        if not comp_df.empty else 0
    )

    approved_comp = (
        int((comp_df["Status"] == "approved").sum())
        if not comp_df.empty else 0
    )

    # --------------------------------------------------------
    # REQUEST OVERVIEW
    # --------------------------------------------------------

    st.subheader("Request Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Pending Leaves", pending_leave)
    col2.metric("Approved Leaves", approved_leave)
    col3.metric("Pending Comp-Offs", pending_comp)
    col4.metric("Approved Comp-Offs", approved_comp)

    st.divider()

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Apply for Leave",
        "Apply for Comp-Off",
        "Review Leave",
        "Review Comp-Off",
        "Request History"
    ])

    # ========================================================
    # TAB 1: APPLY FOR LEAVE
    # ========================================================

    with tab1:

        st.subheader("Submit Employee Leave Request")

        with st.form("leave_request_form"):

            selected_employee = st.selectbox(
                "Select Employee",
                employee_labels,
                key="leave_employee"
            )

            leave_type = st.selectbox(
                "Leave Type",
                ["planned", "emergency", "sick", "personal"],
                key="leave_type"
            )

            start_date = st.date_input(
                "Leave Start Date",
                value=date(2027, 1, 1),
                key="leave_start"
            )

            end_date = st.date_input(
                "Leave End Date",
                value=date(2027, 1, 1),
                key="leave_end"
            )

            reason = st.text_area(
                "Reason for Leave",
                placeholder="Enter the reason for leave"
            )

            submitted = st.form_submit_button(
                "Submit Leave Request",
                type="primary"
            )

            if submitted:

                employee_id = employee_options[selected_employee]

                if end_date < start_date:
                    st.error("End date cannot be before start date.")

                elif not reason.strip():
                    st.error("Please enter a reason for leave.")

                else:
                    submit_leave_request(
                        employee_id,
                        start_date,
                        end_date,
                        leave_type,
                        reason.strip()
                    )

                    st.success("Leave request submitted successfully!")
                    st.rerun()

    # ========================================================
    # TAB 2: APPLY FOR COMP-OFF
    # ========================================================

    with tab2:

        st.subheader("Submit Comp-Off Request")

        with st.form("comp_off_request_form"):

            selected_employee = st.selectbox(
                "Select Employee",
                employee_labels,
                key="comp_employee"
            )

            comp_off_date = st.date_input(
                "Comp-Off Date",
                value=date(2027, 1, 1),
                key="comp_date"
            )

            earned_date = st.date_input(
                "Date on Which Extra Work Was Completed",
                value=date(2026, 12, 31),
                key="earned_date"
            )

            reason = st.text_area(
                "Reason",
                placeholder="Example: Worked on a public holiday"
            )

            submitted = st.form_submit_button(
                "Submit Comp-Off Request",
                type="primary"
            )

            if submitted:

                employee_id = employee_options[selected_employee]

                if not reason.strip():
                    st.error("Please enter a reason.")

                elif earned_date >= comp_off_date:
                    st.error(
                        "The earned date must be before the comp-off date."
                    )

                else:
                    submit_comp_off_request(
                        employee_id,
                        comp_off_date,
                        earned_date,
                        reason.strip()
                    )

                    st.success("Comp-off request submitted successfully!")
                    st.rerun()

    # ========================================================
    # TAB 3: REVIEW LEAVE
    # ========================================================

    with tab3:

        st.subheader("Review Pending Leave Requests")

        pending_df = (
            leave_df[leave_df["Status"] == "pending"]
            if not leave_df.empty
            else pd.DataFrame()
        )

        if pending_df.empty:

            st.info("There are no pending leave requests.")

        else:

            st.dataframe(
                pending_df,
                use_container_width=True,
                hide_index=True
            )

            reviewer = st.selectbox(
                "Reviewed By (Manager / Pod Lead)",
                employee_labels,
                key="leave_reviewer"
            )

            request_ids = pending_df["Request ID"].tolist()

            selected_request = st.selectbox(
                "Select Leave Request ID",
                request_ids,
                key="leave_review_id"
            )

            decision = st.radio(
                "Decision",
                ["approved", "rejected"],
                horizontal=True,
                key="leave_decision"
            )

            comments = st.text_area(
                "Manager Approval / Rejection Comments",
                placeholder="Enter the reason for your decision...",
                key="leave_review_comments"
            )

            if st.button("Save Leave Decision", type="primary"):

                if not comments.strip():
                    st.error("Please enter manager comments.")

                else:
                    success, message = review_leave_request(
                        int(selected_request),
                        employee_options[reviewer],
                        decision,
                        comments.strip()
                    )

                    if success:
                        st.success(message)
                    else:
                        st.error(message)

                    st.rerun()

    # ========================================================
    # TAB 4: REVIEW COMP-OFF
    # ========================================================

    with tab4:

        st.subheader("Review Pending Comp-Off Requests")

        pending_df = (
            comp_df[comp_df["Status"] == "pending"]
            if not comp_df.empty
            else pd.DataFrame()
        )

        if pending_df.empty:

            st.info("There are no pending comp-off requests.")

        else:

            st.dataframe(
                pending_df,
                use_container_width=True,
                hide_index=True
            )

            reviewer = st.selectbox(
                "Reviewed By (Manager / Pod Lead)",
                employee_labels,
                key="comp_reviewer"
            )

            request_ids = pending_df["Request ID"].tolist()

            selected_request = st.selectbox(
                "Select Comp-Off Request ID",
                request_ids,
                key="comp_review_id"
            )

            decision = st.radio(
                "Decision",
                ["approved", "rejected"],
                horizontal=True,
                key="comp_decision"
            )

            comments = st.text_area(
                "Manager Approval / Rejection Comments",
                placeholder="Enter the reason for your decision...",
                key="comp_review_comments"
            )

            if st.button("Save Comp-Off Decision", type="primary"):

                if not comments.strip():
                    st.error("Please enter manager comments.")

                else:
                    success, message = review_comp_off_request(
                        int(selected_request),
                        employee_options[reviewer],
                        decision,
                        comments.strip()
                    )

                    if success:
                        st.success(message)
                    else:
                        st.error(message)

                    st.rerun()

    # ========================================================
    # TAB 5: REQUEST HISTORY
    # ========================================================

    with tab5:

        st.subheader("Complete Leave Request History")

        if leave_df.empty:

            st.info("No leave requests have been submitted yet.")

        else:

            st.dataframe(
                leave_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Leave History CSV",
                data=leave_df.to_csv(index=False).encode("utf-8"),
                file_name="leave_request_history.csv",
                mime="text/csv"
            )

        st.divider()

        st.subheader("Complete Comp-Off Request History")

        if comp_df.empty:

            st.info("No comp-off requests have been submitted yet.")

        else:

            st.dataframe(
                comp_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Comp-Off History CSV",
                data=comp_df.to_csv(index=False).encode("utf-8"),
                file_name="comp_off_request_history.csv",
                mime="text/csv"
            )