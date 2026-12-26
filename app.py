import os
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from rag import (
    answer,
    build_index,
    detect_target_reports,
    expand_adjacent_chunks,
    search,
    search_each,
    unverified_citations,
)
from styles import DESIGN_CSS

st.set_page_config(
    page_title="ReportLens · Annual Report Intelligence",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(DESIGN_CSS, unsafe_allow_html=True)

# Espresso dark palette
PALETTE = {
    "TCS": "#36ECDE",      # Neon Mint
    "Infosys": "#E6E9EC",  # Soft Gray
}



EXAMPLES = [
    "Latest Infosys key risks?",
    "TCS revenue & profit, FY23 to FY26?",
    "TCS vs Infosys AI, FY2026?",
]


@st.cache_resource
def get_index():
    index = build_index()
    reports = sorted({m["report"] for m in index.get(include=["metadatas"])["metadatas"]})
    return index, reports


def get_api_key():
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key
    try:
        return st.secrets["GEMINI_API_KEY"]
    except Exception:
        return None


def _friendly_gemini_error(error):
    msg = str(error)
    upper = msg.upper()
    if any(code in upper for code in ("503", "UNAVAILABLE", "500", "502", "504", "OVERLOADED")):
        return (
            "warning",
            "Gemini is temporarily experiencing high demand (503). Please wait a few seconds and try again.",
        )
    if any(code in upper for code in ("429", "RESOURCE_EXHAUSTED", "RATE LIMIT", "QUOTA")):
        return (
            "warning",
            "Gemini rate limit or quota reached (429). Please wait a moment and try again.",
        )
    if any(code in upper for code in ("401", "403", "API_KEY", "UNAUTHENTICATED", "PERMISSION_DENIED")):
        return (
            "error",
            "Gemini API key was rejected (401/403). Check your `GEMINI_API_KEY` in `.streamlit/secrets.toml` or environment variables.",
        )
    if "404" in upper or "NOT_FOUND" in upper:
        return (
            "error",
            "The configured Gemini model was not found (404). Check `GEMINI_MODEL` in your environment or `rag.py`.",
        )
    return ("error", f"Could not generate an answer right now: {msg}")


@st.cache_data
def load_figures():
    df = pd.read_csv("data/financials.csv").sort_values(["company", "year"]).reset_index(drop=True)
    df["profit_margin"] = (df["net_profit"] / df["revenue"]) * 100
    df["rev_per_employee_lakh"] = (df["revenue"] * 100) / df["employees"]
    year_diff = df.groupby("company")["year"].diff()
    df["revenue_growth"] = (df.groupby("company")["revenue"].pct_change() * 100).where(year_diff == 1)
    df["net_profit_growth"] = (df.groupby("company")["net_profit"].pct_change() * 100).where(year_diff == 1)
    return df


def badge_html(val, suffix="%"):
    if pd.isna(val):
        return '<span class="rl-badge-neutral">Base yr</span>'
    cls = "rl-badge-pos" if val >= 0 else "rl-badge-neg"
    return f'<span class="{cls}">{val:+.1f}{suffix}</span>'


def page_header(title, subtitle="", status="FY23–FY26 · Verified"):
    sub_html = f'<div class="rl-sub">{subtitle}</div>' if subtitle else ""
    pill_html = f'<div class="rl-status-pill">{status}</div>' if status else ""
    st.markdown(
        f'<div class="rl-header"><div><div class="rl-title">{title}</div>{sub_html}</div>{pill_html}</div>',
        unsafe_allow_html=True,
    )


def chart_revenue_flow(df, company, selected_year):
    sub = df[df["company"] == company].sort_values("year")
    accent = PALETTE.get(company, "#BCAAA4")
    colors = [accent if int(y) == int(selected_year) else "#6D4C41" for y in sub["year"]]
    borders = ["#FBF6F2" if int(y) == int(selected_year) else "rgba(188,170,164,0.18)" for y in sub["year"]]
    text_colors = ["#241411" if int(y) == int(selected_year) else "#FBF6F2" for y in sub["year"]]
    fig = go.Figure(
        go.Bar(
            x=[f"FY{int(y)}" for y in sub["year"]],
            y=sub["revenue"],
            customdata=sub["year"].astype(int),
            marker=dict(color=colors, cornerradius=10, line=dict(color=borders, width=1.5)),
            text=[f"₹{v:,.0f}" for v in sub["revenue"]],
            textposition="inside",
            textfont=dict(color=text_colors, size=11),
            name="Revenue",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=230,
        margin=dict(l=6, r=6, t=10, b=6),
        xaxis=dict(showgrid=False, color="#FBF6F2"),
        yaxis=dict(showgrid=True, gridcolor="rgba(188,170,164,0.14)", color="#DFD2CD"),
        showlegend=False,
        clickmode="event+select",
    )
    return fig

def chart_revenue_split(latest_all):
    fig = go.Figure(
        go.Pie(
            labels=latest_all["company"],
            values=latest_all["revenue"],
            hole=0.72,
            marker=dict(
                colors=[PALETTE.get(c, "#8D6E63") for c in latest_all["company"]],
                line=dict(color="#4E342E", width=3),
            ),
            textinfo="percent",
            textfont=dict(color="#241411", size=12),
        )
    )
    total = latest_all["revenue"].sum()
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=230,
        margin=dict(l=6, r=6, t=10, b=6),
        annotations=[dict(text=f"₹{total/100000:.2f}L Cr", x=0.5, y=0.5, font=dict(size=15, color="#FBF6F2"), showarrow=False)],
        legend=dict(font=dict(color="#FBF6F2"), orientation="h", y=-0.12, x=0.22),
    )
    return fig


# --- 4 DISTINCT COMPARISON CHARTS ---


def chart_cmp_grouped_bar(df):
    """1. Grouped Bar Chart for Consolidated Revenue"""
    fig = go.Figure()
    for comp in sorted(df["company"].unique()):
        sub = df[df["company"] == comp]
        fig.add_trace(
            go.Bar(
                name=comp,
                x=[f"FY{int(y)}" for y in sub["year"]],
                y=sub["revenue"],
                marker=dict(color=PALETTE.get(comp, "#BCAAA4"), cornerradius=8),
                text=[f"₹{v/1000:.0f}k" for v in sub["revenue"]],
                textposition="outside",
                textfont=dict(color="#FBF6F2", size=10),
            )
        )
    fig.update_layout(
        barmode="group",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=290,
        margin=dict(l=8, r=8, t=28, b=8),
        xaxis=dict(showgrid=False, color="#FBF6F2"),
        yaxis=dict(showgrid=True, gridcolor="rgba(188,170,164,0.14)", color="#DFD2CD", title="₹ Crore"),
        legend=dict(font=dict(color="#FBF6F2"), orientation="h", y=1.14),
    )
    return fig


def chart_cmp_line_margin(df):
    """2. Smooth Spline Line Chart for Net Profit Margin (%)"""
    fig = go.Figure()
    for comp in sorted(df["company"].unique()):
        sub = df[df["company"] == comp].sort_values("year")
        fig.add_trace(
            go.Scatter(
                name=comp,
                x=[f"FY{int(y)}" for y in sub["year"]],
                y=sub["profit_margin"],
                mode="lines+markers+text",
                line=dict(color=PALETTE.get(comp, "#BCAAA4"), width=3.5, shape="linear"),
                marker=dict(size=10, color=PALETTE.get(comp, "#BCAAA4"), line=dict(color="#3E2723", width=2)),
                text=[f"{v:.1f}%" for v in sub["profit_margin"]],
                textposition="top center",
                textfont=dict(color="#FBF6F2", size=10),
            )
        )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=290,
        margin=dict(l=8, r=8, t=28, b=8),
        xaxis=dict(showgrid=False, color="#FBF6F2"),
        yaxis=dict(showgrid=True, gridcolor="rgba(188,170,164,0.14)", color="#DFD2CD", title="Margin %"),
        legend=dict(font=dict(color="#FBF6F2"), orientation="h", y=1.14),
    )
    return fig


def chart_cmp_area_rev_emp(df):
    """3. Filled Area Chart for Revenue per Employee (₹ Lakh)"""
    fig = go.Figure()
    fills = {"TCS": "rgba(188, 170, 164, 0.28)", "Infosys": "rgba(141, 110, 99, 0.38)"}
    for comp in sorted(df["company"].unique()):
        sub = df[df["company"] == comp].sort_values("year")
        fig.add_trace(
            go.Scatter(
                name=comp,
                x=[f"FY{int(y)}" for y in sub["year"]],
                y=sub["rev_per_employee_lakh"],
                mode="lines+markers",
                fill="tozeroy",
                fillcolor=fills.get(comp, "rgba(188,170,164,0.2)"),
                line=dict(color=PALETTE.get(comp, "#BCAAA4"), width=2.8),
                marker=dict(size=8, color=PALETTE.get(comp, "#BCAAA4")),
            )
        )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=290,
        margin=dict(l=8, r=8, t=28, b=8),
        xaxis=dict(showgrid=False, color="#FBF6F2"),
        yaxis=dict(showgrid=True, gridcolor="rgba(188,170,164,0.14)", color="#DFD2CD", title="₹ Lakh"),
        legend=dict(font=dict(color="#FBF6F2"), orientation="h", y=1.14),
    )
    return fig


def chart_cmp_dumbbell_profit(df):
    """4. Horizontal Dumbbell Range Chart for Net Profit Gap (Infosys vs TCS)"""
    years = sorted(df["year"].astype(int).unique())
    fig = go.Figure()

    for y in years:
        sub = df[df["year"] == y]
        if len(sub) < 2:
            continue
        vals = sub.sort_values("net_profit")["net_profit"].tolist()
        fig.add_trace(
            go.Scatter(
                x=vals,
                y=[f"FY{y}", f"FY{y}"],
                mode="lines",
                line=dict(color="#6D4C41", width=6),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    for comp in sorted(df["company"].unique()):
        sub = df[df["company"] == comp].sort_values("year")
        fig.add_trace(
            go.Scatter(
                name=comp,
                x=sub["net_profit"],
                y=[f"FY{int(y)}" for y in sub["year"]],
                mode="markers+text",
                marker=dict(size=14, color=PALETTE.get(comp, "#BCAAA4"), line=dict(color="#3E2723", width=2)),
                text=[f"₹{v/1000:.1f}k" for v in sub["net_profit"]],
                textposition="top center",
                textfont=dict(color="#FBF6F2", size=10),
            )
        )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=290,
        margin=dict(l=8, r=18, t=28, b=8),
        xaxis=dict(showgrid=True, gridcolor="rgba(188,170,164,0.14)", color="#DFD2CD", title="Net Profit (₹ Cr)"),
        yaxis=dict(showgrid=False, color="#FBF6F2"),
        legend=dict(font=dict(color="#FBF6F2"), orientation="h", y=1.14),
    )
    return fig


def render_overview(df, selected_company):
    comp_df = df[df["company"] == selected_company].sort_values("year")
    available_years = sorted(comp_df["year"].astype(int).unique())

    state_key = f"selected_year_{selected_company}"
    if state_key not in st.session_state or st.session_state[state_key] not in available_years:
        st.session_state[state_key] = 2026 if 2026 in available_years else available_years[-1]

    chart_key = f"rev_flow_{selected_company}"
    if chart_key in st.session_state:
        points = st.session_state[chart_key].get("selection", {}).get("points", [])
        if points:
            clicked_x = points[0].get("x", "")
            if isinstance(clicked_x, str) and clicked_x.startswith("FY"):
                clicked_yr = int(clicked_x.replace("FY", ""))
                if clicked_yr in available_years:
                    st.session_state[state_key] = clicked_yr

    selected_yr = int(st.session_state[state_key])
    active_row = comp_df[comp_df["year"] == selected_yr].iloc[0]
    active_all = df[df["year"] == selected_yr]

    page_header(
        f"{selected_company} Executive Overview",
        f"Showing FY{selected_yr} · Click any bar in Revenue Flow below to cross-filter the entire dashboard.",
        status=f"Active Year: FY{selected_yr}",
    )

    hero_col, kpi_col = st.columns([1.25, 1.35], gap="medium")
    with hero_col:
        rev_g = active_row["revenue_growth"]
        g_line = f"{rev_g:+.1f}% YoY vs FY{selected_yr - 1}" if pd.notna(rev_g) else "Base year"
        st.markdown(
            f"""
            <div class="rl-hero">
                <div>
                    <div class="rl-hero-label">{selected_company} Consolidated Revenue · FY{selected_yr}</div>
                    <div class="rl-hero-val">₹{active_row['revenue']:,.0f} Cr</div>
                    <div class="rl-hero-meta">{g_line} · Source: Consolidated P&amp;L PDF p. {int(active_row['page'])}</div>
                </div>
                <div class="rl-hero-pills">
                    <span class="rl-pill-dark">Consolidated INR</span>
                    <span class="rl-pill-light">FY{selected_yr} Selected</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with kpi_col:
        r1c1, r1c2 = st.columns(2, gap="small")
        with r1c1:
            st.markdown(
                f'<div class="rl-kpi"><div class="rl-kpi-top"><span class="rl-kpi-label">Net Profit</span>{badge_html(active_row["net_profit_growth"])}</div><div class="rl-kpi-val">₹{active_row["net_profit"]:,.0f} Cr</div></div>',
                unsafe_allow_html=True,
            )
        with r1c2:
            st.markdown(
                f'<div class="rl-kpi"><div class="rl-kpi-top"><span class="rl-kpi-label">Profit Margin</span><span class="rl-badge-neutral">FY{selected_yr}</span></div><div class="rl-kpi-val">{active_row["profit_margin"]:.1f}%</div></div>',
                unsafe_allow_html=True,
            )
        st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
        r2c1, r2c2 = st.columns(2, gap="small")
        with r2c1:
            st.markdown(
                f'<div class="rl-kpi"><div class="rl-kpi-top"><span class="rl-kpi-label">Rev / Employee</span><span class="rl-badge-neutral">Efficiency</span></div><div class="rl-kpi-val">₹{active_row["rev_per_employee_lakh"]:.1f} L</div></div>',
                unsafe_allow_html=True,
            )
        with r2c2:
            st.markdown(
                f'<div class="rl-kpi"><div class="rl-kpi-top"><span class="rl-kpi-label">Global Headcount</span><span class="rl-badge-pos">On-Roll</span></div><div class="rl-kpi-val">{int(active_row["employees"]):,}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown('<div style="height:18px"></div>', unsafe_allow_html=True)

    c1, c2 = st.columns([1.35, 1.0], gap="medium")
    with c1:
        with st.container(border=True):
            st.markdown(
                '<div class="rl-panel-title">Revenue Flow (₹ Cr) — Click a bar</div><div class="rl-panel-sub">Click FY2023–FY2026 to cross-filter</div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                chart_revenue_flow(df, selected_company, selected_yr),
                key=chart_key,
                on_select="rerun",
                selection_mode="points",
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with c2:
        with st.container(border=True):
            st.markdown(
                f'<div class="rl-panel-title">Revenue share: TCS vs Infosys · FY{selected_yr}</div><div class="rl-panel-sub">TCS vs Infosys combined revenue</div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                chart_revenue_split(active_all),
                use_container_width=True,
                config={"displayModeBar": False},
            )

    st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown(
            '<div class="rl-panel-title">Auditable Financial Ledger · FY2023–FY2026</div><div class="rl-panel-sub">Every row maps directly to a verified P&amp;L PDF page</div>',
            unsafe_allow_html=True,
        )
        display_df = df[
            ["company", "year", "revenue", "net_profit", "profit_margin", "revenue_growth", "employees", "page"]
        ].copy()
        display_df.columns = [
            "Company",
            "FY",
            "Revenue (₹ Cr)",
            "Net Profit (₹ Cr)",
            "Margin %",
            "YoY Rev %",
            "Employees",
            "PDF Page",
        ]
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "FY": st.column_config.NumberColumn("FY", format="%d"),
                "Revenue (₹ Cr)": st.column_config.NumberColumn("Revenue (₹ Cr)", format="₹%,.0f"),
                "Net Profit (₹ Cr)": st.column_config.NumberColumn("Net Profit (₹ Cr)", format="₹%,.0f"),
                "Margin %": st.column_config.NumberColumn("Margin %", format="%.2f%%"),
                "YoY Rev %": st.column_config.NumberColumn("YoY Rev %", format="%+.2f%%"),
                "Employees": st.column_config.NumberColumn("Employees", format="%,d"),
                "PDF Page": st.column_config.NumberColumn("PDF Page", format="%d"),
            },
        )
        st.download_button(
            "Download Full Financial Summary CSV",
            display_df.to_csv(index=False).encode("utf-8"),
            file_name="financial_summary_fy23_fy26.csv",
            mime="text/csv",
        )


def render_comparison(df):
    page_header(
        "TCS vs Infosys Comparison",
        "Four distinct views comparing scale, profitability, efficiency, and profit gap across FY2023–FY2026.",
        status="2 Companies · 4 Years",
    )
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with st.container(border=True):
            st.markdown('<div class="rl-panel-title">Revenue Scale (Grouped Bar · ₹ Cr)</div>', unsafe_allow_html=True)
            st.plotly_chart(chart_cmp_grouped_bar(df), use_container_width=True, config={"displayModeBar": False})
    with c2:
        with st.container(border=True):
            st.markdown('<div class="rl-panel-title">Net Profit Margin Trend (Line · %)</div>', unsafe_allow_html=True)
            st.plotly_chart(chart_cmp_line_margin(df), use_container_width=True, config={"displayModeBar": False})

    st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)

    c3, c4 = st.columns(2, gap="medium")
    with c3:
        with st.container(border=True):
            st.markdown('<div class="rl-panel-title">Revenue per Employee (Area · ₹ Lakh)</div>', unsafe_allow_html=True)
            st.plotly_chart(chart_cmp_area_rev_emp(df), use_container_width=True, config={"displayModeBar": False})
    with c4:
        with st.container(border=True):
            st.markdown('<div class="rl-panel-title">Net Profit Gap (Dumbbell · ₹ Cr)</div>', unsafe_allow_html=True)
            st.plotly_chart(chart_cmp_dumbbell_profit(df), use_container_width=True, config={"displayModeBar": False})


def render_ask():
    page_header("Ask the Annual Reports", subtitle="", status="")
    api_key = get_api_key()
    if not api_key:
        st.error("GEMINI_API_KEY not found. Add it to `.streamlit/secrets.toml` or your environment variables.")
        return

    index, reports = get_index()
    selected_report = st.selectbox("Report scope", ["All reports"] + reports)

    st.caption("Starter analyst prompts:")
    ex_cols = st.columns(len(EXAMPLES))
    for i, ex in enumerate(EXAMPLES):
        if ex_cols[i].button(ex, key=f"ex_{i}", use_container_width=True):
            st.session_state["q_input"] = ex

    with st.form("rag_form"):
        question = st.text_input(
            "Ask a business question",
            value=st.session_state.get("q_input", ""),
            placeholder="e.g., What are the five transformation pillars of TCS's AI strategy?",
        )
        submitted = st.form_submit_button("Generate Cited Answer", type="primary")

    if submitted and question.strip():
        with st.spinner(""):
            if selected_report == "All reports":
                target_reports = detect_target_reports(question, reports)
                if len(target_reports) == 1:
                    chunks = search(index, question, report=target_reports[0])
                else:
                    per_report_k = 6 if len(target_reports) <= 2 else 3
                    chunks = search_each(index, question, target_reports, k=per_report_k)
            else:
                chunks = search(index, question, report=selected_report)

            chunks = expand_adjacent_chunks(chunks, window=1, max_extra=8)
            try:
                reply = answer(question, chunks, api_key)
            except Exception as exc:
                level, message = _friendly_gemini_error(exc)
                (st.warning if level == "warning" else st.error)(message)
                return

            if not reply or not str(reply).strip():
                st.warning("Gemini returned an empty response. Please try asking again.")
                return

            bad = unverified_citations(reply, chunks)

        with st.container(border=True):
            st.markdown(
                '<div class="rl-answer-head">Analyst Brief · Cited from Annual Reports</div>',
                unsafe_allow_html=True,
            )
            st.markdown(reply)
        if bad:
            st.warning(f"Unverified citation(s) detected: {bad}")

        with st.expander(f"Inspect supporting passages ({len(chunks)} retrieved chunks)"):
            for c in chunks:
                st.markdown(
                    f'<div class="rl-source"><b>{c["report"]}</b> · PDF Page {c["page"]}<br/>'
                    f'<span style="color:#E7DCD8;">{c["text"][:480]}...</span></div>',
                    unsafe_allow_html=True,
                )


def main():
    df = load_figures()
    companies = sorted(df["company"].unique())

    # Clean Top Website Navbar (replaces sidebar)
    nb_brand, nb_nav, nb_comp = st.columns([1.4, 2.5, 0.9], vertical_alignment="center")
    with nb_brand:
        st.markdown(
            '<div class="nav-brand"><span class="nav-logo"></span> ReportLens <span class="nav-tag">FY23–FY26</span></div>',
            unsafe_allow_html=True,
        )
    with nb_nav:
        nav = st.radio(
            "Navigation",
            ["Overview", "Comparison", "Ask the Reports"],
            horizontal=True,
            label_visibility="collapsed",
        )
    with nb_comp:
        selected_company = st.selectbox(
            "Company",
            companies,
            index=companies.index("TCS") if "TCS" in companies else 0,
            label_visibility="collapsed",
        )

    st.markdown('<div class="nav-divider"></div>', unsafe_allow_html=True)

    if nav == "Overview":
        render_overview(df, selected_company)
    elif nav == "Comparison":
        render_comparison(df)
    else:
        render_ask()


if __name__ == "__main__":
    main()

