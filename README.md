# Autonóm parkolóellenőrzés Kecskeméten

Haladó Programozás beadandó, 5. félév. Készítette Rózsa Viktor Zsolt.

A Streamlit alkalmazás kameraképről azonosítja a járművet, rendszám alapján ellenőrzi a parkolójegyet, és helyenként naplózza a döntést. A jegyek kézzel rögzíthetők. A térképen a nyilvántartott járművek és a járőrrobot pozíciója látható. A megjelenített díjak és bírságok a beadandó szimulációs szabályai.

## Telepítés és indítás

A parancsokat a projekt gyökérmappájában, Python 3.12 környezetben futtasd.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Az alkalmazás címe [http://localhost:8501](http://localhost:8501). Az első képfeldolgozáshoz internetkapcsolat kell a YOLOv8n, a MobileNetV2 és az EasyOCR modellfájljainak letöltéséhez. Az OpenStreetMap térképcsempék a böngészőben töltődnek be.

## Induló adatok

Az alkalmazás az első indításkor ABC-sorrendben feldolgozza az öt mellékelt képet. A jegyek érvényességi ideje a sikeres feldolgozás időpontjához viszonyul. A képeken olvasható rendszám kerül a nyilvántartásba. Ha az OCR nem tud rendszámot azonosítani, az induló sor üres rendszámmezővel jelenik meg.

| Kép | Hely | Szélesség | Hosszúság | Induló jegy |
|---|---|---:|---:|---|
| `auto.jpg` | A1 | 46.9073 | 19.6917 | Érvényes, +2 óra |
| `brumm.jpg` | A2 | 46.9068 | 19.6925 | Zöld rendszámnál díjmentes, egyébként +3 óra |
| `kocs.jpg` | A3 | 46.9078 | 19.6908 | Nincs jegy, 0 Ft fizetett díj |
| `zoldrendszam.png` | B1 | 46.9125 | 19.6980 | Lejárt, −1 óra |
| `zoldrendszam2.png` | B2 | 46.9020 | 19.6850 | Érvényes, +2 óra |

A jegy állapotát és a rendszám színét külön mező tárolja. Ellenőrzéskor a zöld rendszám mentessége elsőbbséget élvez a jegy állapotával szemben.

## Használat

- **Rendszam Ellenorzes (Kamera)**. A járőr aktuális parkolóhelyén kamerával vagy feltöltött képpel ellenőrizhetsz egy járművet. Az **Összes rögzített jármű ellenőrzése** gomb közös időpontban értékeli az adatbázis összes sorát, képfeldolgozás nélkül. Az eredmények táblázatban jelennek meg, és bekerülnek a naplóba.
- **Jegyvaltas es Uj Jarmu**. Add meg a rendszámot, a zónát, az időtartamot és a járműtípust. Utólagos képimporthoz másold a JPG, JPEG, PNG vagy WebP fájlokat a `kepek/` mappába, válassz zónát, és kattints az **Új képek beolvasása** gombra. A felismert új rendszámokat a rendszer jegy nélkül rögzíti, a zöld rendszámúakat díjmentesként. A korábban rögzített rendszámokat az import átugorja.
- **Zonaterkep (Kecskemet)**. Az autóikonra kattintva látható a rendszám, a járműtípus, a zóna, a parkolóhely és az ellenőrzéskori jegyállapot. A robotot kék kör jelöli. A járőr az oldalsávban léptethető.
- **Jarorozesi Naplo**. Megmutatja a kamera és a teljes lista ellenőrzéseit. A napló zónánként szűrhető.

Az új jármű a választott zóna következő szabad helyét kapja. A koordináta az adott helyhez tartozik, azonos zónában történő jegymegújításkor megmarad. Az első öt hely koordinátái zónánként rögzítettek. A további szimulált helyeket a rendszer állandó koordinátarácsból osztja ki.

| Zóna | Óradíj | Lejárt jegy | Hiányzó jegy |
|---|---:|---:|---:|
| A | 600 Ft | 10 000 Ft | 18 000 Ft |
| B | 300 Ft | 5 000 Ft | 9 000 Ft |

Zöld rendszám esetén mindkét zónában 0 Ft a parkolási díj és a bírság.

## Felépítés és tárolás

| Fájl | Szerep |
|---|---|
| `ai_pipeline.py` | Járműdetektálás YOLOv8n-nel, járműtípus-becslés MobileNetV2-vel, rendszámfelismerés EasyOCR-rel és színvizsgálat OpenCV-vel |
| `database.py` | Induló adatok, jegyek, helyfoglalás, képimport és CSV-tárolás |
| `robot_logic.py` | Járőrpozíció, jegykiértékelés és naplóbejegyzések előállítása |
| `app.py` | Streamlit felület és Folium-térkép |

A `parkolo_jegyek.csv` a parkolóhelyet, a zónát, a GPS-koordinátákat, a rendszámot, a járműtípust, a zöld rendszám jelölését, a jegy állapotát, az időpontokat és a fizetett összeget tárolja. A `robot_jarorat_log.csv` minden ellenőrzéshez külön sort tartalmaz. A két CSV helyben keletkezik.
