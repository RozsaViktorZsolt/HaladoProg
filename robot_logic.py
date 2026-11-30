
from datetime import datetime

from database import append_log, get_all_tickets, get_ticket_by_plate, normalize_plate


ZONE_RULES = {
    "A": {"nev": "A Zona (Belvaros)", "oradij": 600, "birsag_lejart": 10000, "birsag_hianyzo": 18000},
    "B": {"nev": "B Zona (Kulvaros)", "oradij": 300, "birsag_lejart": 5000, "birsag_hianyzo": 9000},
}


def ticket_price(zone, duration_hours, is_green):
    return 0 if is_green else ZONE_RULES[zone]["oradij"] * abs(duration_hours)


def _jegy_dontes(jegy, rendszam, zold, zona, most):
    tarifak = ZONE_RULES[zona]
    if zold:
        return "OK", "Díjmentes", "Környezetkímélő mentesség", 0
    if not normalize_plate(rendszam):
        return "UNREADABLE", "Nem olvasható", "Kézi ellenőrzés szükséges.", 0
    if not jegy or jegy["jegy_statusz"] == "Nincs jegy" or jegy["lejarati_ido"] in ("", "-"):
        return "MISSING", "Nincs jegy", "A járműhöz nincs parkolójegy.", tarifak["birsag_hianyzo"]

    try:
        lejarat = datetime.fromisoformat(jegy["lejarati_ido"])
    except ValueError:
        return "MISSING", "Hiányzó jegy", "A jegy lejárati adata érvénytelen.", tarifak["birsag_hianyzo"]
    ellenorzes = most.astimezone(lejarat.tzinfo) if lejarat.tzinfo else most
    if lejarat <= ellenorzes:
        return "EXPIRED", "Lejárt jegy", "A jegy érvényességi ideje lejárt.", tarifak["birsag_lejart"]
    if jegy["zona"] != zona:
        return "WRONG_ZONE", "Másik zónára váltott jegy", "A jegy csak a vásárlás zónájában használható.", tarifak["birsag_lejart"]
    return "OK", "Érvényes jegy", "A parkolójegy érvényes.", 0


def _dontes(jegy, plate, vehicle_type, is_green, zone, spot, most):
    zold = bool(jegy["is_green"]) if jegy is not None else bool(is_green)
    kod, cimke, indok, birsag = _jegy_dontes(jegy, plate, zold, zone, most)
    hely = jegy["hely"] if (not spot or spot == "-") and jegy and jegy["zona"] == zone else spot or "-"
    return {
        "status_code": kod,
        "status_label": cimke,
        "fine_amount": birsag,
        "reason": indok,
        "zone_name": ZONE_RULES[zone]["nev"],
        "zone": zone,
        "plate": jegy["rendszam"] if jegy else plate or "Nem olvasható",
        "vehicle_type": vehicle_type,
        "is_green": zold,
        "spot": hely,
        "expires_at": (jegy["lejarati_ido"] or "-") if jegy else "-",
    }


def _naplosor(dontes, most):
    return {
        "idobelyeg": most.isoformat(sep=" ", timespec="seconds"),
        "zona": dontes["zone"],
        "parkolohely_id": dontes["spot"],
        "rendszam": dontes["plate"],
        "jarmu_tipusa": dontes["vehicle_type"],
        "zold_rendszam": "Igen" if dontes["is_green"] else "Nem",
        "dontes": dontes["status_label"],
        "birsag_osszeg": dontes["fine_amount"],
    }


class ParkingRobot:
    def evaluate_single(self, plate, vehicle_type, is_green, zone, spot="-", write_log=True):
        if zone not in ZONE_RULES:
            raise ValueError("Ismeretlen parkolási zóna.")
        most = datetime.now()
        jegy = get_ticket_by_plate(plate)
        dontes = _dontes(jegy, plate, vehicle_type, is_green, zone, spot, most)
        if write_log:
            append_log(_naplosor(dontes, most))
        return dontes

    def evaluate_ticket(self, jegy, most):
        return _dontes(
            jegy, jegy["rendszam"], jegy["jarmu_tipus"], jegy["is_green"], jegy["zona"], jegy["hely"], most,
        )

    def audit_entire_fleet(self):
        most = datetime.now()
        eredmenyek = [self.evaluate_ticket(jegy, most) for jegy in get_all_tickets()]
        append_log([_naplosor(dontes, most) for dontes in eredmenyek])
        return eredmenyek, {
            "checked": len(eredmenyek),
            "regular": sum(sor["status_code"] == "OK" for sor in eredmenyek),
            "fined": sum(sor["fine_amount"] > 0 for sor in eredmenyek),
            "total_fines": sum(sor["fine_amount"] for sor in eredmenyek),
        }
