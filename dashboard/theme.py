# dashboard/theme.py
"""Design system du dashboard : CSS, template Plotly et composants réutilisables."""

import html

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ── Palette ────────────────────────────────────────────────
INDIGO, CYAN, PINK, AMBER, EMERALD, ROSE = (
    "#818CF8", "#22D3EE", "#F472B6", "#FBBF24", "#34D399", "#FB7185")
COLORWAY = [INDIGO, CYAN, PINK, AMBER, EMERALD, "#A78BFA", ROSE, "#60A5FA"]
STATUT_COLORS = {"payée": INDIGO, "expédiée": CYAN, "livrée": EMERALD,
                 "annulée": ROSE, "remboursée": AMBER}
LAYER_COLORS = {"bronze": "#D97706", "silver": "#94A3B8", "gold": "#FACC15"}
MUTED = "#94A3B8"

pio.templates["datapulse"] = go.layout.Template(layout=dict(
    font=dict(family="Inter, sans-serif", color="#CBD5E1", size=13),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    colorway=COLORWAY,
    xaxis=dict(gridcolor="rgba(148,163,184,.08)", zerolinecolor="rgba(148,163,184,.15)",
               linecolor="rgba(148,163,184,.15)"),
    yaxis=dict(gridcolor="rgba(148,163,184,.08)", zerolinecolor="rgba(148,163,184,.15)",
               linecolor="rgba(148,163,184,.15)"),
    hoverlabel=dict(bgcolor="#1E293B", bordercolor="#334155", font=dict(color="#F1F5F9")),
    legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", y=-0.15),
    margin=dict(l=10, r=10, t=40, b=10),
    title=dict(font=dict(size=15, color="#F1F5F9"), x=0, xanchor="left"),
))
pio.templates.default = "plotly_dark+datapulse"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stText { font-family: 'Inter', sans-serif; }
.stApp {
  background:
    radial-gradient(1200px 600px at 10% -10%, rgba(99,102,241,.18), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(34,211,238,.10), transparent 60%),
    #0B1020;
}
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1500px; }
header[data-testid="stHeader"] { background: transparent; }
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0F1630 0%, #0B1020 100%);
  border-right: 1px solid rgba(148,163,184,.10);
}
/* Hero */
.dp-hero { display:flex; align-items:flex-end; justify-content:space-between; gap:1rem;
  margin-bottom: 1.2rem; }
.dp-hero h1 { font-size: 2rem; font-weight: 800; margin: 0; letter-spacing: -.02em;
  background: linear-gradient(90deg, #F8FAFC 0%, #C7D2FE 60%, #67E8F9 100%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
.dp-hero p { color: #94A3B8; margin: .25rem 0 0 0; font-size: .95rem; }
.dp-chip { display:inline-flex; align-items:center; gap:.4rem; padding:.3rem .7rem;
  border-radius: 999px; font-size:.78rem; font-weight:600;
  background: rgba(129,140,248,.12); color:#C7D2FE; border:1px solid rgba(129,140,248,.25); }
.dp-chip.ok { background: rgba(52,211,153,.12); color:#6EE7B7; border-color: rgba(52,211,153,.3); }
.dp-chip.warn { background: rgba(251,191,36,.12); color:#FCD34D; border-color: rgba(251,191,36,.3); }
.dp-dot { width:7px; height:7px; border-radius:50%; background: currentColor;
  box-shadow: 0 0 8px currentColor; }
/* KPI cards */
.dp-kpi { position:relative; overflow:hidden; padding: 1.05rem 1.15rem; border-radius: 18px;
  background: linear-gradient(145deg, rgba(30,41,82,.65), rgba(15,22,48,.65));
  border: 1px solid rgba(148,163,184,.12); backdrop-filter: blur(12px);
  box-shadow: 0 10px 30px -12px rgba(0,0,0,.6); transition: transform .2s, border-color .2s; }
.dp-kpi:hover { transform: translateY(-2px); border-color: rgba(129,140,248,.45); }
.dp-kpi::before { content:""; position:absolute; inset:0 0 auto 0; height:3px;
  background: var(--accent, linear-gradient(90deg,#818CF8,#22D3EE)); }
.dp-kpi .lbl { color:#94A3B8; font-size:.78rem; font-weight:600; text-transform:uppercase;
  letter-spacing:.06em; display:flex; align-items:center; gap:.45rem; }
.dp-kpi .ico { font-size: 1rem; }
.dp-kpi .val { font-size: 1.75rem; font-weight: 800; color:#F8FAFC; margin-top:.35rem;
  letter-spacing:-.02em; white-space: nowrap; }
.dp-kpi .sub { font-size: .8rem; color:#64748B; margin-top:.15rem; }
.dp-delta { font-size:.78rem; font-weight:700; padding:.12rem .45rem; border-radius:6px; margin-left:.3rem; }
.dp-delta.up { color:#34D399; background: rgba(52,211,153,.12); }
.dp-delta.down { color:#FB7185; background: rgba(251,113,133,.12); }
/* Section */
.dp-section { display:flex; align-items:center; gap:.6rem; margin: 1.6rem 0 .6rem 0; }
.dp-section h3 { margin:0; font-size:1.08rem; font-weight:700; color:#E2E8F0; }
.dp-section .bar { width:4px; height:18px; border-radius:4px;
  background: linear-gradient(180deg,#818CF8,#22D3EE); }
.dp-section span.hint { color:#64748B; font-size:.82rem; }
/* Containers with border → glass cards */
div[data-testid="stVerticalBlockBorderWrapper"] {
  background: linear-gradient(145deg, rgba(23,32,66,.55), rgba(13,19,42,.55));
  border-radius: 18px !important; border-color: rgba(148,163,184,.12) !important; }
/* Insight */
.dp-insight { padding:.85rem 1rem; border-radius:14px; margin-bottom:.6rem;
  background: rgba(129,140,248,.07); border:1px solid rgba(129,140,248,.18); }
.dp-insight b { color:#E0E7FF; }
.dp-insight .k { color:#94A3B8; font-size:.76rem; text-transform:uppercase; letter-spacing:.06em; }
/* Pipeline flow */
.dp-flow { display:flex; align-items:stretch; gap:.5rem; flex-wrap:wrap; }
.dp-node { flex:1; min-width:140px; padding:1rem; border-radius:16px; text-align:center;
  background: rgba(15,22,48,.8); border:1px solid rgba(148,163,184,.15); }
.dp-node .t { font-weight:800; font-size:.95rem; }
.dp-node .n { font-size:1.5rem; font-weight:800; color:#F8FAFC; margin:.3rem 0; }
.dp-node .d { color:#94A3B8; font-size:.76rem; }
.dp-arrow { display:flex; align-items:center; color:#475569; font-size:1.4rem; }
/* Tabs */
.stTabs [data-baseweb="tab-list"] { gap:.3rem; background: rgba(15,22,48,.6); padding:.3rem;
  border-radius: 12px; border:1px solid rgba(148,163,184,.1); }
.stTabs [data-baseweb="tab"] { border-radius: 9px; padding: .4rem .9rem; }
.stTabs [aria-selected="true"] { background: rgba(129,140,248,.18); }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display:none; }
/* Buttons */
.stButton > button, .stDownloadButton > button {
  border-radius: 12px; font-weight: 600; border: 1px solid rgba(129,140,248,.35); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: linear-gradient(90deg,#6366F1,#06B6D4); border: none; }
div[data-testid="stDataFrame"] { border-radius: 14px; overflow: hidden; }
.dp-brand { display:flex; align-items:center; gap:.6rem; padding:.2rem 0 1rem 0; }
.dp-logo { width:38px; height:38px; border-radius:11px; display:grid; place-items:center;
  background: linear-gradient(135deg,#6366F1,#06B6D4); font-weight:900; color:white;
  box-shadow: 0 6px 20px -6px rgba(99,102,241,.7); }
.dp-brand .name { font-weight:800; font-size:1.15rem; color:#F8FAFC; line-height:1; }
.dp-brand .tag { font-size:.72rem; color:#64748B; }
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def fmt_mad(v: float, compact=True) -> str:
    if compact and abs(v) >= 1_000_000:
        return f"{v / 1_000_000:,.2f} M MAD".replace(",", " ")
    if compact and abs(v) >= 10_000:
        return f"{v / 1_000:,.1f} k MAD".replace(",", " ")
    return f"{v:,.0f} MAD".replace(",", " ")


def fmt_int(v) -> str:
    return f"{int(v):,}".replace(",", " ")


def hero(title: str, subtitle: str, chips: list[tuple[str, str]] | None = None):
    chips_html = "".join(
        f'<span class="dp-chip {cls}"><span class="dp-dot"></span>{html.escape(t)}</span>'
        for t, cls in (chips or []))
    st.markdown(f'<div class="dp-hero"><div><h1>{html.escape(title)}</h1>'
                f'<p>{html.escape(subtitle)}</p></div><div style="display:flex;gap:.4rem;'
                f'flex-wrap:wrap">{chips_html}</div></div>', unsafe_allow_html=True)


def kpi(label: str, value: str, icon: str = "", sub: str = "", delta: float | None = None,
        invert=False, accent: str | None = None):
    d = ""
    if delta is not None and abs(delta) < 10:
        good = (delta >= 0) != invert
        d = (f'<span class="dp-delta {"up" if good else "down"}">'
             f'{"▲" if delta >= 0 else "▼"} {abs(delta) * 100:.1f}%</span>')
    style = f'style="--accent:{accent}"' if accent else ""
    st.markdown(f'<div class="dp-kpi" {style}><div class="lbl"><span class="ico">{icon}</span>'
                f'{html.escape(label)}</div><div class="val">{value}{d}</div>'
                f'<div class="sub">{html.escape(sub)}</div></div>', unsafe_allow_html=True)


def section(title: str, hint: str = ""):
    st.markdown(f'<div class="dp-section"><div class="bar"></div><h3>{html.escape(title)}</h3>'
                f'<span class="hint">{html.escape(hint)}</span></div>', unsafe_allow_html=True)


def insight(k: str, text: str):
    st.markdown(f'<div class="dp-insight"><div class="k">{html.escape(k)}</div>{text}</div>',
                unsafe_allow_html=True)


def chart(fig, height=360):
    fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
