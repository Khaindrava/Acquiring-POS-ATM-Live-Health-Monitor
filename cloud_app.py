import json
import os
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Acquiring POS & ATM — Live Health Monitor",
    page_icon="💳",
    layout="wide"
)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATUS_PATH = os.path.join(APP_DIR, "status.json")


# ============================================================
# MODULE MAPPING (SMS, CSS, CardModule, UFC, PayCore/Yazara, RS Service)
# ============================================================

def map_module(group: str, service_name: str) -> str:
    g = (group or "").strip().lower()
    s = (service_name or "").strip().lower()

    if g == "css":
        return "CSS"
    if "sms" in s or "sms" in g:
        return "SMS Module"
    if "ufc" in s or g == "ufc":
        return "UFC"
    if "paycore" in s or "yazara" in s or "paycore" in g or "yazara" in g:
        return "PayCore / Yazara"
    if "rs" in g or s.startswith("rs "):
        return "RS Service"
    if "cardmodule" in g:
        return "CardModule"
    return group or "CardModule"


# ============================================================
# DARK MODE MODULAR DASHBOARD CSS & HTML
# ============================================================

DASHBOARD_CSS = """
<style>
.stApp {
    background-color: #0b0e14;
    color: #e5e7eb;
}

/* ზედა KPI ბარათები */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 12px;
    margin: 10px 0 18px 0;
}

.kpi-card {
    background: #141922;
    border: 1px solid #232a36;
    border-radius: 10px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 4px;
}

.kpi-label {
    font-size: 12.5px;
    font-weight: 600;
    color: #9ca3af;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    display: flex;
    align-items: center;
    gap: 6px;
}

.kpi-value {
    font-size: 30px;
    font-weight: 700;
    color: #f9fafb;
    line-height: 1.1;
}

/* 3-სვეტიანი მოდულების ბადე */
.modules-grid {
    display: grid;
    grid-template-columns: 1fr 1.45fr 1fr;
    gap: 14px;
    align-items: start;
    margin-bottom: 18px;
}

@media (max-width: 1100px) {
    .kpi-grid { grid-template-columns: repeat(3, 1fr); }
    .modules-grid { grid-template-columns: 1fr; }
}

.module-col {
    display: flex;
    flex-direction: column;
    gap: 14px;
}

.module-box {
    background: #141922;
    border: 1px solid #232a36;
    border-radius: 12px;
    overflow: hidden;
}

.module-header {
    background: #19202c;
    border-bottom: 1px solid #232a36;
    padding: 11px 14px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.module-title {
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: 0.6px;
    text-transform: uppercase;
    color: #f3f4f6;
}

.module-badge {
    font-size: 12px;
    font-weight: 600;
    color: #9ca3af;
    background: #0f141c;
    border: 1px solid #2b3342;
    border-radius: 999px;
    padding: 2px 9px;
}

.service-list {
    display: flex;
    flex-direction: column;
}

.service-row {
    display: grid;
    grid-template-columns: 1fr auto 98px;
    align-items: center;
    gap: 10px;
    padding: 10px 14px;
    border-bottom: 1px solid #1d2430;
}

.service-row:last-child {
    border-bottom: none;
}

.service-row.row-ERROR {
    background: rgba(239, 68, 68, 0.08);
}

.service-row.row-WARNING {
    background: rgba(249, 115, 22, 0.06);
}

.service-row.row-CHECK {
    background: rgba(245, 158, 11, 0.05);
}

.service-info {
    display: flex;
    flex-direction: column;
    min-width: 0;
}

.service-name {
    font-size: 14px;
    font-weight: 600;
    color: #e5e7eb;
    line-height: 1.3;
}

.service-period {
    font-size: 12px;
    color: #6b7280;
    margin-top: 2px;
}

.service-count {
    font-size: 15px;
    font-weight: 700;
    color: #f9fafb;
    font-variant-numeric: tabular-nums;
    text-align: right;
}

.status-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.4px;
    padding: 4px 9px;
    border-radius: 999px;
    text-transform: uppercase;
}

.dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}

@keyframes pulse-red {
    0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.75); }
    70% { box-shadow: 0 0 0 6px rgba(239, 68, 68, 0); }
    100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
}

.pill-OK      { background: rgba(34, 197, 94, 0.12);  color: #4ade80; border: 1px solid rgba(34, 197, 94, 0.25); }
.pill-INFO    { background: rgba(59, 130, 246, 0.12); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.25); }
.pill-CHECK   { background: rgba(245, 158, 11, 0.14); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.30); }
.pill-WARNING { background: rgba(249, 115, 22, 0.14); color: #fb923c; border: 1px solid rgba(249, 115, 22, 0.30); }
.pill-ERROR   { background: rgba(239, 68, 68, 0.16);  color: #f87171; border: 1px solid rgba(239, 68, 68, 0.35); }
.pill-UNKNOWN { background: rgba(156, 163, 175, 0.12); color: #9ca3af; border: 1px solid rgba(156, 163, 175, 0.25); }

.dot-OK      { background: #22c55e; }
.dot-INFO    { background: #3b82f6; }
.dot-CHECK   { background: #f59e0b; }
.dot-WARNING { background: #f97316; }
.dot-ERROR   { background: #ef4444; animation: pulse-red 1.5s infinite; }
.dot-UNKNOWN { background: #9ca3af; }
</style>
"""


def render_kpi_html(df: pd.DataFrame) -> str:
    items = [
        ("OK", "OK"),
        ("INFO", "INFO"),
        ("CHECK", "CHECK"),
        ("WARNING", "WARNING"),
        ("ERROR", "ERROR"),
        ("UNKNOWN", "UNKNOWN"),
    ]
    cards = []
    for key, label in items:
        cnt = int((df["Status"] == key).sum())
        cards.append(
            f'<div class="kpi-card">'
            f'  <div class="kpi-label"><span class="dot dot-{key}"></span>{label}</div>'
            f'  <div class="kpi-value">{cnt}</div>'
            f'</div>'
        )
    return f'<div class="kpi-grid">{"".join(cards)}</div>'


def render_module_box_html(title: str, icon: str, mod_df: pd.DataFrame) -> str:
    if mod_df.empty:
        return ""
    status_priority = {"ERROR": 0, "UNKNOWN": 1, "WARNING": 2, "CHECK": 3, "INFO": 4, "OK": 5}
    mod_sorted = mod_df.assign(_prio=mod_df["Status"].map(status_priority)).sort_values(
        by=["_prio", "Service"]
    ).drop(columns=["_prio"])

    rows = []
    for _, row in mod_sorted.iterrows():
        status = row["Status"]
        name = row["Service"]
        period = row.get("Period", "-") or "-"
        count_str = "-" if pd.isna(row["Count"]) else f"{int(row['Count']):,}"
        rows.append(
            f'<div class="service-row row-{status}">'
            f'  <div class="service-info">'
            f'    <div class="service-name">{name}</div>'
            f'    <div class="service-period">Period: {period}</div>'
            f'  </div>'
            f'  <div class="service-count">{count_str}</div>'
            f'  <span class="status-pill pill-{status}"><span class="dot dot-{status}"></span>{status}</span>'
            f'</div>'
        )

    return (
        f'<div class="module-box">'
        f'  <div class="module-header">'
        f'    <div class="module-title">{icon} {title}</div>'
        f'    <div class="module-badge">{len(mod_sorted)}</div>'
        f'  </div>'
        f'  <div class="service-list">{"".join(rows)}</div>'
        f'</div>'
    )


def render_modules_html(df: pd.DataFrame) -> str:
    df_mod = df.copy()
    df_mod["Module"] = [map_module(g, s) for g, s in zip(df_mod["Group"], df_mod["Service"])]

    sms_html = render_module_box_html("SMS Module", "💬", df_mod[df_mod["Module"] == "SMS Module"])
    css_html = render_module_box_html("CSS", "⚙️", df_mod[df_mod["Module"] == "CSS"])
    card_html = render_module_box_html("CardModule", "💳", df_mod[df_mod["Module"] == "CardModule"])
    ufc_html = render_module_box_html("UFC", "🏦", df_mod[df_mod["Module"] == "UFC"])
    paycore_html = render_module_box_html("PayCore / Yazara", "🏛️", df_mod[df_mod["Module"] == "PayCore / Yazara"])
    rs_html = render_module_box_html("RS Service (Revenue Service)", "🧾", df_mod[df_mod["Module"] == "RS Service"])

    return (
        f'<div class="modules-grid">'
        f'  <div class="module-col">{sms_html}{css_html}</div>'
        f'  <div class="module-col">{card_html}</div>'
        f'  <div class="module-col">{ufc_html}{paycore_html}{rs_html}</div>'
        f'</div>'
    )


def style_status(val):
    colors = {
        "OK": "background-color: rgba(34, 197, 94, 0.18); color: #4ade80; font-weight: bold;",
        "INFO": "background-color: rgba(59, 130, 246, 0.18); color: #60a5fa; font-weight: bold;",
        "CHECK": "background-color: rgba(245, 158, 11, 0.20); color: #fbbf24; font-weight: bold;",
        "WARNING": "background-color: rgba(249, 115, 22, 0.20); color: #fb923c; font-weight: bold;",
        "ERROR": "background-color: rgba(239, 68, 68, 0.22); color: #f87171; font-weight: bold;",
        "UNKNOWN": "background-color: rgba(156, 163, 175, 0.18); color: #d1d5db; font-weight: bold;",
    }
    return colors.get(val, "")


@st.fragment(run_every=15)
def render_snapshot():
    if not os.path.exists(STATUS_PATH):
        st.error("status.json not found.")
        return

    with open(STATUS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    last_update = data.get("last_update", "Unknown")
    df = pd.DataFrame(data.get("services", []))

    st.caption(f"**🟢 LIVE Snapshot** | Last update from monitor: **{last_update}**")

    if df.empty:
        st.info("No monitoring data available yet.")
        return

    st.markdown(DASHBOARD_CSS, unsafe_allow_html=True)

    # ზედა KPI ბარათები
    st.markdown(render_kpi_html(df), unsafe_allow_html=True)

    # მოდულების 3-სვეტიანი ბადე
    st.markdown(render_modules_html(df), unsafe_allow_html=True)

    with st.expander("📋 Detailed System Logs & Live SQL Metrics"):
        status_priority = {"ERROR": 0, "UNKNOWN": 1, "WARNING": 2, "CHECK": 3, "INFO": 4, "OK": 5}
        df_sorted = df.assign(_prio=df["Status"].map(status_priority)).sort_values(
            by=["_prio", "Group", "Service"]
        ).drop(columns=["_prio"])
        styled_df = df_sorted.style.map(style_status, subset=["Status"])
        st.dataframe(styled_df, use_container_width=True, hide_index=True, height=500)


st.title("💳 Acquiring POS & ATM — Live Health Monitor")
render_snapshot()