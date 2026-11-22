# Sprawozdanie — Laboratorium 2: Analiza danych przestrzennych
## Część A: GeoPandas — jakość powietrza (PM2.5) w Opolu

**Przedmiot:** Analiza danych przestrzennych
**Temat:** Wczytywanie, czyszczenie i wizualizacja danych przestrzennych w GeoPandas
**Dane wejściowe:** `pm25_sensors.csv`, `opole_districts.geojson`, `opole_schools.geojson`

---

## Cel ćwiczenia

Firma zewnętrzna dostarczyła plik CSV z odczytami PM2.5 z czujników rozmieszczonych w Opolu. Plik zawiera typowe błędy spotykane w danych "z terenu" (duplikaty, braki, zamienione współrzędne, kody błędów czujnika). Celem ćwiczenia jest:

1. Wczytanie i oczyszczenie danych tabelarycznych.
2. Przekształcenie ich w dane przestrzenne (`GeoDataFrame`).
3. Przygotowanie danych do odpowiedzi na pytania: *które dzielnice mają najgorsze powietrze?* i *jak wygląda sytuacja w pobliżu szkół?*

Kluczowa zasada przyjęta na początku ćwiczenia: **dane przestrzenne = zwykłe dane + geometria + układ współrzędnych (CRS)**, a każdy z tych trzech elementów może się zepsuć niezależnie od pozostałych.

---

## Krok 0. Przygotowanie środowiska

### 0.1. Struktura katalogów

Utworzono katalog roboczy projektu z podkatalogiem `dane/` zawierającym pliki od prowadzącego:

```
geoPandasProject/
└── dane/
    ├── pm25_sensors.csv
    ├── opole_districts.geojson
    ├── opole_schools.geojson
    ├── S2_L2A_2026-10-06_B04.tiff
    └── S2_L2A_2026-10-06_B08.tiff
```

![Katalogi](img/img2.png)

### 0.2. Środowisko Pythona

Utworzono wirtualne środowisko i zainstalowano wymagane biblioteki:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install geopandas rasterio matplotlib mapclassify folium streamlit streamlit-folium
```

Zależności zapisano w `requirements.txt`, tak aby środowisko było odtwarzalne na innym komputerze (`pip install -r requirements.txt`).

Jako alternatywę dla Jupyter Notebooka, do zbudowania części interaktywnej wykorzystano **Streamlit** (`app.py`) — upraszcza to prezentację wyników (tabele, statystyki, mapa) bez potrzeby ręcznego odświeżania komórek notebooka.

**Komórka kontrolna — sprawdzenie wersji bibliotek:**

```python
import geopandas as gpd
import rasterio
import shapely

print("geopandas", gpd.__version__)
print("rasterio ", rasterio.__version__, "| GDAL", rasterio.__gdal_version__)
print("shapely  ", shapely.__version__)
```

**Wynik rzeczywisty:**

```
geopandas 1.2.0
rasterio  1.5.2 | GDAL 3.12.2
shapely   2.2.0
```

**Punkt kontrolny spełniony** — trzy wiersze z numerami wersji, bez błędów, GeoPandas ≥ 1.0.

---

## A1. Geometria i GeoDataFrame od zera

GeoPandas opiera się na `pandas` (tabele) i `Shapely` (geometrie). Zbudowano dwa podstawowe obiekty geometryczne — punkt (Rynek w Opolu) i wielokąt (przykładowy kwadrat) — i złożono je w `GeoDataFrame`:

```python
from shapely.geometry import Point, Polygon
import geopandas as gpd

rynek = Point(17.9226, 50.6681)          # (x, y) = (długość, szerokość geograficzna)
square = Polygon([(17.92, 50.66), (17.93, 50.66), (17.93, 50.67), (17.92, 50.67)])

places = gpd.GeoDataFrame(
    {"name": ["Rynek", "Square"]},
    geometry=[rynek, square],
    crs="EPSG:4326",                     # WGS 84 — stopnie dł./szer. geograficznej
)
```

**Wyniki:**

| Wielkość | Wartość |
|---|---|
| `places.crs` | `EPSG:4326` |
| `places.geom_type` | `Point`, `Polygon` |
| `square.area` | `0.0001` (stopnie²) |
| `square.contains(rynek)` | `True` |

**Punkt kontrolny spełniony** — `crs = EPSG:4326`, typy geometrii to `Point` i `Polygon`.

![Elementy](img/img1.png)

**Uwaga metodologiczna:** we współrzędnych geograficznych zawsze podaje się najpierw **x = długość geograficzna (lon)**, potem **y = szerokość geograficzna (lat)**. To odwrotnie niż w mowie potocznej ("szerokość, długość") — błąd na tym etapie jest jedną z najczęstszych przyczyn "czujników na złym kontynencie" (patrz A4).

---

## A2. Wczytanie surowych danych

Plik CSV wczytano jako zwykłą tabelę `pandas` — to **jeszcze nie są dane przestrzenne**, tylko tabela, w której dwie kolumny przypadkiem zawierają współrzędne:

```python
import pandas as pd

raw = pd.read_csv("dane/pm25_sensors.csv", parse_dates=["measured_at"])
```

Zgodnie z zasadą *"zanim cokolwiek policzysz, obejrzyj dane"* wykonano wstępną diagnostykę:

```python
raw[["lat", "lon", "pm25"]].describe()
raw.isna().sum()
raw.duplicated().sum()
```

**Wyniki rzeczywiste:**

- Rozmiar danych: **145 wierszy, 5 kolumn**
- `describe()`:

  | | lat | lon | pm25 |
  |---|---|---|---|
  | min | **17.87** | 17.79 | **-999.0** |
  | max | 50.77 | **50.68** | 35.3 |

- Braki danych: `lat` — 3, `lon` — 4, pozostałe kolumny — 0
- Liczba zduplikowanych wierszy: **5**

**Punkt kontrolny spełniony** — 145 wierszy/5 kolumn, min `pm25 = -999`, min `lat ≈ 17.87`, 3 braki w `lat`, 4 w `lon`, 5 duplikatów.

** Odpowiedź na pytanie kontrolne — skąd się wzięło `lat ≈ 17.9`, jeśli Opole leży na szerokości ~50,7°?**

Wartość `17.9` to w rzeczywistości poprawna **długość geograficzna** Opola — dla niektórych wierszy kolumny `lat` i `lon` zostały zamienione miejscami już w źródłowym pliku CSV (błąd po stronie dostawcy danych/czujnika). Stąd w kolumnie `lat` pojawiają się wartości typowe dla `lon` (ok. 17–18), a w `lon` wartości typowe dla `lat` (ok. 50–51, stąd też `max(lon) ≈ 50.68`).

---

## A3. Czyszczenie danych

Zidentyfikowano i naprawiono cztery problemy, licząc liczbę wierszy po każdym kroku (raport przebiegu czyszczenia):

```python
df = raw.copy()
report = {"input rows": len(df)}

# 1. Duplikaty — ten sam odczyt wysłany dwukrotnie
df = df.drop_duplicates()
report["after drop_duplicates"] = len(df)

# 2. Wiersze bez współrzędnych nie da się umieścić na mapie
df = df.dropna(subset=["lat", "lon"])
report["after dropna"] = len(df)

# 3. Zamienione współrzędne: w Polsce lat ∈ [49,55], lon ∈ [14,24]
swapped = df["lat"].between(14, 24.5) & df["lon"].between(49, 55)
df.loc[swapped, ["lat", "lon"]] = df.loc[swapped, ["lon", "lat"]].to_numpy()
report["swapped rows fixed"] = int(swapped.sum())

# 4. -999 to kod błędu czujnika, nie pomiar
df = df[df["pm25"] >= 0].reset_index(drop=True)
report["clean rows"] = len(df)
```

**Wynik rzeczywisty (raport czyszczenia):**

| Etap | Liczba wierszy |
|---|---|
| input rows | 145 |
| after drop_duplicates | 140 |
| after dropna | 134 |
| swapped rows fixed | 3 |
| **clean rows** | **130** |

Statystyki po czyszczeniu: `lat` ∈ [50.62, 50.77], `lon` ∈ [17.79, 18.02], `pm25` ∈ [9.2, 35.3], średnia `pm25 ≈ 18.9 µg/m³`.

**Punkt kontrolny spełniony** — przebieg 145 → 140 → 134 wierszy, 3 naprawione wiersze, 130 wierszy na końcu; zakresy `lat`/`pm25` zgodne z oczekiwanymi.

**Uwaga techniczna:** użycie `.to_numpy()` w kroku 3 jest konieczne — bez niego `pandas` dopasowałby wartości po nazwach kolumn (`lat`→`lat`, `lon`→`lon`) i przypisanie nie zamieniłoby niczego (zamiana "odwróciłaby się" samą siebie, czyli de facto nic by się nie zmieniło).

**Odpowiedź na pytanie kontrolne — dlaczego zamienione współrzędne naprawiono, a wiersze z `-999` usunięto?**

To dwa różne typy błędów:
- **Zamienione współrzędne** to błąd *odwracalny* — obie wartości są prawidłowymi pomiarami geograficznymi, tylko w złej kolumnie. Dane się nie zgubiły, więc wiersz można **naprawić**, zamieniając kolumny.
- **`-999`** to umowny **kod błędu czujnika** (sentinel value) oznaczający "brak prawidłowego odczytu" — nie reprezentuje żadnej rzeczywistej wartości PM2.5, więc nie da się go "naprawić" ani zinterpretować liczbowo. Jedyną poprawną reakcją jest **odrzucenie** takiego wiersza.

![Elementy po czyszczeniu](img/img3.png)
---

## A4. Z tabeli do GeoDataFrame

Dopiero po oczyszczeniu tabela została przekształcona w dane przestrzenne, z zachowaniem poprawnej kolejności współrzędnych (`x = lon`, `y = lat`):

```python
sensors = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(df["lon"], df["lat"]),   # x = lon, y = lat!
    crs="EPSG:4326",
)
```

**Wyniki rzeczywiste:**

| Wielkość | Wartość |
|---|---|
| `sensors.geom_type.unique()` | `['Point']` |
| `sensors.crs` | `EPSG:4326` |
| `sensors.total_bounds` | `[17.786, 50.617, 18.020, 50.768]` |

**Punkt kontrolny spełniony** — geometrie typu `Point`, CRS `EPSG:4326`, `total_bounds ≈ [17.79, 50.62, 18.02, 50.77]` — wszystkie wartości leżą w granicach Opola.

Szybki podgląd na interaktywnej mapie:

```python
sensors.explore(column="pm25", cmap="Oranges", marker_kwds={"radius": 6})
```

![Mapa czujników PM2.5 w Opolu](img/img4.png)

**Odpowiedź na pytanie kontrolne — co się stanie po zamianie argumentów `points_from_xy(df["lat"], df["lon"])`?**

Sprawdzono eksperymentalnie — zamiana argumentów daje:

```
total_bounds (zamienione): [50.617, 17.786, 50.768, 18.020]
```

Ponieważ GeoPandas zawsze interpretuje pierwszy argument jako `x` (długość geograficzną) a drugi jako `y` (szerokość geograficzną), podanie `lat` jako `x` i `lon` jako `y` przenosi wszystkie punkty do współrzędnych *(x ≈ 50.6–50.8°E, y ≈ 17.8–18.0°N)*. To lokalizacja na **Półwyspie Arabskim** (okolice Jemenu/Arabii Saudyjskiej) — **ok. 4000 km od Opola**. Czujniki "wylądowały" po drugiej stronie kontynentu, mimo że dane liczbowe się nie zmieniły — zmieniła się tylko ich interpretacja jako współrzędnych.

![Mapa czujników PM2.5 na Półwyspie Arabskim](img/img5.png)

---

## A5. Układy współrzędnych

Najważniejszy krok tej części ćwiczenia dotyczy układów odniesienia. `EPSG:4326` zapisuje położenie w stopniach — to wygodny format do przechowywania i wymiany danych, ale stopień nie jest jednostką długości: stopień szerokości geograficznej odpowiada zawsze ok. 111 km, natomiast stopień długości geograficznej w okolicach Opola to już tylko ok. 70 km (południki zbiegają się w kierunku biegunów). Liczenie odległości bezpośrednio na współrzędnych w stopniach jest więc bezsensowne liczbowo.

Sprawdzono to na odległości między dwoma pierwszymi czujnikami:

```python
a, b = sensors.geometry.iloc[0], sensors.geometry.iloc[1]
a.distance(b)
```

Wynik to ok. 0,045 — liczba w stopniach, która nic nie mówi o rzeczywistej odległości. Dane przeliczono więc do układu metrycznego — w Polsce standardem jest `EPSG:2180` (PUWG 1992):

```python
sensors_m = sensors.to_crs("EPSG:2180")
sensors_m.geometry.iloc[0].distance(sensors_m.geometry.iloc[1])
sensors_m.head(3)[["sensor_id", "geometry"]]
```

**Punkt kontrolny spełniony** — odległość po przeliczeniu wynosi ok. 4906 m, a współrzędne w `EPSG:2180` są liczbami rzędu setek tysięcy (metry), co potwierdza, że układ jest rzeczywiście metryczny.

Powstało pytanie, czy podobnie zachowa się `EPSG:3857` (Web Mercator) — układ, w którym działają mapy internetowe (OpenStreetMap, Google Maps, Leaflet) i który również wyrażony jest w metrach. Trzy układy porównano na dłuższym odcinku Gdańsk — Zakopane, odnosząc się do odległości geodezyjnej liczonej na elipsoidzie (biblioteka `pyproj`):

```python
from pyproj import Geod

gdansk, zakopane = (18.6466, 54.3520), (19.9496, 49.2992)
pts = gpd.GeoSeries.from_xy([gdansk[0], zakopane[0]], [gdansk[1], zakopane[1]], crs="EPSG:4326")

_, _, true_m = Geod(ellps="WGS84").inv(*gdansk, *zakopane)
print(f"geodesic : {true_m / 1000:8.1f} km")

for crs in ["EPSG:3857", "EPSG:2180"]:
    p = pts.to_crs(crs)
    d = p.iloc[0].distance(p.iloc[1])
    print(f"{crs}: {d / 1000:8.1f} km   error {100 * (d / true_m - 1):+.2f} %")
```

**Wyniki rzeczywiste:**

| Układ | Odległość | Błąd względem geodezyjnej |
|---|---|---|
| geodezyjna (WGS84, elipsoida) | 569,3 km | — |
| `EPSG:2180` | 568,9 km | −0,07% |
| `EPSG:3857` | 922,8 km | +62% |

`EPSG:2180` praktycznie zgadza się z odległością geodezyjną, natomiast Merkator rozciąga ją o ponad 60%. Powodem jest czynnik skali Merkatora `1 / cos(szerokości)` — dla ok. 52° szerokości wynosi on ok. 1,62. Dlatego na mapach internetowych Grenlandia wygląda tak samo wielka jak Afryka, mimo że w rzeczywistości jest od niej kilkanaście razy mniejsza.

Z tego ćwiczenia wynika praktyczna zasada stosowana w dalszej części analizy: dane przechowuje się w `EPSG:4326`, odległości i powierzchnie liczy się w układzie metrycznym właściwym dla danego obszaru (w Polsce `EPSG:2180`), a do wyświetlania można użyć dowolnego układu. `EPSG:3857` nadaje się do renderowania kafli mapy, nie do pomiarów.

---

## A6. Poligony: dzielnice Opola

Drugą warstwą danych są poligony granic dzielnic Opola. Plików przestrzennych, w odróżnieniu od CSV, nie wczytuje się funkcjami `pandas`, tylko `gpd.read_file`, która rozpoznaje format na podstawie zawartości pliku i obsługuje GeoJSON, Shapefile, GeoPackage i wiele innych:

```python
districts = gpd.read_file("dane/opole_districts.geojson")
print(len(districts), districts.crs)
districts.head()
```

Podobnie jak w przypadku czujników, dane od razu przeliczono do układu metrycznego i policzono powierzchnię każdej dzielnicy:

```python
districts = districts.to_crs("EPSG:2180")
districts["area_km2"] = districts.area / 1e6        # m² -> km²

print(f"City area: {districts['area_km2'].sum():.1f} km²")
districts.sort_values("area_km2", ascending=False).head()
```

Na podstawie tych danych wykonano statyczną mapę chloropletową (`.plot()` korzysta z `matplotlib`):

```python
import matplotlib.pyplot as plt

ax = districts.plot(column="area_km2", cmap="Blues", legend=True,
                    edgecolor="white", figsize=(7, 7))
ax.set_title("Opole districts by area [km²]")
ax.set_axis_off()
plt.show()
```

![Mapa dzielnic Opola według powierzchni](img/img6.png)

**Punkt kontrolny spełniony** — plik zawiera 29 dzielnic w układzie `EPSG:4326`, a powierzchnia całego miasta po przeliczeniu do `EPSG:2180` wynosi 148,8 km². Największą dzielnicą jest Czarnowąsy (ok. 14,1 km²), najmniejszą — Borki (ok. 0,66 km²).

**Odpowiedź na pytanie kontrolne — co dałoby policzenie `.area` bez `to_crs` i dlaczego GeoPandas wyświetla wtedy ostrzeżenie?**

Bez przeliczenia do układu metrycznego geometrie pozostają w `EPSG:4326`, a `.area` zwróciłaby wynik w stopniach kwadratowych — liczbę formalnie poprawną, ale fizycznie bezsensowną, bo stopień nie jest jednostką długości (patrz A5). Co więcej, jeden stopień długości geograficznej odpowiada innej odległości w metrach w zależności od szerokości geograficznej, więc nawet porównywanie takich „powierzchni” między sobą byłoby błędne. GeoPandas wykrywa, że CRS geometrii jest układem geograficznym (kątowym), a nie projekcyjnym (płaskim, metrycznym), i w takiej sytuacji wyświetla ostrzeżenie — operacje takie jak `.area` czy `.length` zakładają płaską, kartezjańską przestrzeń, której `EPSG:4326` nie zapewnia.

---

## A7. Złączenie przestrzenne

Mając punkty (czujniki) i poligony (dzielnice), należało ustalić, w której dzielnicy leży każdy czujnik. W zwykłym `pandas` wystarczyłby `merge` po wspólnej kolumnie, ale takiej kolumny tu nie ma — kluczem złączenia jest relacja przestrzenna, realizowana przez `gpd.sjoin`:

```python
joined = gpd.sjoin(
    sensors_m,                                   # left: points
    districts[["name", "geometry"]],             # right: polygons (only the columns we need)
    how="left",
    predicate="within",                          # point lies within polygon
)
print(len(joined), joined["name"].isna().sum())
joined[["sensor_id", "pm25", "name"]].head()
```

Warunkiem poprawności złączenia jest zgodność układów współrzędnych obu warstw — stąd wcześniejsze przeliczenie `sensors_m` i `districts` do `EPSG:2180`. Gdyby układy się różniły, `sjoin` wyświetliłby ostrzeżenie, a wynik byłby bez sensu (dopasowania przypadkowe albo brak dopasowań).

Dalsza analiza to już zwykłe grupowanie i uśrednianie w `pandas`:

```python
stats = (joined.groupby("name")
               .agg(pm25_mean=("pm25", "mean"), sensor_count=("pm25", "size"))
               .round(1))

summary = districts.merge(stats, on="name", how="left")
summary.sort_values("pm25_mean", ascending=False).head()
```

Średnia obliczona z jednego czujnika jest statystycznie słabą podstawą do wniosków, dlatego wyniki odfiltrowano do dzielnic z co najmniej trzema czujnikami:

```python
reliable = summary[summary["sensor_count"] >= 3]
reliable.nlargest(3, "pm25_mean")[["name", "pm25_mean", "sensor_count"]]
```

Wynik przedstawiono dodatkowo jako kartogram — mapę interaktywną, na której kolor poligonu odpowiada wartości średniej:

```python
summary.explore(column="pm25_mean", cmap="Oranges", scheme="quantiles", k=5,
                legend_kwds={"caption": "mean PM2.5 [µg/m³]"},
                missing_kwds={"color": "lightgray", "label": "no sensors"})
```

`scheme="quantiles"` (biblioteka `mapclassify`) dzieli wartości na 5 klas o zbliżonej liczbie dzielnic w każdej, co ułatwia odczyt mapy.

![Kartogram średniego PM2.5 w dzielnicach Opola](img/img7.png)

**Punkt kontrolny spełniony** — po złączeniu 130 czujników ma przypisaną dzielnicę (0 bez dopasowania), 3 dzielnice nie mają żadnego czujnika. Wśród dzielnic z co najmniej 3 czujnikami najgorsze powietrze ma Stare Miasto (29,6 µg/m³), następnie Śródmieście (26,8 µg/m³) i Zaodrze (22,5 µg/m³).

**Odpowiedź na pytanie kontrolne — czy zamiana `predicate="within"` na `predicate="intersects"` zmienia wynik?**

Dla geometrii typu punkt różnica między tymi predykatami sprowadza się do jednego przypadku szczególnego: punktu leżącego dokładnie na granicy poligonu. `within` wymaga, by punkt leżał w jego wnętrzu (zgodnie z definicją DE-9IM używaną przez Shapely granica nie jest już wnętrzem), natomiast `intersects` zalicza do dopasowania również punkty leżące na samej granicy. W tym zbiorze danych współrzędne czujników są losowymi liczbami zmiennoprzecinkowymi, więc szansa, że którykolwiek z nich trafi dokładnie na linię granicy dzielnicy, jest praktycznie zerowa — wynik złączenia pozostaje identyczny (130 dopasowań). Różnica zaczęłaby mieć znaczenie przy danych, w których punkty są celowo umieszczone na granicach (np. stacje pomiarowe na granicy dzielnic), albo przy złączeniach poligon–poligon, gdzie sąsiadujące poligony stykają się wspólną krawędzią — tam `intersects` zwróci oba sąsiadujące poligony, a `within` żadnego (bo żaden poligon nie leży całkowicie we wnętrzu drugiego).

---

## A8. Bufory

Drugie pytanie badawcze dotyczyło sytuacji w pobliżu szkół. Określenie „w pobliżu” zamieniono na konkretną geometrię — bufor o promieniu 500 m wokół każdej szkoły:

```python
schools = gpd.read_file("dane/opole_schools.geojson").to_crs("EPSG:2180")

buffers = schools.copy()
buffers["geometry"] = schools.buffer(500)          # metres, because EPSG:2180
buffers.head(3)
```

Promień bufora ma sens fizyczny tylko dlatego, że `schools` zostało wcześniej przeliczone do `EPSG:2180` — w układzie metrycznym `buffer(500)` oznacza rzeczywiście 500 metrów (patrz też odpowiedź na pytanie kontrolne poniżej).

Na buforach wykonano ten sam typ złączenia przestrzennego co w A7:

```python
near_schools = gpd.sjoin(sensors_m, buffers[["name", "geometry"]], predicate="within")

print("schools:", len(schools))
print("schools with a sensor within 500 m:", near_schools["name"].nunique())
print(f"mean PM2.5 near schools: {near_schools['pm25'].mean():.1f} µg/m³")
```

Policzono również, jaka część powierzchni miasta leży w zasięgu 500 m od jakiejkolwiek szkoły. Bufory sąsiednich szkół mogą się nakładać, więc przed obliczeniem powierzchni połączono je w jedną geometrię (`union_all`) i przycięto do granic miasta:

```python
city = districts.union_all()
coverage = buffers.union_all().intersection(city).area / city.area
print(f"{coverage:.1%} of the city")
```

Całość przedstawiono na mapie z kilkoma warstwami — każde kolejne wywołanie `.explore(m=m)` dokłada warstwę do tej samej mapy, co pozwala na jednym rysunku pokazać granice dzielnic, bufory i czujniki:

```python
m = districts.explore(color="gray", style_kwds={"fillOpacity": 0.05}, name="districts")
buffers.explore(m=m, color="orange", name="500 m buffers")
sensors_m.explore(m=m, color="black", marker_kwds={"radius": 3}, name="sensors")
m
```

![Mapa czujników i buforów 500 m wokół szkół](img/img8.png)

**Punkt kontrolny spełniony** — w Opolu zarejestrowano 19 szkół, z czego 11 ma czujnik PM2.5 w promieniu 500 m, średnie PM2.5 w ich otoczeniu wynosi ok. 22,3 µg/m³, a bufory 500 m pokrywają łącznie ok. 9,5% powierzchni miasta.

**Odpowiedź na pytanie kontrolne — co się zmienia przy promieniu 1500 m i dlaczego `buffer(1500)` liczony w `EPSG:4326` byłby katastrofą?**

Sprawdzono eksperymentalnie, zwiększając promień bufora do 1500 m (wciąż w `EPSG:2180`, czyli w metrach):

```
radius=1500m   schools_with_sensor=19/19   mean_pm25=21.5   coverage=50.4%
```

Przy promieniu 1500 m wszystkie 19 szkół ma już co najmniej jeden czujnik w zasięgu (wobec 11 z 19 przy 500 m), średnie PM2.5 w otoczeniu lekko spada do ok. 21,5 µg/m³, a łączna powierzchnia pokryta buforami wzrasta do ok. 50,4% miasta — logiczny efekt tego, że promień bufora wzrósł trzykrotnie, a jego powierzchnia rośnie z kwadratem promienia.

Wykonanie tej samej operacji na danych w `EPSG:4326` (`schools.buffer(1500)` bez wcześniejszego `to_crs`) byłoby katastrofalne nie dlatego, że wynik byłby „nieco” niedokładny, ale dlatego, że jednostką w `EPSG:4326` są stopnie, nie metry — `buffer(1500)` próbowałoby więc utworzyć bufor o promieniu 1500 stopni. Cały glob ma obwód 360 stopni długości geograficznej, więc promień 1500 stopni wielokrotnie „owija” kulę ziemską. Sprawdzono to eksperymentalnie: GeoPandas zgłasza ostrzeżenie o geometrii w układzie geograficznym, a otrzymany poligon jest zdegenerowany — jego powierzchnia wychodzi jako `NaN`. To nie jest więc błąd rzędu kilkudziesięciu procent, jak w przypadku odległości Gdańsk–Zakopane w `EPSG:3857` (A5), ale błąd, który unieważnia wynik w całości.

---

## A9. Zapis wyników

Wyniki analizy zapisano w formatach przestrzennych, aby można je otworzyć w QGIS albo w kolejnym programie:

```python
from pathlib import Path

out = Path("wyniki")
out.mkdir(exist_ok=True)

# GeoPackage: many layers in one file, any CRS - the default choice
summary.to_file(out / "pm25.gpkg", layer="districts", driver="GPKG")
sensors_m.to_file(out / "pm25.gpkg", layer="sensors", driver="GPKG")

# GeoJSON: for web applications - always save it in EPSG:4326
summary.to_crs("EPSG:4326").to_file(out / "pm25_districts.geojson", driver="GeoJSON")

gpd.list_layers(out / "pm25.gpkg")
```

GeoPackage wybrano jako format domyślny, bo pozwala przechowywać wiele warstw w jednym pliku niezależnie od ich układu współrzędnych, natomiast GeoJSON zapisano osobno i zawsze w `EPSG:4326` — to format przeznaczony do zastosowań webowych, gdzie `EPSG:4326` jest standardem wymiany.

Poprawność zapisu zweryfikowano, wczytując plik z powrotem:

```python
check = gpd.read_file(out / "pm25.gpkg", layer="districts")
print(len(check), check.crs)
```

**Punkt kontrolny spełniony** — `list_layers` zwraca dwie warstwy (`districts`, `sensors`), a wczytana z powrotem warstwa `districts` ma 29 wierszy i zachowany układ `EPSG:2180`.

Plik `wyniki/pm25.gpkg` otworzono dodatkowo w QGIS (przeciągając go do okna programu), aby zweryfikować poprawność eksportu poza samym Pythonem — obie warstwy są widoczne, poprawnie wyrenderowane i mają zachowaną geometrię oraz atrybuty (`name`, `area_km2`, `pm25_mean`, `sensor_count` dla `districts`; `sensor_id`, `pm25`, `measured_at` dla `sensors`).

![Wyeksportowane warstwy pm25.gpkg w programie QGIS](img/img9.png)

---

## Podsumowanie

Przeprowadzone ćwiczenie pokazało, że surowe dane "z terenu" wymagają weryfikacji na trzech niezależnych poziomach: wartości (duplikaty, braki, kody błędów typu `-999`), geometrii (poprawna kolejność `x, y`) i układu współrzędnych (CRS). Każdy z tych elementów może zawierać błąd niezależnie od pozostałych, a połączenie ich w jeden `GeoDataFrame` nie gwarantuje, że dane są poprawne przestrzennie — gwarantuje tylko, że mają właściwy *format*.

Zestaw 145 surowych odczytów PM2.5 został doprowadzony do 130 wiarygodnych punktów pomiarowych poprzez usunięcie duplikatów i wierszy bez współrzędnych, naprawienie trzech przypadków zamienionych kolumn `lat`/`lon` oraz odrzucenie odczytów oznaczonych kodem błędu `-999`. Finalny zbiór `sensors` ma poprawny typ geometrii (`Point`), układ `EPSG:4326` i zasięg zgodny z granicami Opola, co stanowi solidną podstawę do dalszych analiz (porównania między dzielnicami, odległości od szkół).

Ćwiczenie z celowym odwróceniem `x`/`y` w kroku A4 dodatkowo potwierdziło główny wniosek całego laboratorium: błąd w kolejności współrzędnych **nie powoduje awarii programu**, tylko **ciche, błędne umiejscowienie danych na mapie** — a to jest znacznie trudniejsze do wykrycia niż błąd zgłoszony wyjątkiem, dlatego wymaga świadomej weryfikacji (np. przez `total_bounds` lub szybki podgląd `.explore()`) na każdym etapie pracy z danymi przestrzennymi.

Druga połowa ćwiczenia (A5–A9) pokazała, że ten sam mechanizm cichego błędu dotyczy nie tylko kolejności `x`/`y`, ale całego układu współrzędnych. Odległość i powierzchnia policzone w `EPSG:4326` nie generują wyjątku — po prostu zwracają liczby w stopniach, które łatwo odczytać jako metry lub kilometry. Porównanie trzech układów na odcinku Gdańsk–Zakopane pokazało, że nawet metryczny z nazwy `EPSG:3857` (Web Mercator) zawyża odległości o ponad 60% względem odległości geodezyjnej, podczas gdy dedykowany lokalny układ `EPSG:2180` myli się o mniej niż 0,1%. Z tego wynika jasny podział ról: `EPSG:4326` do przechowywania i wymiany danych, `EPSG:2180` (lub inny układ projekcyjny właściwy dla obszaru) do pomiarów, `EPSG:3857` wyłącznie do renderowania kafli mapy.

Złączenie przestrzenne (A7) i analiza buforowa (A8) zamieniły tę wiedzę o CRS w konkretny wynik analityczny: po przypisaniu 130 czujników do 29 dzielnic najgorsze powietrze zarejestrowano w Starym Mieście, Śródmieściu i Zaodrzu, a 11 z 19 szkół w Opolu ma czujnik PM2.5 w promieniu 500 m, ze średnią ok. 22,3 µg/m³ w ich otoczeniu. Eksperyment ze zwiększeniem promienia bufora do 1500 m (19/19 szkół, pokrycie ok. 50,4% miasta) pokazał, że promień bufora jest decyzją analityczną, a nie tylko parametrem technicznym — zmienia on nie tylko liczbę wyników, ale i interpretację pytania badawczego ("w pobliżu" może znaczyć 500 m albo 1500 m, w zależności od tego, co chcemy zmierzyć). Jednocześnie próba policzenia tego samego bufora bez przeliczenia do układu metrycznego (`EPSG:4326`, jednostki w stopniach) nie dałaby wyniku "nieco gorszego", lecz geometrię zdegenerowaną — kolejne potwierdzenie, że operacje przestrzenne (`sjoin`, `buffer`, `.area`) wymagają zgodnego, metrycznego CRS po obu stronach, inaczej wynik jest albo bezsensowny, albo nieprawidłowy bez żadnego ostrzeżenia w postaci wyjątku.

Ostatni krok (A9) zamknął cały potok pracy eksportem wyników do formatów gotowych do dalszego użycia: GeoPackage jako format domyślny (wiele warstw, dowolny CRS, jeden plik) oraz GeoJSON zawsze w `EPSG:4326` dla zastosowań webowych. Odczytanie zapisanego pliku z powrotem i otworzenie go w QGIS potwierdziło, że geometria, atrybuty i układ współrzędnych przeszły przez cały proces bez uszkodzenia, co zamyka ścieżkę od surowego, zaszumionego pliku CSV od dostawcy do gotowego, przestrzennie poprawnego produktu, który można otworzyć w innym programie GIS.

Całość laboratorium — od A1 do A9 — potwierdza jedną tezę, powtarzaną na różnych poziomach: w danych przestrzennych błąd rzadko objawia się wyjątkiem. Zły typ geometrii, zamienione kolumny, odwrócone `x`/`y`, niewłaściwy CRS do pomiaru odległości czy bufor liczony w złych jednostkach — każdy z tych błędów "działa" bez ostrzeżenia i zwraca liczbę, która wygląda jak wynik. Jedyną obroną jest systematyczna weryfikacja na każdym etapie: sprawdzanie `crs`, `geom_type`, `total_bounds`, porównywanie wyniku z niezależnym punktem odniesienia (odległość geodezyjna, znana liczba dzielnic czy szkół) i — tam gdzie to możliwe — szybki podgląd na mapie.
