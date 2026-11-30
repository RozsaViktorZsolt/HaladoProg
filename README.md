
# Kecskeméti autonóm parkolóellenőrzés

Haladó Programozás beadandó, Rózsa Viktor Zsolt (BKN5NQ), Jónás Péter (UL3T7C)

A Streamlit alkalmazás járműfotókat ellenőriz, parkolójegyeket kezel, és térképen jeleníti meg a járművek helyét. A díjak és bírságok a beadandó szimulációs szabályai.

## Telepítés

A projekt gyökérmappájában, Python 3.12 környezetben futtasd a következő parancsokat.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
~~~

A helyi alkalmazás a [localhost:8501](http://localhost:8501) címen érhető el. A YOLOv8n, a MobileNetV2 és az EasyOCR első betöltéséhez internetkapcsolat kell. A térképcsempéket a böngésző tölti be az OpenStreetMap szolgáltatásából.

## Adatbázis és képimport

Indításkor a gyökérmappában található JPG, JPEG, PNG és WebP fájlok átkerülnek a `kepek` mappába. Névütközéskor a fájlnév számozott utótagot kap. Az alkalmazás a `parkolo_jegyek.csv` első létrehozásakor és az alapadatbázis újrakeverésekor feldolgozza a képmappa összes támogatott képét.

Az induló adatbázishoz legalább hat kép kell, köztük legalább három normál és egy zöld rendszámúnak felismert járművel. A rendszer véletlenszerűen osztja el a járműveket az A és B zóna között, mindkét zónába legalább hármat helyezve. A normál rendszámú járművek között legalább egy érvényes, egy lejárt és egy hiányzó jegyállapot szerepel. A zöld rendszámú járművek díjmentes státuszt kapnak. Mindkét zóna első öt helyének rögzített GPS-koordinátája van, a további helyek koordinátáit determinisztikus rácseltolás adja.

Az utólagos importnál kiválasztható a célzóna. Az új normál rendszámú jármű jegy nélkül kerül a nyilvántartásba, a zöld rendszámú díjmentes. Az import a normalizált rendszám alapján kihagyja a már nyilvántartott járműveket, az olvashatatlan új rendszámokat pedig jelzi.

## Felület

- **Képalapú ellenőrzés**. Válassz zónát, majd tölts fel egy járműfotót, vagy válassz mintaképet a `kepek` mappából. Kézzel javíthatod a rendszámot és a zöld jelölést, majd újraértékelheted a döntést. Nyilvántartott rendszámnál a tárolt zöld jelölés érvényes. Egy munkameneten belül a rendszer képenként és zónánként egyszer naplózza az automatikus értékelést, a kézi újraértékeléseket pedig külön rögzíti. A nyers OCR-szöveg lenyitható.
- **Flottaellenőrzés**. Egy futásban értékeli az összes nyilvántartott járművet, megjeleníti az összesítést, és rögzíti a döntéseket a naplóban.
- **Jegyváltás és nyilvántartás**. Jegyet rögzíthetsz és újíthatsz meg, lejárt jegyet szimulálhatsz, új fotókat olvashatsz be, vagy törölhetsz egy kiválasztott járművet.
- **Zónatérkép (Kecskemét)**. A zónakörök és az autóikonok a nyilvántartott helyeket mutatják. Az ikonra kattintva megnyílnak a jármű adatai. A lila jelölés másik zónára váltott jegyet jelent.
- **Járőrözési napló**. A CSV-letöltés az éppen kiválasztott zónaszűrést követi. Az ürítés külön megerősítést igényel.

| Zóna | Óradíj | Lejárt jegy | Hiányzó jegy |
|---|---:|---:|---:|
| A | 600 Ft | 10 000 Ft | 18 000 Ft |
| B | 300 Ft | 5 000 Ft | 9 000 Ft |

Zöld rendszám esetén a rendszer 0 Ft bírságot alkalmaz. Az olvashatatlan normál rendszám kézi ellenőrzést igényel.

## Modulok

| Fájl | Szerep |
|---|---|
| ai_pipeline.py | Képdekódolás, járműdetektálás, kategorizálás, rendszámfelismerés és zöld tábla azonosítása |
| database.py | CSV-tárolás, induló adatok, helyfoglalás és képimport |
| robot_logic.py | Tarifák, az egyedi és flottaszintű ellenőrzés szabályai, naplóbejegyzések |
| app.py | Streamlit felület, feltöltés, adatbázisnézet és Folium-térkép |

A két CSV helyben keletkezik. A járőrnapló ürítése a jegynyilvántartást nem érinti.
