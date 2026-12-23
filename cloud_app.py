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

ORBS_CSS = """
<style>
@keyframes pulse-red {
    0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.75); }
    70% { box-shadow: 0 0 0 10px rgba(239, 68, 68, 0); }
    100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
}
.orb-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 12px;
    margin-top: 10px;
    margin-bottom: 20px;
}
.orb-card {
    background: #1e222a;
    border: 1px solid #2e3440;
    border-radius: 12px;
    padding: 12px 14px;
    display: flex;
    align-items: center;
    gap: 12px;
}
.orb-card.error-card { border-color: #ef4444; background: #2b1a1c; }
.orb-card.check-card { border-color: #f59e0b; }
.orb-dot { width: 18px; height: 18px; min-width: 18px; border-radius: 50%; display: inline-block; }
.orb-OK      { background: #22c55e; box-shadow: 0 0 8px rgba(34, 197, 94, 0.6); }
.orb-INFO    { background: #3b82f6; box-shadow: 0 0 8px rgba(59, 130, 246, 0.6); }
.orb-CHECK   { background: #f59e0b; box-shadow: 0 0 8px rgba(245, 158, 11, 0.6); }
.orb-WARNING { background: #f97316; box-shadow: 0 0 8px rgba(249, 115, 22, 0.6); }
.orb-ERROR   { background: #ef4444; animation: pulse-red 1.5s infinite; }
.orb-UNKNOWN { background: #9ca3af; }
.orb-info { display: flex; flex-direction: column; overflow: hidden; }
.orb-name { font-size: 13px; font-weight: 600; color: #f3f4f6; line-height: 1.25; }
.orb-meta { font-size: 11px; color: #9ca3af; margin-top: 3px; }
.orb-count { font-size: 15px; font-weight: 700; color: #ffffff; margin-left: auto; padding-left: 6px; }
</style>
"""

def render_orbs_html(df):
    cards = []
    for _, row in df.iterrows():
        status = row["Status"]
        name = row["Service"]
        group = row["Group"]
        count = "-" if pd.isna(row["Count"]) else int(row["Count"])
        card_class = "orb-card"
        if status == "ERROR":
            card_class += " error-card"
        elif status in ("CHECK", "WARNING"):
            card_class += " check-card"
        cards.append(
            f'<div class="{card_class}">'
            f'  <span class="orb-dot orb-{status}"></span>'
            f'  <div class="orb-info">'
            f'    <div class="orb-name">{name}</div>'
            f'    <div class="orb-meta">{group} • {status}</div>'
            f'  </div>'
            f'  <div class="orb-count">{count}</div>'
            f'</div>'
        )
    return f'<div class="orb-grid">{"".join(cards)}</div>'

def style_status(val):
    colors = {
        "OK": "background-color: #d4edda; color: #155724; font-weight: bold;",
        "INFO": "background-color: #d1ecf1; color: #0c5460; font-weight: bold;",
        "CHECK": "background-color: #fff3cd; color: #856404; font-weight: bold;",
        "WARNING": "background-color: #ffe5b4; color: #7c4d00; font-weight: bold;",
        "ERROR": "background-color: #f8d7da; color: #721c24; font-weight: bold;",
        "UNKNOWN": "background-color: #e2e3e5; color: #383d41; font-weight: bold;",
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

    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("🟢 OK", int((df["Status"] == "OK").sum()))
    m2.metric("🔵 INFO", int((df["Status"] == "INFO").sum()))
    m3.metric("🟡 CHECK", int((df["Status"] == "CHECK").sum()))
    m4.metric("🟠 WARNING", int((df["Status"] == "WARNING").sum()))
    m5.metric("🔴 ERROR", int((df["Status"] == "ERROR").sum()))
    m6.metric("⚪ UNKNOWN", int((df["Status"] == "UNKNOWN").sum()))

    st.markdown(ORBS_CSS, unsafe_allow_html=True)
    status_priority = {"ERROR": 0, "UNKNOWN": 1, "WARNING": 2, "CHECK": 3, "INFO": 4, "OK": 5}
    df_sorted = df.assign(_prio=df["Status"].map(status_priority)).sort_values(
        by=["_prio", "Group", "Service"]
    ).drop(columns=["_prio"])
    st.markdown(render_orbs_html(df_sorted), unsafe_allow_html=True)

    with st.expander("📋 Show detailed table"):
        styled_df = df_sorted.style.map(style_status, subset=["Status"])
        st.dataframe(styled_df, width="stretch", hide_index=True, height=500)

st.title("💳 Acquiring POS & ATM — Live Health Monitor")
render_snapshot()