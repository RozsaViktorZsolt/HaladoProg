
import csv
import re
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
TERKEP_KOZEPPONT = (46.9073, 19.6917)
ZONA_SUGARAK = {"A": 550, "B": 1600}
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


def ensure_database_initialized(analyze_func):
    with _ZAR:
        kepek = _rendez_kepeket()
        fajl = PROJEKT_MAPPA / PARKOLO_JEGYEK_FAJL
        if fajl.exists():
            return

        sorok = []
        forgatokonyv = (("A", 2, 1200), ("A", 3, 1800), ("A", 0, 0), ("B", -1, 300), ("B", 2, 600))
        most = datetime.now().replace(microsecond=0)
        for index, kep in enumerate(_kepek_rendezve(kepek)):
            try:
                ai = analyze_func(str(kep))
            except (OSError, RuntimeError, ValueError) as hiba:
                raise RuntimeError(f"Az induló kép feldolgozása sikertelen ({kep.name}). {hiba}") from hiba
            zold = ai["is_green_detected"]
            zona, orak, osszeg = forgatokonyv[index] if index < len(forgatokonyv) else ("A", 0, 0)
            if zold and (index == 1 or index >= len(forgatokonyv)):
                orak, osszeg = 4, 0
            sorok.append(_jegy_sor(
                _kovetkezo_hely(zona, sorok), zona, normalize_plate(ai["plate_clean"]),
                ai["vehicle_type"], zold, orak, osszeg, most,
            ))
        _ir_csv(fajl, JEGY_FEJLEC, sorok)


def upsert_ticket(plate, vehicle_type, zone, duration_hours, is_green, *, paid_amount):
    rendszam = normalize_plate(plate)
    if not re.fullmatch(r"(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{4,10}", rendszam):
        raise ValueError("A rendszám 4–10 betűből és számból álljon.")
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
