import io
import json
from datetime import datetime

import pandas as pd
import streamlit as st
from PIL import Image

from trove_core import (
    build_tile_board,
    image_to_bytes,
    analyse_tile_defects,
    create_room_visual,
    calculate_quotation,
    dataframe_to_csv_bytes,
)


st.set_page_config(
    page_title="Trove Visual Studio",
    page_icon="🏺",
    layout="wide",
)

# -----------------------------
# Session State
# -----------------------------
if "samples" not in st.session_state:
    st.session_state.samples = []

if "quotation_items" not in st.session_state:
    st.session_state.quotation_items = []


# -----------------------------
# Styling
# -----------------------------
st.markdown(
    """
    <style>
    .main-title {
        font-size: 2.4rem;
        font-weight: 800;
        margin-bottom: 0.2rem;
    }
    .sub-title {
        font-size: 1.05rem;
        opacity: 0.78;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 18px;
        padding: 1rem;
        background: rgba(128,128,128,0.06);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Header
# -----------------------------
st.markdown('<div class="main-title">Trove Visual Studio</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-title">Tile sample upload, board generation, defect check, room visualizer and quotation workspace.</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.title("Trove")
    page = st.radio(
        "Workspace",
        [
            "Dashboard",
            "Sample Library",
            "Tile Board",
            "Room Visualizer",
            "Defect Check",
            "Quotation",
            "Export Pack",
        ],
    )

    st.divider()

    st.caption("Project Settings")
    project_name = st.text_input("Project name", "Trove Customer Concept")
    client_name = st.text_input("Client name", "Walk-in Customer")
    gst_rate = st.number_input("GST %", min_value=0.0, max_value=28.0, value=18.0, step=1.0)


# -----------------------------
# Dashboard
# -----------------------------
if page == "Dashboard":
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.metric("Tile Samples", len(st.session_state.samples))

    with c2:
        st.metric("Quotation Items", len(st.session_state.quotation_items))

    with c3:
        if st.session_state.quotation_items:
            df_quote = pd.DataFrame(st.session_state.quotation_items)
            result = calculate_quotation(df_quote, gst_rate)
            st.metric("Grand Total", f"₹{result['grand_total']:,.0f}")
        else:
            st.metric("Grand Total", "₹0")

    with c4:
        st.metric("Visualizer", "Ready")

    st.divider()

    left, right = st.columns([1.1, 0.9])

    with left:
        st.subheader("What this app does")
        st.write(
            """
            Trove Visual Studio is a showroom-side tool for tile consultants, architects,
            interior designers and customers. It helps upload tile photos, build tile boards,
            simulate room looks, check visible defects and prepare simple quotations.
            """
        )

        st.info(
            "Use the sidebar to upload samples first. Then generate boards, room mockups and quotation exports."
        )

    with right:
        st.subheader("Suggested showroom flow")
        st.write(
            """
            1. Upload available tile samples  
            2. Review surface quality and visible defects  
            3. Create a tile board  
            4. Upload room photo and generate look  
            5. Prepare quotation  
            6. Export customer pack  
            """
        )


# -----------------------------
# Sample Library
# -----------------------------
elif page == "Sample Library":
    st.subheader("Upload Tile Samples")

    uploaded = st.file_uploader(
        "Upload tile photos",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
    )

    if uploaded:
        for file in uploaded:
            image = Image.open(file).convert("RGB")

            exists = any(sample["name"] == file.name for sample in st.session_state.samples)
            if not exists:
                metrics = analyse_tile_defects(image)
                st.session_state.samples.append(
                    {
                        "name": file.name,
                        "image": image,
                        "metrics": metrics,
                    }
                )

        st.success(f"{len(uploaded)} file(s) processed.")

    st.divider()

    if not st.session_state.samples:
        st.warning("No samples uploaded yet.")
    else:
        st.subheader("Available Sample Library")

        cols = st.columns(3)

        for idx, sample in enumerate(st.session_state.samples):
            with cols[idx % 3]:
                st.image(sample["image"], caption=sample["name"], use_container_width=True)

                metrics = sample["metrics"]
                st.caption(
                    f"Quality score: {metrics['quality_score']}/100 | "
                    f"Risk: {metrics['risk_level']}"
                )

                if st.button("Remove", key=f"remove_{idx}"):
                    st.session_state.samples.pop(idx)
                    st.rerun()


# -----------------------------
# Tile Board
# -----------------------------
elif page == "Tile Board":
    st.subheader("Tile Board Generator")

    if not st.session_state.samples:
        st.warning("Upload tile samples first.")
    else:
        names = [sample["name"] for sample in st.session_state.samples]
        selected_names = st.multiselect("Choose samples for board", names, default=names[:4])

        col1, col2, col3 = st.columns(3)

        with col1:
            rows = st.slider("Rows", 1, 8, 3)

        with col2:
            cols = st.slider("Columns", 1, 8, 4)

        with col3:
            tile_px = st.slider("Tile size px", 120, 420, 220)

        selected_images = [
            sample["image"]
            for sample in st.session_state.samples
            if sample["name"] in selected_names
        ]

        if selected_images:
            board = build_tile_board(selected_images, rows=rows, cols=cols, tile_px=tile_px)
            st.image(board, caption="Generated Tile Board", use_container_width=True)

            st.download_button(
                "Download tile board PNG",
                data=image_to_bytes(board),
                file_name="trove_tile_board.png",
                mime="image/png",
            )
        else:
            st.warning("Select at least one sample.")


# -----------------------------
# Room Visualizer
# -----------------------------
elif page == "Room Visualizer":
    st.subheader("Room Visualizer")

    room_file = st.file_uploader(
        "Upload room photo",
        type=["png", "jpg", "jpeg", "webp"],
        key="room_upload",
    )

    if not st.session_state.samples:
        st.warning("Upload tile samples first.")
    elif room_file is None:
        st.info("Upload a room photo to generate a quick concept look.")
    else:
        room_image = Image.open(room_file).convert("RGB")

        names = [sample["name"] for sample in st.session_state.samples]
        selected_name = st.selectbox("Choose tile sample", names)

        opacity = st.slider("Tile overlay opacity", 0.1, 0.9, 0.45, 0.05)
        area = st.selectbox(
            "Apply tile to area",
            ["Floor / lower half", "Back wall / middle band", "Full image concept"],
        )

        tile_image = next(
            sample["image"]
            for sample in st.session_state.samples
            if sample["name"] == selected_name
        )

        visual = create_room_visual(
            room_image=room_image,
            tile_image=tile_image,
            opacity=opacity,
            area=area,
        )

        c1, c2 = st.columns(2)

        with c1:
            st.image(room_image, caption="Original Room", use_container_width=True)

        with c2:
            st.image(visual, caption="Trove Visualized Look", use_container_width=True)

        st.download_button(
            "Download visualized room PNG",
            data=image_to_bytes(visual),
            file_name="trove_room_visualizer.png",
            mime="image/png",
        )


# -----------------------------
# Defect Check
# -----------------------------
elif page == "Defect Check":
    st.subheader("Visible Defect Check")

    st.write(
        """
        This is a showroom-side visual screening tool. It does not replace laboratory testing,
        but it helps flag possible visible issues such as blur, uneven lighting, stains,
        strong edge noise or surface inconsistency.
        """
    )

    if not st.session_state.samples:
        st.warning("Upload tile samples first.")
    else:
        rows = []

        for sample in st.session_state.samples:
            metrics = sample["metrics"]
            rows.append(
                {
                    "Sample": sample["name"],
                    "Quality Score": metrics["quality_score"],
                    "Risk Level": metrics["risk_level"],
                    "Sharpness": metrics["sharpness"],
                    "Brightness": metrics["brightness"],
                    "Contrast": metrics["contrast"],
                    "Edge Intensity": metrics["edge_intensity"],
                    "Possible Issues": ", ".join(metrics["possible_issues"]),
                }
            )

        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True)

        selected = st.selectbox("Inspect sample", [sample["name"] for sample in st.session_state.samples])
        sample = next(s for s in st.session_state.samples if s["name"] == selected)

        c1, c2 = st.columns([0.8, 1.2])

        with c1:
            st.image(sample["image"], caption=sample["name"], use_container_width=True)

        with c2:
            st.json(sample["metrics"])

        st.download_button(
            "Download defect report CSV",
            data=dataframe_to_csv_bytes(df),
            file_name="trove_defect_report.csv",
            mime="text/csv",
        )


# -----------------------------
# Quotation
# -----------------------------
elif page == "Quotation":
    st.subheader("Customer Quotation")

    st.write("Add quotation items manually or upload a CSV.")

    with st.expander("Upload quotation CSV"):
        st.caption("Expected columns: item, area_sqft, rate_per_sqft, quantity_boxes")
        quotation_csv = st.file_uploader(
            "Upload CSV",
            type=["csv"],
            key="quotation_csv",
        )

        if quotation_csv:
            df_uploaded = pd.read_csv(quotation_csv)
            required = {"item", "area_sqft", "rate_per_sqft", "quantity_boxes"}

            if required.issubset(df_uploaded.columns):
                st.session_state.quotation_items = df_uploaded.to_dict("records")
                st.success("Quotation CSV loaded.")
            else:
                st.error("CSV must contain: item, area_sqft, rate_per_sqft, quantity_boxes")

    st.divider()

    with st.form("manual_quote_form"):
        c1, c2, c3, c4 = st.columns(4)

        with c1:
            item = st.text_input("Item / Tile name")

        with c2:
            area_sqft = st.number_input("Area sq.ft", min_value=0.0, value=100.0, step=5.0)

        with c3:
            rate_per_sqft = st.number_input("Rate / sq.ft ₹", min_value=0.0, value=120.0, step=5.0)

        with c4:
            quantity_boxes = st.number_input("Boxes", min_value=0.0, value=5.0, step=1.0)

        submitted = st.form_submit_button("Add item")

        if submitted:
            if item.strip():
                st.session_state.quotation_items.append(
                    {
                        "item": item.strip(),
                        "area_sqft": area_sqft,
                        "rate_per_sqft": rate_per_sqft,
                        "quantity_boxes": quantity_boxes,
                    }
                )
                st.success("Item added.")
            else:
                st.error("Enter item name.")

    st.divider()

    if not st.session_state.quotation_items:
        st.warning("No quotation items yet.")
    else:
        df_quote = pd.DataFrame(st.session_state.quotation_items)
        result = calculate_quotation(df_quote, gst_rate)
        df_result = result["items"]

        st.dataframe(df_result, use_container_width=True)

        c1, c2, c3 = st.columns(3)

        with c1:
            st.metric("Subtotal", f"₹{result['subtotal']:,.2f}")

        with c2:
            st.metric("GST", f"₹{result['gst_amount']:,.2f}")

        with c3:
            st.metric("Grand Total", f"₹{result['grand_total']:,.2f}")

        st.download_button(
            "Download quotation CSV",
            data=dataframe_to_csv_bytes(df_result),
            file_name="trove_quotation.csv",
            mime="text/csv",
        )

        if st.button("Clear quotation"):
            st.session_state.quotation_items = []
            st.rerun()


# -----------------------------
# Export Pack
# -----------------------------
elif page == "Export Pack":
    st.subheader("Export Customer Pack")

    export_data = {
        "project_name": project_name,
        "client_name": client_name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sample_count": len(st.session_state.samples),
        "samples": [
            {
                "name": sample["name"],
                "defect_metrics": sample["metrics"],
            }
            for sample in st.session_state.samples
        ],
        "quotation_items": st.session_state.quotation_items,
        "gst_rate": gst_rate,
    }

    if st.session_state.quotation_items:
        quote_df = pd.DataFrame(st.session_state.quotation_items)
        quote_result = calculate_quotation(quote_df, gst_rate)
        export_data["quotation_summary"] = {
            "subtotal": quote_result["subtotal"],
            "gst_amount": quote_result["gst_amount"],
            "grand_total": quote_result["grand_total"],
        }

    st.json(export_data)

    st.download_button(
        "Download customer pack JSON",
        data=json.dumps(export_data, indent=2).encode("utf-8"),
        file_name="trove_customer_pack.json",
        mime="application/json",
    )