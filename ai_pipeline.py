
import re
from math import ceil, floor
from pathlib import Path
from threading import Lock

import cv2
import easyocr
import numpy as np
import streamlit as st
import torch
from PIL import Image
from torchvision.models import MobileNet_V2_Weights, mobilenet_v2
from ultralytics import YOLO


JARMU_OSZTALYOK = {2: "Személyautó", 3: "Motorkerékpár", 5: "Autóbusz", 7: "Teherautó"}
IMAGENET_KATEGORIAK = {
    "sports car": "Személyautó", "racer": "Személyautó", "convertible": "Személyautó",
    "beach wagon": "Személyautó", "limousine": "Személyautó", "cab": "Személyautó",
    "jeep": "Személyautó", "grille": "Személyautó", "car wheel": "Személyautó",
    "minivan": "Furgon", "minibus": "Furgon", "ambulance": "Furgon", "police van": "Furgon",
    "pickup": "Személyautó", "tow truck": "Teherautó", "moving van": "Teherautó",
    "garbage truck": "Teherautó", "trailer truck": "Teherautó", "fire engine": "Teherautó",
    "school bus": "Autóbusz", "trolleybus": "Autóbusz",
    "moped": "Motorkerékpár", "motor scooter": "Motorkerékpár",
}
OCR_KARAKTEREK = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"
BETU_CSERE = str.maketrans("0124568", "OIZASGB")
SZAM_CSERE = str.maketrans("ODQILZASGB", "0001124568")
ZOLD_ALSO = (35, 45, 40)
ZOLD_FELSO = (85, 255, 255)
_AI_ZAR = Lock()


@st.cache_resource(show_spinner=False)
def _betolt_yolo():
    return YOLO("yolov8n.pt")


@st.cache_resource(show_spinner=False)
def _betolt_mobilenet():
    weights = MobileNet_V2_Weights.DEFAULT
    return mobilenet_v2(weights=weights).eval(), weights.transforms(), weights.meta["categories"]


@st.cache_resource(show_spinner=False)
def _betolt_easyocr():
    return easyocr.Reader(["en"], gpu=torch.cuda.is_available(), verbose=False)


def _dekodol(image_source):
    if isinstance(image_source, str):
        image_source = Path(image_source).read_bytes()
    if not isinstance(image_source, bytes) or not image_source:
        raise ValueError("Adj meg egy képfájl-elérési utat vagy nem üres bájtsorozatot.")
    try:
        kep = cv2.imdecode(np.frombuffer(image_source, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as hiba:
        raise ValueError("A kép nem dekódolható.") from hiba
    if kep is None:
        raise ValueError("A kép nem dekódolható.")
    return kep


def _jarmu_kivagasa(kep):
    h, w = kep.shape[:2]
    eredmeny = _betolt_yolo().predict(kep, classes=list(JARMU_OSZTALYOK), verbose=False)[0]
    jeloltek = []
    for box in eredmeny.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        x1, y1 = max(0, floor(x1)), max(0, floor(y1))
        x2, y2 = min(w, ceil(x2)), min(h, ceil(y2))
        if x2 > x1 and y2 > y1:
            jeloltek.append(((x2 - x1) * (y2 - y1), x1, y1, x2, y2, int(box.cls[0])))
    if not jeloltek:
        return kep, None
    _, x1, y1, x2, y2, osztaly = max(jeloltek, key=lambda jelolt: jelolt[0])
    return kep[y1:y2, x1:x2], osztaly


def _jarmu_tipus(rgb, osztaly):
    model, transform, categories = _betolt_mobilenet()
    with torch.inference_mode():
        bizalom, index = model(transform(Image.fromarray(rgb)).unsqueeze(0))[0].softmax(0).max(dim=0)
    kategorianev = IMAGENET_KATEGORIAK.get(categories[int(index)])
    if kategorianev == "Személyautó" or (kategorianev and float(bizalom) >= 0.25):
        return kategorianev
    if kategorianev == "Furgon" and osztaly in (2, 7):
        return "Személyautó"
    return JARMU_OSZTALYOK.get(osztaly, "Személyautó")


def _rendszam_formatum(szoveg):
    nagybetus = szoveg.upper()
    tiszta = re.sub(r"[^A-Z0-9]", "", nagybetus)
    if tiszta.startswith("H"):
        if len(tiszta) == 8:
            tiszta = tiszta[1:]
        elif len(tiszta) == 7:
            regi_betuk = tiszta[1:4].translate(BETU_CSERE)
            regi_szamok = tiszta[4:].translate(SZAM_CSERE)
            uj_tagolas = re.fullmatch(r"\s*[A-Z0-9]{2}-[A-Z0-9]{2}-[A-Z0-9]{3}\s*", nagybetus)
            if regi_betuk.isalpha() and regi_szamok.isdigit() and not uj_tagolas:
                tiszta = tiszta[1:]
    betuk_szama = {6: 3, 7: 4}.get(len(tiszta))
    if not betuk_szama:
        return 0, ""
    betuk = tiszta[:betuk_szama].translate(BETU_CSERE)
    szamok = tiszta[betuk_szama:].translate(SZAM_CSERE)
    if not (betuk.isalpha() and szamok.isdigit()):
        return 0, ""
    javitasok = sum(a != b for a, b in zip(tiszta, betuk + szamok))
    rendszam = f"{betuk}-{szamok}" if betuk_szama == 3 else f"{betuk[:2]}-{betuk[2:]}-{szamok}"
    return 5 - javitasok, rendszam


def _zold_maszk(kep):
    return cv2.inRange(cv2.cvtColor(kep, cv2.COLOR_BGR2HSV), ZOLD_ALSO, ZOLD_FELSO)


def _tabla_jeloltek(maszk):
    kernel = np.ones((3, max(3, maszk.shape[1] // 95)), np.uint8)
    zart = cv2.morphologyEx(maszk, cv2.MORPH_CLOSE, kernel)
    konturok, _ = cv2.findContours(zart, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    jeloltek = []
    for kontur in konturok:
        kozep, (w, h), szog = cv2.minAreaRect(kontur)
        if h > w:
            w, h, szog = h, w, szog + 90
        szog = (szog + 90) % 180 - 90
        if h < 5 or not 2.0 <= w / h <= 6.5 or abs(szog) > 30:
            continue
        kitoltes = cv2.contourArea(kontur) / (w * h)
        if 0.002 <= w * h / maszk.size <= 0.10 and kitoltes >= 0.60:
            pont = kitoltes - 0.10 * abs(w / h - 4.0)
            jeloltek.append((pont, cv2.boundingRect(kontur), kozep, w, h, szog))
    return sorted(jeloltek, reverse=True)


def _zold_tabla(kep, doboz):
    x, y, w, h = doboz
    dx, dy = round(w * 0.20), round(h * 0.30)
    kivagas = kep[max(0, y - dy):y + h + dy, max(0, x - dx):x + w + dx]
    szegely = cv2.copyMakeBorder(kivagas, 25, 25, 25, 25, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    return cv2.resize(szegely, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)


def _zold_jeloltek(kep):
    return [
        jelolt for jelolt in _tabla_jeloltek(_zold_maszk(kep))
        if jelolt[0] >= 0.57 and jelolt[1][1] > 0
    ][:2]


def _egyenes_tabla(kep, kozep, w, h, szog):
    szelesseg = max(1, round(52 * w / h))
    irany = np.array([np.cos(np.deg2rad(szog)), np.sin(np.deg2rad(szog))])
    x = irany * w * 0.52
    y = np.array([-irany[1], irany[0]]) * h * 0.53
    kozep = np.array(kozep)
    forras = np.float32([kozep - x - y, kozep + x - y, kozep + x + y, kozep - x + y])
    cel = np.float32([(0, 0), (szelesseg - 1, 0), (szelesseg - 1, 51), (0, 51)])
    matrix = cv2.getPerspectiveTransform(forras, cel)
    return cv2.warpPerspective(kep, matrix, (szelesseg, 52), flags=cv2.INTER_CUBIC)


def _doboz_zold(maszk, doboz):
    magassag, szelesseg = maszk.shape
    poligon = np.rint(doboz).astype(np.int32)
    bal, fent = np.maximum(poligon.min(axis=0), 0)
    jobb, lent = np.minimum(poligon.max(axis=0) + 1, (szelesseg, magassag))
    if jobb <= bal or lent <= fent:
        return False
    terulet = np.zeros((lent - fent, jobb - bal), dtype=np.uint8)
    cv2.fillPoly(terulet, [poligon - (bal, fent)], 1)
    pixelek = maszk[fent:lent, bal:jobb][terulet != 0]
    return bool(pixelek.size and np.mean(pixelek != 0) > 0.15)


def _rendszam_felismeres(kep, eredeti):
    reader = _betolt_easyocr()
    kontrasztjavito = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    also_60 = kep[int(kep.shape[0] * 0.40):]
    also_fel = kep[kep.shape[0] // 2:]
    also_eredeti = eredeti[int(eredeti.shape[0] * 0.40):]
    zold_forras = also_60
    zold_jeloltek = _zold_jeloltek(zold_forras)
    if not zold_jeloltek and eredeti is not kep:
        zold_forras = also_eredeti
        zold_jeloltek = _zold_jeloltek(zold_forras)
    nyers = []
    legjobb = (0, 0.0, "", False)

    def ocr(eredmenyek, maszk, zold=False, bonusz=0.0, keretes=False):
        nonlocal legjobb
        for doboz, szoveg, bizalom in eredmenyek:
            nyers.append(szoveg)
            szin = zold or (maszk is not None and _doboz_zold(maszk, doboz))
            tomor = re.sub(r"[^A-Z0-9]", "", szoveg.upper())
            if keretes:
                if re.fullmatch(r"[A-Z]{3}[0-9]{3}[1I]", tomor):
                    szoveg = tomor[:-1]
            if szin and re.fullmatch(r"I[A-Z]{3}[0-9]{3}", tomor):
                szoveg = tomor[1:]
            pont, rendszam = _rendszam_formatum(szoveg)
            if pont >= 3 and bizalom >= 0.10:
                jelolt = (pont, float(bizalom) + bonusz, rendszam, szin)
                if jelolt[:2] > legjobb[:2]:
                    legjobb = jelolt

    for _, doboz, *_ in zold_jeloltek:
        tabla = _zold_tabla(zold_forras, doboz)
        ocr(reader.readtext(tabla, width_ths=1.2, allowlist=OCR_KARAKTEREK), _zold_maszk(tabla), True, 0.05)

    maszk = _zold_maszk(also_fel)
    ocr(reader.readtext(also_fel, width_ths=1.2, allowlist=OCR_KARAKTEREK), maszk)
    if legjobb[0] < 5 or legjobb[1] < 0.65:
        kontraszt = kontrasztjavito.apply(cv2.cvtColor(also_fel, cv2.COLOR_BGR2GRAY))
        ocr(reader.readtext(kontraszt, width_ths=1.2, allowlist=OCR_KARAKTEREK), maszk)
    if legjobb[0] < 5 or legjobb[1] < 0.80:
        reszlet = cv2.resize(eredeti, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
        reszlet = reszlet[int(reszlet.shape[0] * 0.40):]
        kontraszt = kontrasztjavito.apply(cv2.cvtColor(reszlet, cv2.COLOR_BGR2GRAY))
        ocr(reader.readtext(kontraszt, width_ths=1.2, allowlist=OCR_KARAKTEREK), _zold_maszk(reszlet))

    if legjobb[0] < 5 or legjobb[1] < 0.65:
        szurke = cv2.cvtColor(also_eredeti, cv2.COLOR_BGR2GRAY)
        telitett = cv2.cvtColor(also_eredeti, cv2.COLOR_BGR2HSV)[:, :, 1]
        vilagos = np.uint8((szurke > 125) & (telitett < 110)) * 255
        szines = [(jelolt, True) for jelolt in _zold_jeloltek(also_eredeti)]
        feher = [(jelolt, False) for jelolt in _tabla_jeloltek(vilagos)[:3]]
        for (_, _, kozep, w, h, szog), zold in (*szines, *feher):
            tabla = _egyenes_tabla(szurke, kozep, w, h, szog)
            if zold:
                tabla = cv2.adaptiveThreshold(tabla, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 17, 7)
            ferde = abs(szog) > 8
            if ferde:
                tabla = kontrasztjavito.apply(tabla)
            bal = round(tabla.shape[1] * (0.15 if ferde else 0.04))
            jobb = round(tabla.shape[1] * (0.98 if ferde else 0.94))
            belso = tabla[4:-4, bal:jobb]
            keretes = cv2.copyMakeBorder(belso, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=215)
            ocr(reader.recognize(keretes, allowlist=OCR_KARAKTEREK), None, zold, 0.05, keretes=True)

    if not legjobb[2] and eredeti is not kep:
        szurke = cv2.cvtColor(also_60, cv2.COLOR_BGR2GRAY)
        telitett = cv2.cvtColor(also_60, cv2.COLOR_BGR2HSV)[:, :, 1]
        vilagos = np.uint8((szurke > 125) & (telitett < 110)) * 255
        for _, _, kozep, w, h, szog in _tabla_jeloltek(vilagos)[:3]:
            tabla = _egyenes_tabla(szurke, kozep, w, h, szog)
            szelesseg = tabla.shape[1]
            belso = tabla[4:-4, round(szelesseg * 0.12):round(szelesseg * 0.94)]
            keretes = cv2.copyMakeBorder(belso, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=215)
            ocr(reader.recognize(keretes, allowlist=OCR_KARAKTEREK), None, bonusz=0.05)

    rendszam = legjobb[2] or "Nem olvasható"
    zold = bool(legjobb[3])
    if not legjobb[2]:
        zold = bool(zold_jeloltek)
    return rendszam, zold, " ".join(dict.fromkeys(nyers))


def analyze_vehicle_image(image_source):
    kep = _dekodol(image_source)
    with _AI_ZAR:
        eredeti, osztaly = _jarmu_kivagasa(kep)
        jarmu = eredeti
        if jarmu.shape[1] < 800:
            jarmu = cv2.resize(jarmu, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(jarmu, cv2.COLOR_BGR2RGB)
        tipus = _jarmu_tipus(cv2.cvtColor(eredeti, cv2.COLOR_BGR2RGB), osztaly)
        rendszam, zold, nyers = _rendszam_felismeres(jarmu, eredeti)
    return {
        "car_crop": rgb, "vehicle_type": tipus, "plate_clean": rendszam,
        "is_green_detected": zold, "raw_ocr": nyers,
    }
