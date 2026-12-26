DESIGN_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
    --navy: #00203F;
    --graphite: #2F2F2F;
    --mint: #36ECDE;
    --gray: #E6E9EC;
    --ink: #001529;
}

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', sans-serif !important;
}

/* Core Navy canvas with subtle Neon Mint ambient glow */
.stApp {
    background:
        radial-gradient(circle at 12% 8%, rgba(54, 236, 222, 0.14) 0%, transparent 40%),
        radial-gradient(circle at 88% 12%, rgba(47, 47, 47, 0.35) 0%, transparent 38%),
        #00203F !important;
    color: var(--gray) !important;
}

/* Hide sidebar & default Streamlit chrome */
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {
    display: none !important;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 0.5rem !important;
}
#MainMenu, footer, .stDeployButton, [data-testid="stStatusWidget"] {
    display: none !important;
}
.block-container {
    max-width: 1320px !important;
    padding-top: 1.4rem !important;
    padding-bottom: 3rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
}

/* Top Navbar */
.nav-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 22px;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: var(--gray);
    padding-top: 4px;
}
.nav-logo {
    width: 14px;
    height: 14px;
    border-radius: 4px;
    background: var(--mint);
    box-shadow: 0 0 12px rgba(54, 236, 222, 0.65);
    display: inline-block;
}
.nav-tag {
    font-size: 11px;
    font-weight: 800;
    color: var(--ink);
    background: var(--mint);
    padding: 3px 10px;
    border-radius: 999px;
    margin-left: 4px;
}

/* Horizontal Navbar Pills */
div[data-testid="stRadio"] > div[role="radiogroup"] {
    flex-direction: row !important;
    gap: 6px !important;
    background: rgba(47, 47, 47, 0.92);
    border: 1px solid rgba(54, 236, 222, 0.22);
    border-radius: 999px;
    padding: 5px;
    justify-content: center;
}
div[data-testid="stRadio"] label {
    margin: 0 !important;
    padding: 6px 18px !important;
    border-radius: 999px !important;
    color: var(--gray) !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    transition: all 0.2s ease !important;
    cursor: pointer;
}
div[data-testid="stRadio"] label:has(input:checked) {
    background: var(--mint) !important;
    color: var(--ink) !important;
    box-shadow: 0 4px 16px rgba(54, 236, 222, 0.35) !important;
}
div[data-testid="stRadio"] label div:first-child {
    display: none !important;
}

.nav-divider {
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(54, 236, 222, 0.38), transparent);
    margin: 12px 0 22px 0;
}

/* Page Header */
.rl-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    margin-bottom: 18px;
}
.rl-title {
    font-size: 32px;
    font-weight: 800;
    letter-spacing: -0.7px;
    color: var(--gray);
    line-height: 1.15;
}
.rl-sub {
    font-size: 14px;
    color: #B8C4CE;
    margin-top: 4px;
}
.rl-status-pill {
    background: rgba(54, 236, 222, 0.14);
    border: 1px solid rgba(54, 236, 222, 0.45);
    color: var(--mint);
    font-size: 12px;
    font-weight: 800;
    padding: 7px 15px;
    border-radius: 999px;
    box-shadow: 0 0 18px rgba(54, 236, 222, 0.18);
    white-space: nowrap;
}

/* Bordered Chart / Content Cards (Graphite Black with Neon Mint hover glow) */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--graphite) !important;
    border: 1px solid rgba(230, 233, 236, 0.12) !important;
    border-radius: 20px !important;
    padding: 16px 18px 8px 18px !important;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.32) !important;
    transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover {
    transform: translateY(-3px);
    border-color: var(--mint) !important;
    box-shadow: 0 18px 38px rgba(0, 0, 0, 0.42), 0 0 24px rgba(54, 236, 222, 0.22) !important;
}

/* Hero Card (Neon Mint -> Core Navy accent with crisp dark text) */
.rl-hero {
    background: linear-gradient(135deg, #36ECDE 0%, #24B8AC 100%);
    color: var(--ink);
    border-radius: 22px;
    padding: 24px 26px;
    min-height: 228px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 18px 38px rgba(0, 0, 0, 0.35), 0 0 28px rgba(54, 236, 222, 0.18);
    transition: transform 0.25s ease, box-shadow 0.25s ease;
}
.rl-hero:hover {
    transform: translateY(-4px);
    box-shadow: 0 22px 46px rgba(54, 236, 222, 0.32);
}
.rl-hero-label {
    font-size: 12px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--navy);
}
.rl-hero-val {
    font-size: 42px;
    font-weight: 800;
    letter-spacing: -1.2px;
    margin: 6px 0 4px 0;
    color: var(--ink);
}
.rl-hero-meta {
    font-size: 13px;
    font-weight: 700;
    color: var(--navy);
}
.rl-hero-pills {
    display: flex;
    gap: 8px;
    margin-top: 16px;
    flex-wrap: wrap;
}
.rl-pill-dark {
    background: var(--navy);
    color: var(--gray);
    padding: 7px 14px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
}
.rl-pill-light {
    background: rgba(0, 32, 63, 0.14);
    border: 1px solid rgba(0, 32, 63, 0.35);
    color: var(--ink);
    padding: 7px 14px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
}

/* KPI Cards */
.rl-kpi {
    background: var(--graphite);
    border: 1px solid rgba(230, 233, 236, 0.12);
    border-radius: 18px;
    padding: 18px 20px;
    height: 106px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
    transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease;
}
.rl-kpi:hover {
    transform: translateY(-3px);
    border-color: var(--mint);
    box-shadow: 0 14px 30px rgba(0, 0, 0, 0.38), 0 0 18px rgba(54, 236, 222, 0.18);
}
.rl-kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.rl-kpi-label {
    font-size: 12px;
    font-weight: 700;
    color: #B8C4CE;
}
.rl-kpi-val {
    font-size: 26px;
    font-weight: 800;
    color: var(--gray);
    letter-spacing: -0.6px;
}
.rl-badge-pos {
    background: rgba(54, 236, 222, 0.18);
    color: var(--mint);
    border: 1px solid rgba(54, 236, 222, 0.4);
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 800;
}
.rl-badge-neg {
    background: rgba(230, 233, 236, 0.14);
    color: var(--gray);
    border: 1px solid rgba(230, 233, 236, 0.3);
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 800;
}
.rl-badge-neutral {
    background: rgba(0, 32, 63, 0.7);
    color: var(--gray);
    border: 1px solid rgba(230, 233, 236, 0.18);
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 800;
}

.rl-panel-title {
    font-size: 15px;
    font-weight: 800;
    color: var(--gray);
    margin-bottom: 2px;
}
.rl-panel-sub {
    font-size: 11.5px;
    color: #B8C4CE;
    margin-bottom: 6px;
}

/* Report Cards */
.rl-card-tcs, .rl-card-infy {
    border-radius: 16px;
    padding: 16px 18px;
    margin-bottom: 12px;
    transition: transform 0.25s ease, box-shadow 0.25s ease;
}
.rl-card-tcs {
    background: linear-gradient(135deg, #36ECDE 0%, #1F9E96 100%);
    color: var(--ink);
    box-shadow: 0 10px 22px rgba(0, 0, 0, 0.28);
}
.rl-card-tcs:hover {
    transform: translateY(-3px);
    box-shadow: 0 14px 30px rgba(54, 236, 222, 0.32);
}
.rl-card-infy {
    background: linear-gradient(135deg, #00203F 0%, #2F2F2F 100%);
    color: var(--gray);
    border: 1px solid rgba(54, 236, 222, 0.28);
    box-shadow: 0 10px 22px rgba(0, 0, 0, 0.28);
}
.rl-card-infy:hover {
    transform: translateY(-3px);
    box-shadow: 0 14px 30px rgba(0, 0, 0, 0.42);
}
.rl-card-row {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    font-weight: 700;
    margin-top: 8px;
}

/* RAG Analyst Brief Card (Crisp Soft Gray with Core Navy text) */
.rl-answer {
    background: var(--gray);
    border: 2px solid var(--mint);
    border-left: 6px solid var(--navy);
    border-radius: 18px;
    padding: 26px 28px;
    margin: 16px 0;
    line-height: 1.72;
    font-size: 14.5px;
    color: var(--ink);
    box-shadow: 0 16px 36px rgba(0, 0, 0, 0.35);
}
.rl-answer-head {
    display: inline-block;
    background: #C8FF4D;
    color: #0A0C10 !important;
    font-size: 11px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    padding: 4px 12px;
    border-radius: 999px;
    margin-bottom: 12px;
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] p,
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] li {
    color: var(--gray);
    font-size: 14.5px;
    line-height: 1.72;
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] strong {
    color: #FFFFFF;
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] code {
    background: rgba(54, 236, 222, 0.14);
    color: var(--mint);
    padding: 1px 6px;
    border-radius: 6px;
}
.rl-source {
    background: var(--navy);
    border: 1px solid rgba(54, 236, 222, 0.22);
    border-radius: 14px;
    padding: 13px 16px;
    margin-bottom: 10px;
    font-size: 13px;
    line-height: 1.6;
    color: var(--gray);
}

/* Primary Buttons (Core Navy text on Neon Mint) */
button[kind="primaryFormSubmit"], button[kind="primary"] {
    background: var(--mint) !important;
    color: var(--ink) !important;
    font-weight: 800 !important;
    border: none !important;
    border-radius: 999px !important;
    padding: 0.55rem 1.5rem !important;
    transition: transform 0.2s ease, background 0.2s ease, box-shadow 0.2s ease !important;
}
button[kind="primaryFormSubmit"]:hover, button[kind="primary"]:hover {
    background: var(--gray) !important;
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 22px rgba(54, 236, 222, 0.35) !important;
}

.rl-footer {
    text-align: center;
    color: #B8C4CE;
    font-size: 12px;
    margin-top: 32px;
    padding-top: 16px;
    border-top: 1px solid rgba(54, 236, 222, 0.22);
}
</style>
"""
