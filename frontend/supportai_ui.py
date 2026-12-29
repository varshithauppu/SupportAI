from html import escape

import streamlit as st


MASCOT = """
<svg class="supportai-mascot" viewBox="0 0 180 180" role="img" aria-label="SupportAI robotic cat">
  <defs>
    <linearGradient id="catShell" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#fffdfd"/>
      <stop offset=".52" stop-color="#f8dde5"/>
      <stop offset="1" stop-color="#e9a9bc"/>
    </linearGradient>
    <linearGradient id="roseMetal" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#f6d1d0"/>
      <stop offset=".48" stop-color="#c77b86"/>
      <stop offset="1" stop-color="#8f4257"/>
    </linearGradient>
    <radialGradient id="faceGlass" cx=".48" cy=".3" r=".8">
      <stop offset="0" stop-color="#49313b"/>
      <stop offset="1" stop-color="#211a22"/>
    </radialGradient>
    <filter id="pinkGlow" x="-100%" y="-100%" width="300%" height="300%">
      <feGaussianBlur stdDeviation="3.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <path d="M34 58 29 15q-1-10 9-4l31 23m47 0 31-23q10-6 9 4l-5 43"
        fill="url(#catShell)" stroke="#c77b86" stroke-width="4" stroke-linejoin="round"/>
  <path d="m42 47-4-24 22 16m78 0 22-16-4 24"
        fill="#e9a9bc" opacity=".8"/>
  <path d="M31 75a59 59 0 0 1 118 0v36a59 59 0 0 1-118 0z"
        fill="url(#catShell)" stroke="#c77b86" stroke-width="3"/>
  <path d="M41 76a49 49 0 0 1 98 0v29a49 49 0 0 1-98 0z"
        fill="url(#faceGlass)" stroke="#f1c4cf" stroke-width="3"/>
  <path d="M31 72a59 59 0 0 1 118 0" fill="none" stroke="url(#roseMetal)" stroke-width="10"/>
  <rect x="22" y="66" width="18" height="42" rx="9" fill="url(#roseMetal)" stroke="#f3d5d7" stroke-width="2"/>
  <rect x="140" y="66" width="18" height="42" rx="9" fill="url(#roseMetal)" stroke="#f3d5d7" stroke-width="2"/>
  <path d="M61 86q9-11 18 0" fill="none" stroke="#ff91bb" stroke-width="4" stroke-linecap="round" filter="url(#pinkGlow)"/>
  <path d="M101 86q9-11 18 0" fill="none" stroke="#ff91bb" stroke-width="4" stroke-linecap="round" filter="url(#pinkGlow)"/>
  <ellipse cx="72" cy="98" rx="5" ry="8" fill="#ffd7e5" filter="url(#pinkGlow)"/>
  <ellipse cx="108" cy="98" rx="5" ry="8" fill="#ffd7e5" filter="url(#pinkGlow)"/>
  <path d="M86 110q4-4 8 0-4 6-8 0" fill="#d985a0"/>
  <path d="M90 115q-7 9-14 1m14-1q7 9 14 1" fill="none" stroke="#f2b4c5" stroke-width="2.5" stroke-linecap="round"/>
  <circle cx="48" cy="119" r="3" fill="#d985a0" opacity=".65"/>
  <circle cx="132" cy="119" r="3" fill="#d985a0" opacity=".65"/>
  <path d="M60 146h60l11 15H49z" fill="url(#catShell)" stroke="#c77b86" stroke-width="3" stroke-linejoin="round"/>
  <path d="M73 148v12m34-12v12" stroke="#d897a7" stroke-width="2"/>
  <circle cx="90" cy="153" r="4" fill="#c77b86"/>
</svg>
"""

STYLE = """
<style>
:root {
  --blush: #F8DDE5; --rose: #EFB7C8; --metal: #C77B86; --deep-rose: #A94F68;
  --light-pink: #FFF4F6; --cream: #FFF9F8; --burgundy: #421C2A;
  --charcoal: #292329; --muted: #806c74; --line: rgba(169,79,104,.18);
}
html, body, [class*="css"] { font-family: 'Aptos', 'Segoe UI', sans-serif; color: var(--charcoal); }
.stApp {
  background:
    radial-gradient(ellipse at 12% 4%, rgba(248,221,229,.76), transparent 36%),
    radial-gradient(ellipse at 94% 88%, rgba(239,183,200,.22), transparent 34%),
    linear-gradient(135deg, #fff9f8 0%, #fff4f6 56%, #fdf0f3 100%);
}
[data-testid="stHeader"] { background: rgba(255,249,248,.72); }
[data-testid="stBottom"] {
  background: linear-gradient(180deg, rgba(255,244,246,0), rgba(255,244,246,.98)) !important;
}
[data-testid="stBottom"] > div { background: transparent !important; }
[data-testid="stSidebar"] {
  background: linear-gradient(165deg, rgba(255,249,248,.98), rgba(248,221,229,.88));
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] > div:first-child { padding-top: 1.25rem; }
h1, h2, h3 { color: var(--burgundy) !important; font-family: 'Aptos Display', 'Segoe UI', sans-serif !important; letter-spacing: -.035em; }
h1 { font-weight: 800 !important; }
h2, h3 { font-weight: 700 !important; }
p, label, [data-testid="stCaptionContainer"] { color: var(--charcoal); }
[data-testid="stVerticalBlockBorderWrapper"] {
  background: rgba(255,249,248,.72);
  border: 1px solid rgba(199,123,134,.22) !important;
  border-radius: 20px !important;
  box-shadow: 0 12px 34px rgba(91,44,61,.055);
  backdrop-filter: blur(12px);
}
.stButton > button, [data-testid="stFormSubmitButton"] > button {
  border: 1px solid rgba(125,55,75,.24);
  border-radius: 12px;
  color: #fff9f8;
  background: linear-gradient(135deg, #d9939f, #a94f68 70%, #8c3e57);
  box-shadow: 0 7px 18px rgba(169,79,104,.2), inset 0 1px rgba(255,255,255,.35);
  font-weight: 700;
  transition: transform .18s ease, box-shadow .18s ease;
}
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover {
  color: white; border-color: #a94f68; transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(169,79,104,.28);
}
.stButton > button:focus, [data-testid="stFormSubmitButton"] > button:focus {
  color: white; border-color: #a94f68;
  box-shadow: 0 0 0 3px rgba(199,123,134,.23);
}
[data-testid="stChatInput"] {
  background: rgba(255,249,248,.95) !important;
  border: 1px solid rgba(199,123,134,.38) !important;
  border-radius: 18px !important;
  box-shadow: 0 8px 28px rgba(91,44,61,.08);
}
[data-testid="stChatInput"] textarea,
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea {
  color: #000000 !important;
  caret-color: #000000 !important;
  -webkit-text-fill-color: #000000 !important;
}
[data-testid="stChatInput"] textarea::placeholder,
[data-baseweb="input"] input::placeholder,
[data-baseweb="textarea"] textarea::placeholder {
  color: #66565d !important;
  opacity: 1;
}
[data-testid="stChatMessage"] {
  border: 1px solid rgba(199,123,134,.18);
  border-radius: 18px;
  background: rgba(255,249,248,.78);
  padding: .8rem 1rem;
  box-shadow: 0 5px 18px rgba(91,44,61,.035);
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
  background: linear-gradient(135deg, rgba(248,221,229,.74), rgba(255,244,246,.9));
  border-color: rgba(199,123,134,.32);
}
[data-testid="stMetric"] {
  background: rgba(255,249,248,.68);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 15px 18px;
  box-shadow: 0 8px 24px rgba(91,44,61,.045);
}
[data-testid="stMetricLabel"] { color: var(--muted); font-weight: 600; }
[data-testid="stMetricValue"] { color: var(--burgundy); font-family: 'Aptos Display', 'Segoe UI', sans-serif; font-weight: 800; }
[data-baseweb="input"] > div, [data-baseweb="textarea"] > div,
[data-baseweb="select"] > div {
  background: rgba(255,249,248,.9) !important;
  border-color: rgba(199,123,134,.34) !important;
  border-radius: 11px !important;
}
[data-baseweb="tab-list"] { gap: 8px; }
[data-baseweb="tab"] { color: var(--muted); }
[data-baseweb="tab-highlight"] { background: var(--deep-rose); }
[data-testid="stProgress"] > div > div { background: linear-gradient(90deg, #efb7c8, #a94f68); }
.supportai-brand { display:flex; align-items:center; gap:.7rem; margin:.15rem 0 1.35rem; }
.supportai-mark { width:42px; height:42px; display:flex; align-items:center; justify-content:center; border-radius:14px; background:linear-gradient(145deg,#fff,#f3c8d3); border:1px solid rgba(199,123,134,.42); box-shadow:0 5px 14px rgba(169,79,104,.13); }
.supportai-mark svg { width:36px; height:36px; }
.supportai-wordmark { color:var(--burgundy); font:800 1.13rem 'Aptos Display','Segoe UI',sans-serif; letter-spacing:-.04em; }
.supportai-eyebrow { color:var(--deep-rose); font-size:.72rem; font-weight:700; letter-spacing:.14em; text-transform:uppercase; margin:0 0 .35rem; }
.supportai-hero { padding:1.4rem 1.55rem; border:1px solid rgba(199,123,134,.24); border-radius:24px; background:linear-gradient(125deg,rgba(255,249,248,.94),rgba(248,221,229,.61)); box-shadow:0 16px 42px rgba(91,44,61,.07); }
.supportai-hero-row { display:flex; align-items:center; gap:1.2rem; }
.supportai-hero h2 { margin:.15rem 0 .35rem; color:var(--burgundy); font:800 clamp(1.5rem,3vw,2.15rem) 'Aptos Display','Segoe UI',sans-serif; letter-spacing:-.045em; }
.supportai-hero p { color:var(--muted); margin:0; }
.supportai-mascot { width:100%; height:auto; max-width:178px; display:block; filter:drop-shadow(0 10px 18px rgba(169,79,104,.15)); }
.supportai-mascot-small { max-width:72px; }
.supportai-badge { display:inline-flex; align-items:center; padding:.28rem .68rem; border:1px solid var(--line); border-radius:999px; color:var(--burgundy); background:rgba(255,249,248,.84); font-size:.76rem; font-weight:700; }
.supportai-badge-open { color:#7e3f51; background:#fff0f3; }
.supportai-badge-in-progress { color:#713e54; background:#f7e4ec; }
.supportai-badge-waiting-for-customer { color:#713e54; background:#f9e8ed; }
.supportai-badge-waiting { color:#713e54; background:#f9e8ed; }
.supportai-badge-escalated { color:#8c304d; background:#ffe2eb; }
.supportai-badge-resolved { color:#713e54; background:#f1dce3; }
.supportai-badge-closed { color:#685b64; background:#f0eaee; }
.supportai-badge-high { color:#8c304d; background:#ffe2eb; }
.supportai-badge-urgent { color:#74213e; background:#f6ccd8; }
.supportai-badge-medium { color:#713e54; background:#f7e4ec; }
.supportai-badge-low { color:#713e54; background:#f9e8ed; }
.supportai-muted { color:var(--muted); font-size:.88rem; }
.supportai-login { padding:1.6rem; background:rgba(255,249,248,.76); border:1px solid rgba(199,123,134,.25); border-radius:24px; box-shadow:0 22px 56px rgba(91,44,61,.1); }
.supportai-distribution { margin:.75rem 0 1rem; }
.supportai-distribution-label { display:flex; justify-content:space-between; color:var(--burgundy); font-size:.88rem; margin-bottom:.38rem; }
.supportai-track { height:8px; overflow:hidden; background:#f6e8ec; border-radius:999px; }
.supportai-track span { display:block; height:100%; border-radius:inherit; transition:width .3s ease; }
[data-testid="stSidebar"] [role="radiogroup"] { gap:.25rem; }
[data-testid="stSidebar"] [role="radio"] { padding:.42rem .58rem; border-radius:10px; }
[data-testid="stSidebar"] [role="radio"]:has(input:checked) { background:rgba(199,123,134,.18); }
[data-testid="stSidebar"] input[type="radio"] { accent-color:#a94f68 !important; }
.supportai-badge-positive { color:#713e54; background:#f9e8ed; }
.supportai-badge-negative { color:#fff9f8; background:#a94f68; }
.supportai-badge-neutral { color:#713e54; background:#f1dce3; }
.supportai-badge-unknown { color:#685b64; background:#f0eaee; }
@media (max-width: 760px) {
  .supportai-hero { padding:1.1rem; }
  .supportai-hero-row { gap:.5rem; }
  .supportai-mascot { max-width:112px; }
  [data-testid="stMetric"] { padding:11px; }
  [data-testid="stMetricValue"] { font-size:1.4rem; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition:none !important; scroll-behavior:auto !important; } }
</style>
"""


def apply_theme(page_title: str) -> None:
    st.set_page_config(
        page_title=f"{page_title} | SupportAI",
        page_icon="◈",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(STYLE, unsafe_allow_html=True)


def render_brand() -> None:
    st.markdown(
        f'<div class="supportai-brand"><span class="supportai-mark">{MASCOT}</span>'
        '<span class="supportai-wordmark">SupportAI</span></div>',
        unsafe_allow_html=True,
    )


def render_hero(title: str, description: str, eyebrow: str = "SUPPORTAI") -> None:
    st.markdown(
        '<section class="supportai-hero"><div class="supportai-hero-row">'
        f'{MASCOT}<div><div class="supportai-eyebrow">{escape(eyebrow)}</div>'
        f'<h2>{escape(title)}</h2><p>{escape(description)}</p></div></div></section>',
        unsafe_allow_html=True,
    )


def render_page_header(title: str, description: str) -> None:
    st.markdown(
        f'<div class="supportai-eyebrow">SUPPORTAI</div>'
        f'<h1>{escape(title)}</h1><p class="supportai-muted">{escape(description)}</p>',
        unsafe_allow_html=True,
    )


def render_badge(label: str, kind: str = "") -> None:
    safe_kind = kind if kind.replace("-", "").isalnum() else ""
    st.markdown(
        f'<span class="supportai-badge supportai-badge-{safe_kind}">{escape(label)}</span>',
        unsafe_allow_html=True,
    )
