
import streamlit as st
import pandas as pd

from modules.database import get_connection


# ============================================================
# ROSTERIQ - PROCESS MANAGEMENT
# ============================================================

SAMPLE_PROCESSES = {
    "Nykaa": [
        ("Customer Support", "Customer queries and assistance", 2),
        ("Order Management", "Order processing and tracking", 1),
        ("Returns and Refunds", "Product returns and refund handling", 1),
    ],
    "boAt": [
        ("Customer Support", "Customer queries and technical assistance", 2),
        ("Warranty Management", "Warranty claims and service requests", 1),
        ("Order Management", "Order processing and tracking", 1),
    ],
    "Myntra": [
        ("Order Management", "Fashion order processing", 1),
        ("Returns Management", "Product returns and exchanges", 2),
        ("Customer Support", "Customer assistance", 1),
    ],
    "Mamaearth": [
        ("Customer Support", "Customer queries and complaints", 1),
        ("Social Media Management", "Social media engagement", 1),
        ("Order Management", "Order processing and tracking", 1),
    ],
    "Flipkart": [
        ("Order Processing", "Order processing and fulfilment", 2),
        ("Seller Support", "Seller queries and assistance", 1),
        ("Returns and Refunds", "Returns and refund management", 2),
    ],
    "Nike": [
        ("Customer Support", "Customer assistance", 1),
        ("Inventory Management", "Stock and inventory tracking", 1),
        ("Order Management", "Online order processing", 1),
    ],
    "Apple": [
        ("Technical Support", "Technical customer assistance", 2),
        ("Service Management", "Repair and service requests", 1),
        ("Customer Support", "General customer assistance", 1),
    ],
    "Amazon": [
        ("Order Fulfilment", "Order processing and fulfilment", 2),
        ("Customer Support", "Customer queries and assistance", 2),
        ("Quality Assurance", "Service quality checks", 1),
    ],
    "Sephora": [
        ("Beauty Consultation Support", "Product and beauty assistance", 1),
        ("Order Management", "Order processing", 1),
        ("Customer Support", "Customer queries", 1),
    ],
    "Walmart": [
        ("Inventory Management", "Stock and inventory operations", 2),
        ("Order Management", "Order processing", 1),
        ("Customer Support", "Customer assistance", 1),
    ],
}


# ============================================================
# DATABASE FUNCTIONS
# ============================================================

def get_brands():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT id, brand_name
            FROM brands
            WHERE is_active = 1
            ORDER BY brand_name
        """).fetchall()

    return [dict(row) for row in rows]


def get_processes():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                p.id,
                p.brand_id,
                b.brand_name,
                p.process_name,
                p.description,
                p.minimum_staff,
                p.duration_hours,
                p.operating_rule,
                p.is_active,
                p.created_at
            FROM processes p
            JOIN brands b ON p.brand_id = b.id
            ORDER BY b.brand_name, p.process_name
        """).fetchall()

    return [dict(row) for row in rows]


def add_process(
    brand_id,
    process_name,
    description,
    minimum_staff,
    duration_hours,
    operating_rule
):
    try:
        with get_connection() as connection:
            connection.execute("""
                INSERT INTO processes (
                    brand_id,
                    process_name,
                    description,
                    minimum_staff,
                    duration_hours,
                    operating_rule,
                    is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, 1)
            """, (
                brand_id,
                process_name.strip(),
                description.strip(),
                minimum_staff,
                duration_hours,
                operating_rule
            ))

        return True, "Process added successfully."

    except Exception as error:
        return False, str(error)


def update_process(
    process_id,
    process_name,
    description,
    minimum_staff,
    duration_hours,
    operating_rule
):
    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE processes
                SET process_name = ?,
                    description = ?,
                    minimum_staff = ?,
                    duration_hours = ?,
                    operating_rule = ?
                WHERE id = ?
            """, (
                process_name.strip(),
                description.strip(),
                minimum_staff,
                duration_hours,
                operating_rule,
                process_id
            ))

        return True, "Process updated successfully."

    except Exception as error:
        return False, str(error)


def change_process_status(process_id, active):
    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE processes
                SET is_active = ?
                WHERE id = ?
            """, (
                1 if active else 0,
                process_id
            ))

        return True, "Process status updated successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# BULK CREATE SAMPLE PROCESSES
# ============================================================

def add_sample_processes():
    added = []
    skipped = []
    errors = []

    with get_connection() as connection:
        for brand_name, process_list in SAMPLE_PROCESSES.items():

            brand = connection.execute("""
                SELECT id
                FROM brands
                WHERE LOWER(brand_name) = LOWER(?)
            """, (brand_name,)).fetchone()

            if not brand:
                errors.append(
                    f"{brand_name}: Brand not found. Create the brand first."
                )
                continue

            brand_id = brand["id"]

            for process_name, description, minimum_staff in process_list:

                existing = connection.execute("""
                    SELECT id
                    FROM processes
                    WHERE brand_id = ?
                    AND LOWER(process_name) = LOWER(?)
                """, (brand_id, process_name)).fetchone()

                if existing:
                    skipped.append(f"{brand_name} - {process_name}")
                    continue

                try:
                    connection.execute("""
                        INSERT INTO processes (
                            brand_id,
                            process_name,
                            description,
                            minimum_staff,
                            duration_hours,
                            operating_rule,
                            is_active
                        )
                        VALUES (?, ?, ?, ?, 4, 'daily', 1)
                    """, (
                        brand_id,
                        process_name,
                        description,
                        minimum_staff
                    ))

                    added.append(f"{brand_name} - {process_name}")

                except Exception as error:
                    errors.append(
                        f"{brand_name} - {process_name}: {error}"
                    )

    return added, skipped, errors


# ============================================================
# PROCESS MANAGEMENT INTERFACE
# ============================================================

def render_process_management():

    st.title("⚙️ Process Management")

    st.write(
        "Create and manage processes, staffing requirements "
        "and daily task durations for each brand."
    )

    brands = get_brands()
    processes = get_processes()

    active_processes = [
        p for p in processes if p["is_active"] == 1
    ]

    inactive_processes = [
        p for p in processes if p["is_active"] == 0
    ]

    col1, col2, col3 = st.columns(3)

    col1.metric("Total Processes", len(processes))
    col2.metric("Active Processes", len(active_processes))
    col3.metric("Inactive Processes", len(inactive_processes))

    st.divider()

    tab1, tab2, tab3, tab4 = st.tabs([
        "Add Process",
        "Bulk Sample Processes",
        "Process Directory",
        "Edit Process"
    ])

    # --------------------------------------------------------
    # ADD PROCESS
    # --------------------------------------------------------

    with tab1:

        st.subheader("Add New Process")

        if not brands:
            st.warning("Please create an active brand first.")

        else:
            brand_lookup = {
                b["brand_name"]: b["id"]
                for b in brands
            }

            with st.form("add_process_form"):

                selected_brand = st.selectbox(
                    "Select Brand",
                    list(brand_lookup.keys())
                )

                process_name = st.text_input(
                    "Process Name *",
                    placeholder="Example: Customer Support"
                )

                description = st.text_area(
                    "Process Description"
                )

                minimum_staff = st.number_input(
                    "Minimum Employees Required",
                    min_value=1,
                    max_value=100,
                    value=1,
                    step=1
                )

                duration_hours = st.number_input(
                    "Task Duration (Hours)",
                    min_value=0.5,
                    max_value=12.0,
                    value=4.0,
                    step=0.5,
                    help="Estimated hours required by one employee "
                         "to complete this process for one day."
                )

                operating_rule = st.selectbox(
                    "Basic Operating Rule",
                    [
                        "daily",
                        "weekdays",
                        "exclude_sundays",
                        "exclude_public_holidays"
                    ],
                    format_func=lambda x: {
                        "daily": "Every day",
                        "weekdays": "Monday to Friday",
                        "exclude_sundays": "Every day except Sunday",
                        "exclude_public_holidays":
                            "Every day except public holidays"
                    }[x]
                )

                submitted = st.form_submit_button(
                    "Create Process",
                    use_container_width=True
                )

                if submitted:

                    if not process_name.strip():
                        st.error("Process name is required.")

                    else:
                        success, message = add_process(
                            brand_lookup[selected_brand],
                            process_name,
                            description,
                            int(minimum_staff),
                            float(duration_hours),
                            operating_rule
                        )

                        if success:
                            st.success(message)
                            st.rerun()

                        elif "UNIQUE constraint failed" in message:
                            st.error(
                                "This process already exists for this brand."
                            )

                        else:
                            st.error(message)

    # --------------------------------------------------------
    # BULK SAMPLE PROCESSES
    # --------------------------------------------------------

    with tab2:

        st.subheader("Create Sample Processes for 10 Brands")

        st.info(
            "Creates 30 sample processes across 10 brands. "
            "Existing processes are skipped. New processes receive "
            "a default task duration of 4 hours."
        )

        sample_rows = []

        for brand_name, process_list in SAMPLE_PROCESSES.items():
            for name, description, staff in process_list:
                sample_rows.append({
                    "Brand": brand_name,
                    "Process": name,
                    "Minimum Staff": staff,
                    "Task Duration (Hours)": 4
                })

        st.dataframe(
            pd.DataFrame(sample_rows),
            use_container_width=True,
            hide_index=True
        )

        if st.button(
            "Create All Sample Processes",
            type="primary",
            use_container_width=True
        ):

            added, skipped, errors = add_sample_processes()

            st.session_state["process_bulk_result"] = {
                "added": added,
                "skipped": skipped,
                "errors": errors
            }

            st.rerun()

        result = st.session_state.get("process_bulk_result")

        if result:

            st.divider()
            st.subheader("Import Results")

            st.success(
                f"Processes added: {len(result['added'])}"
            )

            if result["skipped"]:
                st.warning(
                    f"Already existing and skipped: "
                    f"{len(result['skipped'])}"
                )

            if result["errors"]:
                st.error("Some processes could not be added.")

                for error in result["errors"]:
                    st.write(error)

    # --------------------------------------------------------
    # PROCESS DIRECTORY
    # --------------------------------------------------------

    with tab3:

        st.subheader("Process Directory")

        if processes:

            brand_filter = st.selectbox(
                "Filter by Brand",
                ["All Brands"] +
                sorted(set(p["brand_name"] for p in processes))
            )

            status_filter = st.selectbox(
                "Process Status",
                ["All", "Active", "Inactive"]
            )

            filtered = processes

            if brand_filter != "All Brands":
                filtered = [
                    p for p in filtered
                    if p["brand_name"] == brand_filter
                ]

            if status_filter == "Active":
                filtered = [
                    p for p in filtered if p["is_active"] == 1
                ]

            elif status_filter == "Inactive":
                filtered = [
                    p for p in filtered if p["is_active"] == 0
                ]

            if filtered:

                dataframe = pd.DataFrame(filtered)

                dataframe["Status"] = dataframe["is_active"].map({
                    1: "Active",
                    0: "Inactive"
                })

                dataframe = dataframe.rename(columns={
                    "brand_name": "Brand",
                    "process_name": "Process",
                    "description": "Description",
                    "minimum_staff": "Minimum Staff",
                    "duration_hours": "Task Duration (Hours)",
                    "operating_rule": "Operating Rule"
                })

                st.dataframe(
                    dataframe[
                        [
                            "Brand",
                            "Process",
                            "Description",
                            "Minimum Staff",
                            "Task Duration (Hours)",
                            "Operating Rule",
                            "Status"
                        ]
                    ],
                    use_container_width=True,
                    hide_index=True
                )

            else:
                st.info("No matching processes found.")

        else:
            st.info("No processes have been created yet.")

    # --------------------------------------------------------
    # EDIT PROCESS
    # --------------------------------------------------------

    with tab4:

        st.subheader("Edit Process Details")

        if not processes:

            st.info("Create a process first.")

        else:

            process_lookup = {
                f'{p["brand_name"]} - {p["process_name"]} (ID: {p["id"]})': p
                for p in processes
            }

            selected_label = st.selectbox(
                "Select Process",
                list(process_lookup.keys())
            )

            selected = process_lookup[selected_label]

            with st.form("edit_process_form"):

                edit_name = st.text_input(
                    "Process Name",
                    value=selected["process_name"]
                )

                edit_description = st.text_area(
                    "Description",
                    value=selected["description"] or ""
                )

                edit_staff = st.number_input(
                    "Minimum Employees Required",
                    min_value=1,
                    max_value=100,
                    value=max(1, int(selected["minimum_staff"] or 1))
                )

                edit_duration = st.number_input(
                    "Task Duration (Hours)",
                    min_value=0.5,
                    max_value=12.0,
                    value=float(selected["duration_hours"] or 4),
                    step=0.5
                )

                rules = [
                    "daily",
                    "weekdays",
                    "exclude_sundays",
                    "exclude_public_holidays"
                ]

                current_rule = selected["operating_rule"] or "daily"

                if current_rule not in rules:
                    current_rule = "daily"

                edit_rule = st.selectbox(
                    "Operating Rule",
                    rules,
                    index=rules.index(current_rule),
                    format_func=lambda x: {
                        "daily": "Every day",
                        "weekdays": "Monday to Friday",
                        "exclude_sundays": "Every day except Sunday",
                        "exclude_public_holidays":
                            "Every day except public holidays"
                    }[x]
                )

                save = st.form_submit_button(
                    "Save Changes",
                    use_container_width=True
                )

                if save:

                    if not edit_name.strip():
                        st.error("Process name is required.")

                    else:
                        success, message = update_process(
                            selected["id"],
                            edit_name,
                            edit_description,
                            int(edit_staff),
                            float(edit_duration),
                            edit_rule
                        )

                        if success:
                            st.success(message)
                            st.rerun()

                        elif "UNIQUE constraint failed" in message:
                            st.error(
                                "This brand already has a process "
                                "with that name."
                            )

                        else:
                            st.error(message)

            st.divider()

            st.write("**Process Status**")

            if selected["is_active"] == 1:

                if st.button(
                    "Deactivate Process",
                    key="deactivate_process"
                ):

                    success, message = change_process_status(
                        selected["id"], False
                    )

                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)

            else:

                if st.button(
                    "Reactivate Process",
                    key="reactivate_process"
                ):

                    success, message = change_process_status(
                        selected["id"], True
                    )

                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
