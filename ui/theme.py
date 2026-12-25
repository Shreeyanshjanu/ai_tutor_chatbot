"""Orbit's mark, illustrated horizon and glass surfaces, generated in Python."""

from base64 import b64encode
from html import escape
from random import Random

import streamlit as st


def icon(name):
    return f":material/{name}:"


def heading(title, detail=""):
    st.html(f'<h1 class="title">{escape(title)}</h1>' +
            (f'<div class="detail">{escape(detail)}</div>' if detail else ""))


def label(text):
    st.html(f'<div class="eyebrow">{escape(text)}</div>')


def brand():
    mark = """<svg xmlns="http://www.w3.org/2000/svg" width="42" height="42" viewBox="0 0 48 48"
    fill="none" stroke="#84ecd3" stroke-width="3.2">
    <circle cx="24" cy="24" r="14"/>
    <ellipse cx="24" cy="24" rx="24" ry="7" transform="rotate(-35 24 24)"/>
    <circle cx="39" cy="8" r="3" fill="#84ecd3" stroke="none"/></svg>"""
    data = b64encode(mark.encode()).decode()
    st.html(f"""<div class="wordmark"><img alt="" width="40" height="40"
    src="data:image/svg+xml;base64,{data}"><strong>Orbit</strong><span>AI Tutor</span></div>""")


def horizon():
    """Generate a small self-contained night landscape, without external asset requests."""
    rng = Random(71)
    stars = "".join(
        f'<circle cx="{rng.randrange(1000)}" cy="{rng.randrange(210)}" '
        f'r="{rng.choice([0.6,0.8,1.1,1.5])}" fill="white" opacity="{rng.random() * .8:.2f}"/>'
        for _ in range(125)
    )
    sky = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 300">
    <defs>
      <linearGradient id="sky" x2="1" y2=".18">
        <stop stop-color="#142338"/><stop offset=".55" stop-color="#17354a"/>
        <stop offset="1" stop-color="#245663"/></linearGradient>
      <radialGradient id="glow"><stop stop-color="#81fce3" stop-opacity=".55"/>
        <stop offset="1" stop-color="#71d2d4" stop-opacity="0"/></radialGradient>
      <linearGradient id="sea" x2="0" y2="1"><stop stop-color="#579da5"/>
        <stop offset="1" stop-color="#113347"/></linearGradient>
      <linearGradient id="moon" x1=".3" y1="0" x2=".7" y2="1">
        <stop stop-color="#dcfff0"/><stop offset="1" stop-color="#68daca"/></linearGradient>
      <linearGradient id="shade"><stop stop-color="#101e32"/><stop offset=".7" stop-color="#101e32" stop-opacity="0"/></linearGradient>
    </defs>
    <path fill="url(#sky)" d="M0 0H1000V300H0Z"/>{stars}
    <circle cx="790" cy="126" r="245" fill="url(#glow)"/>
    <g fill="none" stroke="#acfaea" stroke-width="1" opacity=".36" transform="rotate(-18 790 115)">
      <ellipse cx="790" cy="115" rx="209" ry="52"/><ellipse cx="790" cy="115" rx="255" ry="72"/>
      <circle cx="621" cy="84" r="3.5" fill="#dcfff4"/></g>
    <circle cx="790" cy="115" r="65" fill="url(#moon)"/>
    <path d="M598 184Q694 180 826 124T968 42" stroke="#edfffa" fill="none" opacity=".7"/>
    <path fill="#448794" d="M260 220L455 140 521 170 589 131 620 146 652 143 680 158 720 139 747 152 784 169 829 150 860 128 886 134 937 91 1000 97V300H260Z"/>
    <path fill="#2a6475" d="M0 185L430 105 470 119 514 112 550 125 580 123 646 162 698 175 753 161 800 189 855 156 897 146 937 129 964 131 1000 102V300H0Z"/>
    <path fill="#1b485d" d="M0 150L410 126 560 153 621 174 721 187 768 197 827 186 907 170 1000 130V300H0Z"/>
    <path fill="url(#sea)" d="M0 192H1000V300H0Z"/>
    <path fill="#9ae8d5" opacity=".56" d="M763 195h60l-44 4 43 3-63 4 51 3-57 3 67 4-86 2 57-9-51-1 47-6-37-3Z"/>
    <path fill="#102f43" d="M0 174L530 167 660 194 731 204 509 221 0 257ZM1000 148L942 174 915 191 857 196 816 209 1000 219Z"/>
    <path fill="#0d2335" d="M0 183L464 196 585 216 790 254 888 219 941 200 1000 195V300H0Z"/>
    <path fill="url(#shade)" d="M0 0H1000V300H0Z"/>
    </svg>"""
    return b64encode(sky.encode()).decode()


def styles():
    st.html("<style>" + CSS.replace("HORIZON_ART", horizon()) + "</style>")


CSS = """
:root {
 --mint:#84ecd3; --muted:#a7b8cb; --edge:1px solid rgba(188,225,255,.14);
 --glass:linear-gradient(120deg,rgba(45,65,88,.43),rgba(24,35,56,.57));
 --sm:clamp(.8rem,.76rem + .15vw,.9rem); --body:clamp(.94rem,.87rem + .2vw,1.04rem);
 --title:clamp(1.8rem,1.25rem + 1.3vw,2.5rem);
}
.stApp {
 background:radial-gradient(ellipse at 95% 15%,#12334088,transparent 52%),
 radial-gradient(ellipse at 28% 105%,#24274a99,transparent 55%),#0b111d;
}
[data-testid=stHeader], [data-testid=stBottom], [data-testid=stBottom] > div {
 background:transparent;
}
[data-testid=stToolbarActions], #MainMenu, [data-testid=stDecoration] {display:none}
[data-testid=stMainBlockContainer] {max-width:1180px; padding:3.2rem 4.2% 4rem}
[data-testid=stSidebar] {background:#0d1625de; backdrop-filter:blur(24px);border-right:var(--edge)}
[data-testid=stSidebarUserContent] {padding:0 0 2rem}
[data-testid=stSidebarHeader] {height:3rem;padding:.6rem 1rem}
[data-testid=stSidebar] [data-testid=stVerticalBlock] {gap:.37rem}
.wordmark {display:flex;align-items:center;gap:.55rem;color:var(--mint);margin:0 .3rem 1.65rem}
.wordmark strong {color:#f4f9ff;font-size:1.65rem; letter-spacing:-.05em}
.wordmark span {font-size:var(--sm);color:var(--muted);padding:.1rem 0 0 .3rem}
.eyebrow {color:var(--muted);text-transform:uppercase;font-size:.75rem;
 font-weight:600;letter-spacing:.12em;margin:1.3rem .65rem .5rem}
h1.title, .hero h1 {font-size:var(--title);font-weight:640;letter-spacing:-.04em;padding:0;line-height:1.16}
.detail {color:var(--muted);font-size:var(--body);margin:.45rem 0 .6rem}
h2, h3 {letter-spacing:-.025em!important;font-weight:600!important}
[data-testid=stMain] h3 {font-size:1.15rem;padding:.15rem 0}
.stButton button, [data-testid=stPopover] button, [data-testid=stFormSubmitButton] button {
 min-height:44px;border-radius:13px;transition:background .18s,border-color .18s,transform .18s;
}
.stButton button[kind=secondary], [data-testid=stPopover] button {
 background:#a6d8ff09; border:var(--edge)
}
.stButton button[kind=primary], [data-testid=stFormSubmitButton] button[kind=primaryFormSubmit] {
 color:#092925;background:var(--mint);border-color:transparent;font-weight:650;
}
.stButton button:hover, [data-testid=stPopover] button:hover {transform:translateY(-2px);border-color:#75e8ce92}
.stButton button[kind=primary]:hover {background:#a6f6e0;color:#092925}
.stButton button p, [data-testid=stPopover] button p {font-size:var(--body);font-weight:500}
[data-testid=stSidebar] .stButton button:not([kind=primary]) {
 justify-content:flex-start;background:transparent;color:#b5c6d8;
 border:1px solid transparent;padding:.58rem .8rem;gap:.8rem
}
[data-testid=stSidebar] .stButton button:not([kind=primary]):hover,
[data-testid=stSidebar] [class*="st-key-current_"] button:not([kind=primary]) {
 background:#77edd013;border-color:#77edd026;color:var(--mint)
}
[data-testid=stSidebar] [class*="st-key-open_"] button p {
 overflow:hidden;white-space:nowrap;text-overflow:ellipsis;max-width:160px;font-size:var(--sm)
}
[data-testid=stSidebar] [data-testid=stPopover] button {border:none;background:transparent;padding:0}
.st-key-sky {
 background:#142439 url(data:image/svg+xml;base64,HORIZON_ART) center right/cover no-repeat;
 padding:clamp(1.45rem,3vw,2.6rem);border:var(--edge);border-radius:26px;overflow:hidden;
 box-shadow:0 20px 55px #03091633;gap:1.85rem!important;
}
.hero h1 {font-size:clamp(2rem,1.4rem + 1.7vw,3.05rem);max-width:58%;line-height:1.1}
.hero .kicker {color:#a2f7e3;letter-spacing:.14em;font-size:.76rem;font-weight:650;margin-bottom:.95rem}
.st-key-sky [data-testid=stChatInput], [data-testid=stChatInput] {
 border:1px solid #c7eee849;background:#0e1c2dcc;backdrop-filter:blur(20px);
 box-shadow:0 8px 30px #00122033;border-radius:18px;padding:.35rem .5rem
}
[data-testid=stChatInput] textarea {background:transparent;color:white}
[data-baseweb=tag] {background:#22534f!important;color:#ebfff9!important}
[data-testid=stChatInput] > div {border-color:transparent;background:transparent;box-shadow:none}
[data-testid=stChatInput]:focus-within {border-color:var(--mint)}
[data-testid=stChatInput] textarea::placeholder {color:#c1d0df}
[data-testid=stChatInputSubmitButton] {background:var(--mint)!important;color:#0a312e!important;border-radius:12px}
[data-testid=stChatInputSubmitButton]:disabled {opacity:.72}
[class*="st-key-pane_"], [data-testid=stForm], [data-testid=stMetric],
[data-testid=stChatMessage], [data-testid=stExpander] {
 background:var(--glass);backdrop-filter:blur(18px);border:var(--edge);border-radius:20px;
 box-shadow:inset 0 1px #ffffff06;
}
[class*="st-key-pane_"] {padding:1.25rem;gap:.9rem!important}
[data-testid=stMetric] {padding:1rem}
[data-testid=stChatMessage] {padding:1rem 1.25rem}
.st-key-shortcuts button[kind=secondary] {
 background:var(--glass);justify-content:flex-start;gap:.75rem;min-height:80px;
 padding:1rem;border-radius:18px;backdrop-filter:blur(15px)
}
.st-key-shortcuts button[kind=secondary]:hover {background:#29455a99;border-color:#91e8d5a6}
.st-key-shortcuts button > div, [data-testid=stSidebar] .stButton button[kind=secondary] > div,
[class*="st-key-pane_"] .stButton button[kind=tertiary] > div {
 width:auto;flex-grow:0;justify-content:flex-start;
}
.st-key-shortcuts [data-has-shortcut], [data-testid=stSidebar] [data-has-shortcut] {gap:.75rem}
.st-key-shortcuts [data-has-shortcut] > span:first-child {overflow:visible;width:2.6rem}
.st-key-shortcuts [data-testid=stIconMaterial] {display:grid;place-items:center;min-width:2.6rem;min-height:2.6rem;border-radius:13px;color:var(--mint);background:#77edd019;font-size:1.4rem}
.st-key-action_quiz [data-testid=stIconMaterial] {color:#cab6ff;background:#c4a3ff1c}
.st-key-action_revision [data-testid=stIconMaterial] {color:#ffcea0;background:#ffc08b1a}
.st-key-shortcuts button p {font-weight:570}
.st-key-shortcuts button:after {content:"↗";color:#99adbd;margin-left:auto;font-size:1.1rem}
[class*="st-key-pane_"] .stButton button[kind=tertiary] {justify-content:flex-start;text-align:left;gap:.65rem}
[class*="st-key-pane_"] .stButton button[kind=tertiary] p {overflow-wrap:anywhere}
[class*="st-key-pane_"] .stButton button[kind=tertiary]:hover {color:var(--mint)}
[class*="st-key-pane_"] [data-testid=stIconMaterial] {color:var(--mint)}
.topline {display:flex;justify-content:space-between;gap:1rem;align-items:center;margin-bottom:.45rem}
.topline h2 {font-size:1.32rem;padding:0}
.topline span {color:var(--muted);font-size:var(--sm)}
[data-testid=stCaptionContainer] p, [data-testid=stCaptionContainer] {color:var(--muted)!important;font-size:var(--sm)}
@media(max-width:760px){
 [data-testid=stMainBlockContainer] {padding:3.9rem 1rem 3rem}
 .st-key-sky {background-position:73% center;padding:1.2rem;gap:1.4rem!important}
 .hero h1 {font-size:1.85rem;max-width:76%;text-shadow:0 2px 12px #04121c}
 .hero .kicker {font-size:.75rem}
 .st-key-shortcuts button[kind=secondary] {min-height:58px;padding:.55rem .85rem}
 .topline span {font-size:.78rem}
 [class*="st-key-pane_"] {padding:1rem}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important;transform:none!important}}
"""
