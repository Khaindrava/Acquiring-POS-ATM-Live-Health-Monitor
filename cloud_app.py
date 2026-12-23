import os
import json
import time
import threading
import subprocess
from datetime import datetime, time as dt_time
from io import BytesIO

import pandas as pd
import pyodbc
import streamlit as st


# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

# Cloud Viewer Git repository configuration
CLOUD_REPO_DIR = r"C:\CredoMonitoring\cloud_viewer"
STATUS_FILE_PATH = os.path.join(CLOUD_REPO_DIR, "status.json")

ACTIVE_START = dt_time(9, 0)   # 09:00
ACTIVE_END = dt_time(20, 0)    # 20:00

st.set_page_config(
    page_title="Acquiring POS & ATM — Live Health Monitor",
    page_icon="💳",
    layout="wide"
)


# ============================================================
# ACTIVE HOURS CHECK
# ============================================================

def is_within_active_hours():
    now_time = datetime.now().time()
    return ACTIVE_START <= now_time < ACTIVE_END


# ============================================================
# LOAD CONFIGURATION
# ============================================================

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    if not isinstance(config, dict):
        raise ValueError("config.json must contain a JSON object.")

    if not isinstance(config.get("services"), list):
        raise ValueError('config.json must contain a "services" array.')

    return config


# ============================================================
# DATABASE CONNECTION
# ============================================================

def get_connection_string(cfg):
    server = os.getenv("SQL_SERVER", cfg.get("server", ""))
    database = os.getenv("SQL_DATABASE", cfg.get("database", ""))
    driver = os.getenv("SQL_DRIVER", cfg.get("driver", "ODBC Driver 18 for SQL Server"))
    username = os.getenv("SQL_USERNAME", "")
    password = os.getenv("SQL_PASSWORD", "")
    encrypt = os.getenv("SQL_ENCRYPT", str(cfg.get("encrypt", "yes")))
    trust_cert = os.getenv(
        "SQL_TRUST_SERVER_CERTIFICATE",
        str(cfg.get("trust_server_certificate", "yes"))
    )

    if username and password:
        return (
            f"DRIVER={{{driver}}};"
            f"SERVER={server};"
            f"DATABASE={database};"
            f"UID={username};"
            f"PWD={password};"
            f"Encrypt={encrypt};"
            f"TrustServerCertificate={trust_cert};"
            "Connection Timeout=15;"
        )

    return (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        f"Encrypt={encrypt};"
        f"TrustServerCertificate={trust_cert};"
        "Connection Timeout=15;"
    )


# ============================================================
# STATUS EVALUATION
# ============================================================

def evaluate_status(count, status_rule, service=None):
    service = service or {}

    if status_rule == "informational":
        return "INFO"

    elif status_rule == "warning_if_below_threshold":
        threshold = service.get("threshold", 0)
        return "WARNING" if count < threshold else "OK"

    elif status_rule == "check_if_positive":
        return "CHECK" if count > 0 else "OK"

    elif status_rule == "error_if_positive":
        return "ERROR" if count > 0 else "OK"

    elif status_rule == "warning_if_zero_else_ok":
        return "WARNING" if count == 0 else "OK"

    else:
        raise ValueError(f"Unsupported status_rule: {status_rule}")


# ============================================================
# GITHUB CLOUD SYNC (Sanitized status.json -> git push)
# ============================================================

def push_status_to_github(df: pd.DataFrame, last_run_str: str) -> tuple[bool, str]:
    """
    წმენდს მონაცემებს (არ აგზავნის SQL Error დეტალებს ან შიდა IP-ებს),
    ინახავს cloud_viewer/status.json-ში და აკეთებს git push-ს GitHub-ზე.
    """
    if not os.path.isdir(CLOUD_REPO_DIR):
        return False, f"Cloud repo directory not found: {CLOUD_REPO_DIR}"

    try:
        # 1. გაწმენდილი მონაცემების მომზადება
        items_list = []
        for _, row in df.iterrows():
            count_val = None if pd.isna(row["Count"]) else int(row["Count"])
            items_list.append({
                "Group": str(row["Group"]),
                "Service": str(row["Service"]),
                "Status": str(row["Status"]),
                "Count": count_val,
                "Period": str(row["Period"]),
                "Description": str(row["Description"]),
                "Duration (s)": float(row["Duration (s)"]) if not pd.isna(row["Duration (s)"]) else 0.0,
                "Checked At": str(row["Checked At"]),
            })

        # cloud_app.py ელოდება "last_run" და "items" გასაღებებს
        payload = {
            "last_run": last_run_str,
            "items": items_list,
        }

        # 2. status.json-ის ჩაწერა
        with open(STATUS_FILE_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        # 3. Git add, commit, push
        subprocess.run(
            ["git", "add", "status.json"],
            cwd=CLOUD_REPO_DIR,
            check=True,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        commit_msg = f"Auto-sync status: {last_run_str}"
        commit_res = subprocess.run(
            ["git", "commit", "-m", commit_msg],
            cwd=CLOUD_REPO_DIR,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        if "nothing to commit" not in (commit_res.stdout + commit_res.stderr):
            subprocess.run(
                ["git", "push", "origin", "main"],
                cwd=CLOUD_REPO_DIR,
                check=True,
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )

        return True, f"Synced at {last_run_str}"

    except subprocess.CalledProcessError as e:
        err_text = (e.stderr or e.stdout or str(e)).strip()
        return False, f"Git error: {err_text}"
    except Exception as e:
        return False, f"Sync error: {e}"


# ============================================================
# BACKGROUND LIVE WORKER (დინამიური კონტროლით და განრიგით)
# ============================================================

def run_monitoring_once(cfg):
    conn_str = get_connection_string(cfg)
    services = [s for s in cfg.get("services", []) if s.get("enabled", True)]
    results = []

    with pyodbc.connect(conn_str, timeout=15) as conn:
        cursor = conn.cursor()

        for service in services:
            name = service.get("name", "Unnamed")
            group = service.get("group", "General")
            period = service.get("period", "")
            description = service.get("description", "")
            status_rule = service.get("status_rule", "")
            query = service.get("query", "")

            start_time = time.time()
            checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            count_val = None
            status = "UNKNOWN"
            error_msg = ""

            try:
                cursor.execute(query)
                row = cursor.fetchone()
                if row is not None:
                    count_val = int(row[0]) if row[0] is not None else 0
                    status = evaluate_status(count_val, status_rule, service)
                else:
                    error_msg = "Query returned no rows."
            except Exception as e:
                status = "UNKNOWN"
                description = "Monitoring query failed"
                error_msg = str(e)

            duration = round(time.time() - start_time, 2)

            results.append({
                "Group": group,
                "Service": name,
                "Status": status,
                "Count": count_val,
                "Period": period,
                "Description": description,
                "Error": error_msg,
                "Duration (s)": duration,
                "Checked At": checked_at,
            })

    return pd.DataFrame(results)


@st.cache_resource
def get_live_state():
    return {
        "df": None,
        "last_run": None,
        "last_run_ts": 0.0,
        "last_error": None,
        "cloud_sync_status": "Pending first run",
        "cloud_sync_ok": None,
        "is_running": False,
        "thread_started": False,
        "auto_refresh": True,
        "interval_sec": 300,
        "trigger_now": True,
        "lock": threading.Lock(),
    }


def start_background_monitor(cfg):
    state = get_live_state()
    if state["thread_started"]:
        return

    def loop():
        while True:
            should_run = False
            with state["lock"]:
                now = time.time()
                if not state["is_running"]:
                    if state["trigger_now"]:
                        should_run = True
                        state["trigger_now"] = False
                    elif (
                        state["auto_refresh"]
                        and is_within_active_hours()
                        and (now - state["last_run_ts"]) >= state["interval_sec"]
                    ):
                        should_run = True

            if should_run:
                with state["lock"]:
                    state["is_running"] = True
                try:
                    df = run_monitoring_once(cfg)
                    run_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    with state["lock"]:
                        state["df"] = df
                        state["last_run"] = run_time_str
                        state["last_run_ts"] = time.time()
                        state["last_error"] = None

                    # ავტომატური გაგზავნა GitHub-ზე (Cloud Dashboard-ისთვის)
                    sync_ok, sync_msg = push_status_to_github(df, run_time_str)
                    with state["lock"]:
                        state["cloud_sync_ok"] = sync_ok
                        state["cloud_sync_status"] = sync_msg

                except Exception as e:
                    with state["lock"]:
                        state["last_error"] = str(e)
                        state["last_run_ts"] = time.time()
                finally:
                    with state["lock"]:
                        state["is_running"] = False

            time.sleep(1)

    state["thread_started"] = True
    t = threading.Thread(target=loop, daemon=True)
    t.start()


# ============================================================
# EXCEL EXPORT
# ============================================================

def to_excel_bytes(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Monitoring")
    output.seek(0)
    return output.getvalue()


# ============================================================
# STATUS ORBS CSS & HTML
# ============================================================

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

.orb-card.error-card {
    border-color: #ef4444;
    background: #2b1a1c;
}

.orb-card.check-card {
    border-color: #f59e0b;
}

.orb-dot {
    width: 18px;
    height: 18px;
    min-width: 18px;
    border-radius: 50%;
    display: inline-block;
}

.orb-OK      { background: #22c55e; box-shadow: 0 0 8px rgba(34, 197, 94, 0.6); }
.orb-INFO    { background: #3b82f6; box-shadow: 0 0 8px rgba(59, 130, 246, 0.6); }
.orb-CHECK   { background: #f59e0b; box-shadow: 0 0 8px rgba(245, 158, 11, 0.6); }
.orb-WARNING { background: #f97316; box-shadow: 0 0 8px rgba(249, 115, 22, 0.6); }
.orb-ERROR   { background: #ef4444; animation: pulse-red 1.5s infinite; }
.orb-UNKNOWN { background: #9ca3af; }

.orb-info {
    display: flex;
    flex-direction: column;
    overflow: hidden;
}

.orb-name {
    font-size: 13px;
    font-weight: 600;
    color: #f3f4f6;
    line-height: 1.25;
}

.orb-meta {
    font-size: 11px;
    color: #9ca3af;
    margin-top: 3px;
}

.orb-count {
    font-size: 15px;
    font-weight: 700;
    color: #ffffff;
    margin-left: auto;
    padding-left: 6px;
}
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


# ============================================================
# LIVE UI FRAGMENT
# ============================================================

@st.fragment(run_every=5)
def live_dashboard(cfg):
    state = get_live_state()

    with state["lock"]:
        df = state["df"].copy() if state["df"] is not None else None
        last_run = state["last_run"]
        last_error = state["last_error"]
        cloud_sync_status = state["cloud_sync_status"]
        cloud_sync_ok = state["cloud_sync_ok"]
        is_running = state["is_running"]
        auto_refresh = state["auto_refresh"]
        interval_sec = state["interval_sec"]

    # სტატუსის ზოლი
    if is_running:
        status_badge = "🔄 Checking SQL Server in background..."
    elif auto_refresh and not is_within_active_hours():
        status_badge = "🌙 Paused (Auto-refresh runs 09:00–20:00)"
    elif auto_refresh:
        status_badge = f"🟢 LIVE (Auto-check every {interval_sec // 60} min | 09:00–20:00)"
    else:
        status_badge = "⏸ Manual mode (Auto-refresh OFF)"

    sync_badge = "☁️ " + cloud_sync_status
    if cloud_sync_ok is True:
        sync_badge = f"✅ Cloud: {cloud_sync_status}"
    elif cloud_sync_ok is False:
        sync_badge = f"⚠️ Cloud: {cloud_sync_status}"

    if last_run:
        st.caption(f"**{status_badge}** | Last update: **{last_run}** | {sync_badge}")
    else:
        st.info("⏳ პირველი შემოწმება მიმდინარეობს... (~1–1.5 წუთში ბურთულები გამოჩნდება)")

    if last_error:
        st.error(f"Database connection error: {last_error}")

    if df is None or df.empty:
        return

    # შეჯამების მეტრიკები
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("🟢 OK", int((df["Status"] == "OK").sum()))
    m2.metric("🔵 INFO", int((df["Status"] == "INFO").sum()))
    m3.metric("🟡 CHECK", int((df["Status"] == "CHECK").sum()))
    m4.metric("🟠 WARNING", int((df["Status"] == "WARNING").sum()))
    m5.metric("🔴 ERROR", int((df["Status"] == "ERROR").sum()))
    m6.metric("⚪ UNKNOWN", int((df["Status"] == "UNKNOWN").sum()))

    # Excel ექსპორტი
    st.download_button(
        label="⬇ Download Excel report",
        data=to_excel_bytes(df),
        file_name=f"acquiring_pos_atm_monitor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    # ბურთულების ვიზუალი (ERROR / WARNING / CHECK პირველ ადგილზე!)
    st.markdown(ORBS_CSS, unsafe_allow_html=True)

    status_priority = {"ERROR": 0, "UNKNOWN": 1, "WARNING": 2, "CHECK": 3, "INFO": 4, "OK": 5}
    df_sorted = df.assign(_prio=df["Status"].map(status_priority)).sort_values(
        by=["_prio", "Group", "Service"]
    ).drop(columns=["_prio"])

    st.markdown(render_orbs_html(df_sorted), unsafe_allow_html=True)

    # დეტალური ცხრილი
    with st.expander("📋 Show detailed table"):
        styled_df = df_sorted.style.map(style_status, subset=["Status"])
        st.dataframe(styled_df, use_container_width=True, hide_index=True, height=500)


# ============================================================
# MAIN
# ============================================================

def main():
    st.title("💳 Acquiring POS & ATM — Live Health Monitor")

    try:
        cfg = load_config()
    except Exception as e:
        st.error(f"Failed to load config.json: {e}")
        st.stop()

    state = get_live_state()

    # კონტროლის პანელი
    c1, c2, c3, c4 = st.columns([1.8, 1.5, 1.2, 3])
    with c1:
        auto_refresh = st.toggle(
            "LIVE Auto-refresh",
            value=state["auto_refresh"]
        )
    with c2:
        interval_options = [2, 5, 10, 15, 30]
        current_min = state["interval_sec"] // 60
        default_idx = interval_options.index(current_min) if current_min in interval_options else 1
        interval_min = st.selectbox(
            "Interval (min)",
            options=interval_options,
            index=default_idx,
            disabled=not auto_refresh,
            format_func=lambda x: f"Every {x} min",
            label_visibility="collapsed"
        )
    with c3:
        if st.button("▶ Run now", type="primary", use_container_width=True):
            with state["lock"]:
                state["trigger_now"] = True

    # ბექგრაუნდ-ვორქერის პარამეტრების განახლება
    with state["lock"]:
        state["auto_refresh"] = auto_refresh
        state["interval_sec"] = interval_min * 60

    start_background_monitor(cfg)
    live_dashboard(cfg)


if __name__ == "__main__":
    main()