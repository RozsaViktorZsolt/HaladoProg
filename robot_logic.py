
from datetime import datetime

from database import PARKING_ZONES, get_all_tickets, normalize_plate, save_patrol_log


class ParkingRobot:
    def __init__(self):
        self.hely = "A1"

    def pozicio(self, jegyek):
        return next((jegy for jegy in jegyek if jegy["hely"] == self.hely), jegyek[0])

    def kovetkezo_hely(self, jegyek):
        rendezett = sorted(jegyek, key=lambda jegy: (jegy["zona"], len(jegy["hely"]), jegy["hely"]))
        aktualis = rendezett.index(self.pozicio(jegyek))
        kovetkezo = (aktualis + 1) % len(rendezett)
        self.hely = rendezett[kovetkezo]["hely"]


def parkolas_kiertekeles(jegy, zona, most, is_green=False):
    dijak = PARKING_ZONES[zona]
    if is_green or (jegy and jegy["is_green"]):
        return "Díjmentes (zöld rendszám)", 0, "mentes"
    if not jegy or jegy["jegy_statusz"] == "Nincs jegy" or not jegy["lejarati_ido"]:
        return "Nincs jegy", dijak["birsag_hianyzo"], "hianyzo"

    try:
        lejarat = datetime.fromisoformat(jegy["lejarati_ido"])
    except ValueError:
        return "Érvénytelen lejárati adat", dijak["birsag_hianyzo"], "hianyzo"
    ellenorzes_ideje = most.astimezone(lejarat.tzinfo) if lejarat.tzinfo else most
    if jegy["zona"] != zona:
        return "Másik zónára váltott jegy", dijak["birsag_lejart"], "lejart"
    if lejarat <= ellenorzes_ideje:
        return "Lejárt", dijak["birsag_lejart"], "lejart"
    return "Érvényes", 0, "ervenyes"


def _naplosor(most, zona, hely, rendszam, tipus, zold, allapot, birsag):
    return {
        "idobelyeg": most.isoformat(sep=" ", timespec="seconds"),
        "zona": zona,
        "parkolohely_id": hely,
        "rendszam": rendszam or "",
        "jarmu_tipusa": tipus or "Ismeretlen",
        "zold_rendszam": "Igen" if zold else "Nem",
        "dontes": allapot,
        "birsag_osszeg": birsag,
    }


def osszes_auto_ellenorzese():
    most = datetime.now()
    naplo, eredmenyek = [], []
    for jegy in get_all_tickets():
        zona = jegy["zona"]
        allapot, birsag, kategoria = parkolas_kiertekeles(jegy, zona, most)
        naplo.append(_naplosor(
            most, zona, jegy["hely"], jegy["rendszam"], jegy["jarmu_tipus"], jegy["is_green"], allapot, birsag,
        ))
        eredmenyek.append({
            "Parkolóhely": jegy["hely"],
            "Zóna": zona,
            "Rendszám": jegy["rendszam"] or "Nem olvasható",
            "Járműtípus": jegy["jarmu_tipus"],
            "Zöld rendszám": "Igen" if jegy["is_green"] else "Nem",
            "Jegy állapota": allapot,
            "Lejárat": jegy["lejarati_ido"],
            "Bírság (Ft)": birsag,
            "kategoria": kategoria,
        })

    save_patrol_log(naplo)
    return eredmenyek


def kamera_ellenorzes(ai, pozicio):
    most = datetime.now()
    zona = pozicio["zona"]
    rendszam = normalize_plate(ai["plate"])
    jegy = None
    if rendszam:
        jegy = next(
            (sor for sor in get_all_tickets() if normalize_plate(sor["rendszam"]) == rendszam),
            None,
        )
    zold = ai["is_green"] or bool(jegy and jegy["is_green"])
    if rendszam:
        allapot, birsag, _ = parkolas_kiertekeles(jegy, zona, most, zold)
    else:
        allapot, birsag = "Nem olvasható rendszám. Kézi ellenőrzés szükséges.", 0
    save_patrol_log([_naplosor(
        most, zona, pozicio["hely"], ai["plate"], ai["vehicle_type"], zold, allapot, birsag,
    )])
    return allapot, birsag
