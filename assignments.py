
import streamlit as st
import pandas as pd

from modules.database import get_connection


SINGLE_RESOURCE_BRANDS = [
    "Nykaa", "boAt", "Myntra", "Mamaearth",
    "Nike", "Apple", "Sephora", "Walmart"
]

MULTI_RESOURCE_BRANDS = ["Amazon", "Flipkart"]

ALL_BRANDS = SINGLE_RESOURCE_BRANDS + MULTI_RESOURCE_BRANDS


# ============================================================
# EMPLOYEE DATA - BALANCED ACROSS PODS
# ============================================================

def get_active_employees_round_robin():

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT e.id, e.employee_code, e.full_name,
                   e.pod_id, p.pod_name
            FROM employees e
            LEFT JOIN pods p ON e.pod_id = p.id
            WHERE e.is_active = 1
            ORDER BY p.pod_name, e.employee_code
        """).fetchall()

    groups = {}

    for row in rows:
        employee = dict(row)
        groups.setdefault(employee["pod_id"], []).append(employee)

    ordered = []

    while any(groups.values()):
        for pod_id in list(groups.keys()):
            if groups[pod_id]:
                ordered.append(groups[pod_id].pop(0))

    return ordered


# ============================================================
# ASSIGNMENT DIRECTORY
# ============================================================

def get_assignment_data():

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                a.id,
                a.employee_id,
                e.employee_code,
                e.full_name,
                a.brand_id,
                b.brand_name,
                a.process_id,
                p.process_name,
                a.pod_id,
                pod.pod_name,
                a.assignment_type,
                a.is_active,
                a.effective_from,
                a.effective_to
            FROM employee_assignments a
            JOIN employees e ON a.employee_id = e.id
            JOIN brands b ON a.brand_id = b.id
            JOIN processes p ON a.process_id = p.id
            LEFT JOIN pods pod ON a.pod_id = pod.id
            ORDER BY b.brand_name, p.process_name, e.full_name
        """).fetchall()

    return [dict(row) for row in rows]


# ============================================================
# BRAND AND PROCESS DATA
# ============================================================

def get_brand_process_data():

    with get_connection() as connection:

        brands = connection.execute("""
            SELECT id, brand_name
            FROM brands
            WHERE is_active = 1
            ORDER BY brand_name
        """).fetchall()

        processes = connection.execute("""
            SELECT id, brand_id, process_name, minimum_staff
            FROM processes
            WHERE is_active = 1
            ORDER BY brand_id, process_name
        """).fetchall()

    brand_lookup = {
        row["brand_name"]: row["id"]
        for row in brands
    }

    process_lookup = {}

    for row in processes:

        process_lookup.setdefault(
            row["brand_id"], []
        ).append({
            "id": row["id"],
            "name": row["process_name"],
            "minimum_staff": max(
                1, int(row["minimum_staff"] or 1)
            )
        })

    return brand_lookup, process_lookup


# ============================================================
# MANUAL ASSIGNMENT OPTIONS
# ============================================================

def get_manual_assignment_options():

    with get_connection() as connection:

        employees = connection.execute("""
            SELECT id, employee_code, full_name, pod_id
            FROM employees
            WHERE is_active = 1
            ORDER BY full_name
        """).fetchall()

        brands = connection.execute("""
            SELECT id, brand_name
            FROM brands
            WHERE is_active = 1
            ORDER BY brand_name
        """).fetchall()

        processes = connection.execute("""
            SELECT id, brand_id, process_name
            FROM processes
            WHERE is_active = 1
            ORDER BY process_name
        """).fetchall()

    return (
        [dict(row) for row in employees],
        [dict(row) for row in brands],
        [dict(row) for row in processes]
    )


# ============================================================
# MANUAL ASSIGNMENT
# ============================================================

def create_manual_assignment(
    employee_id,
    brand_id,
    process_id,
    assignment_type
):

    with get_connection() as connection:

        employee = connection.execute("""
            SELECT id, employee_code, full_name, pod_id
            FROM employees
            WHERE id = ? AND is_active = 1
        """, (employee_id,)).fetchone()

        if not employee:
            return False, "Selected employee is not active."

        process = connection.execute("""
            SELECT id
            FROM processes
            WHERE id = ?
              AND brand_id = ?
              AND is_active = 1
        """, (process_id, brand_id)).fetchone()

        if not process:
            return False, "Selected process does not belong to this brand."

        existing = connection.execute("""
            SELECT id
            FROM employee_assignments
            WHERE employee_id = ?
              AND process_id = ?
              AND is_active = 1
        """, (employee_id, process_id)).fetchone()

        if existing:
            return False, "Employee already has an active assignment."

        connection.execute("""
            INSERT INTO employee_assignments (
                employee_id,
                brand_id,
                process_id,
                pod_id,
                shift_id,
                assignment_type,
                effective_from,
                effective_to,
                is_active
            )
            VALUES (?, ?, ?, ?, NULL, ?, NULL, NULL, 1)
        """, (
            employee["id"],
            brand_id,
            process_id,
            employee["pod_id"],
            assignment_type
        ))

    return True, "Assignment added successfully."


# ============================================================
# BUILD CORRECTED 30-EMPLOYEE DISTRIBUTION
# ============================================================

def generate_sample_assignments():

    employees = get_active_employees_round_robin()

    if len(employees) < 30:
        return {
            "error": (
                f"30 active employees are required. "
                f"Currently found: {len(employees)}."
            )
        }

    employees = employees[:30]

    brand_lookup, process_lookup = get_brand_process_data()

    missing_brands = [
        brand for brand in ALL_BRANDS
        if brand not in brand_lookup
    ]

    if missing_brands:
        return {
            "error": "Missing brands: " + ", ".join(missing_brands)
        }

    for brand in ALL_BRANDS:

        brand_id = brand_lookup[brand]

        if not process_lookup.get(brand_id):
            return {
                "error": f"No active processes found for {brand}."
            }

    # --------------------------------------------------------
    # EXACT 30-EMPLOYEE DISTRIBUTION
    # --------------------------------------------------------

    single_primary = employees[0:8]
    single_backup = employees[8:16]

    amazon_primary = employees[16:19]
    flipkart_primary = employees[19:22]

    amazon_backup = employees[22:25]
    flipkart_backup = employees[25:28]

    floating_backup = employees[28:30]

    new_assignments = []
    warnings = []

    def add(employee, brand_name, process, assignment_type):

        new_assignments.append((
            employee["id"],
            brand_lookup[brand_name],
            process["id"],
            employee["pod_id"],
            assignment_type
        ))

    # --------------------------------------------------------
    # 8 SINGLE-RESOURCE BRANDS
    # 1 primary + 1 dedicated backup per brand
    # --------------------------------------------------------

    for index, brand_name in enumerate(SINGLE_RESOURCE_BRANDS):

        brand_id = brand_lookup[brand_name]

        primary_employee = single_primary[index]
        backup_employee = single_backup[index]

        for process in process_lookup[brand_id]:

            add(
                primary_employee,
                brand_name,
                process,
                "primary"
            )

            add(
                backup_employee,
                brand_name,
                process,
                "backup"
            )

            if process["minimum_staff"] > 1:
                warnings.append(
                    f"{brand_name} - {process['name']} requires "
                    f"{process['minimum_staff']} staff. "
                    "Only one dedicated primary employee is allocated."
                )

    # --------------------------------------------------------
    # AMAZON AND FLIPKART
    # 3 primary + 3 dedicated backups per brand
    # --------------------------------------------------------

    def distribute_multi_brand(
        brand_name,
        primary_team,
        backup_team
    ):

        brand_id = brand_lookup[brand_name]
        processes = process_lookup[brand_id]

        primary_cursor = 0

        for process in processes:

            required = process["minimum_staff"]

            if required > len(primary_team):
                warnings.append(
                    f"{brand_name} - {process['name']} requires "
                    f"{required} primary employees, but only 3 "
                    "are allocated."
                )

            # Distribute primary employees across processes.
            primary_count = min(required, len(primary_team))

            for slot in range(primary_count):

                employee = primary_team[
                    (primary_cursor + slot) % len(primary_team)
                ]

                add(
                    employee,
                    brand_name,
                    process,
                    "primary"
                )

            primary_cursor += primary_count

            # IMPORTANT FIX:
            # All 3 dedicated backups are assigned to EVERY
            # process of their own brand.
            # This allows the roster generator to select any
            # eligible backup when another employee is unavailable.

            for backup_employee in backup_team:

                add(
                    backup_employee,
                    brand_name,
                    process,
                    "backup"
                )

    distribute_multi_brand(
        "Amazon",
        amazon_primary,
        amazon_backup
    )

    distribute_multi_brand(
        "Flipkart",
        flipkart_primary,
        flipkart_backup
    )

    # --------------------------------------------------------
    # 2 FLOATING BACKUPS
    # Both can support all 10 brands and all processes.
    # --------------------------------------------------------

    for employee in floating_backup:

        for brand_name in ALL_BRANDS:

            brand_id = brand_lookup[brand_name]

            for process in process_lookup[brand_id]:

                add(
                    employee,
                    brand_name,
                    process,
                    "backup"
                )

    # --------------------------------------------------------
    # VALIDATE DUPLICATES BEFORE SAVING
    # --------------------------------------------------------

    unique_assignments = []
    seen = set()

    for item in new_assignments:

        key = (item[0], item[2])

        if key in seen:
            continue

        seen.add(key)
        unique_assignments.append(item)

    new_assignments = unique_assignments

    # --------------------------------------------------------
    # REBUILD ACTIVE ASSIGNMENTS
    # Old records are deactivated, never deleted.
    # --------------------------------------------------------

    brand_ids = [
        brand_lookup[brand]
        for brand in ALL_BRANDS
    ]

    placeholders = ",".join(["?"] * len(brand_ids))

    with get_connection() as connection:

        connection.execute("BEGIN")

        connection.execute(f"""
            UPDATE employee_assignments
            SET is_active = 0
            WHERE brand_id IN ({placeholders})
              AND is_active = 1
        """, brand_ids)

        connection.executemany("""
            INSERT INTO employee_assignments (
                employee_id,
                brand_id,
                process_id,
                pod_id,
                shift_id,
                assignment_type,
                effective_from,
                effective_to,
                is_active
            )
            VALUES (?, ?, ?, ?, NULL, ?, NULL, NULL, 1)
        """, new_assignments)

    primary_count = sum(
        1 for item in new_assignments
        if item[4] == "primary"
    )

    backup_count = sum(
        1 for item in new_assignments
        if item[4] == "backup"
    )

    return {
        "primary_count": primary_count,
        "backup_count": backup_count,
        "total_count": len(new_assignments),
        "primary_employees": 14,
        "backup_employees": 16,
        "warnings": warnings
    }


# ============================================================
# ASSIGNMENT MANAGEMENT PAGE
# ============================================================

def render_assignment_management():

    st.title("Employee Brand & Process Assignments")

    st.write(
        "Manage dedicated primary employees, brand-specific "
        "backup employees and floating backup resources."
    )

    assignments = get_assignment_data()

    active = [
        a for a in assignments
        if a["is_active"] == 1
    ]

    primary = [
        a for a in active
        if a["assignment_type"] == "primary"
    ]

    backup = [
        a for a in active
        if a["assignment_type"] == "backup"
    ]

    col1, col2, col3 = st.columns(3)

    col1.metric("Active Assignments", len(active))
    col2.metric("Primary Assignments", len(primary))
    col3.metric("Backup Assignments", len(backup))

    st.divider()

    tab1, tab2, tab3 = st.tabs([
        "Generate Assignments",
        "Manual Assignment",
        "Assignment Directory"
    ])

    # ========================================================
    # TAB 1 - GENERATE
    # ========================================================

    with tab1:

        st.subheader("30-Employee Staffing Distribution")

        st.markdown("""
        | Allocation | Employees |
        |---|---:|
        | Single-brand primary employees | 8 |
        | Dedicated single-brand backups | 8 |
        | Amazon primary | 3 |
        | Flipkart primary | 3 |
        | Amazon dedicated backups | 3 |
        | Flipkart dedicated backups | 3 |
        | Floating backups | 2 |
        | **Total** | **30** |
        """)

        st.warning(
            "Rebuilding deactivates existing active assignments "
            "for these 10 brands and creates the corrected distribution. "
            "No employee or historical assignment records are deleted."
        )

        confirm = st.checkbox(
            "I confirm that existing active assignments for these "
            "10 brands can be deactivated and rebuilt."
        )

        if st.button(
            "Rebuild Corrected Employee Assignments",
            type="primary",
            use_container_width=True,
            disabled=not confirm
        ):

            result = generate_sample_assignments()

            st.session_state["assignment_result"] = result

            st.rerun()

        result = st.session_state.get("assignment_result")

        if result:

            st.divider()
            st.subheader("Generation Results")

            if result.get("error"):

                st.error(result["error"])

            else:

                col1, col2, col3 = st.columns(3)

                col1.metric(
                    "Primary Assignments",
                    result["primary_count"]
                )

                col2.metric(
                    "Backup Assignments",
                    result["backup_count"]
                )

                col3.metric(
                    "Total Assignments",
                    result["total_count"]
                )

                st.success(
                    "The corrected 30-employee assignment structure was created."
                )

                st.info(
                    "14 primary employees and 16 backup employees "
                    "have been allocated."
                )

                if result["warnings"]:

                    st.warning("Staffing warnings:")

                    for warning in result["warnings"]:
                        st.write("- " + warning)

    # ========================================================
    # TAB 2 - MANUAL ASSIGNMENT
    # ========================================================

    with tab2:

        st.subheader("Add Employee Assignment")

        employees, brands, processes = get_manual_assignment_options()

        if not employees or not brands or not processes:

            st.warning(
                "Active employees, brands and processes are required."
            )

        else:

            employee_options = {
                f"{e['employee_code']} - {e['full_name']}": e["id"]
                for e in employees
            }

            brand_options = {
                b["brand_name"]: b["id"]
                for b in brands
            }

            with st.form("manual_assignment_form"):

                selected_employee = st.selectbox(
                    "Select Employee",
                    list(employee_options.keys())
                )

                selected_brand = st.selectbox(
                    "Select Brand",
                    list(brand_options.keys())
                )

                selected_brand_id = brand_options[selected_brand]

                brand_processes = [
                    p for p in processes
                    if p["brand_id"] == selected_brand_id
                ]

                process_options = {
                    p["process_name"]: p["id"]
                    for p in brand_processes
                }

                if process_options:

                    selected_process = st.selectbox(
                        "Select Process",
                        list(process_options.keys())
                    )

                    assignment_type = st.selectbox(
                        "Assignment Type",
                        ["primary", "backup"]
                    )

                    submitted = st.form_submit_button(
                        "Save Assignment",
                        type="primary",
                        use_container_width=True
                    )

                    if submitted:

                        success, message = create_manual_assignment(
                            employee_options[selected_employee],
                            selected_brand_id,
                            process_options[selected_process],
                            assignment_type
                        )

                        if success:
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)

                else:

                    st.warning(
                        "No active processes found for this brand."
                    )

    # ========================================================
    # TAB 3 - DIRECTORY
    # ========================================================

    with tab3:

        st.subheader("All Employee Assignments")

        assignments = get_assignment_data()

        if assignments:

            dataframe = pd.DataFrame(assignments)

            dataframe["Status"] = dataframe["is_active"].map({
                1: "Active",
                0: "Inactive"
            })

            dataframe = dataframe.rename(columns={
                "employee_code": "Employee Code",
                "full_name": "Employee",
                "pod_name": "Pod",
                "brand_name": "Brand",
                "process_name": "Process",
                "assignment_type": "Assignment Type",
                "effective_from": "Effective From",
                "effective_to": "Effective To"
            })

            st.dataframe(
                dataframe[
                    [
                        "Employee Code",
                        "Employee",
                        "Pod",
                        "Brand",
                        "Process",
                        "Assignment Type",
                        "Status",
                        "Effective From",
                        "Effective To"
                    ]
                ],
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download Assignment CSV",
                dataframe.to_csv(index=False),
                file_name="rosteriq_employee_assignments.csv",
                mime="text/csv"
            )

        else:

            st.info("No employee assignments found.")
