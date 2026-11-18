
import csv
import re
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock


PROJEKT_MAPPA = Path(__file__).resolve().parent
KEPEK_MAPPA = PROJEKT_MAPPA / "kepek"
PARKOLO_JEGYEK_FAJL = PROJEKT_MAPPA / "parkolo_jegyek.csv"
LOG_FAJL = PROJEKT_MAPPA / "robot_jarorat_log.csv"
KEP_KITERJESZTESEK = (".jpg", ".jpeg", ".png", ".webp")
ALAP_KEPEK = ("auto.jpg", "brumm.jpg", "kocs.jpg", "zoldrendszam.png", "zoldrendszam2.png")
TERKEP_KOZEPPONT = (46.9073, 19.6917)
PARKING_ZONES = {
    "A": {
        "nev": "Kecskemét belváros",
        "oradij": 600,
        "birsag_lejart": 10000,
        "birsag_hianyzo": 18000,
        "sugar": 550,
        "uj_helyek_kozepe": TERKEP_KOZEPPONT,
    },
    "B": {
        "nev": "Kecskemét külső övezet",
        "oradij": 300,
        "birsag_lejart": 5000,
        "birsag_hianyzo": 9000,
        "sugar": 1600,
        "uj_helyek_kozepe": (46.9135, 19.7015),
    },
}
FIX_HELYEK = {
    "A": ((46.9073, 19.6917), (46.9068, 19.6925), (46.9078, 19.6908), (46.9062, 19.6905), (46.9085, 19.6940)),
    "B": ((46.9125, 19.6980), (46.9020, 19.6850), (46.9128, 19.6988), (46.9110, 19.6958), (46.9135, 19.6998)),
}
JEGY_FEJLEC = (
    "hely", "zona", "lat", "lon", "rendszam", "jarmu_tipus", "is_green",
    "jegy_statusz", "vasarlas_ideje", "lejarati_ido", "fizetett_osszeg",
)
LOG_FEJLEC = (
    "idobelyeg", "zona", "parkolohely_id", "rendszam", "jarmu_tipusa",
    "zold_rendszam", "dontes", "birsag_osszeg",
)
_NINCS = "Nincs jegy"
_MENTES = "Díjmentes (zöld rendszám)"
_ZAR = RLock()


def normalize_plate(plate):
    return re.sub(r"[^A-Z0-9]", "", str(plate or "").upper())


def _format_plate(plate):
    rendszam = normalize_plate(plate)
    if re.fullmatch(r"[A-Z]{4}[0-9]{3}", rendszam):
        return f"{rendszam[:2]}-{rendszam[2:4]}-{rendszam[4:]}"
    for betuk in (3, 4):
        if len(rendszam) == 6 and rendszam[:betuk].isalpha() and rendszam[betuk:].isdigit():
            return f"{rendszam[:betuk]}-{rendszam[betuk:]}"
    return rendszam


def _olvas_csv(fajl):
    if not fajl.exists():
        return (), []
    with fajl.open(newline="", encoding="utf-8-sig") as forras:
        olvaso = csv.DictReader(forras)
        return tuple(olvaso.fieldnames or ()), list(olvaso)


def _ir_csv(fajl, fejlec, sorok):
    with NamedTemporaryFile(mode="w", dir=fajl.parent, encoding="utf-8", newline="", delete=False) as temp:
        temp_ut = Path(temp.name)
        try:
            iro = csv.DictWriter(temp, fieldnames=fejlec)
            iro.writeheader()
            iro.writerows(sorok)
            temp.close()
            temp_ut.replace(fajl)
        finally:
            temp.close()
            temp_ut.unlink(missing_ok=True)


def get_all_tickets():
    with _ZAR:
        fejlec, sorok = _olvas_csv(PARKOLO_JEGYEK_FAJL)
        if fejlec and fejlec != JEGY_FEJLEC:
            szukseges = set(JEGY_FEJLEC) - {"hely", "is_green"}
            if not szukseges.issubset(fejlec) or not {"hely", "parkolohely"}.intersection(fejlec):
                raise ValueError("A parkolójegyek CSV-fejléce nem használható.")
            for sor in sorok:
                sor["hely"] = sor.get("hely") or sor.get("parkolohely")
                if "is_green" not in fejlec:
                    statusz = sor["jegy_statusz"].casefold()
                    sor["is_green"] = str("zöld" in statusz or "ingyenes" in statusz).lower()
            sorok = [{mezo: sor[mezo] for mezo in JEGY_FEJLEC} for sor in sorok]
            _ir_csv(PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)

    return [
        {
            **sor,
            "lat": float(sor["lat"]),
            "lon": float(sor["lon"]),
            "is_green": sor["is_green"].strip().casefold() in {"true", "1", "igen"},
            "fizetett_osszeg": int(sor["fizetett_osszeg"] or 0),
        }
        for sor in sorok
    ]


def _kovetkezo_hely(zona, sorok):
    elfoglalt_helyek = {sor["hely"] for sor in sorok}
    elfoglalt_pontok = {(sor["lat"], sor["lon"]) for sor in sorok}
    index = 1
    for lat, lon in FIX_HELYEK[zona]:
        hely = f"{zona}{index}"
        if hely not in elfoglalt_helyek and (lat, lon) not in elfoglalt_pontok:
            return hely, lat, lon
        index += 1

    lat0, lon0 = PARKING_ZONES[zona]["uj_helyek_kozepe"]
    racspontok = sorted(product(range(-8, 9), repeat=2), key=lambda pont: pont[0] ** 2 + pont[1] ** 2)
    for dlat, dlon in racspontok:
        lat = round(lat0 + dlat * 0.00015, 6)
        lon = round(lon0 + dlon * 0.00022, 6)
        if (lat, lon) in FIX_HELYEK[zona]:
            continue
        hely = f"{zona}{index}"
        if hely not in elfoglalt_helyek and (lat, lon) not in elfoglalt_pontok:
            return hely, lat, lon
        index += 1

    raise ValueError(f"A(z) {zona} zónában elfogytak a kijelölt parkolóhelyek.")


def _jegy_sor(pozicio, zona, rendszam, tipus, zold, orak, most):
    hely, lat, lon = pozicio
    vasarlas = None
    lejarat = None
    osszeg = 0
    if orak == 0:
        statusz = _NINCS
    elif orak is None:
        statusz = _MENTES
    elif orak < 0:
        lejarat = most + timedelta(hours=orak)
        vasarlas = lejarat - timedelta(hours=1)
        osszeg = PARKING_ZONES[zona]["oradij"]
        statusz = "Lejárt"
    else:
        vasarlas = most
        lejarat = most + timedelta(hours=orak)
        osszeg = orak * PARKING_ZONES[zona]["oradij"]
        statusz = "Érvényes"

    return {
        "hely": hely,
        "zona": zona,
        "lat": lat,
        "lon": lon,
        "rendszam": _format_plate(rendszam),
        "jarmu_tipus": tipus or "Ismeretlen",
        "is_green": bool(zold),
        "jegy_statusz": statusz,
        "vasarlas_ideje": vasarlas.isoformat(sep=" ", timespec="seconds") if vasarlas else "",
        "lejarati_ido": lejarat.isoformat(sep=" ", timespec="seconds") if lejarat else "",
        "fizetett_osszeg": osszeg,
    }


def init_db_from_kepek_folder():
    with _ZAR:
        if get_all_tickets():
            return
        from ai_pipeline import analyze_vehicle_image

        fajlok = [KEPEK_MAPPA / nev for nev in sorted(ALAP_KEPEK, key=str.casefold)]
        for fajl in fajlok:
            if not fajl.is_file():
                raise FileNotFoundError(f"Hiányzó induló kép ({fajl.name}).")

        sorok = []
        for i, fajl in enumerate(fajlok):
            try:
                ai = analyze_vehicle_image(fajl.read_bytes())
            except (OSError, RuntimeError, ValueError) as hiba:
                raise RuntimeError(f"Az induló kép feldolgozása sikertelen ({fajl.name}). {hiba}") from hiba
            zona = "A" if i < 3 else "B"
            index = i if zona == "A" else i - 3
            pozicio = (f"{zona}{index + 1}", *FIX_HELYEK[zona][index])
            orak = (2, None if ai["is_green"] else 3, 0, -1, 2)[i]
            sorok.append((pozicio, zona, ai, orak))

        most = datetime.now()
        jegyek = [
            _jegy_sor(pozicio, zona, ai["plate"], ai["vehicle_type"], ai["is_green"], orak, most)
            for pozicio, zona, ai, orak in sorok
        ]
        _ir_csv(PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, jegyek)


def save_ticket(plate, vehicle_type, zone, duration_hours, is_green):
    rendszam = normalize_plate(plate)
    if not re.fullmatch(r"(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{4,10}", rendszam):
        raise ValueError("A rendszám 4–10 betűből és számból álljon.")
    if zone not in PARKING_ZONES or not isinstance(duration_hours, int) or duration_hours < 1:
        raise ValueError("Válassz érvényes zónát és pozitív óraszámot.")

    with _ZAR:
        sorok = get_all_tickets()
        meglevo = next((sor for sor in sorok if normalize_plate(sor["rendszam"]) == rendszam), None)
        if meglevo and meglevo["zona"] == zone:
            pozicio = meglevo["hely"], meglevo["lat"], meglevo["lon"]
        else:
            pozicio = _kovetkezo_hely(zone, sorok)
        jegy = _jegy_sor(pozicio, zone, rendszam, vehicle_type, is_green, None if is_green else duration_hours, datetime.now())
        if meglevo:
            meglevo.update(jegy)
        else:
            sorok.append(jegy)
        _ir_csv(PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)
    return jegy


def import_new_images(zona):
    from ai_pipeline import analyze_vehicle_image

    if zona not in PARKING_ZONES:
        raise ValueError("Válassz érvényes zónát.")

    alap_nevek = set(ALAP_KEPEK)
    jeloltek = sorted(
        (
            fajl for fajl in KEPEK_MAPPA.iterdir()
            if fajl.is_file() and fajl.suffix.lower() in KEP_KITERJESZTESEK and fajl.name.casefold() not in alap_nevek
        ),
        key=lambda fajl: (fajl.name.casefold(), fajl.name),
    )
    felismert, hibak = [], []
    for fajl in jeloltek:
        try:
            ai = analyze_vehicle_image(fajl.read_bytes())
        except (OSError, RuntimeError, ValueError) as hiba:
            hibak.append(f"{fajl.name} feldolgozása sikertelen. {hiba}")
            continue
        if not ai["plate"]:
            hibak.append(f"{fajl.name} képén nem olvasható rendszám.")
            continue
        felismert.append(ai)

    with _ZAR:
        sorok = get_all_tickets()
        rendszamok = {normalize_plate(sor["rendszam"]) for sor in sorok}
        uj_jegyek = []
        most = datetime.now()
        for ai in felismert:
            rendszam = normalize_plate(ai["plate"])
            if rendszam in rendszamok:
                continue
            pozicio = _kovetkezo_hely(zona, sorok)
            orak = None if ai["is_green"] else 0
            jegy = _jegy_sor(pozicio, zona, rendszam, ai["vehicle_type"], ai["is_green"], orak, most)
            sorok.append(jegy)
            uj_jegyek.append(jegy)
            rendszamok.add(rendszam)
        if uj_jegyek:
            _ir_csv(PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)
    return uj_jegyek, hibak


def read_patrol_log():
    with _ZAR:
        fejlec, sorok = _olvas_csv(LOG_FAJL)
        if fejlec and fejlec != LOG_FEJLEC:
            raise ValueError("A járőrnapló CSV-fejléce nem használható.")
    return [{**sor, "birsag_osszeg": int(sor["birsag_osszeg"])} for sor in sorok]


def save_patrol_log(uj_sorok):
    if not uj_sorok:
        return
    with _ZAR:
        sorok = read_patrol_log()
        _ir_csv(LOG_FAJL, LOG_FEJLEC, [*sorok, *uj_sorok])
