"""Run from the repository root with streamlit run app/streamlit_app.py."""
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ui_helpers import PAGES, PROJECT_TITLE


def main():
    st.set_page_config(page_title=PROJECT_TITLE, page_icon=None,
                       layout="wide", initial_sidebar_state="auto")
    st.markdown("""<style>
    :root { color-scheme: light; }
    .stApp { background:#F3F4F6; color:#1F2937; }
    [data-testid="stHeader"] { height:2.15rem; background:transparent; }
    [data-testid="stMainBlockContainer"] {
      max-width:1480px; padding-top:.45rem; padding-bottom:1rem;
    }
    [data-testid="stSidebar"] { background:#FFFFFF; border-right:1px solid #E5E7EB; }
    [data-testid="stSidebar"] > div:first-child { padding-top:.35rem; }
    .sidebar-project-title {
      color:#123B5D; font-size:.86rem; line-height:1.18; font-weight:700; text-align:center;
      margin:.15rem .5rem .4rem; padding-bottom:.4rem; border-bottom:1px solid #CBD5E1;
    }
    [data-testid="stSidebarHeader"] { height:1.8rem; margin-bottom:0; }
    [data-testid="stSidebarNavItems"] { padding-top:.05rem; }
    [data-testid="stSidebarNavItems"] > :first-child > [data-testid="stNavSectionHeader"] p {
      color:#123B5D; font-size:1.05rem; font-weight:700;
    }
    h1 { color:#123B5D; margin:.05rem 0 .2rem; font-size:clamp(2rem, 3vw, 2.4rem); }
    h2 { color:#17324D; font-size:1.42rem; margin:.7rem 0 .2rem; }
    h3 { color:#17324D; font-size:1.08rem; margin:.6rem 0 .15rem; }
    p, .stMarkdown, .stCaption { color:#1F2937; }
    [data-testid="stMetric"] {
      background:#FFFFFF; border:1px solid #D1D5DB; border-radius:10px;
      padding:.75rem .9rem; box-shadow:0 1px 2px rgb(15 23 42 / 4%);
    }
    [data-testid="stMetricLabel"] { color:#374151; font-weight:600; }
    .st-key-remediation-overview [data-testid="stMetric"] {
      background:transparent; border:0; padding:0; box-shadow:none;
    }
    .remediation-metric-status { min-height:2rem; }
    .project-title { color:#123B5D; font-size:clamp(1.7rem, 3vw, 2.35rem); line-height:1.12; font-weight:800; text-align:center; margin:0 0 .2rem; }
    .project-subtitle {
      color:#374151; padding:.15rem 0 .35rem; margin:0; border-bottom:1px solid #CBD5E1; text-align:center;
    }
    .workflow-accessible-label { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0,0,0,0); }
    .st-key-workflow-header {
      width:100%; box-sizing:border-box; overflow-x:auto; overscroll-behavior-inline:contain;
      margin:.25rem 0 .15rem; padding:.3rem .35rem; border:1px solid #CBD5E1; border-radius:7px;
      background:#EFF6FF;
    }
    .st-key-workflow-header-dashboard {
      width:100%; box-sizing:border-box; overflow-x:auto; overscroll-behavior-inline:contain;
      margin:.1rem 0 .15rem; padding:.25rem .35rem; border:1px solid #CBD5E1; border-radius:7px;
      background:#EFF6FF;
    }
    .st-key-workflow-header [data-testid="stHorizontalBlock"],
    .st-key-workflow-header-dashboard [data-testid="stHorizontalBlock"] { min-width:0; gap:.2rem; }
    .st-key-workflow-header [data-testid="column"],
    .st-key-workflow-header-dashboard [data-testid="column"] { min-width:0; padding:0 .08rem !important; }
    .st-key-workflow-header [data-testid="stPageLink"] a {
      width:100%; box-sizing:border-box; min-height:1.8rem; padding:.22rem .25rem; border:1px solid #94A3B8; border-radius:5px;
      background:#FFF; color:#1F2937; font-size:.78rem; line-height:1.15; white-space:nowrap;
      text-decoration:none; justify-content:center;
    }
    .st-key-workflow-header [data-testid="stPageLink"] a[aria-current="page"],
    .st-key-workflow-header [data-testid="stPageLink"] a[aria-disabled="true"] {
      border:2px solid #123B5D; background:#DBEAFE; font-weight:700;
    }
    .st-key-workflow-header-dashboard [data-testid="stPageLink"] a {
      width:100%; box-sizing:border-box; min-height:1.8rem; padding:.22rem .25rem; border:1px solid #94A3B8; border-radius:5px;
      background:#FFF; color:#1F2937; font-size:.78rem; line-height:1.15; white-space:nowrap;
      text-decoration:none; justify-content:center;
    }
    .st-key-workflow-header-dashboard [data-testid="stPageLink"] a[aria-current="page"],
    .st-key-workflow-header-dashboard [data-testid="stPageLink"] a[aria-disabled="true"] {
      border:2px solid #123B5D; background:#DBEAFE; font-weight:700;
    }
    .workflow-guidance { margin:.25rem 0 .45rem; color:#374151; font-size:.86rem; }
    .section-heading { border-bottom:1px solid #CBD5E1; margin-top:.55rem; }
    .section-heading h2 { margin-bottom:.2rem; }
    .summary-card { min-height:4.8rem; padding:.7rem .8rem; border:1px solid #D1D5DB; border-radius:8px; background:#FFF; box-sizing:border-box; }
    .summary-card-label { color:#475569; font-size:.82rem; font-weight:600; }
    .summary-card-value { color:#123B5D; font-size:1.65rem; font-weight:700; margin-top:.25rem; }
    .summary-card-critical { border-left:4px solid #B91C1C; }
    .summary-card-high { border-left:4px solid #C2410C; }
    .summary-card-medium { border-left:4px solid #A16207; }
    .summary-card-low { border-left:4px solid #15803D; }
    .summary-card-info { border-left:4px solid #1D4ED8; }
    [data-testid="stForm"] { border:1px solid #D1D5DB; border-radius:8px; padding:.75rem; background:#FFFFFF; }
    [data-testid="stExpander"] { border-color:#D1D5DB; border-radius:8px; background:#FFFFFF; margin-bottom:.35rem; }
    .status-badge {
      display:inline-flex; align-items:center; min-height:1.5rem; margin:.12rem .15rem .35rem 0;
      padding:.15rem .58rem; border:1px solid var(--badge-border); border-radius:999px;
      background:var(--badge-bg); color:var(--badge-text); font-weight:700; font-size:.82rem;
      line-height:1.25; letter-spacing:.01em;
    }
    .stButton button, .stDownloadButton button { min-height:2.5rem; border-radius:7px; white-space:normal; }
    .st-key-report-download-row [data-testid="stHorizontalBlock"] {
      display:flex; flex-flow:row nowrap; align-items:center; gap:.35rem; width:100%;
    }
    .st-key-report-download-row [data-testid="column"] {
      flex:1 1 0; min-width:0; padding:0 !important;
    }
    .st-key-report-download-row .stDownloadButton { width:100%; }
    .st-key-report-download-row .stDownloadButton button {
      width:100%; min-height:2.5rem; padding:.35rem .42rem; font-size:.78rem;
      line-height:1.15; white-space:nowrap;
    }
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
      color:#4B5563 !important; opacity:1 !important;
    }
    @media (max-width: 800px) {
      [data-testid="stMainBlockContainer"] { padding: .4rem .65rem 1rem; }
      h1 { font-size:1.9rem; }
      .summary-card { min-height:4.4rem; }
      .stDownloadButton button { min-height:3rem; line-height:1.15; }
      .st-key-report-download-row [data-testid="stHorizontalBlock"] {
        overflow-x:auto; flex-flow:row nowrap; padding-bottom:.25rem;
      }
      .st-key-report-download-row [data-testid="column"] { flex:0 0 9rem; }
      .st-key-workflow-header [data-testid="stHorizontalBlock"],
      .st-key-workflow-header-dashboard [data-testid="stHorizontalBlock"] { min-width:48rem; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { scroll-behavior:auto !important; animation-duration:.01ms !important; }
    }
    </style>""", unsafe_allow_html=True)
    pages = [
        st.Page(f"pages/{filename}.py", title=title, default=index == 0)
        for index, (title, filename) in enumerate(PAGES)
    ]
    navigation = st.navigation(pages)
    navigation.run()


if __name__ == "__main__":
    main()

