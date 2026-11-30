
from datetime import datetime
from hashlib import sha256
from html import escape
from pathlib import Path

import folium
import pandas as pd
import streamlit as st

import database
from ai_pipeline import analyze_vehicle_image
from robot_logic import ParkingRobot, ZONE_RULES, ticket_price


CIM = "Kecskemét Parkolóellenőrző Rendszer"
MENUPONTOK = (
    "Képalapú ellenőrzés",
    "Flottaellenőrzés",
    "Jegyváltás és nyilvántartás",
    "Zónatérkép (Kecskemét)",
    "Járőrözési napló",
)
ZONA_CIMKEK = {"A": "A Zóna – Belváros", "B": "B Zóna – Külváros"}
MARKER_SZINEK = {"OK": "green", "EXPIRED": "orange", "WRONG_ZONE": "purple", "MISSING": "red", "UNREADABLE": "gray"}
DONTES_SZINEK = {"OK": "rendben", "EXPIRED": "lejart", "WRONG_ZONE": "lejart", "MISSING": "hianyzo", "UNREADABLE": "kezi"}
JARMUTIPUSOK = ("Személyautó", "Furgon", "Teherautó", "Autóbusz", "Motorkerékpár")
JEGY_IDOTARTAMOK = {1: "+1 óra", 2: "+2 óra", 3: "+3 óra", -1: "Lejárt jegy (-1 óra)"}
JEGY_OSZLOPOK = {
    "hely": "Hely",
    "zona": "Zóna",
    "rendszam": "Rendszám",
    "jarmu_tipus": "Járműtípus",
    "is_green": "Zöld rendszám",
    "jegy_statusz": "Rögzített jegyállapot",
    "vasarlas_ideje": "Vásárlás ideje",
    "lejarati_ido": "Lejárat",
    "fizetett_osszeg": "Fizetett összeg (Ft)",
    "lat": "Szélesség",
    "lon": "Hosszúság",
}
FLOTTA_OSZLOPOK = {
    "spot": "Hely",
    "zone": "Zóna",
    "plate": "Rendszám",
    "vehicle_type": "Járműtípus",
    "is_green": "Zöld rendszám",
    "expires_at": "Jegy érvényessége",
    "status_label": "Státusz",
    "fine_amount": "Bírság",
}
NAPLO_OSZLOPOK = {
    "idobelyeg": "Időpont",
    "zona": "Zóna",
    "parkolohely_id": "Hely",
    "rendszam": "Rendszám",
    "jarmu_tipusa": "Járműtípus",
    "zold_rendszam": "Zöld rendszám",
    "dontes": "Döntés",
    "birsag_osszeg": "Bírság (Ft)",
}
STILUS = """
<style>
:root {
    --park-hatter: #f8fafc;
    --park-feher: #ffffff;
    --park-keret: #cbd5e1;
    --park-sotet: #0f172a;
    --park-kek: #0284c7;
    --park-kiemeles: #38bdf8;
    --park-arnyek: 0 2px 8px rgba(15, 23, 42, .045);
}
[data-testid="stAppViewContainer"], [data-testid="stApp"], [data-testid="stHeader"] {
    background: var(--park-hatter);
    color: var(--park-sotet);
}
[data-testid="stHeader"] { background: var(--park-hatter); }
[data-testid="stHeader"] button { color: var(--park-sotet); }
[data-testid="stDecoration"] { display: none; }
[data-testid="stSidebar"] {
    color-scheme: dark;
    background: var(--park-sotet);
    color: var(--park-hatter);
}
[data-testid="stSidebar"] :is(h1, h2, h3, p, span, label, button) {
    color: var(--park-hatter);
}
[data-testid="stSidebar"] button[aria-controls="stSidebar"] {
    visibility: visible;
    opacity: 1;
}
.st-key-oldalsav_menu [role="radiogroup"] { gap: .3rem; }
.st-key-oldalsav_menu label:has(input[type="radio"]) {
    width: 100%;
    min-height: 2.8rem;
    margin: 0;
    padding: .55rem .7rem;
    border-left: 3px solid transparent;
    border-radius: 0 6px 6px 0;
}
.st-key-oldalsav_menu label:has(input[type="radio"]):hover { background: #1e293b; }
.st-key-oldalsav_menu label:has(input[type="radio"]:checked) {
    background: #1e293b;
    border-left-color: var(--park-kiemeles);
    font-weight: 700;
}
.st-key-oldalsav_menu label:has(input:focus-visible) {
    outline: 2px solid var(--park-kiemeles);
    outline-offset: -2px;
}
[data-testid="stMainBlockContainer"] {
    color-scheme: light;
    max-width: none;
    padding: 2.75rem clamp(1rem, 3.2vw, 3.5rem) 3rem;
}
[data-testid="stMainBlockContainer"] :is(h1, h2, h3, h4, h5, h6, p, label, legend, summary, pre, code, a),
[data-testid="stMainBlockContainer"] [data-testid="stWidgetLabel"] *,
[data-testid="stMainBlockContainer"] [data-testid="stExpander"] summary *,
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"],
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"] * {
    color: var(--park-sotet);
}
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"],
[data-testid="stMainBlockContainer"] [data-testid="stFileUploader"] small { opacity: 1; }
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] a {
    text-decoration: underline;
}
[data-testid="stMainBlockContainer"] :not(pre) > code {
    background-color: #e2e8f0;
    color: var(--park-sotet);
}
.park-fejlec {
    background: var(--park-sotet);
    color: #ffffff;
    border-radius: 10px;
    padding: 1.45rem clamp(1.1rem, 3.2vw, 2.2rem);
    border: 1px solid #1e293b;
}
[data-testid="stMainBlockContainer"] .park-fejlec h1 {
    color: #ffffff;
    font-size: clamp(1.28rem, 2.7vw, 2rem);
    font-weight: 690;
    letter-spacing: -.035em;
    line-height: 1.18;
    margin: 0;
    padding: 0;
}
[data-testid="stMainBlockContainer"] .park-fejlec p {
    color: #e2e8f0;
    margin: .45rem 0 0;
    font-size: .92rem;
}
[data-testid="stVerticalBlock"][class*="st-key-panel_"],
[class*="st-key-mutatok_"] [data-testid="stMetric"] {
    color: var(--park-sotet);
    background: var(--park-feher);
    border: 1px solid var(--park-keret);
    border-radius: 10px;
    box-shadow: var(--park-arnyek);
}
[data-testid="stVerticalBlock"][class*="st-key-panel_"] { padding: 1.15rem; }
[class*="st-key-mutatok_"] [data-testid="stMetric"] {
    padding: .72rem .9rem;
    min-height: 4.7rem;
}
[data-testid="stMetricLabel"] p {
    color: var(--park-sotet);
    font-size: .875rem;
    white-space: normal;
}
[data-testid="stMainBlockContainer"] [data-testid="stMetricDelta"] {
    background-color: #e2e8f0;
    color: var(--park-sotet);
}
[data-testid="stMetricDelta"] :is(div, p, span) {
    color: var(--park-sotet);
    background-color: transparent;
}
[data-testid="stMetricDelta"] svg { display: none; }
[data-testid="stMetricValue"] {
    color: var(--park-sotet);
    font-size: clamp(1.12rem, 2vw, 1.55rem);
    font-weight: 680;
    letter-spacing: -.035em;
    font-variant-numeric: tabular-nums;
}
[data-testid="stMainBlockContainer"] h3 {
    font-size: 1.08rem;
    font-weight: 670;
    letter-spacing: -.018em;
    margin: 0;
    padding: 0;
}
[data-testid="stFileUploaderDropzone"] {
    background: var(--park-hatter);
    border: 1px dashed #94a3b8;
    border-radius: 10px;
    min-height: 6rem;
}
[data-testid="stMainBlockContainer"] :is([data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div, details),
[role="listbox"], [role="listbox"] [role="option"] {
    color: var(--park-sotet);
    background: var(--park-feher);
    border-color: var(--park-keret);
}
[data-testid="stMainBlockContainer"] :is([data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"], [data-baseweb="select"] > div),
[data-testid="stMainBlockContainer"] [data-testid="stTextInput"] input,
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] div:has(> [role="combobox"]) {
    background-color: var(--park-feher) !important;
}
[data-testid="stMainBlockContainer"] :is(input:not([type="checkbox"]):not([type="radio"]), [data-baseweb="select"] span, [data-testid="stFileUploader"] small, [data-testid="stFileUploader"] [data-testid="stMarkdownContainer"]) {
    color: var(--park-sotet);
}
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] svg path:not([fill="none"]) { fill: #475569; }
[data-testid="stMainBlockContainer"] input::placeholder { color: #475569; }
[role="listbox"] [role="option"]:is(:hover, [aria-selected="true"]) { background: #e2e8f0; }
[role="listbox"] [role="option"] * { color: inherit; }
[data-testid="stMainBlockContainer"] [data-testid="stCheckbox"] label:has(input[type="checkbox"]:not(:checked)) > div:first-of-type {
    background-color: var(--park-feher);
    border-color: #64748b;
}
[data-testid="stMainBlockContainer"] [data-testid="stAlert"] [data-baseweb="notification"] {
    background: #eff6ff;
    color: var(--park-sotet);
    border: 1px solid var(--park-keret);
}
[data-testid="stMainBlockContainer"] :is([data-testid^="stBaseButton-secondary"], [data-testid="stFileUploaderDropzone"] button) {
    background: var(--park-feher);
    color: var(--park-sotet);
    border: 1px solid #94a3b8;
}
[data-testid="stMainBlockContainer"] :is([data-testid^="stBaseButton-secondary"], [data-testid="stFileUploaderDropzone"] button):hover {
    background: #e2e8f0;
    border-color: #64748b;
}
[data-testid="stMainBlockContainer"] [data-testid^="stBaseButton-primary"] {
    background: var(--park-kek);
    border-color: var(--park-kek);
    color: #ffffff;
    font-size: 1.1875rem;
    font-weight: 700;
}
[data-testid="stMainBlockContainer"] [data-testid^="stBaseButton-primary"]:hover {
    background: #0369a1;
    border-color: #0369a1;
}
[data-testid="stMainBlockContainer"] button[data-testid^="stBaseButton"] p {
    color: inherit;
    font-size: inherit;
    font-weight: inherit;
}
[data-testid="stMainBlockContainer"] button[data-testid^="stBaseButton"]:disabled {
    background: #e2e8f0;
    color: #334155;
    border-color: #94a3b8;
}
[data-testid="stMainBlockContainer"] button:focus-visible {
    outline: 2px solid #0369a1;
    outline-offset: 2px;
}
.park-helyorzo {
    min-height: 12rem;
    display: grid;
    place-content: center;
    text-align: center;
    padding: 1rem;
    background: var(--park-hatter);
    border: 1px dashed var(--park-keret);
    border-radius: 10px;
    color: var(--park-sotet);
}
.park-helyorzo strong { color: var(--park-sotet); }
.st-key-panel_eredmeny [data-testid="stImage"] img {
    max-height: 19rem;
    object-fit: contain;
    object-position: center;
    background: #f1f5f9;
    border-radius: 9px;
}
.park-tabla {
    display: inline-flex;
    align-items: stretch;
    color: #101827;
    background: #ffffff;
    border: 2px solid #1e293b;
    border-radius: 7px;
    overflow: hidden;
    font-family: ui-monospace, Consolas, monospace;
    font-size: clamp(1.15rem, 4vw, 2.05rem);
    font-weight: 750;
    line-height: 1.5;
    letter-spacing: .04em;
}
.park-tabla-zold { background: #dcfce7; }
.park-tabla-azonosito { padding: .12em .4em; }
.park-eusav {
    display: flex;
    flex-direction: column;
    justify-content: space-around;
    align-items: center;
    min-width: 1.85rem;
    background: #1646a3;
    color: #ffffff;
    font-size: .73rem;
    padding: .25rem .18rem .15rem;
    letter-spacing: 0;
}
.park-eucsillagok {
    width: 14px;
    height: 14px;
    border: 2px dotted #ffdf55;
    border-radius: 50%;
}
.park-dontes {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: .8rem;
    padding: .8rem 1rem;
    border: 1px solid;
    border-radius: 10px;
}
.park-dontes strong { font-size: .98rem; }
.park-dontes span { font-weight: 750; font-size: 1.27rem; white-space: nowrap; }
.park-dontes-rendben { background: #ecfdf5; border-color: #a7f3d0; color: #065f46; }
.park-dontes-lejart { background: #fff7ed; border-color: #fed7aa; color: #9a3412; }
.park-dontes-hianyzo { background: #fef2f2; border-color: #fecaca; color: #991b1b; }
.park-dontes-kezi { background: #f1f5f9; border-color: #cbd5e1; color: #334155; }
.park-jelmagyarazat {
    display: flex;
    flex-wrap: wrap;
    gap: .45rem 1.25rem;
    color: var(--park-sotet);
    font-size: .84rem;
}
.park-jelmagyarazat span::before {
    content: "";
    display: inline-block;
    width: .55rem;
    height: .55rem;
    border-radius: 50%;
    margin-right: .35rem;
    background: var(--jel-szin);
}
@media (max-width: 720px) {
    [data-testid="stMainBlockContainer"] { padding-top: 2.1rem; }
    [class*="st-key-mutatok_"] [data-testid="stHorizontalBlock"] {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    [class*="st-key-mutatok_"] [data-testid="stColumn"] { width: 100%; min-width: 0; }
}
</style>
"""


def forint(osszeg):
    return f"{osszeg:,} Ft".replace(",", " ")


def mutatosor(kulcs, mutatok):
    with st.container(key=f"mutatok_{kulcs}"):
        for oszlop, (cimke, ertek, *reszlet) in zip(st.columns(4, gap="small"), mutatok):
            oszlop.metric(cimke, ertek, delta=reszlet[0] if reszlet else None, delta_color="off")


def zona_valaszto(cimke, kulcs):
    return st.selectbox(cimke, tuple(ZONE_RULES), format_func=ZONA_CIMKEK.__getitem__, key=kulcs)


def hely_sorrend(sor, zona, hely):
    return sor[zona], len(sor[hely]), sor[hely]


def terkep_szoveg(ertek):
    return escape(str(ertek)).replace(chr(96), "&#96;").replace("$", "&#36;").replace(chr(92), "&#92;")


@st.cache_data(show_spinner=False, max_entries=128)
def kep_metaadatok(kep):
    eredmeny = analyze_vehicle_image(kep)
    return {mezo: eredmeny[mezo] for mezo in ("plate_clean", "vehicle_type", "is_green_detected")}


def fajl_metaadatok(kep_ut: str) -> dict[str, str | bool]:
    return kep_metaadatok(Path(kep_ut).read_bytes())


def kep_kiertekelese(kep, zona, robot):
    ujjlenyomat = sha256(kep).hexdigest()
    kulcs = ujjlenyomat, zona
    tarolt = st.session_state.get("kepvizsgalat")
    if tarolt and tarolt["kulcs"] == kulcs:
        return tarolt

    for mezo in ("kezi_rendszam", "kezi_zold"):
        st.session_state.pop(mezo, None)
    naplozott_kepek = st.session_state.setdefault("naplozott_kepek", set())
    eredmeny = {"kulcs": kulcs}
    try:
        with st.spinner("A járműkép feldolgozása folyamatban"):
            ai = tarolt.get("ai") if tarolt and tarolt["kulcs"][0] == ujjlenyomat else None
            if ai is None:
                ai = analyze_vehicle_image(kep)
            eredmeny["ai"] = ai
            eredmeny["dontes"] = robot.evaluate_single(
                ai["plate_clean"], ai["vehicle_type"], ai["is_green_detected"], zona,
                write_log=kulcs not in naplozott_kepek,
            )
            naplozott_kepek.add(kulcs)
    except (OSError, RuntimeError, ValueError) as hiba:
        eredmeny["hiba"] = f"A kép ellenőrzése sikertelen. {hiba}"

    st.session_state.kepvizsgalat = eredmeny
    return eredmeny


def kezi_ujraertekeles(robot):
    eredmeny = st.session_state.kepvizsgalat
    rendszam = st.session_state.kezi_rendszam.strip()
    zold = st.session_state.kezi_zold
    try:
        eredmeny["dontes"] = robot.evaluate_single(
            rendszam, eredmeny["ai"]["vehicle_type"], zold, eredmeny["kulcs"][1], write_log=True,
        )
    except (OSError, RuntimeError, ValueError) as hiba:
        eredmeny["kezi_hiba"] = f"A kézi újraértékelés sikertelen. {hiba}"
    else:
        eredmeny["kezi_adatok"] = rendszam, zold
        eredmeny.pop("kezi_hiba", None)


def kep_eredmenye(eredmeny, robot):
    if "hiba" in eredmeny:
        st.error(eredmeny["hiba"])
        return
    ai = eredmeny["ai"]
    dontes = eredmeny["dontes"]
    st.image(ai["car_crop"], width="stretch")
    rendszam = escape(dontes["plate"])
    tabla_osztaly = " park-tabla-zold" if dontes["is_green"] else ""
    st.html(
        f'<div class="park-tabla{tabla_osztaly}" aria-label="Rendszám {rendszam}">'
        '<span class="park-eusav" aria-hidden="true"><i class="park-eucsillagok"></i>H</span>'
        f'<span class="park-tabla-azonosito">{rendszam}</span></div>'
    )
    st.write(f"**Járműkategória** · {dontes['vehicle_type']}")
    st.caption("Környezetbarát státusz · " + ("Zöld rendszám" if dontes["is_green"] else "Normál rendszám"))

    szin = DONTES_SZINEK[dontes["status_code"]]
    st.html(
        f'<div class="park-dontes park-dontes-{szin}"><div>'
        f'<strong>{escape(dontes["status_label"])}</strong><br>{escape(dontes["reason"])}</div>'
        f'<span>{forint(dontes["fine_amount"])}</span></div>'
    )
    felismert = ai["plate_clean"]
    alap_rendszam = "" if felismert == database.NEM_OLVASHATO else felismert
    kezi_rendszam, kezi_zold = eredmeny.get("kezi_adatok", (alap_rendszam, dontes["is_green"]))
    with st.form("kezi_felulbiralas"):
        st.subheader("Kézi felülbírálás")
        st.text_input("Rendszám", value=kezi_rendszam, key="kezi_rendszam")
        st.checkbox("Zöld rendszám", value=kezi_zold, key="kezi_zold")
        st.form_submit_button("Újraértékelés kézi adatokkal", on_click=kezi_ujraertekeles, args=(robot,))
        if "kezi_hiba" in eredmeny:
            st.error(eredmeny["kezi_hiba"])
    with st.expander("Nyers OCR diagnosztika", expanded=False):
        st.text(ai["raw_ocr"] or "Az OCR nem adott vissza szöveget.")


def feltoltott_kep_eltavolitasa():
    st.session_state.pop("feltoltott_kep", None)
    st.session_state.pop("kepvizsgalat", None)
    st.session_state.feltoltes_sorszama = st.session_state.get("feltoltes_sorszama", 0) + 1


def kepfeltoltes_valtozott(kulcs):
    kep = st.session_state[kulcs]
    if kep is None:
        feltoltott_kep_eltavolitasa()
    else:
        st.session_state.feltoltott_kep = kep.getvalue()
        st.session_state.pop("kepvizsgalat", None)


def mintakep_valtozott():
    st.session_state.minta_fajl = st.session_state.minta_valaszto
    feltoltott_kep_eltavolitasa()


def kep_ful(robot):
    mappa = database.PROJEKT_MAPPA / database.KEPEK_MAPPA
    fajlnevek = sorted(
        (fajl.name for fajl in mappa.iterdir()
         if fajl.suffix.lower() in database.KEP_KITERJESZTESEK and fajl.is_file() and not fajl.is_symlink()),
        key=lambda nev: (nev.casefold(), nev),
    )
    nincs_minta = "Nincs kiválasztva"
    mintak = [nincs_minta, *fajlnevek]
    minta = st.session_state.get("minta_fajl")
    feltoltes_kulcs = f"jarmufoto_{st.session_state.get('feltoltes_sorszama', 0)}"
    bemenet, kimenet = st.columns([1, 1.35], gap="medium")
    with bemenet, st.container(key="panel_bemenet"):
        st.subheader("Bemenet")
        zona = zona_valaszto("Ellenőrzési zóna", "kep_zona")
        feltolto, valaszto = st.columns(2)
        kep = feltolto.file_uploader(
            "Járműfotó feltöltése", type=sorted(kiterjesztes[1:] for kiterjesztes in database.KEP_KITERJESZTESEK),
            key=feltoltes_kulcs, on_change=kepfeltoltes_valtozott, args=(feltoltes_kulcs,),
        )
        minta = valaszto.selectbox(
            "Mintakép kiválasztása a kepek mappából", mintak,
            index=mintak.index(minta) if minta in mintak else 0,
            key="minta_valaszto", on_change=mintakep_valtozott,
        )
        kep_adat = st.session_state.get("feltoltott_kep")
        if kep is None and kep_adat is not None:
            st.button("Feltöltött kép eltávolítása", on_click=feltoltott_kep_eltavolitasa)

    with kimenet, st.container(key="panel_eredmeny"):
        st.subheader("Eredmény")
        if kep_adat is None and minta != nincs_minta:
            try:
                kep_adat = (mappa / minta).read_bytes()
            except OSError as hiba:
                st.error(f"A mintakép megnyitása sikertelen. {hiba}")
                return
        if kep_adat is None:
            st.html(
                '<div class="park-helyorzo"><strong>Nincs kiválasztott kép</strong>'
                '<span>Tölts fel egy járműfotót, vagy válassz mintaképet.</span></div>'
            )
            return
        kep_eredmenye(kep_kiertekelese(kep_adat, zona, robot), robot)


def flotta_ful(robot):
    with st.container(key="panel_flotta"):
        st.caption("Az adatbázis minden járművéhez kiértékeli a jegyet és rögzíti a döntést a naplóban.")
        if st.button("Összes rögzített jármű ellenőrzése", type="primary"):
            try:
                with st.spinner("A flotta ellenőrzése folyamatban"):
                    st.session_state.flotta_eredmeny = robot.audit_entire_fleet()
            except (OSError, ValueError) as hiba:
                st.error(f"A flottaellenőrzés sikertelen. {hiba}")
        if "flotta_eredmeny" not in st.session_state:
            return

        eredmenyek, statisztika = st.session_state.flotta_eredmeny
        mutatosor("flotta", (
            ("Ellenőrzött autók", statisztika["checked"]),
            ("Szabályos / Zöld rendszámos", statisztika["regular"]),
            ("Megbírságolt autók", statisztika["fined"]),
            ("Összes bírság", forint(statisztika["total_fines"])),
        ))
        rendezett = sorted(eredmenyek, key=lambda sor: hely_sorrend(sor, "zone", "spot"))
        tabla = pd.DataFrame(rendezett, columns=list(FLOTTA_OSZLOPOK))
        tabla["is_green"] = tabla["is_green"].map({True: "Igen", False: "Nem"})
        st.dataframe(tabla.rename(columns=FLOTTA_OSZLOPOK), width="stretch")


def jegy_rogzitese():
    with st.form("jegyvaltas", border=False):
        rendszam = st.text_input("Rendszám", max_chars=20)
        jarmu_tipus = st.selectbox("Járműtípus", JARMUTIPUSOK)
        zona_oszlop, ido_oszlop = st.columns(2)
        with zona_oszlop:
            zona = zona_valaszto("Parkolási zóna", "jegy_zona")
        orak = ido_oszlop.selectbox("Érvényesség", tuple(JEGY_IDOTARTAMOK), format_func=JEGY_IDOTARTAMOK.__getitem__)
        zold = st.checkbox("Zöld rendszám")
        ment = st.form_submit_button("Jegy rögzítése", type="primary")

    if ment:
        try:
            jegy = database.upsert_ticket(
                rendszam, jarmu_tipus, zona, orak, zold,
                paid_amount=ticket_price(zona, orak, zold),
            )
            st.success(f"{jegy['rendszam']} rögzítve itt: {jegy['hely']}. Fizetett összeg {forint(jegy['fizetett_osszeg'])}.")
            return True
        except (OSError, ValueError) as hiba:
            st.error(str(hiba))
    return False


def uj_kepek_beolvasasa():
    st.caption("Másold a járműfotókat a `kepek` mappába, majd válaszd ki a zónát.")
    zona = zona_valaszto("Beolvasás célzónája", "import_zona")
    if not st.button("Új képek beolvasása"):
        return False

    try:
        with st.spinner("Az új képek feldolgozása folyamatban"):
            ujak, hibak = database.sync_new_images_from_kepek(fajl_metaadatok, zona)
    except (OSError, ValueError) as hiba:
        st.error(f"A képek importálása sikertelen. {hiba}")
        return False

    if ujak:
        st.success(f"{len(ujak)} új jármű rögzítve.")
    else:
        st.info("Nem került be új jármű.")
    for hiba in hibak:
        st.warning(hiba)
    return bool(ujak)


def jarmu_torlese(rendszam):
    try:
        jegy = database.delete_ticket(rendszam)
    except (OSError, ValueError) as hiba:
        st.session_state.jarmu_torles_visszajelzes = False, f"A jármű törlése sikertelen. {hiba}"
    else:
        st.session_state.pop("flotta_eredmeny", None)
        st.session_state.jarmu_torles_visszajelzes = True, f"{jegy['rendszam']} törölve a nyilvántartásból."


def jegy_ful(jegyek):
    bal, jobb = st.columns([1, 1.6], gap="medium")
    with bal:
        with st.container(key="panel_jegy"):
            st.subheader("Parkolójegy rögzítése")
            mentve = jegy_rogzitese()
        with st.container(key="panel_import"):
            st.subheader("Új képek beolvasása")
            importalva = uj_kepek_beolvasasa()
        with st.container(key="panel_ujrakeveres"):
            st.caption("Az újrakeverés lecseréli a jelenlegi jegynyilvántartást a képmappa alapján.")
            ujrakeverve = False
            if st.button("Alap adatbázis újrakeverése"):
                try:
                    reset = getattr(database, "reset_and_randomize_database", None)
                    if not callable(reset):
                        fajl = getattr(database, "__file__", "ismeretlen hely")
                        raise RuntimeError(
                            f"A betöltött adatbázismodulban nincs újrakeverés ({fajl}). "
                            "Indítsd újra az alkalmazást a frissített projektből."
                        )
                    with st.spinner("A járművek újrakeverése folyamatban"):
                        reset(fajl_metaadatok)
                except (OSError, RuntimeError, ValueError) as hiba:
                    st.error(f"Az újrakeverés sikertelen. {hiba}")
                else:
                    st.session_state.pop("flotta_eredmeny", None)
                    feltoltott_kep_eltavolitasa()
                    ujrakeverve = True
                    st.success("Az induló járművek újrakeverése kész.")

        if mentve or importalva or ujrakeverve:
            jegyek = database.get_all_tickets()
        rendezett = sorted(jegyek, key=lambda sor: hely_sorrend(sor, "zona", "hely"))
        with st.container(key="panel_torles"):
            st.subheader("Jármű törlése")
            valasztek = {f"{jegy['rendszam']} – {jegy['hely']}": jegy["rendszam"] for jegy in rendezett}
            jarmu = st.selectbox("Törlendő jármű", tuple(valasztek), index=None, placeholder="Válassz járművet")
            st.button(
                "Kiválasztott jármű törlése", disabled=jarmu is None,
                on_click=jarmu_torlese, args=(valasztek.get(jarmu),),
            )
            visszajelzes = st.session_state.pop("jarmu_torles_visszajelzes", None)
            if visszajelzes:
                sikeres, uzenet = visszajelzes
                (st.success if sikeres else st.error)(uzenet)

    with jobb, st.container(key="panel_adatbazis"):
        st.subheader("Parkolási adatbázis")
        tabla = pd.DataFrame(rendezett, columns=list(JEGY_OSZLOPOK))
        tabla["is_green"] = tabla["is_green"].map({True: "Igen", False: "Nem"})
        st.dataframe(tabla.rename(columns=JEGY_OSZLOPOK), width="stretch")
    return jegyek


def terkep_ful(jegyek, robot):
    with st.container(key="panel_terkep"):
        st.html(
            '<div class="park-jelmagyarazat">'
            '<span style="--jel-szin:#15803d">Érvényes vagy díjmentes</span>'
            '<span style="--jel-szin:#c2410c">Lejárt jegy</span>'
            '<span style="--jel-szin:#7e22ce">Másik zónára váltott jegy</span>'
            '<span style="--jel-szin:#b91c1c">Hiányzó jegy</span>'
            '<span style="--jel-szin:#64748b">Kézi ellenőrzés</span></div>'
        )
        kozeppont = database.TERKEP_KOZEPPONT
        terkep = folium.Map(location=kozeppont, zoom_start=14, tiles="OpenStreetMap")
        for zona, szin in (("B", "royalblue"), ("A", "crimson")):
            folium.Circle(
                location=kozeppont,
                radius=database.ZONA_SUGARAK[zona],
                color=szin,
                fill=True,
                fill_opacity=0.08,
                tooltip=ZONA_CIMKEK[zona],
            ).add_to(terkep)

        most = datetime.now()
        for jegy in jegyek:
            dontes = robot.evaluate_ticket(jegy, most)
            mezok = {
                "Parkolóhely": jegy["hely"],
                "Zóna": jegy["zona"],
                "Rendszám": jegy["rendszam"] or "Nem olvasható",
                "Járműtípus": jegy["jarmu_tipus"],
                "Jegy állapota": dontes["status_label"],
            }
            tartalom = "<br>".join(f"<b>{nev}</b> {terkep_szoveg(ertek)}" for nev, ertek in mezok.items())
            folium.Marker(
                location=(jegy["lat"], jegy["lon"]),
                icon=folium.Icon(icon="car", prefix="fa", color=MARKER_SZINEK[dontes["status_code"]]),
                tooltip=folium.Tooltip(
                    terkep_szoveg(jegy["rendszam"]), permanent=True, direction="top", offset=(0, -32),
                ),
                popup=folium.Popup(tartalom, max_width=320),
            ).add_to(terkep)
        st.iframe(terkep.get_root().render(), width="stretch", height=600)


def naplo_ful(naplo):
    tabla = pd.DataFrame(naplo, columns=database.LOG_FEJLEC)
    with st.container(key="panel_naplo"):
        szuro, letoltes, torles = st.columns([2, 1, 1], vertical_alignment="bottom")
        zona = szuro.selectbox("Zóna szűrése", ("Összes", *ZONE_RULES), key="naplo_zona")
        if zona != "Összes":
            tabla = tabla[tabla["zona"] == zona]
        letoltes.download_button(
            "Napló letöltése (CSV)",
            data=tabla.to_csv(index=False).encode("utf-8-sig"),
            file_name=database.LOG_FAJL,
            mime="text/csv",
            disabled=tabla.empty,
            on_click="ignore",
        )
        if torles.button("Napló ürítése", disabled=not naplo):
            st.session_state.naplo_urites = True

        if st.session_state.get("naplo_urites") and naplo:
            st.warning("Az ürítés véglegesen eltávolítja a járőrnapló összes bejegyzését.")
            megerosit, megse = st.columns(2)
            if megse.button("Mégse"):
                st.session_state.pop("naplo_urites", None)
                st.rerun()
            if megerosit.button("Napló ürítésének megerősítése", type="primary"):
                try:
                    database.clear_logs()
                except OSError as hiba:
                    st.error(f"A napló ürítése sikertelen. {hiba}")
                else:
                    st.session_state.pop("naplo_urites", None)
                    st.session_state.naplo_torolve = True
                    st.rerun()

        if st.session_state.pop("naplo_torolve", False):
            st.success("A járőrnapló kiürült.")
        if not naplo:
            st.session_state.pop("naplo_urites", None)
            st.info("Még nincs rögzített ellenőrzés.")
            return
        st.dataframe(tabla.iloc[::-1].reset_index(drop=True).rename(columns=NAPLO_OSZLOPOK), width="stretch")


def main():
    st.set_page_config(page_title=CIM, layout="wide", initial_sidebar_state="expanded")
    st.html(STILUS)
    menupont = st.sidebar.radio("Navigáció", MENUPONTOK, key="oldalsav_menu", width="stretch")
    st.html(
        f'<header class="park-fejlec"><h1>{CIM}</h1>'
        '<p>Járműellenőrzés, parkolójegyek és zónafelügyelet.</p></header>'
    )
    mutatok = st.container()
    try:
        with st.spinner("A parkolási adatbázis betöltése"):
            database.ensure_database_initialized(fajl_metaadatok)
            jegyek = database.get_all_tickets()
    except (OSError, RuntimeError, ValueError) as hiba:
        st.error(f"A parkolási adatbázis betöltése sikertelen. {hiba}")
        st.stop()

    if "robot" not in st.session_state:
        st.session_state.robot = ParkingRobot()

    robot = st.session_state.robot
    if menupont == MENUPONTOK[0]:
        kep_ful(robot)
    elif menupont == MENUPONTOK[1]:
        flotta_ful(robot)
    elif menupont == MENUPONTOK[2]:
        jegyek = jegy_ful(jegyek)
    elif menupont == MENUPONTOK[3]:
        terkep_ful(jegyek, robot)
    try:
        naplo = database.get_logs()
        if menupont == MENUPONTOK[4]:
            naplo_ful(naplo)
    except (OSError, ValueError) as hiba:
        naplo = None
        if menupont == MENUPONTOK[4]:
            st.error(f"A napló betöltése sikertelen. {hiba}")

    tarifak = [
        (
            f"{zona} Zóna tarifák",
            f"{forint(szabaly['oradij'])}/óra",
            f"{forint(szabaly['birsag_lejart'])} – {forint(szabaly['birsag_hianyzo'])} bírság",
        )
        for zona, szabaly in ZONE_RULES.items()
    ]
    osszesen = forint(sum(sor["birsag_osszeg"] for sor in naplo)) if naplo is not None else "–"
    with mutatok:
        mutatosor("allapot", (
            ("Regisztrált járművek", len(jegyek)),
            *tarifak,
            ("Naplózott bírságok összesen", osszesen),
        ))



if __name__ == "__main__":
    main()
