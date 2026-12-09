
import streamlit as st
import pandas as pd
from modules.database import get_connection


def get_pods(include_inactive=True):
    with get_connection() as conn:
        query = """
            SELECT
                p.id,
                p.pod_name,
                p.pod_lead_id,
                p.description,
                p.is_active,
                e.full_name AS pod_lead
            FROM pods p
            LEFT JOIN employees e ON p.pod_lead_id = e.id
        """

        if not include_inactive:
            query += " WHERE p.is_active = 1"

        query += " ORDER BY p.pod_name"

        return pd.read_sql_query(query, conn)


def get_active_employees():
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT id, employee_code, full_name
            FROM employees
            WHERE is_active = 1
            ORDER BY full_name
            """,
            conn
        )


def add_pod(pod_name, description, pod_lead_id):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO pods (pod_name, description, pod_lead_id)
            VALUES (?, ?, ?)
            """,
            (pod_name.strip(), description.strip(), pod_lead_id)
        )


def update_pod(pod_id, pod_name, description, pod_lead_id):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE pods
            SET pod_name = ?, description = ?, pod_lead_id = ?
            WHERE id = ?
            """,
            (pod_name.strip(), description.strip(), pod_lead_id, pod_id)
        )


def change_pod_status(pod_id, is_active):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE pods
            SET is_active = ?
            WHERE id = ?
            """,
            (1 if is_active else 0, pod_id)
        )


def render_pod_management():
    st.title("Pod Management")
    st.write("Create and manage operational pods and assign pod leads.")

    tabs = st.tabs([
        "Add Pod",
        "Pod Directory",
        "Edit Pod"
    ])

    # ADD POD
    with tabs[0]:
        st.subheader("Create New Pod")

        with st.form("add_pod_form"):
            pod_name = st.text_input(
                "Pod Name",
                placeholder="Example: Pod Alpha"
            )

            description = st.text_area(
                "Description",
                placeholder="Describe the pod's responsibilities"
            )

            employees = get_active_employees()

            lead_options = {"No pod lead": None}

            for _, employee in employees.iterrows():
                label = (
                    f"{employee['full_name']} "
                    f"({employee['employee_code']})"
                )
                lead_options[label] = int(employee["id"])

            selected_lead = st.selectbox(
                "Pod Lead",
                list(lead_options.keys())
            )

            submitted = st.form_submit_button(
                "Create Pod",
                use_container_width=True
            )

            if submitted:
                if not pod_name.strip():
                    st.error("Please enter a pod name.")
                else:
                    try:
                        add_pod(
                            pod_name,
                            description,
                            lead_options[selected_lead]
                        )
                        st.success(f"{pod_name} created successfully!")
                        st.rerun()
                    except Exception as error:
                        if "UNIQUE constraint failed" in str(error):
                            st.error("A pod with this name already exists.")
                        else:
                            st.error(f"Could not create pod: {error}")

    # POD DIRECTORY
    with tabs[1]:
        st.subheader("All Pods")

        pods = get_pods()

        if pods.empty:
            st.info("No pods created yet.")
        else:
            display = pods.copy()
            display["Status"] = display["is_active"].map(
                {1: "Active", 0: "Inactive"}
            )
            display["Pod Lead"] = display["pod_lead"].fillna("Not assigned")

            st.dataframe(
                display[
                    ["pod_name", "Pod Lead", "description", "Status"]
                ].rename(columns={"pod_name": "Pod Name"}),
                use_container_width=True,
                hide_index=True
            )

            st.metric("Total Pods", len(pods))
            st.metric(
                "Active Pods",
                int((pods["is_active"] == 1).sum())
            )

    # EDIT POD
    with tabs[2]:
        st.subheader("Edit or Deactivate a Pod")

        pods = get_pods()

        if pods.empty:
            st.info("Create a pod first.")
        else:
            pod_options = {
                f"{row['pod_name']} (ID: {row['id']})": int(row["id"])
                for _, row in pods.iterrows()
            }

            selected_pod = st.selectbox(
                "Select Pod",
                list(pod_options.keys())
            )

            pod_id = pod_options[selected_pod]
            selected_data = pods[pods["id"] == pod_id].iloc[0]

            employees = get_active_employees()

            lead_options = {"No pod lead": None}

            for _, employee in employees.iterrows():
                label = (
                    f"{employee['full_name']} "
                    f"({employee['employee_code']})"
                )
                lead_options[label] = int(employee["id"])

            current_lead_id = selected_data["pod_lead_id"]

            selected_lead_label = "No pod lead"

            for label, employee_id in lead_options.items():
                if employee_id == current_lead_id:
                    selected_lead_label = label
                    break

            with st.form("edit_pod_form"):
                new_name = st.text_input(
                    "Pod Name",
                    value=selected_data["pod_name"]
                )

                new_description = st.text_area(
                    "Description",
                    value=selected_data["description"] or ""
                )

                new_lead = st.selectbox(
                    "Pod Lead",
                    list(lead_options.keys()),
                    index=list(lead_options.keys()).index(
                        selected_lead_label
                    )
                )

                save = st.form_submit_button(
                    "Save Changes",
                    use_container_width=True
                )

                if save:
                    if not new_name.strip():
                        st.error("Pod name cannot be empty.")
                    else:
                        try:
                            update_pod(
                                pod_id,
                                new_name,
                                new_description,
                                lead_options[new_lead]
                            )
                            st.success("Pod updated successfully!")
                            st.rerun()
                        except Exception as error:
                            if "UNIQUE constraint failed" in str(error):
                                st.error("Another pod already uses this name.")
                            else:
                                st.error(f"Could not update pod: {error}")

            st.divider()

            if selected_data["is_active"] == 1:
                if st.button("Deactivate This Pod"):
                    change_pod_status(pod_id, False)
                    st.success("Pod deactivated.")
                    st.rerun()
            else:
                if st.button("Reactivate This Pod"):
                    change_pod_status(pod_id, True)
                    st.success("Pod reactivated.")
                    st.rerun()
