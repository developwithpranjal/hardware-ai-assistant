
import os
import html
import json
import pandas as pd
import streamlit as st

from google import genai

from main import (
    APP_NAME,
    MODEL_NAME,
    create_chat,
    classify_api_error,
    TOOL_EXECUTION_LOG,
    get_system_info,
    get_cpu_info,
    get_ram_info,
    get_gpu_info,
    get_performance_snapshot,
    get_diagnostic_report,
    get_ram_upgrade_assessment,
    get_storage_compatibility_report,
    get_disk_space_info,
    get_performance_history
)

from history_store import get_recent_samples


st.set_page_config(
    page_title="Hardware AI | Command Center",
    page_icon="💻",
    layout="wide",
    initial_sidebar_state="expanded"
)


st.markdown("""


<style>
:root {
    color-scheme: light;
}

.stApp,
[data-testid="stAppViewContainer"] {
    background: #F4F7FB !important;
    color: #243247 !important;
}

[data-testid="stHeader"] {
    background: rgba(244,247,251,.96) !important;
}

.block-container {
    max-width: 1480px;
    padding: 2rem 2.5rem 3rem;
}

h1, h2, h3, h4 {
    color: #15243A !important;
    font-family: "Inter", sans-serif !important;
    font-weight: 700 !important;
}

p, li, label,
[data-testid="stMarkdownContainer"],
[data-testid="stWidgetLabel"] p {
    color: #34445B !important;
}

[data-testid="stSidebar"] {
    background: #FFFFFF !important;
    border-right: 1px solid #E2E8F0 !important;
}

[data-testid="stSidebar"] * {
    color: #34445B;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label p {
    color: #34445B !important;
    font-weight: 550;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background: #EFF6FF;
    border-radius: 8px;
}

.hero {
    background: linear-gradient(120deg, #EAF2FF, #F8FBFF);
    border: 1px solid #D7E5F8;
    border-radius: 17px;
    padding: 30px;
    margin-bottom: 24px;
}

.eyebrow {
    color: #2563EB !important;
    font-size: 11px;
    font-weight: 750;
    letter-spacing: 1.8px;
}

.hero h1 {
    color: #142640 !important;
    font-size: 34px !important;
}

.hero p {
    color: #56677F !important;
    font-size: 14px;
}

.section-label {
    color: #738198 !important;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
}

.metric-card {
    background: #FFFFFF;
    border: 1px solid #E3EAF3;
    border-radius: 14px;
    padding: 20px;
    min-height: 125px;
    box-shadow: 0 3px 12px rgba(28,48,80,.045);
}

.metric-label {
    color: #64748B !important;
    font-size: 12px;
    font-weight: 650;
}

.metric-value {
    color: #14243C !important;
    font-size: 28px;
    font-weight: 750;
    margin-top: 10px;
}

.metric-foot {
    color: #718096 !important;
    font-size: 11px;
    margin-top: 5px;
}

.info-card,
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #FFFFFF;
    border-color: #E2E8F0 !important;
    border-radius: 13px;
}

.status-pill {
    display: inline-block;
    background: #E8F8F2;
    color: #087E65 !important;
    border: 1px solid #B8E9D7;
    border-radius: 30px;
    padding: 6px 11px;
    font-size: 11px;
    font-weight: 750;
}

div.stButton > button {
    background: #FFFFFF !important;
    color: #25364C !important;
    border: 1px solid #D5DFEB !important;
    border-radius: 9px;
    font-weight: 650;
}

div.stButton > button:hover {
    background: #EFF6FF !important;
    border-color: #8CB7F3 !important;
    color: #1D4ED8 !important;
}

div.stButton > button[kind="primary"] {
    background: #2563EB !important;
    color: #FFFFFF !important;
    border: 1px solid #2563EB !important;
}

[data-testid="stMetric"] {
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 13px;
    padding: 17px;
    box-shadow: 0 3px 12px rgba(28,48,80,.04);
}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p {
    color: #64748B !important;
}

[data-testid="stMetricValue"] {
    color: #172B45 !important;
}

input, textarea,
[data-baseweb="input"],
[data-baseweb="textarea"] {
    background: #FFFFFF !important;
    color: #172033 !important;
    border-color: #CBD5E1 !important;
}

input::placeholder,
textarea::placeholder {
    color: #94A3B8 !important;
}

[data-testid="stChatMessage"] {
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 12px;
}

[data-testid="stChatMessage"] p {
    color: #25364C !important;
}

[data-testid="stPopover"],
[data-testid="stPopoverBody"] {
    background: #FFFFFF !important;
    color: #243247 !important;
    border-color: #DCE4EF !important;
}

[data-testid="stExpander"] {
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 11px;
}

[data-testid="stDataFrame"] {
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}

[data-testid="stProgressBar"] > div > div {
    background: #2563EB;
}

hr {
    border-color: #E2E8F0 !important;
}

footer {
    visibility: hidden;
}
</style>

""", unsafe_allow_html=True)


def safe_call(function):

    try:
        result = function()

        if isinstance(result, dict):
            return result

        return {"data": result}

    except Exception as error:
        return {
            "error": "Inspection failed",
            "details": str(error)
        }


def get_api_key():

    key = os.getenv("GEMINI_API_KEY")

    if key:
        return key

    try:
        return st.secrets.get("GEMINI_API_KEY", "")

    except Exception:
        return ""


def safe_text(value, default="Unavailable"):

    if value is None:
        return default

    text = str(value).strip()

    return text if text else default


def display_gib(value):

    try:
        return f"{float(value):.2f} GiB"

    except (TypeError, ValueError):
        return "N/A"


def metric_card(label, value, detail, icon):

    label = html.escape(str(label))
    value = html.escape(str(value))
    detail = html.escape(str(detail))

    st.markdown(

        f"""
        <div class="metric-card">
            <div class="metric-label">{icon} &nbsp; {label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-foot">{detail}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


def section_heading(title, subtitle):

    st.markdown(f"### {title}")
    st.markdown(
        f'<p class="section-label">{html.escape(subtitle)}</p>',
        unsafe_allow_html=True
    )


def get_cpu_name(data):

    processors = data.get("processors", [])

    if isinstance(processors, list) and processors:

        first = processors[0]

        if isinstance(first, dict):
            return safe_text(first.get("Name"))

    return safe_text(data.get("processor"))


def load_hardware():

    results = {}

    inspections = {
        "system": get_system_info,
        "cpu": get_cpu_info,
        "ram": get_ram_info,
        "gpu": get_gpu_info,
        "performance": get_performance_snapshot,
        "storage": get_storage_compatibility_report,
        "disk_space": get_disk_space_info
    }

    progress = st.progress(
        0,
        text="Initializing hardware inspection..."
    )

    total = len(inspections)

    for index, (name, function) in enumerate(inspections.items()):

        results[name] = safe_call(function)

        progress.progress(
            (index + 1) / total,
            text=f"Inspecting {name.replace('_', ' ').title()}..."
        )

    progress.empty()

    st.session_state.hardware_snapshot = results
    st.session_state.last_scan = pd.Timestamp.now()


def get_storage_devices(snapshot):

    result = snapshot.get("storage", {})

    assessment = result.get("storage_assessment", {})

    if assessment.get("status") != "analysis_completed":
        return []

    return assessment.get("devices", [])


def get_history_frame(minutes):

    try:
        rows = get_recent_samples(minutes)

    except Exception:
        return pd.DataFrame()

    if isinstance(rows, dict):
        rows = rows.get("samples", [])

    if not isinstance(rows, list) or not rows:
        return pd.DataFrame()

    frame = pd.DataFrame(rows)

    if frame.empty:
        return frame

    timestamp_column = next(
        (
            name for name in (
                "timestamp",
                "captured_at",
                "created_at",
                "captured_at_epoch",
                "timestamp_epoch"
            )
            if name in frame.columns
        ),
        None
    )

    if timestamp_column:

        values = frame[timestamp_column]

        if pd.api.types.is_numeric_dtype(values):

            frame["Time"] = pd.to_datetime(
                values,
                unit="s",
                errors="coerce",
                utc=True
            )

        else:

            frame["Time"] = pd.to_datetime(
                values,
                errors="coerce",
                utc=True
            )

    possible_metrics = {
        "cpu_load_percent": "CPU Usage (%)",
        "memory_used_percent": "Memory Usage (%)",
        "cpu_percent": "CPU Usage (%)",
        "memory_percent": "Memory Usage (%)"
    }

    rename = {}

    for original, friendly in possible_metrics.items():

        if original in frame.columns:
            rename[original] = friendly

    frame = frame.rename(columns=rename)

    for column in (
        "CPU Usage (%)",
        "Memory Usage (%)"
    ):

        if column in frame.columns:
            frame[column] = pd.to_numeric(
                frame[column],
                errors="coerce"
            )

    return frame


def initialize_chat(api_key):

    if not api_key:
        return False

    if st.session_state.get("chat_api_key") == api_key:
        return st.session_state.get("gemini_chat") is not None

    try:

        client = genai.Client(api_key=api_key)
        chat = create_chat(client)

        st.session_state.gemini_client = client
        st.session_state.gemini_chat = chat
        st.session_state.chat_api_key = api_key

        return True

    except Exception as error:

        st.session_state.chat_error = classify_api_error(error)

        return False


def render_ai_chat_popup(api_key):

    st.markdown("### Hardware AI Assistant")

    st.caption(
        "Ask questions about your laptop hardware."
    )

    if not api_key:

        st.warning(
            "Gemini API key is not configured."
        )

        return

    if not initialize_chat(api_key):

        st.error(
            st.session_state.get(
                "chat_error",
                "Unable to connect to Gemini."
            )
        )

        return

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    with st.container(height=340, border=True):

        if not st.session_state.chat_messages:

            st.info(
                "Welcome to Hardware AI Assistant. "
                "Ask your first hardware question below."
            )

        else:

            for message in st.session_state.chat_messages[-12:]:

                with st.chat_message(message["role"]):
                    st.markdown(message["content"])

    with st.form(
        "hardware_ai_popup_form",
        clear_on_submit=True
    ):

        prompt = st.text_input(
            "Your question",
            placeholder="Example: Can I upgrade my RAM?"
        )

        submitted = st.form_submit_button(
            "Send message",
            type="primary",
            use_container_width=True
        )

    if submitted and prompt.strip():

        st.session_state.chat_messages.append({
            "role": "user",
            "content": prompt.strip()
        })

        TOOL_EXECUTION_LOG.clear()

        with st.spinner("Gemini is analyzing your question..."):

            try:

                response = (
                    st.session_state.gemini_chat
                    .send_message(prompt.strip())
                )

                answer = (
                    response.text
                    or "No text response was returned."
                )

            except Exception as error:

                answer = classify_api_error(error)

        st.session_state.chat_messages.append({
            "role": "assistant",
            "content": answer
        })

        st.session_state.last_popup_tool_history = list(
            TOOL_EXECUTION_LOG
        )

        st.rerun()

    tool_history = st.session_state.get(
        "last_popup_tool_history", []
    )

    if tool_history:

        with st.expander("View executed hardware tools"):

            for item in tool_history:

                st.markdown(f"**{item['tool']}**")

                st.caption(
                    f"Execution time: "
                    f"{item['duration_seconds']} seconds"
                )

                st.json(item["result"])


if "hardware_snapshot" not in st.session_state:
    st.session_state.hardware_snapshot = None

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

if "tool_history" not in st.session_state:
    st.session_state.tool_history = []

if "last_scan" not in st.session_state:
    st.session_state.last_scan = None


api_key = get_api_key()


with st.sidebar:

    st.markdown(
        """
        <div class="sidebar-brand">⌘ Hardware AI</div>
        <div class="sidebar-caption">
            INTELLIGENT SYSTEM COMMAND CENTER
        </div>
        """,
        unsafe_allow_html=True
    )

    st.divider()

    page = st.radio(
        "WORKSPACE",
        [
            "Overview",
            "Diagnostics",
            "RAM Upgrade",
            "Storage",
            "Performance History"

        ],
        label_visibility="visible"
    )

    st.divider()

    if api_key:
        st.markdown(
            '<span class="status-pill">● GEMINI CONNECTED</span>',
            unsafe_allow_html=True
        )
    else:
        st.warning("Local-only mode")

    st.markdown("<br>", unsafe_allow_html=True)

    if st.button(
        "↻  Refresh Hardware",
        type="primary",
        use_container_width=True
    ):
        load_hardware()

    if st.session_state.last_scan is not None:

        st.caption(
            "Last scan: "
            + st.session_state.last_scan.strftime(
                "%d %b %Y · %H:%M:%S"
            )
        )

    st.divider()

    st.markdown("**SYSTEM INFORMATION**")
    st.caption(f"Platform: {os.name}")
    st.caption(f"Python: {os.sys.version.split()[0]}")

    st.divider()

    st.caption(
        "Hardware inspection runs locally. Relevant information "
        "is transmitted to Gemini when cloud AI is used. "
        "Performance history is stored in local SQLite."
    )


if st.session_state.hardware_snapshot is None:

    with st.spinner("Performing initial hardware inspection..."):
        load_hardware()


snapshot = st.session_state.hardware_snapshot or {}

system = snapshot.get("system", {})
cpu = snapshot.get("cpu", {})
ram = snapshot.get("ram", {})
gpu = snapshot.get("gpu", {})
performance = snapshot.get("performance", {})
storage = snapshot.get("storage", {})
disk_space = snapshot.get("disk_space", {})

cpu_name = get_cpu_name(cpu)

ram_total = ram.get("total_memory_gib")
ram_available = ram.get("available_memory_gib")

cpu_usage = performance.get("cpu_load_percent")
memory_usage = performance.get("memory_used_percent")

storage_devices = get_storage_devices(snapshot)

manufacturer = safe_text(
    system.get("manufacturer")
)

model = safe_text(
    system.get("model")
)


st.markdown(
    f"""
    <div class="hero">
        <div class="eyebrow">
            HARDWARE INTELLIGENCE PLATFORM
        </div>
        <h1>System Command Center</h1>
        <p>
            Real-time hardware visibility, intelligent diagnostics
            and performance insights.
        </p>
        <br>
        <span class="status-pill">● SYSTEM INSPECTION AVAILABLE</span>
        &nbsp;
        <span style="color:#91a5bf;font-size:12px;">
            {html.escape(manufacturer)} {html.escape(model)}
        </span>
    </div>
    """,
    unsafe_allow_html=True
)
header_space, header_chat = st.columns([7, 2])

with header_chat:
    with st.popover(
        "Chat with AI",
        icon=":material/smart_toy:",
        type="primary",
        width=440,
        key="hardware_ai_chat_popup"
    ):
        render_ai_chat_popup(api_key)


if page == "Overview":

    section_heading(
        "System Overview",
        "YOUR LAPTOP AT A GLANCE"
    )

    c1, c2, c3, c4 = st.columns(4)

    with c1:
        metric_card(
            "CPU UTILIZATION",
            f"{cpu_usage}%" if cpu_usage is not None else "N/A",
            safe_text(cpu.get("processor", cpu_name), cpu_name),
            "◈"
        )

    with c2:
        metric_card(
            "INSTALLED RAM",
            display_gib(ram_total),
            f"{display_gib(ram_available)} available",
            "▦"
        )

    with c3:
        metric_card(
            "MEMORY PRESSURE",
            f"{memory_usage}%" if memory_usage is not None else "N/A",
            "Current OS-reported usage",
            "◉"
        )

    with c4:
        metric_card(
            "STORAGE DEVICES",
            len(storage_devices),
            "Detected storage devices",
            "▤"
        )

    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns([1.25, 1])

    with left:

        with st.container(border=True):

            section_heading(
                "Processor",
                "CPU SPECIFICATIONS"
            )

            st.markdown(f"#### {cpu_name}")

            if isinstance(cpu, dict) and "error" not in cpu:

                st.json(cpu)

            else:
                st.warning("Processor information unavailable.")

    with right:

        with st.container(border=True):

            section_heading(
                "Memory",
                "CURRENT MEMORY STATUS"
            )

            if memory_usage is not None:

                st.progress(
                    min(max(float(memory_usage) / 100, 0), 1),
                    text=f"{memory_usage}% memory used"
                )

            st.metric(
                "Available Memory",
                display_gib(ram_available)
            )

            st.metric(
                "Total Memory",
                display_gib(ram_total)
            )

            if ram.get("error"):
                st.warning(ram["error"])

    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns(2)

    with left:

        with st.container(border=True):

            section_heading(
                "Graphics",
                "DETECTED GRAPHICS ADAPTERS"
            )

            adapters = gpu.get("graphics_adapters", [])

            if adapters:

                for adapter in adapters:
                    st.write("•", adapter)

            else:

                st.info(
                    "No graphics adapter information available."
                )

            st.caption(
                gpu.get("note", "")
            )

    with right:

        with st.container(border=True):

            section_heading(
                "Storage",
                "CONNECTED STORAGE HARDWARE"
            )

            if storage_devices:

                for device in storage_devices:

                    st.markdown(
                        f"**{safe_text(device.get('model'))}**"
                    )

                    st.write(
                        f"Media: {safe_text(device.get('media_type'))}"
                    )

                    st.write(
                        f"Interface: {safe_text(device.get('interface'))}"
                    )

                    st.write(
                        "Capacity: "
                        + display_gib(device.get("capacity_gib"))
                    )

                    st.divider()

            else:

                st.info(
                    "Storage information could not be classified."
                )

    st.markdown("<br>", unsafe_allow_html=True)

    st.caption(
        "Measurements are OS-reported snapshots. "
        "Values may differ in WSL2 and virtualized environments."
    )


elif page == "Diagnostics":

    section_heading(
        "Performance Diagnostics",
        "EVIDENCE-BASED SYSTEM ANALYSIS"
    )

    st.markdown(
        "Identify potential CPU, memory and disk-space bottlenecks."
    )

    if st.button(
        "Run Full Diagnostics",
        type="primary",
        use_container_width=False
    ):

        with st.spinner("Analyzing system performance..."):

            st.session_state.diagnostic_result = safe_call(
                get_diagnostic_report
            )

    result = st.session_state.get("diagnostic_result")

    if result:

        if result.get("status") == "inspection_failed":

            st.error(
                result.get("diagnostic_report", {}).get(
                    "message",
                    "Inspection failed"
                )
            )

        elif result.get("error"):

            st.error(result["error"])

        else:

            st.success("Diagnostic report generated.")

            report = result.get("diagnostic_report", {})

            st.markdown("### Diagnostic findings")

            findings = (
                report.get("findings", [])
                if isinstance(report, dict) else []
            )

            if findings:

                for finding in findings:

                    with st.container(border=True):

                        st.markdown(
                            f"**{safe_text(finding.get('issue'))}**"
                        )

                        st.write(
                            "Severity: "
                            + safe_text(finding.get("severity"))
                        )

                        st.write(
                            finding.get("explanation", "")
                        )

                        st.caption(
                            "Confidence: "
                            + safe_text(finding.get("confidence"))
                        )

            else:

                st.json(report)

            with st.expander("View raw diagnostic evidence"):

                st.json(result)


elif page == "RAM Upgrade":

    section_heading(
        "RAM Upgrade Intelligence",
        "MEMORY CONFIGURATION AND UPGRADE ASSESSMENT"
    )

    st.info(
        "Upgrade recommendations are based on reported firmware "
        "and hardware evidence. They are not a substitute for "
        "manufacturer compatibility documentation."
    )

    if st.button(
        "Analyze RAM Upgrade",
        type="primary"
    ):

        with st.spinner("Inspecting RAM modules and firmware..."):

            st.session_state.ram_result = safe_call(
                get_ram_upgrade_assessment
            )

    result = st.session_state.get("ram_result")

    if result:

        assessment = result.get(
            "upgrade_assessment", {}
        )

        installed = assessment.get("installed_ram_gib")
        maximum = assessment.get(
            "firmware_reported_max_capacity_gib"
        )

        a, b, c = st.columns(3)

        a.metric("Installed RAM", display_gib(installed))
        b.metric("Reported Maximum", display_gib(maximum))

        c.metric(
            "Reported Free Devices",
            safe_text(
                assessment.get(
                    "firmware_reported_unoccupied_devices"
                ),
                "Unknown"
            )
        )

        st.markdown("### Upgrade assessment")

        st.json(assessment)

        with st.expander("View complete memory configuration"):

            st.json(
                result.get("memory_configuration", {})
            )


elif page == "Storage":

    section_heading(
        "Storage Intelligence",
        "MEDIA CLASSIFICATION AND INTERFACE ANALYSIS"
    )

    assessment = storage.get("storage_assessment", {})

    if storage.get("error"):

        st.error(storage["error"])

    elif storage_devices:

        st.metric(
            "Detected Storage Devices",
            len(storage_devices)
        )

        for index, device in enumerate(storage_devices, 1):

            with st.container(border=True):

                st.markdown(
                    f"### Drive {index} · "
                    f"{safe_text(device.get('model'))}"
                )

                a, b, c = st.columns(3)

                a.metric(
                    "Media",
                    safe_text(device.get("media_type"))
                )

                b.metric(
                    "Interface",
                    safe_text(device.get("interface"))
                )

                c.metric(
                    "Capacity",
                    display_gib(device.get("capacity_gib"))
                )

                health = device.get("windows_reported_health")

                if health:

                    st.caption(
                        f"OS-reported health: {health}"
                    )

                for warning in device.get("warnings", []):

                    st.warning(warning)

    else:

        st.warning(
            "Storage devices could not be conclusively identified."
        )

    with st.expander("View detailed storage evidence"):

        st.json(storage)


elif page == "Performance History":

    section_heading(
        "Performance Analytics",
        "LOCAL HISTORICAL PERFORMANCE MEASUREMENTS"
    )

    st.caption(
        "This page displays measurements explicitly collected "
        "by the application. It does not imply background monitoring."
    )

    minutes = st.select_slider(
        "Select historical period",
        options=[5, 15, 30, 60, 360, 720, 1440],
        value=30,
        format_func=lambda value: (
            f"{value} min" if value < 60
            else f"{value // 60} hours"
        )
    )

    if st.button(
        "Collect Five Samples",
        type="primary"
    ):

        with st.spinner("Collecting five system measurements..."):

            st.session_state.history_collection = safe_call(
                get_performance_history
            )

        st.success("Collection request completed.")

    collected = st.session_state.get("history_collection")

    if collected:

        with st.expander("View latest collection report"):

            st.json(collected)

    frame = get_history_frame(minutes)

    if frame.empty:

        st.info(
            "No historical measurements found. "
            "Collect five samples to populate performance analytics."
        )

    else:

        metric_columns = [
            column
            for column in (
                "CPU Usage (%)",
                "Memory Usage (%)"
            )
            if column in frame.columns
        ]

        if metric_columns:

            chart_frame = frame.copy()

            if "Time" in chart_frame.columns:
                chart_frame = chart_frame.dropna(
                    subset=["Time"]
                ).set_index("Time")

            st.markdown("### Performance trends")

            st.line_chart(
                chart_frame[metric_columns],
                height=330
            )

        else:

            st.info(
                "Historical data exists, but recognized CPU/RAM "
                "metric columns are unavailable."
            )

        st.markdown("### Measurement records")

        st.dataframe(
            frame,
            hide_index=True,
            use_container_width=True
        )
    st.markdown(

    """
    <div style="
        text-align:center;
        color:#71869f;
        font-size:11px;
        padding:12px;
    ">
        HARDWARE AI ASSISTANT · INTELLIGENT SYSTEM ANALYSIS
        <br>
        Local hardware inspection · Gemini reasoning · SQLite history
    </div>
    """,
    unsafe_allow_html=True
)
