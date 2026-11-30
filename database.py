
import csv
import random
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock


PROJEKT_MAPPA = Path(__file__).resolve().parent
PARKOLO_JEGYEK_FAJL = "parkolo_jegyek.csv"
LOG_FAJL = "robot_jarorat_log.csv"
KEPEK_MAPPA = "kepek"
KEP_KITERJESZTESEK = {".jpg", ".jpeg", ".png", ".webp"}
TERKEP_KOZEPPONT = [46.9073, 19.6917]
ZONA_SUGARAK = {"A": 450, "B": 1100}
FIX_HELYEK = {
    "A": ((46.9073, 19.6917), (46.9068, 19.6925), (46.9078, 19.6908), (46.9062, 19.6912), (46.9081, 19.6921)),
    "B": ((46.9125, 19.6980), (46.9020, 19.6850), (46.9110, 19.6865), (46.9035, 19.6970), (46.9132, 19.6920)),
}
JEGY_FEJLEC = (
    "hely", "zona", "lat", "lon", "rendszam", "jarmu_tipus", "is_green",
    "jegy_statusz", "vasarlas_ideje", "lejarati_ido", "fizetett_osszeg",
)
LOG_FEJLEC = (
    "idobelyeg", "zona", "parkolohely_id", "rendszam", "jarmu_tipusa",
    "zold_rendszam", "dontes", "birsag_osszeg",
)
NEM_OLVASHATO = "Nem olvasható"
_ZAR = RLock()


def normalize_plate(plate):
    nyers = str(plate or "").strip()
    if nyers.casefold() == NEM_OLVASHATO.casefold():
        return ""
    return re.sub(r"[^A-Z0-9]", "", nyers.upper())


def _ervenyes_rendszam(plate):
    rendszam = normalize_plate(plate)
    if not re.fullmatch(r"(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{4,10}", rendszam):
        raise ValueError("A rendszám 4–10 betűből és számból álljon.")
    return rendszam


def _format_plate(plate):
    if not plate:
        return NEM_OLVASHATO
    if re.fullmatch(r"[A-Z]{4}[0-9]{3}", plate):
        return f"{plate[:2]}-{plate[2:4]}-{plate[4:]}"
    if re.fullmatch(r"(?:[A-Z]{3}[0-9]{3}|[A-Z]{4}[0-9]{2})", plate):
        elvalaszto = 3 if plate[3].isdigit() else 4
        return f"{plate[:elvalaszto]}-{plate[elvalaszto:]}"
    return plate


def _olvas_csv(fajl):
    if not fajl.exists():
        return (), []
    with fajl.open(newline="", encoding="utf-8-sig") as forras:
        olvaso = csv.DictReader(forras)
        return tuple(olvaso.fieldnames or ()), list(olvaso)


def _ir_csv(fajl, fejlec, sorok):
    temp = NamedTemporaryFile(mode="w", dir=fajl.parent, encoding="utf-8", newline="", delete=False)
    temp_ut = Path(temp.name)
    try:
        with temp:
            iro = csv.DictWriter(temp, fieldnames=fejlec)
            iro.writeheader()
            iro.writerows(sorok)
        temp_ut.replace(fajl)
    finally:
        temp_ut.unlink(missing_ok=True)


def get_all_tickets():
    with _ZAR:
        fejlec, sorok = _olvas_csv(PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL)
    if fejlec and fejlec != JEGY_FEJLEC:
        raise ValueError("A parkolójegyek CSV-fejléce nem használható.")
    return [
        {
            **sor, "lat": float(sor["lat"]), "lon": float(sor["lon"]),
            "is_green": sor["is_green"].strip().casefold() in {"true", "1", "igen"},
            "fizetett_osszeg": int(sor["fizetett_osszeg"] or 0),
        }
        for sor in sorok
    ]


def get_ticket_by_plate(plate, tickets=None):
    rendszam = normalize_plate(plate)
    if not rendszam:
        return None
    sorok = get_all_tickets() if tickets is None else tickets
    return next((sor for sor in sorok if normalize_plate(sor["rendszam"]) == rendszam), None)


def _kovetkezo_hely(zona, sorok):
    elfoglalt_helyek = {sor["hely"] for sor in sorok}
    elfoglalt_pontok = {(sor["lat"], sor["lon"]) for sor in sorok}
    lat0, lon0 = TERKEP_KOZEPPONT if zona == "A" else (46.9135, 19.7015)
    eltol = sorted(product(range(-8, 9), repeat=2), key=lambda pont: pont[0] ** 2 + pont[1] ** 2)
    pontok = dict.fromkeys((
        *FIX_HELYEK[zona],
        *((round(lat0 + x * 0.00015, 6), round(lon0 + y * 0.00022, 6)) for x, y in eltol),
    ))
    for index, (lat, lon) in enumerate(pontok, 1):
        hely = f"{zona}{index}"
        if hely not in elfoglalt_helyek and (lat, lon) not in elfoglalt_pontok:
            return hely, lat, lon
    raise ValueError(f"A(z) {zona} zónában elfogytak a kijelölt parkolóhelyek.")


def _jegy_sor(pozicio, zona, plate, tipus, zold, orak, osszeg, most):
    hely, lat, lon = pozicio
    if orak == 0:
        statusz, vasarlas, lejarat = "Nincs jegy", "-", "-"
    else:
        lejarat_ido = most + timedelta(hours=orak)
        vasarlas_ido = lejarat_ido - timedelta(hours=1) if orak < 0 else most
        vasarlas = vasarlas_ido.isoformat(sep=" ", timespec="seconds")
        lejarat = lejarat_ido.isoformat(sep=" ", timespec="seconds")
        statusz = {-1: "Lejárt", 4: "Díjmentes"}.get(orak, "Érvényes")

    return {
        "hely": hely, "zona": zona, "lat": lat, "lon": lon, "rendszam": _format_plate(plate),
        "jarmu_tipus": tipus, "is_green": bool(zold), "jegy_statusz": statusz,
        "vasarlas_ideje": vasarlas, "lejarati_ido": lejarat, "fizetett_osszeg": osszeg,
    }


def _kepek_rendezve(mappa):
    return sorted(
        (fajl for fajl in mappa.iterdir() if fajl.suffix.lower() in KEP_KITERJESZTESEK and fajl.is_file() and not fajl.is_symlink()),
        key=lambda fajl: (fajl.name.casefold(), fajl.name),
    )


def _rendez_kepeket():
    celmappa = PROJEKT_MAPPA / KEPEK_MAPPA
    if celmappa.resolve() != PROJEKT_MAPPA.resolve() / KEPEK_MAPPA:
        raise ValueError("A képmappának a projekt gyökérmappájában kell lennie.")
    celmappa.mkdir(exist_ok=True)
    nevek = {fajl.name.casefold() for fajl in celmappa.iterdir()}
    for fajl in _kepek_rendezve(PROJEKT_MAPPA):
        nev = fajl.name
        index = 2
        while nev.casefold() in nevek:
            nev = f"{fajl.stem}_{index}{fajl.suffix}"
            index += 1
        fajl.rename(celmappa / nev)
        nevek.add(nev.casefold())
    return celmappa


def _randomizalt_jegyek(kepek, analyze_func):
    from robot_logic import ticket_price

    fajlok = _kepek_rendezve(kepek)
    if len(fajlok) < 6:
        raise ValueError("Legalább hat járműfotó kell ahhoz, hogy mindkét zónába három jármű kerüljön.")

    jarmuvek = []
    for kep in fajlok:
        try:
            jarmuvek.append(analyze_func(str(kep)))
        except (OSError, RuntimeError, ValueError) as hiba:
            raise RuntimeError(f"Az induló kép feldolgozása sikertelen ({kep.name}). {hiba}") from hiba

    normal_db = sum(not jarmu["is_green_detected"] for jarmu in jarmuvek)
    if normal_db < 3:
        raise ValueError("A három jegyállapot kiosztásához legalább három nem zöld rendszámos jármű kell.")
    if normal_db == len(jarmuvek):
        raise ValueError("A díjmentes esethez legalább egy felismert zöld rendszámos jármű kell.")

    allapotok = (("Érvényes jegy", (2, 3)), ("Lejárt jegy", (-1, -2)), ("Nincs jegy", (0,)))
    normal_allapotok = [*allapotok, *random.choices(allapotok, k=normal_db - len(allapotok))]
    random.shuffle(normal_allapotok)
    random.shuffle(jarmuvek)
    a_db = random.randint(3, len(jarmuvek) - 3)

    most = datetime.now().replace(microsecond=0)
    sorok = []
    for index, jarmu in enumerate(jarmuvek):
        zona = "A" if index < a_db else "B"
        zold = jarmu["is_green_detected"]
        statusz, idotartamok = ("Díjmentes", (4,)) if zold else normal_allapotok.pop()
        orak = random.choice(idotartamok)
        osszeg = ticket_price(zona, max(1, orak), zold) if orak else 0
        sor = _jegy_sor(
            _kovetkezo_hely(zona, sorok), zona, normalize_plate(jarmu["plate_clean"]),
            jarmu["vehicle_type"], zold, orak, osszeg, most,
        )
        sor["jegy_statusz"] = statusz
        sorok.append(sor)
    return sorok


def ensure_database_initialized(analyze_func):
    with _ZAR:
        kepek = _rendez_kepeket()
        fajl = PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL
        if not fajl.exists():
            _ir_csv(fajl, JEGY_FEJLEC, _randomizalt_jegyek(kepek, analyze_func))


def reset_and_randomize_database(analyze_func: Callable[[str], dict[str, str | bool]]) -> None:
    with _ZAR:
        sorok = _randomizalt_jegyek(_rendez_kepeket(), analyze_func)
        _ir_csv(PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)


def upsert_ticket(plate, vehicle_type, zone, duration_hours, is_green, *, paid_amount):
    rendszam = _ervenyes_rendszam(plate)
    if zone not in FIX_HELYEK or duration_hours not in (-1, 1, 2, 3):
        raise ValueError("Válassz érvényes zónát és jegyidőtartamot.")

    with _ZAR:
        sorok = get_all_tickets()
        meglevo = get_ticket_by_plate(rendszam, sorok)
        if meglevo and meglevo["zona"] == zone:
            pozicio = meglevo["hely"], meglevo["lat"], meglevo["lon"]
        else:
            pozicio = _kovetkezo_hely(zone, sorok)
        jegy = _jegy_sor(
            pozicio, zone, rendszam, vehicle_type, is_green,
            4 if is_green else duration_hours, 0 if is_green else paid_amount, datetime.now(),
        )
        if meglevo:
            meglevo.update(jegy)
        else:
            sorok.append(jegy)
        _ir_csv(PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)
    return jegy


def delete_ticket(plate):
    rendszam = _ervenyes_rendszam(plate)
    with _ZAR:
        sorok = get_all_tickets()
        jegy = get_ticket_by_plate(rendszam, sorok)
        if jegy is None:
            raise ValueError("Ehhez a rendszámhoz nem található parkolójegy.")
        sorok.remove(jegy)
        _ir_csv(PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)
    return jegy


def sync_new_images_from_kepek(analyze_func, zone):
    if zone not in FIX_HELYEK:
        raise ValueError("Válassz érvényes zónát.")
    with _ZAR:
        jeloltek = _kepek_rendezve(_rendez_kepeket())

    felismert, hibak = [], []
    for fajl in jeloltek:
        try:
            ai = analyze_func(str(fajl))
        except (OSError, RuntimeError, ValueError) as hiba:
            hibak.append(f"{fajl.name} feldolgozása sikertelen. {hiba}")
            continue
        rendszam = normalize_plate(ai["plate_clean"])
        if rendszam:
            felismert.append((rendszam, ai["vehicle_type"], ai["is_green_detected"]))
        else:
            hibak.append(f"{fajl.name} képén nem olvasható rendszám.")

    with _ZAR:
        sorok = get_all_tickets()
        rendszamok = {normalize_plate(sor["rendszam"]) for sor in sorok}
        uj_jegyek = []
        most = datetime.now()
        for rendszam, tipus, zold in felismert:
            if rendszam in rendszamok:
                continue
            jegy = _jegy_sor(_kovetkezo_hely(zone, sorok), zone, rendszam, tipus, zold, 4 if zold else 0, 0, most)
            sorok.append(jegy)
            uj_jegyek.append(jegy)
            rendszamok.add(rendszam)
        if uj_jegyek:
            _ir_csv(PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL, JEGY_FEJLEC, sorok)
    return uj_jegyek, hibak


def get_logs():
    with _ZAR:
        fejlec, sorok = _olvas_csv(PROJEKT_MAPPA / LOG_FAJL)
    if fejlec and fejlec != LOG_FEJLEC:
        raise ValueError("A járőrnapló CSV-fejléce nem használható.")
    return [{**sor, "birsag_osszeg": int(sor["birsag_osszeg"])} for sor in sorok]


def append_log(bejegyzesek):
    if isinstance(bejegyzesek, dict):
        bejegyzesek = [bejegyzesek]
    if bejegyzesek:
        with _ZAR:
            _ir_csv(PROJEKT_MAPPA / LOG_FAJL, LOG_FEJLEC, [*get_logs(), *bejegyzesek])


def clear_logs():
    with _ZAR:
        _ir_csv(PROJEKT_MAPPA / LOG_FAJL, LOG_FEJLEC, [])
