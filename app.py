
from collections import Counter
from datetime import datetime
from html import escape

import folium
import pandas as pd
import streamlit as st

from ai_pipeline import analyze_vehicle_image
from database import (
    KEP_KITERJESZTESEK,
    PARKING_ZONES,
    TERKEP_KOZEPPONT,
    get_all_tickets,
    import_new_images,
    init_db_from_kepek_folder,
    read_patrol_log,
    save_ticket,
)
from robot_logic import ParkingRobot, kamera_ellenorzes, osszes_auto_ellenorzese, parkolas_kiertekeles


MENUPONTOK = (
    "Rendszam Ellenorzes (Kamera)",
    "Jegyvaltas es Uj Jarmu",
    "Zonaterkep (Kecskemet)",
    "Jarorozesi Naplo",
)
MARKER_SZINEK = {"ervenyes": "green", "mentes": "green", "lejart": "orange", "hianyzo": "red"}


def forint(osszeg):
    return f"{osszeg:,} Ft".replace(",", " ")


def terkep_szoveg(ertek):
    return escape(str(ertek)).replace(chr(96), "&#96;").replace("$", "&#36;").replace(chr(92), "&#92;")


def kamera_oldal(pozicio):
    st.header("Rendszámellenőrzés")
    st.caption(f"A robot aktuális parkolóhelye {pozicio['hely']} a(z) {pozicio['zona']} zónában.")

    if st.button("Összes rögzített jármű ellenőrzése", type="primary"):
        st.session_state.pop("kamera_eredmeny", None)
        try:
            st.session_state.lista_eredmeny = osszes_auto_ellenorzese()
        except (OSError, ValueError) as hiba:
            st.error(f"A teljes ellenőrzés sikertelen. {hiba}")

    if "lista_eredmeny" in st.session_state:
        eredmenyek = st.session_state.lista_eredmeny
        kategoriak = Counter(sor["kategoria"] for sor in eredmenyek)
        st.subheader("A teljes ellenőrzés eredménye")
        ervenyes, mentes, lejart, hianyzo, birsag = st.columns(5)
        ervenyes.metric("Érvényes", kategoriak["ervenyes"])
        mentes.metric("Díjmentes", kategoriak["mentes"])
        lejart.metric("Lejárt", kategoriak["lejart"])
        hianyzo.metric("Nincs jegy", kategoriak["hianyzo"])
        birsag.metric("Összes bírság", forint(sum(sor["Bírság (Ft)"] for sor in eredmenyek)))
        if eredmenyek:
            st.dataframe(pd.DataFrame(eredmenyek).drop(columns="kategoria"), width="stretch")

    st.subheader("Egy jármű ellenőrzése")
    forras = st.radio("Kép forrása", ("Képfeltöltés", "Kamera"), horizontal=True)
    if forras == "Kamera":
        kep = st.camera_input("Készíts képet a jármű rendszámáról", key=f"kamera_{pozicio['hely']}")
    else:
        kep = st.file_uploader(
            "Kamerakép feltöltése",
            type=[kiterjesztes[1:] for kiterjesztes in KEP_KITERJESZTESEK],
            key=f"feltoltes_{pozicio['hely']}",
        )

    if st.button("Kamerakép ellenőrzése", disabled=kep is None):
        st.session_state.pop("kamera_eredmeny", None)
        try:
            with st.spinner("A kép feldolgozása folyamatban"):
                ai = analyze_vehicle_image(kep.getvalue())
                if ai["car_crop"] is None:
                    st.info("A felvételen nem található jármű.")
                else:
                    allapot, birsag = kamera_ellenorzes(ai, pozicio)
                    st.session_state.kamera_eredmeny = ai, allapot, birsag
        except (OSError, RuntimeError, ValueError) as hiba:
            st.error(f"A kép ellenőrzése sikertelen. {hiba}")

    if "kamera_eredmeny" in st.session_state:
        ai, allapot, birsag = st.session_state.kamera_eredmeny
        kep_oszlop, adatok = st.columns(2)
        with kep_oszlop:
            st.image(ai["car_crop"], width="stretch")
        with adatok:
            st.metric("Rendszám", ai["plate"] or "Nem olvasható")
            st.write(ai["vehicle_type"] or "Ismeretlen járműtípus")
            st.write(allapot)
            st.metric("Bírság", forint(birsag))
            if ai["raw_ocr"]:
                with st.expander("Felismert szöveg"):
                    st.text(ai["raw_ocr"])


def jegy_oldal():
    st.header("Jegyváltás és új jármű")
    bal, jobb = st.columns(2)
    with bal:
        st.subheader("Parkolójegy rögzítése")
        with st.form("jegyvaltas"):
            rendszam = st.text_input("Rendszám", max_chars=20)
            jarmu_tipus = st.selectbox(
                "Járműtípus",
                ("Személyautó", "Sportautó", "Terepjáró", "Furgon", "Motorkerékpár", "Busz", "Teherautó", "Ismeretlen"),
            )
            zona = st.selectbox("Parkolási zóna", tuple(PARKING_ZONES))
            orak = st.selectbox("Érvényesség (óra)", range(1, 6))
            zold = st.checkbox("Zöld rendszám")
            ment = st.form_submit_button("Jegy rögzítése", type="primary")
        if ment:
            try:
                jegy = save_ticket(rendszam, jarmu_tipus, zona, orak, zold)
                st.success(f"{jegy['rendszam']} rögzítve a(z) {jegy['hely']} helyen. Díj {forint(jegy['fizetett_osszeg'])}.")
            except (OSError, ValueError) as hiba:
                st.error(str(hiba))

    with jobb:
        st.subheader("Új képek beolvasása")
        st.caption("Másold a járműfotókat a kepek mappába, majd válassz zónát. A beolvasás a felismert járműveket rögzíti.")
        import_zona = st.selectbox("A beolvasott járművek zónája", tuple(PARKING_ZONES))
        if st.button("Új képek beolvasása"):
            try:
                with st.spinner("A képek feldolgozása folyamatban"):
                    ujak, hibak = import_new_images(import_zona)
                if ujak:
                    st.success(f"{len(ujak)} új jármű rögzítve.")
                else:
                    st.info("A beolvasás során nem került be új jármű.")
                for hiba in hibak:
                    st.warning(hiba)
            except (OSError, ValueError) as hiba:
                st.error(f"A képek importálása sikertelen. {hiba}")

    st.subheader("Zónadíjak")
    st.dataframe(pd.DataFrame([
        {
            "Zóna": zona,
            "Övezet": adat["nev"],
            "Óradíj (Ft)": adat["oradij"],
            "Lejárt jegy (Ft)": adat["birsag_lejart"],
            "Hiányzó jegy (Ft)": adat["birsag_hianyzo"],
        }
        for zona, adat in PARKING_ZONES.items()
    ]), width="stretch")
    st.caption("A zöld rendszámhoz 0 Ft parkolási díj és 0 Ft bírság tartozik.")


def terkep_oldal(jegyek, pozicio):
    st.header("Zónatérkép (Kecskemét)")
    st.caption("A zöld ikon érvényes jegyet vagy díjmentességet, a narancs lejárt jegyet, a piros hiányzó jegyet jelöl. A kék kör a robot helyét mutatja.")
    terkep = folium.Map(location=TERKEP_KOZEPPONT, zoom_start=14, tiles="OpenStreetMap")
    for zona, szin in (("B", "royalblue"), ("A", "crimson")):
        adat = PARKING_ZONES[zona]
        folium.Circle(
            location=TERKEP_KOZEPPONT,
            radius=adat["sugar"],
            color=szin,
            fill=True,
            fill_opacity=0.08,
            tooltip=f"{zona} zóna – {adat['nev']}",
        ).add_to(terkep)

    folium.CircleMarker(
        location=(pozicio["lat"], pozicio["lon"]),
        radius=22,
        color="blue",
        weight=4,
        fill=False,
        tooltip=f"Robot – {terkep_szoveg(pozicio['hely'])}",
    ).add_to(terkep)

    most = datetime.now()
    for jegy in jegyek:
        allapot, _, kategoria = parkolas_kiertekeles(jegy, jegy["zona"], most)
        mezok = {
            "Parkolóhely": jegy["hely"],
            "Zóna": jegy["zona"],
            "Rendszám": jegy["rendszam"] or "Nem olvasható",
            "Járműtípus": jegy["jarmu_tipus"],
            "Jegy állapota": allapot,
        }
        tartalom = "<br>".join(f"<b>{nev}</b> {terkep_szoveg(ertek)}" for nev, ertek in mezok.items())
        folium.Marker(
            location=(jegy["lat"], jegy["lon"]),
            icon=folium.Icon(icon="car", prefix="fa", color=MARKER_SZINEK[kategoria]),
            tooltip=terkep_szoveg(jegy["hely"]),
            popup=folium.Popup(tartalom, max_width=320),
        ).add_to(terkep)
    st.iframe(terkep.get_root().render(), height=600)


def naplo_oldal():
    st.header("Járőrözési napló")
    naplo = read_patrol_log()
    if not naplo:
        st.info("Még nincs rögzített ellenőrzés.")
        return
    zona = st.selectbox("Zóna szűrése", ("Összes", *PARKING_ZONES))
    sorok = [sor for sor in reversed(naplo) if zona == "Összes" or sor["zona"] == zona]
    db, osszeg = st.columns(2)
    db.metric("Ellenőrzések", len(sorok))
    osszeg.metric("Összes bírság", forint(sum(sor["birsag_osszeg"] for sor in sorok)))
    if sorok:
        tabla = pd.DataFrame(sorok).rename(columns={
            "idobelyeg": "Időpont",
            "zona": "Zóna",
            "parkolohely_id": "Parkolóhely",
            "rendszam": "Rendszám",
            "jarmu_tipusa": "Járműtípus",
            "zold_rendszam": "Zöld rendszám",
            "dontes": "Döntés",
            "birsag_osszeg": "Bírság (Ft)",
        })
        st.dataframe(tabla, width="stretch")


def main():
    st.set_page_config(page_title="Kecskeméti parkolóellenőrzés", layout="wide")
    st.title("Kecskeméti parkolóellenőrzés")
    try:
        jegyek = get_all_tickets()
        if not jegyek:
            with st.spinner("Az öt induló jármű feldolgozása folyamatban"):
                init_db_from_kepek_folder()
            jegyek = get_all_tickets()
    except (OSError, RuntimeError, ValueError) as hiba:
        st.error(f"A parkolóadatbázis betöltése sikertelen. {hiba}")
        st.stop()

    menu = st.sidebar.radio("Menü", MENUPONTOK)
    if "robot" not in st.session_state:
        st.session_state.robot = ParkingRobot()
    robot = st.session_state.robot
    st.sidebar.subheader("Járőrrobot")
    if st.sidebar.button("Következő parkolóhely"):
        robot.kovetkezo_hely(jegyek)
        st.session_state.pop("kamera_eredmeny", None)
    pozicio = robot.pozicio(jegyek)
    st.sidebar.write(f"{pozicio['hely']} – {pozicio['zona']} zóna")

    if menu == MENUPONTOK[0]:
        kamera_oldal(pozicio)
    elif menu == MENUPONTOK[1]:
        jegy_oldal()
    elif menu == MENUPONTOK[2]:
        terkep_oldal(jegyek, pozicio)
    else:
        try:
            naplo_oldal()
        except (OSError, ValueError) as hiba:
            st.error(f"A napló betöltése sikertelen. {hiba}")


if __name__ == "__main__":
    main()
