
import io
import re
from functools import cache
from threading import Lock

import cv2
import easyocr
import numpy as np
import torch
from PIL import Image, ImageOps
from torchvision.models import MobileNet_V2_Weights, mobilenet_v2
from ultralytics import YOLO


JARMU_OSZTALYOK = {2: "Személyautó", 3: "Motorkerékpár", 5: "Busz", 7: "Teherautó"}
AUTO_KATEGORIAK = {
    "sports car": "Sportautó",
    "racer": "Versenyautó",
    "convertible": "Kabrió",
    "minivan": "Kisbusz",
    "pickup": "Pickup",
    "jeep": "Terepjáró",
    "limousine": "Limuzin",
    "cab": "Taxi",
    "ambulance": "Mentőautó",
    "beach wagon": "Kombi",
    "police van": "Rendőrautó",
}
OCR_KARAKTEREK = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"
BETU_CSERE = str.maketrans("015268", "OISZGB")
SZAM_CSERE = str.maketrans("OISZGBQD", "01526800")
ZOLD_ALSO = np.array([33, 32, 45], dtype=np.uint8)
ZOLD_FELSO = np.array([88, 255, 255], dtype=np.uint8)
_AI_ZAR = Lock()


@cache
def _betolt_yolo():
    return YOLO("yolov8n.pt")


@cache
def _betolt_mobilenet():
    weights = MobileNet_V2_Weights.IMAGENET1K_V1
    return mobilenet_v2(weights=weights).eval(), weights.transforms(), weights.meta["categories"]


@cache
def _betolt_easyocr():
    return easyocr.Reader(["hu", "en"], gpu=torch.cuda.is_available(), verbose=False)


@cache
def _betolt_latin_alap():
    return easyocr.Reader(["en"], gpu=torch.cuda.is_available(), detector=False, verbose=False)


def _jarmu_kivagasa(kep):
    bgr = cv2.cvtColor(np.asarray(kep), cv2.COLOR_RGB2BGR)
    boxes = _betolt_yolo().predict(bgr, classes=list(JARMU_OSZTALYOK), verbose=False)[0].boxes
    if not len(boxes):
        return None, None

    kep_kozepe = np.array(kep.size) / 2

    def pontszam(box):
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        terulet = (x2 - x1) * (y2 - y1)
        tavolsag = np.linalg.norm((np.array([(x1 + x2) / 2, (y1 + y2) / 2]) - kep_kozepe) / kep_kozepe)
        return float(box.conf[0]) * terulet / (1 + tavolsag)

    box = max(boxes, key=pontszam)
    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
    if x2 <= x1 or y2 <= y1:
        return None, None
    return kep.crop((x1, y1, x2, y2)), int(box.cls[0])


def _jarmu_tipus(kep, osztaly):
    if osztaly != 2:
        return JARMU_OSZTALYOK.get(osztaly, "Ismeretlen")
    model, transform, categories = _betolt_mobilenet()
    with torch.inference_mode():
        valoszinuseg, index = model(transform(kep).unsqueeze(0))[0].softmax(0).max(dim=0)
    if float(valoszinuseg) >= 0.45:
        return AUTO_KATEGORIAK.get(categories[int(index)], JARMU_OSZTALYOK[osztaly])
    return JARMU_OSZTALYOK[osztaly]


def _rendszam_formatum(nyers):
    szoveg = re.sub(r"[^A-Z0-9]", "", nyers.upper())
    lehetosegek = [(szoveg, 0)]
    if szoveg.startswith("H"):
        lehetosegek.append((szoveg[1:], 1))

    talalatok = []
    for jelolt, levagas in lehetosegek:
        for betuk, szamok in ((4, 3), (3, 3), (4, 2)):
            if len(jelolt) != betuk + szamok:
                continue
            elso = jelolt[:betuk].translate(BETU_CSERE)
            utolso = jelolt[betuk:].translate(SZAM_CSERE)
            if elso.isalpha() and utolso.isdigit():
                javitasok = sum(a != b for a, b in zip(jelolt, elso + utolso))
                tagok = (elso[:2], elso[2:], utolso) if (betuk, szamok) == (4, 3) else (elso, utolso)
                talalatok.append((5 - javitasok - levagas, "-".join(tagok)))

    return max(talalatok, default=(0, ""))


def _ocr_sorok(eredmenyek):
    elemek = []
    for pontok, szoveg, bizalom in eredmenyek:
        x_min, y_min = np.floor(np.min(pontok, axis=0)).astype(int)
        x_max, y_max = np.ceil(np.max(pontok, axis=0)).astype(int)
        elemek.append((x_min, y_min, x_max, y_max, szoveg, bizalom))

    elemek.sort()
    for i, (x1, y1, x2, y2, szoveg, bizalom) in enumerate(elemek):
        yield (x1, y1, x2, y2), szoveg, bizalom
        jobb = x2
        for bal, fent, jobb_kov, lent, darab, darab_bizalom in elemek[i + 1:]:
            magassag = max(y2 - y1, lent - fent)
            res = bal - jobb
            if res > magassag * 1.3:
                break
            if res < -magassag * 0.3 or abs((y1 + y2) - (fent + lent)) > magassag:
                continue
            jobb = jobb_kov
            szoveg += darab
            bizalom = min(bizalom, darab_bizalom)
            yield (x1, min(y1, fent), jobb, max(y2, lent)), szoveg, bizalom


def _zold_maszk(kep):
    return cv2.inRange(cv2.cvtColor(kep, cv2.COLOR_RGB2HSV), ZOLD_ALSO, ZOLD_FELSO)


def _ocr_kep(kep):
    szurke = cv2.cvtColor(kep, cv2.COLOR_RGB2GRAY)
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(szurke)


def _tabla_kivagas(kep, kozep, szelesseg, magassag, szog):
    w = round(52 * szelesseg / magassag)
    irany = np.array([np.cos(np.deg2rad(szog)), np.sin(np.deg2rad(szog))])
    vizszintes = irany * szelesseg * 0.52
    fuggoleges = np.array([-irany[1], irany[0]]) * magassag * 0.53
    forras = np.float32([
        kozep - vizszintes - fuggoleges, kozep + vizszintes - fuggoleges,
        kozep + vizszintes + fuggoleges, kozep - vizszintes + fuggoleges,
    ])
    cel = np.float32([(0, 0), (w - 1, 0), (w - 1, 51), (0, 51)])
    matrix = cv2.getPerspectiveTransform(forras, cel)
    return cv2.warpPerspective(kep, matrix, (w, 52), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _tabla_jeloltek(kep):
    hsv = cv2.cvtColor(kep, cv2.COLOR_RGB2HSV)
    zold = _zold_maszk(kep)
    szurke = cv2.cvtColor(kep, cv2.COLOR_RGB2GRAY)
    kernel = np.ones((3, max(3, kep.shape[1] // 75)), np.uint8)
    jeloltek = []
    for maszk, is_green in (
        (zold, True),
        (np.uint8((szurke > 125) & (hsv[:, :, 1] < 110)) * 255, False),
        (np.uint8((szurke > 175) & (hsv[:, :, 1] < 110)) * 255, False),
    ):
        zart = cv2.morphologyEx(maszk, cv2.MORPH_CLOSE, kernel)
        konturok, _ = cv2.findContours(zart, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for kontur in konturok:
            kozep, (w, h), szog = cv2.minAreaRect(kontur)
            if h > w:
                w, h, szog = h, w, szog + 90
            szog = (szog + 90) % 180 - 90
            if h < 6 or not 2.4 <= w / h <= 6.8 or abs(szog) > 35:
                continue
            terulet = w * h
            kitoltes = cv2.contourArea(kontur) / terulet
            if 0.002 <= terulet / szurke.size <= 0.10 and kitoltes >= 0.55:
                pont = kitoltes - 0.12 * abs(w / h - 4.2)
                jeloltek.append((pont, kozep, w, h, szog, is_green))

    kivalasztott = []
    for _, kozep, w, h, szog, is_green in sorted(jeloltek, reverse=True):
        if any(np.linalg.norm(np.subtract(kozep, masik)) < h * 0.65 for masik in kivalasztott):
            continue
        kivalasztott.append(kozep)
        yield _tabla_kivagas(kep, np.array(kozep), w, h, szog), is_green, szog
        if len(kivalasztott) == 5:
            break


def _tabla_ocr(reader, kep):
    h, w = kep.shape
    return reader.recognize(kep, horizontal_list=[[0, w, 0, h]], free_list=[], allowlist=OCR_KARAKTEREK)


def _keret_nelkul(kep, bal_arany):
    w = kep.shape[1]
    belso = kep[4:-4, round(w * bal_arany):round(w * 0.94)]
    return cv2.copyMakeBorder(belso, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=215)


def _rendszam_felismeres(kep):
    also_y = round(kep.shape[0] * 0.4)
    also_resz = kep[also_y:]

    nyers_szovegek = []
    legjobb = (0, 0.0, "", False)
    reader = _betolt_easyocr()
    for tabla, szines_jelolt, szog in _tabla_jeloltek(also_resz):
        szurke = cv2.cvtColor(tabla, cv2.COLOR_RGB2GRAY)
        zold = bool(szines_jelolt and np.mean(_zold_maszk(tabla) > 0) > 0.30)
        valtozatok = [
            (reader, szurke),
            (reader, cv2.normalize(szurke, None, 0, 255, cv2.NORM_MINMAX)),
        ]
        if not zold and abs(szog) > 8:
            valtozatok.append((reader, _keret_nelkul(szurke, 0.15)))
        if zold:
            binaris = cv2.adaptiveThreshold(szurke, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 17, 7)
            valtozatok.append((_betolt_latin_alap(), _keret_nelkul(binaris, 0.04)))
        for felismero, kepvaltozat in valtozatok:
            for _, szoveg, bizalom in _tabla_ocr(felismero, kepvaltozat):
                nyers_szovegek.append(szoveg)
                pont, rendszam = _rendszam_formatum(szoveg)
                if pont >= 3 and bizalom >= 0.18 and (pont, bizalom) > legjobb[:2]:
                    legjobb = (pont, bizalom, rendszam, zold)
        if legjobb[0] == 5 and legjobb[1] >= 0.65:
            return legjobb[2], legjobb[3], " ".join(dict.fromkeys(nyers_szovegek))

    for y, kivagas in ((also_y, also_resz), (0, kep)):
        faktor = min(3.0, max(1.0, 1000 / kivagas.shape[1]))
        nagyitott = cv2.resize(kivagas, None, fx=faktor, fy=faktor, interpolation=cv2.INTER_CUBIC)
        for valtozat in (_ocr_kep(nagyitott), nagyitott):
            eredmenyek = reader.readtext(valtozat, width_ths=1.2, allowlist=OCR_KARAKTEREK)
            nyers_szovegek.extend(szoveg for _, szoveg, _ in eredmenyek)
            for (x1, y1, x2, y2), szoveg, bizalom in _ocr_sorok(eredmenyek):
                pont, rendszam = _rendszam_formatum(szoveg)
                if pont < 3 or (pont, bizalom) <= legjobb[:2]:
                    continue
                bal = max(0, round(x1 / faktor))
                fent = max(0, y + round(y1 / faktor))
                jobb = round(x2 / faktor)
                lent = y + round(y2 / faktor)
                tabla = kep[fent:lent, bal:jobb]
                zold = bool(tabla.size and np.mean(_zold_maszk(tabla) > 0) > 0.30)
                legjobb = (pont, bizalom, rendszam, zold)
            if legjobb[0] == 5 and legjobb[1] >= 0.65:
                return legjobb[2], legjobb[3], " ".join(dict.fromkeys(nyers_szovegek))

    return legjobb[2] or None, legjobb[3], " ".join(dict.fromkeys(nyers_szovegek))


def analyze_vehicle_image(image_bytes):
    with Image.open(io.BytesIO(image_bytes)) as source:
        kep = ImageOps.exif_transpose(source).convert("RGB")

    with _AI_ZAR:
        jarmu, osztaly = _jarmu_kivagasa(kep)
        rendszam, zold, nyers = _rendszam_felismeres(np.asarray(jarmu if jarmu is not None else kep))
        if jarmu is None and rendszam:
            jarmu = kep
        tipus = _jarmu_tipus(jarmu, osztaly) if jarmu is not None else None

    return {
        "car_crop": jarmu,
        "vehicle_type": tipus,
        "plate": rendszam,
        "is_green": zold,
        "raw_ocr": nyers,
    }
