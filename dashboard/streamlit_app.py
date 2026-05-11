"""
dashboard/streamlit_app.py
InnoVista Data Platform — Data Reliability Console
3 pages: Overview · Data Quality & Quarantine · Drift Monitoring
Charts:  matplotlib + seaborn (no Plotly)
Run:
    streamlit run dashboard/streamlit_app.py
"""
import sys
import os

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import warnings
# Suppress only known noisy-but-harmless warnings from matplotlib and seaborn.
# DO NOT use warnings.filterwarnings("ignore") — a blanket suppressor hides
# real bugs (e.g. pandas FutureWarnings about API changes, or deprecation
# warnings from boto3) that you need to see during development.
warnings.filterwarnings("ignore", category=UserWarning,    module=r"matplotlib")
warnings.filterwarnings("ignore", category=UserWarning,    module=r"seaborn")
warnings.filterwarnings("ignore", category=FutureWarning,  module=r"seaborn")
warnings.filterwarnings("ignore", message=r".*Tight layout.*", category=UserWarning)

from datetime import datetime
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="InnoVista Data Platform",
    page_icon="🛡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Palette ───────────────────────────────────────────────────────────────────
PAL = {
    "page_bg":    "#6DA8FF",
    "card":       "#FFFFFF",
    "blue":       "#3A6BC4",
    "blue_soft":  "#7BA7DE",
    "blue_light": "#C8DCFA",
    "rose":       "#D97A8B",
    "rose_light": "#F5D5DB",
    "green":      "#2D7A4F",
    "green_light":"#D6EEE2",
    "amber":      "#B07D2A",
    "amber_light":"#F5EDDA",
    "text":       "#2D3748",
    "text_sec":   "#2D3748",
    "text_muted": "#718096",
    "border":     "#D8E4F2",
    "sidebar":    "#FFE5EC",
}

# Contact email is read from the environment so forks / deployments do not
# require editing source code. Falls back to the author's address.
# Set CONTACT_EMAIL in your .env file or in the deployment environment.
CONTACT_EMAIL: str = os.getenv("CONTACT_EMAIL", "shreyaajoshi88@gmail.com")

# ── Chart defaults ────────────────────────────────────────────────────────────
sns.set_theme(
    style="white",
    rc={
        "axes.facecolor":    PAL["card"],
        "figure.facecolor":  PAL["card"],
        "axes.edgecolor":    PAL["border"],
        "axes.labelcolor":   PAL["text_sec"],
        "xtick.color":       PAL["text_muted"],
        "ytick.color":       PAL["text_muted"],
        "axes.titlecolor":   PAL["text"],
        "axes.grid":         True,
        "grid.color":        PAL["border"],
        "grid.linewidth":    0.6,
        "axes.spines.top":   False,
        "axes.spines.right": False,
    }
)


# ── Theme ─────────────────────────────────────────────────────────────────────
def apply_theme():
    st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=DM+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {{
    font-family: 'DM Sans', sans-serif !important;
    background-color: {PAL['page_bg']} !important;
    color: {PAL['text']} !important;
}}
.block-container {{
    padding-top: 1.2rem !important;
    padding-bottom: 2.5rem !important;
}}
#MainMenu, footer {{ visibility: hidden; }}
[data-testid="stHeader"] {{ background: transparent; }}

/* ── Sidebar ── */
section[data-testid="stSidebar"] {{
    background-color: {PAL['sidebar']} !important;
    border-right: 1px solid {PAL['border']};
}}
section[data-testid="stSidebar"] * {{
    color: {PAL['text']} !important;
}}
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div {{
    color: {PAL['text']} !important;
}}

/* ── Cards ── */
.kpi-card {{
    background: {PAL['card']};
    border: 1px solid {PAL['border']};
    border-radius: 8px;
    padding: 14px 16px 11px;
    border-top: 3px solid var(--accent, {PAL['blue']});
}}
.kpi-label {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: {PAL['text_muted']};
    margin-bottom: 5px;
}}
.kpi-value {{
    font-family: 'DM Mono', monospace;
    font-size: 24px;
    font-weight: 500;
    color: {PAL['text']};
    line-height: 1;
    letter-spacing: -0.02em;
}}
.kpi-footer {{
    font-size: 10px;
    color: {PAL['text_muted']};
    margin-top: 4px;
}}

/* ── Section heading ── */
.sec-head {{
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: {PAL['text_muted']};
    border-bottom: 1px solid {PAL['border']};
    padding-bottom: 7px;
    margin: 22px 0 14px;
}}

/* ── City strip ── */
.city-strip {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    padding: 10px 14px;
    background: {PAL['card']};
    border: 1px solid {PAL['border']};
    border-radius: 8px;
    margin-bottom: 16px;
    align-items: center;
}}
.city-strip-lbl {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: {PAL['text_muted']};
    margin-right: 4px;
}}
.city-tag {{
    background: {PAL['blue_light']};
    color: {PAL['blue']};
    border-radius: 4px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 500;
}}

/* ── Severity cards ── */
.sev-card {{
    border-radius: 8px;
    border: 1px solid;
    padding: 14px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
}}

/* ── Empty state ── */
.empty-state {{
    text-align: center;
    padding: 28px;
    color: {PAL['text_muted']};
    font-size: 12.5px;
    border: 1px dashed {PAL['border']};
    border-radius: 8px;
    background: {PAL['card']};
}}

/* ── Buttons ── */
.stButton > button {{
    background: {PAL['card']} !important;
    border: 1px solid {PAL['border']} !important;
    color: {PAL['text_sec']} !important;
    font-family: 'DM Sans', sans-serif !important;
    font-size: 12px !important;
    border-radius: 6px !important;
    font-weight: 500 !important;
}}
.stButton > button:hover {{
    border-color: {PAL['blue']} !important;
    color: {PAL['blue']} !important;
}}

/* ── Metrics ── */
[data-testid="metric-container"] {{
    background: {PAL['card']} !important;
    border: 1px solid {PAL['border']} !important;
    border-radius: 8px !important;
    padding: 12px 14px !important;
}}
[data-testid="stMetricLabel"] {{
    font-size: 10px !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
    color: {PAL['text_muted']} !important;
    font-weight: 600 !important;
}}
[data-testid="stMetricValue"] {{
    font-family: 'DM Mono', monospace !important;
    color: {PAL['text']} !important;
}}

/* ── Tables ── */
.stDataFrame {{
    border: 1px solid {PAL['border']} !important;
    border-radius: 8px !important;
}}

hr {{ border-color: {PAL['border']} !important; opacity: 0.6; }}

/* ── Fixed contact dropdown ── */
.innov-contact {{
    position: fixed;
    top: 15px;
    right: 15px;
    z-index: 999999;
}}
.innov-contact summary {{
    list-style: none;
    cursor: pointer;
    padding: 7px 16px;
    background: {PAL['card']};
    border: 1px solid {PAL['border']};
    border-radius: 7px;
    color: {PAL['text']};
    font-family: 'DM Sans', sans-serif;
    font-size: 12.5px;
    font-weight: 500;
    transition: 0.15s;
    box-shadow: 0 2px 8px rgba(0,0,0,0.10);
}}
.innov-contact summary:hover {{
    border-color: {PAL['blue']};
    color: {PAL['blue']};
}}
.innov-contact .panel {{
    position: absolute;
    right: 0;
    top: 100%;
    margin-top: 8px;
    width: 290px;
    background: {PAL['card']};
    border: 1px solid {PAL['border']};
    border-left: 4px solid {PAL['blue']};
    border-radius: 10px;
    padding: 18px 20px;
    box-shadow: 0 8px 28px rgba(0,0,0,0.12);
    color: {PAL['text']};
    font-family: 'DM Sans', sans-serif;
}}
.innov-contact .panel h4 {{
    margin: 0 0 8px 0;
    font-size: 13px;
    font-weight: 700;
    color: {PAL['text']};
}}
.innov-contact .panel p {{
    font-size: 12px;
    color: {PAL['text_muted']};
    line-height: 1.65;
    margin: 0 0 10px 0;
}}
.innov-contact .email {{
    font-size: 12.5px;
    font-weight: 700;
    color: {PAL['blue']};
    letter-spacing: 0.02em;
}}
.innov-contact a {{
    color: {PAL['blue']};
    text-decoration: none;
    font-size: 12px;
    font-weight: 500;
}}
.innov-contact a:hover {{
    text-decoration: underline;
}}
</style>
""", unsafe_allow_html=True)


apply_theme()


# ──  contact dropdown ────────────────────────────────
st.markdown(f"""
<div class="innov-contact">
  <details>
    <summary> Contact ▾</summary>
    <div class="panel">
      <h4> For Queries , Suggestions &amp; Feedback  :</h4>
      <a href="mailto:{CONTACT_EMAIL}?subject=InnoVista%20Feedback">📩 Send Email</a>
    </div>
  </details>
</div>
""", unsafe_allow_html=True)


# ── Constants ─────────────────────────────────────────────────────────────────
ALL_CITIES = [
    "Indore", "Mumbai", "Delhi", "Bangalore",
    "Chennai", "Hyderabad", "Kolkata", "Pune",
    "Jaipur", "Ahmedabad", "Lucknow", "Bhopal",
    "Chandigarh", "Kochi", "Patna", "Surat",
    "Nagpur", "Bhubaneswar", "Visakhapatnam", "Noida",
]
DEFAULT_CITIES = ["Indore", "Mumbai", "Delhi", "Bangalore"]
MIN_CITIES     = 4


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(f"""
    <div style="padding:12px 0 8px">
      <div style="font-size:17px;font-weight:700;color:{PAL['text']};letter-spacing:-0.2px">
        🛡 InnoVista
      </div>
      <div style="font-size:9.5px;text-transform:uppercase;letter-spacing:0.12em;
                  color:{PAL['text_muted']};margin-top:2px;font-weight:700">
                  Platform Controls
      </div>
    </div>
    """, unsafe_allow_html=True)
    st.divider()

    # ── Navigation ──
    st.markdown(
        f'<h4 style="font-size:11px;font-weight:700;letter-spacing:0.1em;'
        f'text-transform:uppercase;color:{PAL["text_muted"]};margin:0 0 8px 0">'
        f'Sections </h4>',
        unsafe_allow_html=True,
    )
    page = st.radio(
        "page",
        ["Overview", "Data Quality & Quarantine", "Drift Monitoring"],
        label_visibility="collapsed",
    )
    st.divider()

    # ── Cities ──
    st.markdown(
        f'<div style="font-size:10px;font-weight:700;letter-spacing:0.09em;'
        f'text-transform:uppercase;color:{PAL["text_muted"]};margin-bottom:4px">Cities</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Select at least {MIN_CITIES} cities.")
    selected_cities = st.multiselect(
        "Cities",
        options=ALL_CITIES,
        default=DEFAULT_CITIES,
        label_visibility="collapsed",
        help=f"All {len(ALL_CITIES)} cities available. Minimum {MIN_CITIES} required.",
    )
    st.divider()

    # ── Time window ──
    st.markdown(
        f'<div style="font-size:10px;font-weight:700;letter-spacing:0.09em;'
        f'text-transform:uppercase;color:{PAL["text_muted"]};margin-bottom:4px">Time Window</div>',
        unsafe_allow_html=True,
    )
    time_window = st.radio(
        "window",
        ["Last 24 hours", "Last 7 days", "Last 30 days"],
        index=1,
        label_visibility="collapsed",
    )
    st.divider()

    if st.button("▶  Run Pipeline Now", use_container_width=True):
        with st.spinner("Running pipeline..."):
            try:
                from pipeline.run_pipeline import run_once
                result = run_once()
                st.session_state["manual_run_result"] = result
            except Exception as e:
                st.session_state["manual_run_result"] = {
                    "status":        "FAILED",
                    "error":         str(e),
                    "run_id":        None,
                    "total_fetched": 0,
                    "total_passed":  0,
                    "total_failed":  0,
                    "drift_alerts":  0,
                    "raw_uploaded":  0,
                    "raw_failed":    0,
                }
        st.cache_data.clear()
        st.rerun()

    if st.button("↻  Refresh Data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown(
        f'<div style="font-size:10px;color:{PAL["text_muted"]};'
        f'font-family:monospace;text-align:center;margin-top:4px">'
        f'{datetime.now().strftime("%H:%M:%S")}</div>',
        unsafe_allow_html=True,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────
def hours_for(label: str) -> int:
    return {"Last 24 hours": 24, "Last 7 days": 168, "Last 30 days": 720}.get(label, 168)

since_h    = hours_for(time_window)
cities_key = tuple(sorted(selected_cities))


def safe_df(df) -> bool:
    return df is not None and isinstance(df, pd.DataFrame) and not df.empty

def fmt_dur(v) -> str:
    if v is None: return "—"
    try:
        s = float(v)
        return f"{s:.1f}s" if s < 60 else f"{s/60:.1f}m"
    except (TypeError, ValueError): return "—"

def fmt_dt(v) -> str:
    if v is None: return "—"
    try: return pd.to_datetime(v).strftime("%Y-%m-%d %H:%M")
    except Exception: return str(v)

def section(title: str) -> None:
    st.markdown(f'<div class="sec-head">{title}</div>', unsafe_allow_html=True)

def empty_state(msg: str = "No data for the selected cities and time range.") -> None:
    st.markdown(f'<div class="empty-state">&nbsp; {msg}</div>', unsafe_allow_html=True)

def _fig(w=8, h=3.2):
    fig, ax = plt.subplots(figsize=(w, h))
    fig.patch.set_facecolor(PAL["card"])
    ax.set_facecolor(PAL["card"])
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    for sp in ["bottom", "left"]:
        ax.spines[sp].set_color(PAL["border"])
    ax.tick_params(colors=PAL["text_muted"], labelsize=8)
    ax.grid(True, color=PAL["border"], linewidth=0.5, alpha=0.7)
    return fig, ax

# ── Data loaders ──────────────────────────────────────────────────────────────
# warehouse.queries imports are intentionally deferred inside each loader
# function rather than placed at module top. This allows the dashboard to
# start and display a meaningful error message even when the database is
# temporarily unreachable — an import error at module load would crash the
# entire app before any UI is rendered. Python's module cache ensures each
# import executes only once regardless of how many times the loader is called.

@st.cache_data(ttl=60, show_spinner=False)
def load_kpis(h):
    try:
        from warehouse.queries import get_pipeline_kpis
        r = get_pipeline_kpis(since_hours=h)
        return r if isinstance(r, dict) else {}
    except Exception as e: return {"_err": str(e)}

@st.cache_data(ttl=60, show_spinner=False)
def load_runs(h):
    try:
        from warehouse.queries import get_recent_runs
        df = get_recent_runs(since_hours=h)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_quality_trend(h):
    try:
        from warehouse.queries import get_quality_trend
        df = get_quality_trend(since_hours=h)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_pass_fail(h):
    try:
        from warehouse.queries import get_pass_fail_trend
        df = get_pass_fail_trend(since_hours=h)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_quarantine(cities, h):
    try:
        from warehouse.queries import get_quarantine_records
        df = get_quarantine_records(cities=list(cities), since_hours=h)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_failure_reasons(h):
    try:
        from warehouse.queries import get_failure_reason_counts
        df = get_failure_reason_counts(since_hours=h)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_drift_alerts(cities):
    try:
        from warehouse.queries import get_active_drift_alerts
        df = get_active_drift_alerts(cities=list(cities))
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=60, show_spinner=False)
def load_drift_severity():
    try:
        from warehouse.queries import get_drift_severity_counts
        return get_drift_severity_counts()
    except Exception: return {"LOW": 0, "MEDIUM": 0, "HIGH": 0}

@st.cache_data(ttl=60, show_spinner=False)
def load_latest_readings(cities):
    try:
        from warehouse.queries import get_latest_readings
        df = get_latest_readings(cities=list(cities))
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
    except Exception: return pd.DataFrame()


# ── Main header ───────────────────────────────────────────────────────────────
page_subtitles = {
    "Overview":                  "Platform health snapshot for selected cities",
    "Data Quality & Quarantine": "Validation metrics and quarantine analysis",
    "Drift Monitoring":          "Statistical drift and anomaly detection",
}

st.markdown(f"""
<div style="margin-bottom:6px">
  <div style="font-size:22px;font-weight:700;color:{PAL['text']};
              letter-spacing:-0.3px;line-height:1.2">
      InnoVista Data Reliability Platform
  </div>
  <div style="font-size:12px;color:{PAL['text_muted']};margin-top:5px;font-weight:400">
    Real-time weather data pipeline · 20 Indian cities · validation, drift detection,
    quarantine &amp; trust metrics
  </div>
</div>
<hr style="border:0;border-top:2px solid {PAL['border']};margin:12px 0 18px 0">
<div style="font-size:11px;font-weight:700;letter-spacing:0.09em;text-transform:uppercase;
            color:{PAL['blue']};margin-bottom:2px">{page}</div>
<div style="font-size:12px;color:{PAL['text_muted']};margin-bottom:18px">
  {page_subtitles[page]}
</div>
""", unsafe_allow_html=True)

manual_run_result = st.session_state.pop("manual_run_result", None)
if manual_run_result:
    status       = manual_run_result.get("status", "FAILED")
    fetched      = manual_run_result.get("total_fetched", 0)
    passed       = manual_run_result.get("total_passed", 0)
    failed       = manual_run_result.get("total_failed", 0)
    drift_alerts = manual_run_result.get("drift_alerts", 0)
    raw_uploaded = manual_run_result.get("raw_uploaded", 0)
    raw_failed   = manual_run_result.get("raw_failed", 0)
    run_id       = manual_run_result.get("run_id", "—")
    error        = manual_run_result.get("error")

    msg = (
        f"Run ID: `{run_id}` | Status: **{status}** | "
        f"Fetched: **{fetched}** | Passed: **{passed}** | Failed: **{failed}** | "
        f"Drift Alerts: **{drift_alerts}** | Raw Uploaded: **{raw_uploaded}** | Raw Failed: **{raw_failed}**"
    )

    if status == "SUCCESS":
        st.success(f"Pipeline run completed successfully. {msg}")
    elif status == "PARTIAL":
        st.warning(f"Pipeline run completed with partial success. {msg}")
    else:
        st.error(f"Pipeline run failed. {msg}" + (f" | Error: `{error}`" if error else ""))


# ── City guard ────────────────────────────────────────────────────────────────
if len(selected_cities) < MIN_CITIES:
    st.warning(
        f"⚠ Please select at least {MIN_CITIES} cities from **Project Controls** in the sidebar. "
        f"Currently selected: {len(selected_cities)}."
    )
    st.stop()

# City strip
city_tags = "".join(f'<span class="city-tag">{c}</span>' for c in selected_cities)
st.markdown(
    f'<div class="city-strip">'
    f'<span class="city-strip-lbl">Viewing</span>{city_tags}'
    f'<span style="margin-left:8px;font-size:10px;color:{PAL["text_muted"]}">'
    f'— {time_window.lower()}</span></div>',
    unsafe_allow_html=True,
)

# ═══════════════════════════════════════════════════════════════════════════════
# PAGE 1 — OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════
if page == "Overview":

    kpis   = load_kpis(since_h)
    db_ok  = "_err" not in kpis

    if not db_ok:
        st.error(
            f"Database connection failed: {kpis.get('_err', 'unknown')}. "
            f"Check MYSQL_HOST / MYSQL_USER / MYSQL_PASSWORD in .env."
        )

    last_status  = kpis.get("last_status", "—")
    last_dur     = fmt_dur(kpis.get("last_run_duration_s"))
    avg_dur      = fmt_dur(kpis.get("avg_run_duration_s"))
    records      = kpis.get("records_processed", 0)
    failed       = kpis.get("failed_records", 0)
    pass_rate    = kpis.get("pass_rate", 0.0)
    alerts       = kpis.get("active_drift_alerts", 0)

    runs_df      = load_runs(since_h)
    last_run_ts  = fmt_dt(runs_df.iloc[0]["run_start"]) if safe_df(runs_df) else "—"

    q_df         = load_quarantine(cities_key, since_h)
    quar_count   = len(q_df) if safe_df(q_df) else 0

    status_color = {"SUCCESS": PAL["green"], "PARTIAL": PAL["amber"],
                    "FAILED": PAL["rose"]}.get(last_status, PAL["text_muted"])
    pr_color     = PAL["green"] if pass_rate >= 90 else PAL["amber"] if pass_rate >= 70 else PAL["rose"]

    # ── KPI Row 1: Pipeline ───────────────────────────────────────────────────
    section("Latest Pipeline Run")
    c1, c2, c3, c4 = st.columns(4)

    c1.markdown(f"""
    <div class="kpi-card" style="--accent:{status_color}">
      <div class="kpi-label">Pipeline Status</div>
      <div class="kpi-value" style="font-size:18px;color:{status_color}">{last_status}</div>
      <div class="kpi-footer">Latest run</div>
    </div>""", unsafe_allow_html=True)

    c2.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['blue_soft']}">
      <div class="kpi-label">Last Run Time</div>
      <div class="kpi-value" style="font-size:15px;margin-top:2px">{last_run_ts}</div>
      <div class="kpi-footer">UTC</div>
    </div>""", unsafe_allow_html=True)

    c3.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['blue_soft']}">
      <div class="kpi-label">Last Run Duration</div>
      <div class="kpi-value">{last_dur}</div>
      <div class="kpi-footer">Latest run only</div>
    </div>""", unsafe_allow_html=True)

    c4.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['blue']}">
      <div class="kpi-label">Avg Run Duration</div>
      <div class="kpi-value">{avg_dur}</div>
      <div class="kpi-footer">{time_window.lower()}</div>
    </div>""", unsafe_allow_html=True)

    # ── KPI Row 2: Data ───────────────────────────────────────────────────────
    st.markdown("<div style='margin-top:10px'></div>", unsafe_allow_html=True)
    d1, d2, d3, d4 = st.columns(4)

    d1.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['blue']}">
      <div class="kpi-label">Records Processed</div>
      <div class="kpi-value">{records}</div>
      <div class="kpi-footer">Latest run · all cities</div>
    </div>""", unsafe_allow_html=True)

    d2.markdown(f"""
    <div class="kpi-card" style="--accent:{pr_color}">
      <div class="kpi-label">Quality Score</div>
      <div class="kpi-value" style="color:{pr_color}">{pass_rate}%</div>
      <div class="kpi-footer">Latest run pass rate</div>
    </div>""", unsafe_allow_html=True)

    d3.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['rose'] if failed > 0 else PAL['green']}">
      <div class="kpi-label">Failed Records</div>
      <div class="kpi-value" style="color:{PAL['rose'] if failed > 0 else PAL['green']}">{failed}</div>
      <div class="kpi-footer">Latest run</div>
    </div>""", unsafe_allow_html=True)

    d4.markdown(f"""
    <div class="kpi-card" style="--accent:{PAL['rose'] if alerts > 0 else PAL['green']}">
      <div class="kpi-label">Active Drift Alerts</div>
      <div class="kpi-value" style="color:{PAL['rose'] if alerts > 0 else PAL['green']}">{alerts}</div>
      <div class="kpi-footer">Platform-wide · unresolved</div>
    </div>""", unsafe_allow_html=True)

    # ── Latest trusted readings ───────────────────────────────────────────────
    section(f"Latest Trusted Readings — {len(selected_cities)} selected cities")
    readings = load_latest_readings(cities_key)

    if safe_df(readings):
        readings = (readings
                    .sort_values("event_timestamp", ascending=False)
                    .drop_duplicates("city")
                    .reset_index(drop=True))
        readings = readings[readings["city"].isin(selected_cities)].reset_index(drop=True)

    if safe_df(readings):
        disp = readings.copy()
        if "event_timestamp" in disp.columns:
            disp["event_timestamp"] = pd.to_datetime(disp["event_timestamp"]).dt.strftime("%Y-%m-%d %H:%M")
        for col in ["temperature","humidity","wind_speed","pressure","precipitation"]:
            if col in disp.columns:
                disp[col] = disp[col].apply(lambda x: f"{float(x):.1f}" if pd.notna(x) else "—")
        disp = disp.rename(columns={
            "city": "City", "temperature": "Temp (°C)", "humidity": "Humidity (%)",
            "wind_speed": "Wind (km/h)", "pressure": "Pressure (hPa)",
            "precipitation": "Precip (mm)", "event_timestamp": "Recorded At (UTC)",
        })
        show = [c for c in ["City","Temp (°C)","Humidity (%)","Wind (km/h)",
                             "Pressure (hPa)","Precip (mm)","Recorded At (UTC)"]
                if c in disp.columns]
        st.dataframe(disp[show], use_container_width=True, hide_index=True)
    else:
        empty_state("No clean records yet. Run the pipeline: python main.py")

    # ── Recent pipeline runs ──────────────────────────────────────────────────
    section("Recent Pipeline Runs")
    st.caption("Pipeline runs are platform-wide (not per-city).")

    if safe_df(runs_df):
        disp = runs_df.copy()
        disp["run_start"] = pd.to_datetime(disp["run_start"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        if "run_end" in disp.columns:
            disp["run_end"] = pd.to_datetime(disp["run_end"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
        if "duration_seconds" in disp.columns:
            disp["Duration"] = disp["duration_seconds"].apply(fmt_dur)
        disp["Pass Rate"] = disp.apply(
            lambda r: f"{round(r['total_passed']/r['total_fetched']*100,1)}%"
            if r.get("total_fetched", 0) else "—", axis=1)
        show = [c for c in ["run_id","run_start","status","total_fetched",
                             "total_passed","total_failed","Pass Rate","Duration"]
                if c in disp.columns]
        st.dataframe(
            disp[show].head(10).rename(columns={
                "run_id": "Run ID", "run_start": "Started", "status": "Status",
                "total_fetched": "Fetched", "total_passed": "Passed", "total_failed": "Failed",
            }),
            use_container_width=True, hide_index=True,
        )
    else:
        empty_state("No pipeline runs found in the selected time window.")

# ═══════════════════════════════════════════════════════════════════════════════
# PAGE 2 — DATA QUALITY & QUARANTINE
# ═══════════════════════════════════════════════════════════════════════════════
elif page == "Data Quality & Quarantine":

    section("Quality Score Over Time")
    st.caption("Platform-wide — percentage of records passing all validation rules per pipeline run.")

    col_l, col_r = st.columns(2)

    with col_l:
        q_trend = load_quality_trend(since_h)
        if safe_df(q_trend) and "quality_score" in q_trend.columns:
            df = q_trend.copy()
            df["logged_at"]     = pd.to_datetime(df["logged_at"])
            df["quality_score"] = df["quality_score"].astype(float)
            fig, ax = _fig(7, 3.0)
            ax.plot(df["logged_at"], df["quality_score"],
                    color=PAL["blue"], linewidth=2.0, marker="o", markersize=3.5)
            ax.fill_between(df["logged_at"], df["quality_score"],
                            alpha=0.08, color=PAL["blue"])
            ax.axhline(90, color=PAL["text_muted"], linestyle="--",
                       linewidth=0.8, alpha=0.5)
            ax.text(df["logged_at"].iloc[-1], 91, "90% target",
                    color=PAL["text_muted"], fontsize=7)
            ax.set_ylim(0, 105)
            ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
            ax.set_title("Quality Score per Run", fontsize=10, fontweight="600", pad=8)
            plt.xticks(rotation=25, ha="right", fontsize=7)
            plt.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
        else:
            empty_state("No quality data yet. Run the pipeline to generate trend data.")

    with col_r:
        pf = load_pass_fail(since_h)
        if safe_df(pf) and "passed_records" in pf.columns:
            df = pf.copy()
            df["logged_at"]      = pd.to_datetime(df["logged_at"])
            df["passed_records"] = df["passed_records"].astype(int)
            df["failed_records"] = df["failed_records"].astype(int)
            fig, ax = _fig(7, 3.0)
            ax.bar(df["logged_at"], df["passed_records"],
                   label="Passed", color=PAL["blue_soft"], alpha=0.85, width=0.02)
            ax.bar(df["logged_at"], df["failed_records"],
                   bottom=df["passed_records"],
                   label="Failed", color=PAL["rose"], alpha=0.8, width=0.02)
            ax.legend(fontsize=8, frameon=False)
            ax.set_title("Passed vs Failed Records per Run", fontsize=10, fontweight="600", pad=8)
            plt.xticks(rotation=25, ha="right", fontsize=7)
            plt.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
        else:
            empty_state("No pass/fail trend data yet.")

    # ── Failure reasons ───────────────────────────────────────────────────────
    section("Top Validation Failure Reasons")
    st.caption("Platform-wide breakdown of records that failed validation rules.")

    fr_df = load_failure_reasons(since_h)
    col_chart, _ = st.columns([1, 1])
    with col_chart:
        if safe_df(fr_df) and "failure_reason" in fr_df.columns:
            df = fr_df.copy()
            df["count"] = df["count"].astype(int)
            df = df.sort_values("count", ascending=True).tail(10)
            fig, ax = _fig(6.5, max(2.5, len(df) * 0.38))
            bars = ax.barh(df["failure_reason"], df["count"],
                           color=PAL["rose"], alpha=0.8, height=0.6)
            ax.bar_label(bars, fmt="%d", padding=3, fontsize=8,
                         color=PAL["text_sec"])
            ax.set_xlabel("Record count", fontsize=9)
            ax.set_title("Validation Failure Reasons", fontsize=10, fontweight="600", pad=8)
            ax.grid(axis="y", visible=False)
            plt.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
        else:
            empty_state("No validation failures in this time window.")

    # ── Quarantine records ────────────────────────────────────────────────────
    section(f"Quarantine Records — {len(selected_cities)} selected cities")

    q_df = load_quarantine(cities_key, since_h)

    if safe_df(q_df):
        filtered = q_df[q_df["city"].isin(selected_cities)]

        st.caption(
            f"{len(filtered)} quarantined records · selected cities · {time_window.lower()}. "
            f"Full payloads stored in S3 quarantine/."
        )

        if "city" in filtered.columns and not filtered.empty:
            city_counts = (filtered.groupby("city").size()
                           .reindex(selected_cities, fill_value=0)
                           .reset_index(name="count")
                           .sort_values("count", ascending=False))
            if city_counts["count"].sum() > 0:
                fig, ax = _fig(7, 2.5)
                ax.bar(city_counts["city"], city_counts["count"],
                       color=PAL["rose"], alpha=0.8, width=0.55)
                ax.set_ylabel("Quarantined records", fontsize=9)
                ax.set_title("Quarantine Count by City", fontsize=10, fontweight="600", pad=8)
                ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
                plt.xticks(rotation=30, ha="right", fontsize=8)
                plt.tight_layout()
                st.pyplot(fig, use_container_width=True)
                plt.close(fig)

        disp = filtered.copy()
        if "quarantined_at" in disp.columns:
            disp["quarantined_at"] = pd.to_datetime(
                disp["quarantined_at"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        if "failure_detail" in disp.columns:
            disp["failure_detail"] = disp["failure_detail"].astype(str).str[:90] + "…"
        show = [c for c in ["quarantined_at","city","failure_reason","failure_detail"]
                if c in disp.columns]
        st.dataframe(
            disp[show].rename(columns={
                "quarantined_at": "Quarantined At", "city": "City",
                "failure_reason": "Reason",         "failure_detail": "Detail",
            }),
            use_container_width=True, hide_index=True,
        )
    else:
        st.success(
            f" No quarantined records for the selected cities in "
            f"{time_window.lower()}. All records passed validation."
        )


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE 3 — DRIFT MONITORING
# ═══════════════════════════════════════════════════════════════════════════════
elif page == "Drift Monitoring":

    section("Active Alert Severity — Platform Wide")

    sev = load_drift_severity()
    total_alerts = sum(sev.values())

    s1, s2, s3 = st.columns(3)
    sev_cfg = [
        (s1, "HIGH",   PAL["rose"],     PAL["rose_light"],  "z ≥ 3.5"),
        (s2, "MEDIUM", PAL["amber"],    PAL["amber_light"], "z ≥ 2.5"),
        (s3, "LOW",    PAL["blue_soft"],PAL["blue_light"],  "z ≥ 2.0"),
    ]
    for col, lvl, fg, bg, threshold in sev_cfg:
        count = sev.get(lvl, 0)
        col.markdown(f"""
        <div style="background:{bg};border:1px solid {fg};border-radius:8px;
                    padding:14px 18px;display:flex;justify-content:space-between;
                    align-items:center">
          <div>
            <div style="font-size:28px;font-weight:500;font-family:monospace;
                        color:{fg};line-height:1">{count}</div>
            <div style="font-size:10px;font-weight:700;letter-spacing:0.1em;
                        text-transform:uppercase;color:{fg};margin-top:3px">
              {lvl} Severity
            </div>
          </div>
          <div style="font-family:monospace;font-size:12px;color:{fg};opacity:0.75">
            {threshold}
          </div>
        </div>""", unsafe_allow_html=True)

    if total_alerts == 0:
        st.success("No active drift alerts. All city/metric combinations within baseline thresholds.")
    else:
        st.warning(f"⚠ {total_alerts} active drift alert(s) detected.")

    # Method callout
    st.markdown(f"""
    <div style="background:{PAL['blue_light']};border:1px solid {PAL['blue_soft']};
                border-left:4px solid {PAL['blue']};border-radius:6px;
                padding:9px 14px;font-size:11.5px;color:{PAL['blue']};
                margin:14px 0 4px">
      <strong>Method:</strong> z = |current_mean − baseline_mean| / baseline_std
      &nbsp;·&nbsp; <strong>Baseline:</strong> 7-day rolling window
      &nbsp;·&nbsp; <strong>Current:</strong> last 1 hour
    </div>""", unsafe_allow_html=True)

    # ── Active alerts ──────────────────────────────────────────────────────────
    section(f"Active Drift Alerts — {len(selected_cities)} selected cities")

    drift_df = load_drift_alerts(cities_key)

    if safe_df(drift_df):
        drift_filtered = drift_df[drift_df["city"].isin(selected_cities)].copy()

        if not drift_filtered.empty:
            # Scatter chart
            fig, ax = _fig(8, 3.2)
            sev_colors = {"LOW": PAL["blue_soft"], "MEDIUM": PAL["amber"], "HIGH": PAL["rose"]}
            for sev_level, color in sev_colors.items():
                sub = drift_filtered[drift_filtered["severity"] == sev_level]
                if not sub.empty:
                    ax.scatter(sub["z_score"].astype(float), sub["metric_name"],
                               label=sev_level, color=color, s=70, alpha=0.85, zorder=3)
            for xv, lbl, col in [(2.0,"LOW",PAL["blue_soft"]),(2.5,"MED",PAL["amber"]),(3.5,"HIGH",PAL["rose"])]:
                ax.axvline(xv, color=col, linewidth=0.8, linestyle="--", alpha=0.5)
            ax.legend(fontsize=8, frameon=False, loc="lower right")
            ax.set_xlabel("Z-Score", fontsize=9)
            ax.set_title("Z-Score by Metric — Active Alerts (Selected Cities)",
                         fontsize=10, fontweight="600", pad=8)
            plt.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)

            # Alerts table
            disp = drift_filtered.copy()
            if "detected_at" in disp.columns:
                disp["detected_at"] = pd.to_datetime(
                    disp["detected_at"]).dt.strftime("%Y-%m-%d %H:%M")
            for c in ["z_score","baseline_mean","baseline_std","current_mean"]:
                if c in disp.columns:
                    disp[c] = disp[c].astype(float).round(4)
            if "baseline_mean" in disp.columns and "current_mean" in disp.columns:
                disp["Δ"] = (disp["current_mean"] - disp["baseline_mean"]).round(4)
            col_map = {"detected_at":"Detected At","city":"City","metric_name":"Metric",
                       "baseline_mean":"Baseline μ","baseline_std":"Baseline σ",
                       "current_mean":"Current μ","z_score":"Z-Score","severity":"Severity"}
            show = [v for k, v in col_map.items() if k in disp.columns] + (["Δ"] if "Δ" in disp.columns else [])
            st.dataframe(
                disp.rename(columns=col_map)[show],
                use_container_width=True, hide_index=True,
            )
        else:
            empty_state(
                f"No active drift alerts for the selected cities "
                f"({', '.join(selected_cities[:3])}{'…' if len(selected_cities) > 3 else ''})."
            )
    else:
        st.success(" No active drift alerts. All city/metric pairs within baseline thresholds.")

    # ── Alerts by city ─────────────────────────────────────────────────────────
    section("Drift Alert Count by City — Selected Cities")

    if safe_df(drift_df):
        sub = drift_df[drift_df["city"].isin(selected_cities)]
        if not sub.empty:
            counts = (sub.groupby("city").size()
                      .reindex(selected_cities, fill_value=0)
                      .reset_index(name="alert_count")
                      .sort_values("alert_count", ascending=False))
            fig, ax = _fig(7, 2.8)
            colors = [PAL["rose"] if v > 0 else PAL["blue_light"]
                      for v in counts["alert_count"]]
            ax.bar(counts["city"], counts["alert_count"],
                   color=colors, alpha=0.85, width=0.55)
            ax.set_ylabel("Active alerts", fontsize=9)
            ax.set_title("Active Drift Alerts per City", fontsize=10, fontweight="600", pad=8)
            ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
            plt.xticks(rotation=30, ha="right", fontsize=8)
            plt.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
        else:
            empty_state("No drift alerts for the selected cities.")
    else:
        st.info(
            "No drift data yet. The pipeline needs at least 7 days of data "
            "before drift baselines are established."
        )

# ── Footer ────────────────────────────────────────────────────────────────────
st.divider()
st.markdown(
    f'<div style="display:flex;justify-content:space-between;padding:4px 0;'
    f'color:{PAL["text_muted"]};font-size:10.5px;font-family:monospace">'
    f'<span>Data Reliability Platform</span>'
    f'<span>  Python 3.12 ·  Open-Meteo </span>'
    f'<span>{datetime.now().strftime("%Y-%m-%d")}</span></div>',
    unsafe_allow_html=True,
)