
from datetime import datetime
from hashlib import sha256
from html import escape
from pathlib import Path

import folium
import pandas as pd
import streamlit as st

import database
from ai_pipeline import analyze_vehicle_image
from database import TERKEP_KOZEPPONT, ZONA_SUGARAK
from robot_logic import ParkingRobot, ZONE_RULES, ticket_price


CIM = "Kecskemet Parkoloellenorzo Rendszer"
FUL_CIMKEK = (
    "Kepalapu Ellenorzes",
    "Flottaellenorzes",
    "Jegyvaltas es Nyilvantartas",
    "Zonaterkep (Kecskemet)",
    "Jarorozesi Naplo",
)
ZONA_CIMKEK = {"A": "A Zona - Belvaros", "B": "B Zona - Kulvaros"}
MARKER_SZINEK = {"OK": "green", "EXPIRED": "orange", "MISSING": "red", "UNREADABLE": "gray"}
DONTES_SZINEK = {"OK": "rendben", "EXPIRED": "lejart", "MISSING": "hianyzo", "UNREADABLE": "kezi"}
JARMUTIPUSOK = ("Személyautó", "Furgon", "Teherautó", "Autóbusz", "Motorkerékpár")
JEGY_IDOTARTAMOK = {1: "+1 ora", 2: "+2 ora", 3: "+3 ora", -1: "Lejart jegy (-1 ora)"}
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
    "zone": "Zona",
    "plate": "Rendszam",
    "vehicle_type": "Jarmutipus",
    "is_green": "Zold rendszam",
    "expires_at": "Jegy ervenyessege",
    "status_label": "Statusz",
    "fine_amount": "Birsag",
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
    --park-keret: #e2e8f0;
    --park-sotet: #0f172a;
    --park-masodlagos: #475569;
    --park-kek: #1d4ed8;
    --park-arnyek: 0 2px 8px rgba(15, 23, 42, .045);
}
[data-testid="stAppViewContainer"], [data-testid="stApp"], [data-testid="stHeader"] {
    background: var(--park-hatter);
    color: var(--park-sotet);
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stToolbar"], [data-testid="stDecoration"] { display: none; }
[data-testid="stMainBlockContainer"] {
    max-width: none;
    padding: 2.75rem clamp(1rem, 3.2vw, 3.5rem) 3rem;
}
.park-fejlec {
    background: linear-gradient(112deg, #0f172a 56%, #16274a);
    color: #ffffff;
    border-radius: 10px;
    padding: 1.45rem clamp(1.1rem, 3.2vw, 2.2rem);
    border: 1px solid #1e293b;
}
.park-fejlec h1 {
    color: inherit;
    font-size: clamp(1.28rem, 2.7vw, 2rem);
    font-weight: 690;
    letter-spacing: -.035em;
    line-height: 1.18;
    margin: 0;
    padding: 0;
}
.park-fejlec p {
    color: #d3e0f4;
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
    color: var(--park-masodlagos);
    font-size: .79rem;
    white-space: normal;
}
[data-testid="stMetricDelta"] svg { display: none; }
[data-testid="stMetricValue"] {
    color: var(--park-sotet);
    font-size: clamp(1.12rem, 2vw, 1.55rem);
    font-weight: 680;
    letter-spacing: -.035em;
    font-variant-numeric: tabular-nums;
}
[data-testid="stTabs"] [role="tablist"] {
    gap: .3rem;
    background: #edf2f7;
    border: 1px solid var(--park-keret);
    border-radius: 10px;
    padding: .28rem;
}
[data-testid="stTabs"] [role="tab"] {
    height: auto;
    padding: .62rem .85rem;
    border-radius: 8px;
    color: var(--park-masodlagos);
}
[data-testid="stTabs"] [role="tab"] p { font-weight: 600; font-size: .88rem; }
[data-testid="stTabs"] [role="tab"]:hover { background: #e2e8f0; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: var(--park-kek);
    background: var(--park-feher);
    box-shadow: var(--park-arnyek);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"],
[data-testid="stTabs"] [data-baseweb="tab-border"],
[data-testid="stTabs"] [data-testid="stTabHighlight"],
[data-testid="stTabs"] [data-testid="stTabBorder"] { display: none; }
[data-testid="stTabs"] [role="tabpanel"] { padding-top: .75rem; }
[data-testid="stApp"] h2, [data-testid="stApp"] h3 { color: var(--park-sotet); }
[data-testid="stApp"] h3 {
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
[data-testid="stBaseButton-primary"] {
    background: var(--park-kek);
    border-color: var(--park-kek);
    color: #ffffff;
}
[data-testid="stBaseButton-primary"]:hover { background: #1e40af; border-color: #1e40af; }
.park-helyorzo {
    min-height: 12rem;
    display: grid;
    place-content: center;
    text-align: center;
    padding: 1rem;
    background: var(--park-hatter);
    border: 1px dashed var(--park-keret);
    border-radius: 10px;
    color: var(--park-masodlagos);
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
    color: var(--park-masodlagos);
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
    [data-testid="stTabs"] [role="tab"] { padding: .45rem .6rem; }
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


def fajl_metaadatok(kep_ut):
    return kep_metaadatok(Path(kep_ut).read_bytes())


def kep_kiertekelese(kep, zona, robot):
    ujjlenyomat = sha256(kep).hexdigest()
    tarolt = st.session_state.get("kepvizsgalat")
    if tarolt and tarolt["kulcs"] == (ujjlenyomat, zona):
        return tarolt

    eredmeny = {"kulcs": (ujjlenyomat, zona)}
    try:
        with st.spinner("A járműkép feldolgozása folyamatban"):
            ai = tarolt.get("ai") if tarolt and tarolt["kulcs"][0] == ujjlenyomat else None
            if ai is None:
                ai = analyze_vehicle_image(kep)
            eredmeny["ai"] = ai
            eredmeny["dontes"] = robot.evaluate_single(
                ai["plate_clean"], ai["vehicle_type"], ai["is_green_detected"], zona,
            )
    except (OSError, RuntimeError, ValueError) as hiba:
        eredmeny["hiba"] = f"A kép ellenőrzése sikertelen. {hiba}"

    st.session_state.kepvizsgalat = eredmeny
    return eredmeny


def kep_eredmenye(eredmeny):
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
    with st.expander("Nyers OCR diagnosztika", expanded=False):
        st.text(ai["raw_ocr"] or "Az OCR nem adott vissza szöveget.")


def kep_ful(robot):
    bemenet, kimenet = st.columns([1, 1.35], gap="medium")
    with bemenet, st.container(key="panel_bemenet"):
        st.subheader("Bemenet")
        zona = zona_valaszto("Ellenőrzési zóna", "kep_zona")
        kep = st.file_uploader("Járműfotó feltöltése", type=["jpg", "jpeg", "png", "webp"], key="jarmufoto")

    with kimenet, st.container(key="panel_eredmeny"):
        st.subheader("Eredmény")
        if kep is None:
            st.session_state.pop("kepvizsgalat", None)
            st.html(
                '<div class="park-helyorzo"><strong>Nincs feltöltött kép</strong>'
                '<span>Az ellenőrzés a feltöltés után indul.</span></div>'
            )
            return
        kep_eredmenye(kep_kiertekelese(kep.getvalue(), zona, robot))


def flotta_ful(robot):
    with st.container(key="panel_flotta"):
        st.caption("Az adatbázis minden járművéhez kiértékeli a jegyet és rögzíti a döntést a naplóban.")
        if st.button("Osszes rogzitett jarmu ellenorzese", type="primary"):
            try:
                with st.spinner("A flotta ellenőrzése folyamatban"):
                    st.session_state.flotta_eredmeny = robot.audit_entire_fleet()
            except (OSError, ValueError) as hiba:
                st.error(f"A flottaellenőrzés sikertelen. {hiba}")
        if "flotta_eredmeny" not in st.session_state:
            return

        eredmenyek, statisztika = st.session_state.flotta_eredmeny
        mutatosor("flotta", (
            ("Ellenorzott autok", statisztika["checked"]),
            ("Szabalyos / Zold rendszamos", statisztika["regular"]),
            ("Megbirsagolt autok", statisztika["fined"]),
            ("Osszes birsag", forint(statisztika["total_fines"])),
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
    st.caption("Másold a járműfotókat a kepek mappába, majd válaszd ki a zónát.")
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


def jegy_ful(jegyek):
    bal, jobb = st.columns([1, 1.6], gap="medium")
    with bal:
        with st.container(key="panel_jegy"):
            st.subheader("Parkolójegy rögzítése")
            mentve = jegy_rogzitese()
        with st.container(key="panel_import"):
            st.subheader("Új képek beolvasása")
            importalva = uj_kepek_beolvasasa()

    if mentve or importalva:
        jegyek = database.get_all_tickets()

    with jobb, st.container(key="panel_adatbazis"):
        st.subheader("Parkolási adatbázis")
        rendezett = sorted(jegyek, key=lambda sor: hely_sorrend(sor, "zona", "hely"))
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
            '<span style="--jel-szin:#b91c1c">Hiányzó jegy</span>'
            '<span style="--jel-szin:#64748b">Kézi ellenőrzés</span></div>'
        )
        terkep = folium.Map(location=TERKEP_KOZEPPONT, zoom_start=14, tiles="OpenStreetMap")
        for zona, szin in (("B", "royalblue"), ("A", "crimson")):
            adat = ZONE_RULES[zona]
            folium.Circle(
                location=TERKEP_KOZEPPONT,
                radius=ZONA_SUGARAK[zona],
                color=szin,
                fill=True,
                fill_opacity=0.08,
                tooltip=f"{zona} zóna – {adat['nev']}",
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
                tooltip=terkep_szoveg(jegy["hely"]),
                popup=folium.Popup(tartalom, max_width=320),
            ).add_to(terkep)
        st.iframe(terkep.get_root().render(), width="stretch", height=600)


def naplo_ful(naplo):
    tabla = pd.DataFrame(naplo, columns=database.LOG_FEJLEC)
    with st.container(key="panel_naplo"):
        szuro, letoltes, torles = st.columns([2, 1, 1], vertical_alignment="bottom")
        zona = szuro.selectbox("Zóna szűrése", ("Összes", *ZONE_RULES))
        letoltes.download_button(
            "Naplo letoltese (CSV)",
            data=tabla.to_csv(index=False).encode("utf-8-sig"),
            file_name=database.LOG_FAJL,
            mime="text/csv",
            disabled=not naplo,
            on_click="ignore",
        )
        if torles.button("Naplo uritese", disabled=not naplo):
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
        if zona != "Összes":
            tabla = tabla[tabla["zona"] == zona]
        st.dataframe(tabla.iloc[::-1].reset_index(drop=True).rename(columns=NAPLO_OSZLOPOK), width="stretch")


def main():
    st.set_page_config(page_title=CIM, layout="wide", initial_sidebar_state="collapsed")
    st.html(STILUS)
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
    kep, flotta, jegy, terkep, naplo_tab = st.tabs(FUL_CIMKEK)
    with kep:
        kep_ful(robot)
    with flotta:
        flotta_ful(robot)
    with jegy:
        jegyek = jegy_ful(jegyek)
    with terkep:
        terkep_ful(jegyek, robot)
    with naplo_tab:
        try:
            naplo = database.get_logs()
            naplo_ful(naplo)
        except (OSError, ValueError) as hiba:
            naplo = None
            st.error(f"A napló betöltése sikertelen. {hiba}")

    tarifak = [
        (
            f"{zona} Zona tarifak",
            f"{forint(szabaly['oradij'])}/ora",
            f"{forint(szabaly['birsag_lejart'])} – {forint(szabaly['birsag_hianyzo'])} bírság",
        )
        for zona, szabaly in ZONE_RULES.items()
    ]
    osszesen = forint(sum(sor["birsag_osszeg"] for sor in naplo)) if naplo is not None else "–"
    with mutatok:
        mutatosor("allapot", (
            ("Regisztralt jarmuvek", len(jegyek)),
            *tarifak,
            ("Naplozott birsagok osszesen", osszesen),
        ))



if __name__ == "__main__":
    main()
