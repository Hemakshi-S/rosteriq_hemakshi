
import streamlit as st
import pandas as pd

from modules.database import get_connection


# ============================================================
# ROSTERIQ - EMPLOYEE MANAGEMENT
# ============================================================

def get_pods():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, pod_name
            FROM pods
            WHERE is_active = 1
            ORDER BY pod_name
        """).fetchall()

    return rows


def get_employees(include_inactive=True):
    query = """
        SELECT
            e.id,
            e.employee_code,
            e.full_name,
            e.email,
            e.phone,
            e.pod_id,
            p.pod_name,
            e.employment_type,
            e.daily_capacity,
            e.is_active
        FROM employees e
        LEFT JOIN pods p ON e.pod_id = p.id
    """

    if not include_inactive:
        query += " WHERE e.is_active = 1"

    query += " ORDER BY e.full_name"

    with get_connection() as connection:
        rows = connection.execute(query).fetchall()

    return [dict(row) for row in rows]


# ============================================================
# ADD EMPLOYEE
# ============================================================

def add_employee(
    employee_code, full_name, email, phone,
    pod_id, employment_type, daily_capacity
):
    try:
        with get_connection() as connection:
            connection.execute("""
                INSERT INTO employees (
                    employee_code, full_name, email, phone,
                    pod_id, employment_type, daily_capacity, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                employee_code.strip(),
                full_name.strip(),
                email.strip() or None,
                phone.strip() or None,
                pod_id,
                employment_type,
                daily_capacity
            ))

        return True, "Employee added successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# UPDATE EMPLOYEE
# ============================================================

def update_employee(
    employee_id, employee_code, full_name, email,
    phone, pod_id, employment_type, daily_capacity
):
    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE employees
                SET employee_code = ?,
                    full_name = ?,
                    email = ?,
                    phone = ?,
                    pod_id = ?,
                    employment_type = ?,
                    daily_capacity = ?
                WHERE id = ?
            """, (
                employee_code.strip(),
                full_name.strip(),
                email.strip() or None,
                phone.strip() or None,
                pod_id,
                employment_type,
                daily_capacity,
                employee_id
            ))

        return True, "Employee updated successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# ACTIVATE / DEACTIVATE EMPLOYEE
# ============================================================

def change_employee_status(employee_id, active):
    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE employees
                SET is_active = ?
                WHERE id = ?
            """, (1 if active else 0, employee_id))

        return True, "Employee status updated."

    except Exception as error:
        return False, str(error)


# ============================================================
# BULK POD ASSIGNMENT - NEW FEATURE
# ============================================================

def bulk_assign_employees(employee_ids, pod_id):
    try:
        if not employee_ids:
            return False, "Please select at least one employee."

        with get_connection() as connection:
            connection.executemany("""
                UPDATE employees
                SET pod_id = ?
                WHERE id = ?
            """, [
                (pod_id, employee_id)
                for employee_id in employee_ids
            ])

        return True, f"{len(employee_ids)} employees assigned successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# IMPORT EMPLOYEES FROM CSV / EXCEL
# ============================================================

def import_employees(file):
    try:
        if file.name.lower().endswith(".csv"):
            dataframe = pd.read_csv(file)
        else:
            dataframe = pd.read_excel(file)

        required_columns = ["employee_code", "full_name"]

        missing = [
            column for column in required_columns
            if column not in dataframe.columns
        ]

        if missing:
            return 0, [
                "Missing required columns: " + ", ".join(missing)
            ]

        pods = get_pods()
        pod_lookup = {
            pod["pod_name"]: pod["id"]
            for pod in pods
        }

        imported = 0
        errors = []

        with get_connection() as connection:
            for index, row in dataframe.iterrows():
                try:
                    employee_code = str(row["employee_code"]).strip()
                    full_name = str(row["full_name"]).strip()

                    if not employee_code or not full_name:
                        raise ValueError(
                            "Employee code and name are required."
                        )

                    email = row.get("email", None)
                    phone = row.get("phone", None)
                    pod_name = row.get("pod_name", None)

                    email = (
                        None if pd.isna(email)
                        else str(email).strip() or None
                    )

                    phone = (
                        None if pd.isna(phone)
                        else str(phone).strip() or None
                    )

                    pod_name = (
                        None if pd.isna(pod_name)
                        else str(pod_name).strip()
                    )

                    pod_id = pod_lookup.get(pod_name)

                    employment_type = row.get(
                        "employment_type", "Full-time"
                    )

                    if pd.isna(employment_type):
                        employment_type = "Full-time"

                    daily_capacity = row.get("daily_capacity", 8)

                    if pd.isna(daily_capacity):
                        daily_capacity = 8

                    connection.execute("""
                        INSERT INTO employees (
                            employee_code, full_name, email, phone,
                            pod_id, employment_type,
                            daily_capacity, is_active
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    """, (
                        employee_code,
                        full_name,
                        email,
                        phone,
                        pod_id,
                        str(employment_type),
                        float(daily_capacity)
                    ))

                    imported += 1

                except Exception as error:
                    errors.append(f"Row {index + 2}: {error}")

        return imported, errors

    except Exception as error:
        return 0, [str(error)]


# ============================================================
# EMPLOYEE MANAGEMENT INTERFACE
# ============================================================

def render_employee_management():

    st.title("👥 Employee Management")
    st.write("Add, edit, import and manage your workforce.")

    employees = get_employees()

    active_employees = [
        e for e in employees if e["is_active"] == 1
    ]

    inactive_employees = [
        e for e in employees if e["is_active"] == 0
    ]

    col1, col2, col3 = st.columns(3)

    col1.metric("Total Employees", len(employees))
    col2.metric("Active Employees", len(active_employees))
    col3.metric("Inactive Employees", len(inactive_employees))

    st.divider()

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "➕ Add Employee",
        "📋 Employee Directory",
        "✏️ Edit Employee",
        "📤 Import Employees",
        "👥 Bulk Pod Assignment"
    ])

    pods = get_pods()

    pod_options = {"Unassigned": None}

    for pod in pods:
        pod_options[pod["pod_name"]] = pod["id"]

    # --------------------------------------------------------
    # ADD EMPLOYEE
    # --------------------------------------------------------

    with tab1:
        st.subheader("Add New Employee")

        with st.form("add_employee_form"):
            col1, col2 = st.columns(2)

            with col1:
                employee_code = st.text_input("Employee Code *")
                full_name = st.text_input("Full Name *")
                email = st.text_input("Email Address")

            with col2:
                phone = st.text_input("Phone Number")
                pod_name = st.selectbox(
                    "Assign Pod", list(pod_options.keys())
                )
                employment_type = st.selectbox(
                    "Employment Type",
                    ["Full-time", "Part-time", "Contract", "Intern"]
                )

            daily_capacity = st.number_input(
                "Daily Working Capacity (Hours)",
                min_value=1.0,
                max_value=24.0,
                value=8.0,
                step=0.5
            )

            submitted = st.form_submit_button(
                "Add Employee",
                use_container_width=True
            )

            if submitted:
                if not employee_code.strip():
                    st.error("Employee code is required.")
                elif not full_name.strip():
                    st.error("Employee name is required.")
                elif email and ("@" not in email or "." not in email):
                    st.error("Please enter a valid email.")
                else:
                    success, message = add_employee(
                        employee_code,
                        full_name,
                        email,
                        phone,
                        pod_options[pod_name],
                        employment_type,
                        daily_capacity
                    )

                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)

    # --------------------------------------------------------
    # EMPLOYEE DIRECTORY
    # --------------------------------------------------------

    with tab2:
        st.subheader("Employee Directory")

        search = st.text_input(
            "Search by employee name or code"
        )

        status_filter = st.selectbox(
            "Employee Status",
            ["All", "Active", "Inactive"]
        )

        filtered = employees

        if status_filter == "Active":
            filtered = [
                e for e in filtered if e["is_active"] == 1
            ]
        elif status_filter == "Inactive":
            filtered = [
                e for e in filtered if e["is_active"] == 0
            ]

        if search:
            filtered = [
                e for e in filtered
                if search.lower() in e["full_name"].lower()
                or search.lower() in e["employee_code"].lower()
            ]

        if filtered:
            dataframe = pd.DataFrame(filtered)

            dataframe = dataframe.rename(columns={
                "employee_code": "Employee Code",
                "full_name": "Employee Name",
                "email": "Email",
                "phone": "Phone",
                "pod_name": "Pod",
                "employment_type": "Employment Type",
                "daily_capacity": "Daily Capacity (Hours)",
                "is_active": "Active"
            })

            dataframe["Active"] = dataframe["Active"].map({
                1: "Yes",
                0: "No"
            })

            display_columns = [
                "Employee Code",
                "Employee Name",
                "Email",
                "Phone",
                "Pod",
                "Employment Type",
                "Daily Capacity (Hours)",
                "Active"
            ]

            st.dataframe(
                dataframe[display_columns],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No matching employees found.")

    # --------------------------------------------------------
    # EDIT EMPLOYEE
    # --------------------------------------------------------

    with tab3:
        st.subheader("Edit Employee Details")

        if not employees:
            st.info("Add an employee first.")
        else:
            employee_lookup = {
                f'{e["employee_code"]} - {e["full_name"]}': e
                for e in employees
            }

            selected_label = st.selectbox(
                "Select Employee",
                list(employee_lookup.keys())
            )

            selected = employee_lookup[selected_label]

            with st.form("edit_employee_form"):
                col1, col2 = st.columns(2)

                with col1:
                    edit_code = st.text_input(
                        "Employee Code",
                        value=selected["employee_code"]
                    )
                    edit_name = st.text_input(
                        "Full Name",
                        value=selected["full_name"]
                    )
                    edit_email = st.text_input(
                        "Email",
                        value=selected["email"] or ""
                    )

                with col2:
                    edit_phone = st.text_input(
                        "Phone",
                        value=selected["phone"] or ""
                    )

                    current_pod = next(
                        (
                            name for name, pod_id in pod_options.items()
                            if pod_id == selected["pod_id"]
                        ),
                        "Unassigned"
                    )

                    edit_pod = st.selectbox(
                        "Pod",
                        list(pod_options.keys()),
                        index=list(pod_options.keys()).index(current_pod)
                    )

                    employment_types = [
                        "Full-time", "Part-time", "Contract", "Intern"
                    ]

                    current_type = selected["employment_type"]

                    if current_type not in employment_types:
                        current_type = "Full-time"

                    edit_type = st.selectbox(
                        "Employment Type",
                        employment_types,
                        index=employment_types.index(current_type)
                    )

                edit_capacity = st.number_input(
                    "Daily Working Capacity (Hours)",
                    min_value=1.0,
                    max_value=24.0,
                    value=float(selected["daily_capacity"])
                )

                save_changes = st.form_submit_button(
                    "Save Changes",
                    use_container_width=True
                )

                if save_changes:
                    if not edit_code.strip() or not edit_name.strip():
                        st.error("Employee code and name are required.")
                    elif edit_email and (
                        "@" not in edit_email or "." not in edit_email
                    ):
                        st.error("Enter a valid email.")
                    else:
                        success, message = update_employee(
                            selected["id"],
                            edit_code,
                            edit_name,
                            edit_email,
                            edit_phone,
                            pod_options[edit_pod],
                            edit_type,
                            edit_capacity
                        )

                        if success:
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)

            st.divider()
            st.write("**Employee Account Status**")

            if selected["is_active"] == 1:
                if st.button(
                    "Deactivate Employee",
                    key="deactivate_employee"
                ):
                    success, message = change_employee_status(
                        selected["id"], False
                    )
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
            else:
                if st.button(
                    "Reactivate Employee",
                    key="reactivate_employee"
                ):
                    success, message = change_employee_status(
                        selected["id"], True
                    )
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)

    # --------------------------------------------------------
    # IMPORT EMPLOYEES
    # --------------------------------------------------------

    with tab4:
        st.subheader("Bulk Employee Import")

        st.write(
            "Upload a CSV or Excel file to add multiple employees."
        )

        st.info(
            "Required: employee_code, full_name. "
            "Optional: email, phone, pod_name, "
            "employment_type, daily_capacity."
        )

        uploaded_file = st.file_uploader(
            "Upload Employee File",
            type=["csv", "xlsx"],
            key="employee_import_file"
        )

        if uploaded_file:
            if st.button("Import Employee Records"):
                imported, errors = import_employees(uploaded_file)

                if imported:
                    st.success(
                        f"{imported} employees imported successfully."
                    )

                if errors:
                    st.warning(
                        f"{len(errors)} records could not be imported."
                    )
                    for error in errors:
                        st.write(f"• {error}")

                st.rerun()

    # --------------------------------------------------------
    # BULK POD ASSIGNMENT - NEW
    # --------------------------------------------------------

    with tab5:
        st.subheader("Assign Employees to Pods")

        st.write(
            "Select multiple employees and assign them to one pod "
            "at the same time."
        )

        current_employees = get_employees()

        unassigned = [
            e for e in current_employees
            if e["is_active"] == 1 and e["pod_id"] is None
        ]

        assigned = [
            e for e in current_employees
            if e["is_active"] == 1 and e["pod_id"] is not None
        ]

        col1, col2, col3 = st.columns(3)

        col1.metric("Unassigned Employees", len(unassigned))
        col2.metric("Assigned Employees", len(assigned))
        col3.metric("Active Pods", len(pods))

        if not pods:
            st.warning("Create pods before assigning employees.")

        else:
            st.info(
                "You can assign employees in groups. "
                "For our sample data, aim for 10 employees per pod."
            )

            if not unassigned:
                st.success("All active employees have been assigned.")
            else:
                with st.form("bulk_pod_assignment_form"):
                    selected_pod_name = st.selectbox(
                        "Choose Destination Pod",
                        [pod["pod_name"] for pod in pods]
                    )

                    employee_lookup = {
                        f'{e["employee_code"]} - {e["full_name"]}': e["id"]
                        for e in unassigned
                    }

                    selected_employees = st.multiselect(
                        "Select Employees",
                        options=list(employee_lookup.keys()),
                        help="Select the employees you want to assign."
                    )

                    submitted = st.form_submit_button(
                        "Assign Selected Employees",
                        use_container_width=True
                    )

                    if submitted:
                        if not selected_employees:
                            st.error("Please select at least one employee.")
                        else:
                            selected_pod_id = next(
                                pod["id"] for pod in pods
                                if pod["pod_name"] == selected_pod_name
                            )

                            employee_ids = [
                                employee_lookup[label]
                                for label in selected_employees
                            ]

                            success, message = bulk_assign_employees(
                                employee_ids,
                                selected_pod_id
                            )

                            if success:
                                st.success(message)
                                st.rerun()
                            else:
                                st.error(message)

        st.divider()
        st.subheader("Current Pod Distribution")

        distribution = get_employees()

        for pod in pods:
            pod_count = sum(
                1 for e in distribution
                if e["pod_id"] == pod["id"] and e["is_active"] == 1
            )

            st.write(f"**{pod['pod_name']}: {pod_count} employees**")
            st.progress(min(pod_count / 10, 1.0))
