
import streamlit as st
import pandas as pd

from modules.database import get_connection


# ============================================================
# ROSTERIQ - BRAND MANAGEMENT
# ============================================================

SAMPLE_BRANDS = [
    ("Nykaa", "Indian beauty, cosmetics and fashion retailer"),
    ("boAt", "Indian consumer electronics and audio brand"),
    ("Myntra", "Indian fashion and lifestyle ecommerce retailer"),
    ("Mamaearth", "Indian personal care and skincare brand"),
    ("Flipkart", "Indian ecommerce and online retail platform"),
    ("Nike", "American sportswear, footwear and accessories brand"),
    ("Apple", "American technology and consumer electronics brand"),
    ("Amazon", "American ecommerce and technology company"),
    ("Sephora", "Beauty and cosmetics retail brand"),
    ("Walmart", "American retail and ecommerce company")
]


def get_brands(include_inactive=True):

    query = """
        SELECT id, brand_name, description, is_active, created_at
        FROM brands
    """

    if not include_inactive:
        query += " WHERE is_active = 1"

    query += " ORDER BY brand_name"

    with get_connection() as connection:
        rows = connection.execute(query).fetchall()

    return [dict(row) for row in rows]


# ============================================================
# ADD BRAND
# ============================================================

def add_brand(brand_name, description):

    try:
        with get_connection() as connection:
            connection.execute("""
                INSERT INTO brands (
                    brand_name, description, is_active
                )
                VALUES (?, ?, 1)
            """, (brand_name.strip(), description.strip()))

        return True, "Brand added successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# BULK ADD SAMPLE BRANDS
# ============================================================

def add_sample_brands():

    added = []
    skipped = []
    errors = []

    with get_connection() as connection:

        for brand_name, description in SAMPLE_BRANDS:

            existing = connection.execute("""
                SELECT id FROM brands
                WHERE LOWER(brand_name) = LOWER(?)
            """, (brand_name,)).fetchone()

            if existing:
                skipped.append(brand_name)
                continue

            try:
                connection.execute("""
                    INSERT INTO brands (
                        brand_name, description, is_active
                    )
                    VALUES (?, ?, 1)
                """, (brand_name, description))

                added.append(brand_name)

            except Exception as error:
                errors.append(f"{brand_name}: {error}")

    return added, skipped, errors


# ============================================================
# UPDATE BRAND
# ============================================================

def update_brand(brand_id, brand_name, description):

    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE brands
                SET brand_name = ?, description = ?
                WHERE id = ?
            """, (brand_name.strip(), description.strip(), brand_id))

        return True, "Brand updated successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# ACTIVATE / DEACTIVATE BRAND
# ============================================================

def change_brand_status(brand_id, active):

    try:
        with get_connection() as connection:
            connection.execute("""
                UPDATE brands
                SET is_active = ?
                WHERE id = ?
            """, (1 if active else 0, brand_id))

        return True, "Brand status updated successfully."

    except Exception as error:
        return False, str(error)


# ============================================================
# BRAND MANAGEMENT INTERFACE
# ============================================================

def render_brand_management():

    st.title("🏷️ Brand Management")

    st.write(
        "Create and manage the brands handled by your company."
    )

    brands = get_brands()

    active_brands = [
        b for b in brands if b["is_active"] == 1
    ]

    inactive_brands = [
        b for b in brands if b["is_active"] == 0
    ]

    col1, col2, col3 = st.columns(3)

    col1.metric("Total Brands", len(brands))
    col2.metric("Active Brands", len(active_brands))
    col3.metric("Inactive Brands", len(inactive_brands))

    st.divider()

    tab1, tab2, tab3, tab4 = st.tabs([
        "➕ Add Brand",
        "📥 Bulk Add Sample Brands",
        "📋 Brand Directory",
        "✏️ Edit Brand"
    ])

    # --------------------------------------------------------
    # ADD ONE BRAND
    # --------------------------------------------------------

    with tab1:

        st.subheader("Add New Brand")

        with st.form("add_brand_form"):

            brand_name = st.text_input("Brand Name *")

            description = st.text_area("Brand Description")

            submitted = st.form_submit_button(
                "Create Brand",
                use_container_width=True
            )

            if submitted:

                if not brand_name.strip():
                    st.error("Brand name is required.")

                else:

                    success, message = add_brand(
                        brand_name, description
                    )

                    if success:
                        st.success(message)
                        st.rerun()

                    elif "UNIQUE constraint failed" in message:
                        st.error("This brand already exists.")

                    else:
                        st.error(message)

    # --------------------------------------------------------
    # BULK ADD SAMPLE BRANDS
    # --------------------------------------------------------

    with tab2:

        st.subheader("Add All 10 Sample Brands")

        st.info(
            "This will add the sample brands below to your "
            "database. Existing brands will be skipped. "
            "No existing employee or other records will be deleted."
        )

        sample_dataframe = pd.DataFrame(
            SAMPLE_BRANDS,
            columns=["Brand Name", "Description"]
        )

        st.dataframe(
            sample_dataframe,
            use_container_width=True,
            hide_index=True
        )

        if st.button(
            "Add All 10 Sample Brands",
            type="primary",
            use_container_width=True
        ):

            added, skipped, errors = add_sample_brands()

            st.session_state["brand_bulk_result"] = {
                "added": added,
                "skipped": skipped,
                "errors": errors
            }

            st.rerun()

        result = st.session_state.get("brand_bulk_result")

        if result:

            st.divider()
            st.subheader("Bulk Import Results")

            st.success(
                f"Successfully added: {len(result['added'])}"
            )

            if result["added"]:
                st.write("**Added brands:**")
                st.write(", ".join(result["added"]))

            if result["skipped"]:
                st.warning(
                    "Already existed and skipped: "
                    + ", ".join(result["skipped"])
                )

            if result["errors"]:
                st.error("Some brands could not be added:")
                for error in result["errors"]:
                    st.write(error)

    # --------------------------------------------------------
    # BRAND DIRECTORY
    # --------------------------------------------------------

    with tab3:

        st.subheader("All Brands")

        status_filter = st.selectbox(
            "Brand Status",
            ["All", "Active", "Inactive"]
        )

        filtered = brands

        if status_filter == "Active":
            filtered = [
                b for b in brands if b["is_active"] == 1
            ]

        elif status_filter == "Inactive":
            filtered = [
                b for b in brands if b["is_active"] == 0
            ]

        if filtered:

            dataframe = pd.DataFrame(filtered)

            dataframe["Status"] = dataframe["is_active"].map({
                1: "Active",
                0: "Inactive"
            })

            dataframe = dataframe.rename(columns={
                "brand_name": "Brand Name",
                "description": "Description",
                "created_at": "Created At"
            })

            st.dataframe(
                dataframe[
                    [
                        "Brand Name",
                        "Description",
                        "Status",
                        "Created At"
                    ]
                ],
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No brands found.")

    # --------------------------------------------------------
    # EDIT BRAND
    # --------------------------------------------------------

    with tab4:

        st.subheader("Edit Brand Details")

        if not brands:

            st.info("Create a brand first.")

        else:

            brand_lookup = {
                f'{b["brand_name"]} (ID: {b["id"]})': b
                for b in brands
            }

            selected_label = st.selectbox(
                "Select Brand",
                list(brand_lookup.keys())
            )

            selected = brand_lookup[selected_label]

            with st.form("edit_brand_form"):

                edit_name = st.text_input(
                    "Brand Name",
                    value=selected["brand_name"]
                )

                edit_description = st.text_area(
                    "Description",
                    value=selected["description"] or ""
                )

                save = st.form_submit_button(
                    "Save Changes",
                    use_container_width=True
                )

                if save:

                    if not edit_name.strip():
                        st.error("Brand name is required.")

                    else:

                        success, message = update_brand(
                            selected["id"],
                            edit_name,
                            edit_description
                        )

                        if success:
                            st.success(message)
                            st.rerun()

                        elif "UNIQUE constraint failed" in message:
                            st.error(
                                "Another brand already uses this name."
                            )

                        else:
                            st.error(message)

            st.divider()

            st.write("**Brand Account Status**")

            if selected["is_active"] == 1:

                if st.button(
                    "Deactivate Brand",
                    key="deactivate_brand"
                ):

                    success, message = change_brand_status(
                        selected["id"], False
                    )

                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)

            else:

                if st.button(
                    "Reactivate Brand",
                    key="reactivate_brand"
                ):

                    success, message = change_brand_status(
                        selected["id"], True
                    )

                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
