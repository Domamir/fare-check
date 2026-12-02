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

![Katalogi](geoPandasProject/img/img2.png)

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

![Elementy](geoPandasProject/img/img1.png)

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

![Elementy po czyszczeniu](geoPandasProject/img/img3.png)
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

![Mapa czujników PM2.5 w Opolu](geoPandasProject/img/img4.png)

**Odpowiedź na pytanie kontrolne — co się stanie po zamianie argumentów `points_from_xy(df["lat"], df["lon"])`?**

Sprawdzono eksperymentalnie — zamiana argumentów daje:

```
total_bounds (zamienione): [50.617, 17.786, 50.768, 18.020]
```

Ponieważ GeoPandas zawsze interpretuje pierwszy argument jako `x` (długość geograficzną) a drugi jako `y` (szerokość geograficzną), podanie `lat` jako `x` i `lon` jako `y` przenosi wszystkie punkty do współrzędnych *(x ≈ 50.6–50.8°E, y ≈ 17.8–18.0°N)*. To lokalizacja na **Półwyspie Arabskim** (okolice Jemenu/Arabii Saudyjskiej) — **ok. 4000 km od Opola**. Czujniki "wylądowały" po drugiej stronie kontynentu, mimo że dane liczbowe się nie zmieniły — zmieniła się tylko ich interpretacja jako współrzędnych.

![Mapa czujników PM2.5 na Półwyspie Arabskim](geoPandasProject/img/img5.png)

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

![Mapa dzielnic Opola według powierzchni](geoPandasProject/img/img6.png)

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

![Kartogram średniego PM2.5 w dzielnicach Opola](geoPandasProject/img/img7.png)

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

![Mapa czujników i buforów 500 m wokół szkół](geoPandasProject/img/img8.png)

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

![Wyeksportowane warstwy pm25.gpkg w programie QGIS](geoPandasProject/img/img9.png)

---

## Podsumowanie części A

Przeprowadzone ćwiczenie pokazało, że surowe dane "z terenu" wymagają weryfikacji na trzech niezależnych poziomach: wartości (duplikaty, braki, kody błędów typu `-999`), geometrii (poprawna kolejność `x, y`) i układu współrzędnych (CRS). Każdy z tych elementów może zawierać błąd niezależnie od pozostałych, a połączenie ich w jeden `GeoDataFrame` nie gwarantuje, że dane są poprawne przestrzennie — gwarantuje tylko, że mają właściwy *format*.

Zestaw 145 surowych odczytów PM2.5 został doprowadzony do 130 wiarygodnych punktów pomiarowych poprzez usunięcie duplikatów i wierszy bez współrzędnych, naprawienie trzech przypadków zamienionych kolumn `lat`/`lon` oraz odrzucenie odczytów oznaczonych kodem błędu `-999`. Finalny zbiór `sensors` ma poprawny typ geometrii (`Point`), układ `EPSG:4326` i zasięg zgodny z granicami Opola, co stanowi solidną podstawę do dalszych analiz (porównania między dzielnicami, odległości od szkół).

Ćwiczenie z celowym odwróceniem `x`/`y` w kroku A4 dodatkowo potwierdziło główny wniosek całego laboratorium: błąd w kolejności współrzędnych **nie powoduje awarii programu**, tylko **ciche, błędne umiejscowienie danych na mapie** — a to jest znacznie trudniejsze do wykrycia niż błąd zgłoszony wyjątkiem, dlatego wymaga świadomej weryfikacji (np. przez `total_bounds` lub szybki podgląd `.explore()`) na każdym etapie pracy z danymi przestrzennymi.

Druga połowa ćwiczenia (A5–A9) pokazała, że ten sam mechanizm cichego błędu dotyczy nie tylko kolejności `x`/`y`, ale całego układu współrzędnych. Odległość i powierzchnia policzone w `EPSG:4326` nie generują wyjątku — po prostu zwracają liczby w stopniach, które łatwo odczytać jako metry lub kilometry. Porównanie trzech układów na odcinku Gdańsk–Zakopane pokazało, że nawet metryczny z nazwy `EPSG:3857` (Web Mercator) zawyża odległości o ponad 60% względem odległości geodezyjnej, podczas gdy dedykowany lokalny układ `EPSG:2180` myli się o mniej niż 0,1%. Z tego wynika jasny podział ról: `EPSG:4326` do przechowywania i wymiany danych, `EPSG:2180` (lub inny układ projekcyjny właściwy dla obszaru) do pomiarów, `EPSG:3857` wyłącznie do renderowania kafli mapy.

Złączenie przestrzenne (A7) i analiza buforowa (A8) zamieniły tę wiedzę o CRS w konkretny wynik analityczny: po przypisaniu 130 czujników do 29 dzielnic najgorsze powietrze zarejestrowano w Starym Mieście, Śródmieściu i Zaodrzu, a 11 z 19 szkół w Opolu ma czujnik PM2.5 w promieniu 500 m, ze średnią ok. 22,3 µg/m³ w ich otoczeniu. Eksperyment ze zwiększeniem promienia bufora do 1500 m (19/19 szkół, pokrycie ok. 50,4% miasta) pokazał, że promień bufora jest decyzją analityczną, a nie tylko parametrem technicznym — zmienia on nie tylko liczbę wyników, ale i interpretację pytania badawczego ("w pobliżu" może znaczyć 500 m albo 1500 m, w zależności od tego, co chcemy zmierzyć). Jednocześnie próba policzenia tego samego bufora bez przeliczenia do układu metrycznego (`EPSG:4326`, jednostki w stopniach) nie dałaby wyniku "nieco gorszego", lecz geometrię zdegenerowaną — kolejne potwierdzenie, że operacje przestrzenne (`sjoin`, `buffer`, `.area`) wymagają zgodnego, metrycznego CRS po obu stronach, inaczej wynik jest albo bezsensowny, albo nieprawidłowy bez żadnego ostrzeżenia w postaci wyjątku.

Ostatni krok (A9) zamknął cały potok pracy eksportem wyników do formatów gotowych do dalszego użycia: GeoPackage jako format domyślny (wiele warstw, dowolny CRS, jeden plik) oraz GeoJSON zawsze w `EPSG:4326` dla zastosowań webowych. Odczytanie zapisanego pliku z powrotem i otworzenie go w QGIS potwierdziło, że geometria, atrybuty i układ współrzędnych przeszły przez cały proces bez uszkodzenia, co zamyka ścieżkę od surowego, zaszumionego pliku CSV od dostawcy do gotowego, przestrzennie poprawnego produktu, który można otworzyć w innym programie GIS.

Całość laboratorium — od A1 do A9 — potwierdza jedną tezę, powtarzaną na różnych poziomach: w danych przestrzennych błąd rzadko objawia się wyjątkiem. Zły typ geometrii, zamienione kolumny, odwrócone `x`/`y`, niewłaściwy CRS do pomiaru odległości czy bufor liczony w złych jednostkach — każdy z tych błędów "działa" bez ostrzeżenia i zwraca liczbę, która wygląda jak wynik. Jedyną obroną jest systematyczna weryfikacja na każdym etapie: sprawdzanie `crs`, `geom_type`, `total_bounds`, porównywanie wyniku z niezależnym punktem odniesienia (odległość geodezyjna, znana liczba dzielnic czy szkół) i — tam gdzie to możliwe — szybki podgląd na mapie.

---
---

## Część B: Simple Cars Detector — wykrywanie pojazdów na ortofotomapie (rasterio + YOLO)

**Przedmiot:** Analiza danych przestrzennych
**Temat:** Odczyt rastrów geoprzestrzennych (`rasterio`), interaktywna wizualizacja (`Plotly`) i wykrywanie obiektów na ortofotomapie modelem YOLO (`ultralytics`) w aplikacji Streamlit
**Dane wejściowe:** `centrum_10cm.tif` — fragment ortofotomapy Opola, rozdzielczość 10 cm/piksel, układ `EPSG:2180`
**Aplikacja:** [simple-cars-detector.streamlit.app](https://simple-cars-detector.streamlit.app/)

---

## Cel ćwiczenia

O ile część A dotyczyła danych wektorowych (punkty, poligony), o tyle część B dotyczy drugiego podstawowego typu danych przestrzennych — **rastra**. Celem ćwiczenia jest zbudowanie krok po kroku aplikacji webowej w Streamlit, która:

1. wczytuje ortofotomapę w formacie GeoTIFF wraz z jej georeferencją (`rasterio`),
2. wyświetla ją w interaktywnym, przybliżalnym podglądzie (`Plotly`),
3. wykrywa na niej pojazdy modelem YOLO wytrenowanym na zdjęciach lotniczych,
4. nanosi wykryte obiekty z powrotem na mapę, podając ich współrzędne w układzie `EPSG:2180`.

Przewodnia zasada tej części jest symetryczna do zasady z części A: tam dane punktowe wymagały geometrii i CRS, tutaj **obraz** wymaga tego samego — sama siatka pikseli (jak w zwykłym JPG) nic nie mówi o położeniu w terenie; dopiero `transform` (przepis piksel → metry) i `crs` zamieniają obraz w dane przestrzenne, analogicznie do roli `geometry` i `crs` w `GeoDataFrame`.

---

## Krok 0. Przygotowanie środowiska

### 0.1. Struktura katalogów

```
simple_cars_detector/
├── app.py            ← aplikacja Streamlit
└── data/
    └── centrum_10cm.tif
```

### 0.2. Środowisko Pythona

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install "streamlit>=1.50" ultralytics rasterio plotly pandas pillow
```

Biblioteki pełnią inne role niż w części A, mimo częściowo wspólnego stosu (`rasterio`, `streamlit` były już obecne):

- **rasterio** — odczyt rastra z georeferencją (w części A użyty tylko pośrednio, tu jest głównym narzędziem do wczytania obrazu),
- **ultralytics** — model YOLO do detekcji obiektów (instaluje też PyTorch),
- **plotly** — interaktywny, przybliżalny podgląd obrazu (odpowiednik `.explore()` z części A, tylko dla rastra, a nie wektora),
- **pandas**, **pillow** — tabela wyników i operacje na obrazie (zmniejszanie, zapis do JPEG).

**Punkt kontrolny spełniony** — środowisko uruchamia się komendą `streamlit run app.py` i otwiera stronę pod `http://localhost:8501`.

---

## B1. Strona w Streamlit

Pierwsza wersja aplikacji to pusty szkielet — tytuł strony i krótki opis, ustawione przez `st.set_page_config`, `st.title` i `st.write`.

Kluczowy mechanizm Streamlit, inny niż w klasycznym notatniku Jupyter użytym w części A: **przy każdej interakcji użytkownika (kliknięcie przycisku, przesunięcie suwaka, wgranie pliku) cały skrypt wykonuje się od nowa, od góry do dołu.** Ma to dwie konsekwencje widoczne w dalszych krokach:

- zwykłe zmienne nie przetrwają między uruchomieniami — wyniki detekcji trzeba trzymać w `st.session_state` (krok B4.4),
- kosztowne operacje (wczytanie pliku, załadowanie modelu) trzeba buforować przez `@st.cache_data` i `@st.cache_resource` (kroki B2.2 i B3.2).

**Punkt kontrolny spełniony** — zmiana tekstu w `st.write` i kliknięcie *Rerun* w prawym górnym rogu strony natychmiast odświeża treść, bez restartu serwera.

---

## B2. Wczytywanie obrazów

### Krok 2.1–2.2. Od zwykłego obrazu do GeoTIFF

Pierwsza, najprostsza wersja wczytywała zwykłe zdjęcie (PNG/JPG) przez `PIL` i `numpy` — tablicę o kształcie `(wysokość, szerokość, 3)`. Taki obraz to jednak tylko siatka pikseli: nie wiadomo, gdzie na Ziemi leży dany piksel ani ile metrów ma jego bok. Ortofotomapa w formacie GeoTIFF niesie dodatkowo:

- **CRS** (układ współrzędnych) — tu `EPSG:2180`, polski układ PL-1992 w metrach,
- **`transform`** — przepis zamiany piksela `(kolumna, wiersz)` na współrzędne `(x, y)` na mapie,
- **rozdzielczość (`res`)** — rozmiar piksela w terenie, tu 0,10 m × 0,10 m,
- dowolną liczbę pasm i typ danych.

Plik z `file_uploader` jest w pamięci jako bajty, nie na dysku, więc do odczytu użyto funkcji opartej na `rasterio.io.MemoryFile`, zwracającej obraz jako tablicę `(wysokość, szerokość, pasma)` oraz słownik metadanych (`width`, `height`, `count`, `dtype`, `crs`, `res`, `transform`). Wynik jest buforowany przez `@st.cache_data`, żeby plik 8000 × 8000 px nie był dekodowany przy każdym kliknięciu.

Kolejność osi wymaga uwagi: `rasterio` zwraca tablicę jako `(pasma, wysokość, szerokość)`, a do wyświetlenia potrzeba `(wysokość, szerokość, pasma)` — dokładnie ten sam typ pułapki co zamiana `x`/`y` w części A (kolejność osi/współrzędnych nie jest nigdzie wymuszona przez typ danych, tylko przez konwencję biblioteki).

Obrazy nie-8-bitowe (np. 16-bitowe zdjęcia satelitarne) są dodatkowo rozciągane do zakresu 0–255 metodą rozciągania kontrastu po percentylach 2–98, żeby pojedyncze skrajne piksele nie psuły obrazu.

**Wyniki rzeczywiste (`centrum_10cm.tif`):**

| Metadana | Wartość |
|---|---|
| Rozmiar | 8000 × 8000 px |
| Pasma | 3 (`uint8`) |
| Układ współrzędnych | `EPSG:2180` |
| Rozmiar piksela | 0,10 × 0,10 m |

**Punkt kontrolny spełniony** — wgranie `centrum_10cm.tif` wyświetla w panelu bocznym dokładnie powyższe wartości.

**Odpowiedź na pytanie kontrolne — jaki obszar w terenie obejmuje obraz i ile pikseli ma samochód?**

Obraz 8000 px boku przy pikselu 10 cm odpowiada `8000 × 0,10 m = 800 m` z każdej strony, czyli obszarowi `800 × 800 m = 640 000 m² = 0,64 km²`. Samochód osobowy o długości ok. 4,5 m zajmuje `4,5 m / 0,10 m/px ≈ 45 px` — wystarczająco dużo, by model wykrył go na kafelku w pełnej rozdzielczości (krok B4), ale zdecydowanie za mało, by przetrwać ośmiokrotne zmniejszenie obrazu przed predykcją na całości (krok B3.4).

### Krok 2.4. Interaktywny podgląd z przybliżaniem

`st.image` pokazuje obraz jako statyczny bitmap bez możliwości przybliżenia, a przy rozdzielczości 10 cm/piksel samochody są widoczne dopiero po przybliżeniu — to bezpośredni odpowiednik problemu rozwiązanego w części A przez `sensors.explore()` (mapa interaktywna zamiast statycznego `.plot()`). Rozwiązano to wykresem `Plotly`, zmniejszając obraz do wyświetlenia (maks. 3000 px, JPEG), ale zachowując osie wykresu w pikselach **oryginalnego** obrazu, żeby ramki z modelu (krok B4) nie wymagały żadnego przeliczania współrzędnych.

### Zadanie — współrzędne narożników obrazu

Zgodnie z treścią zadania dopisano w panelu bocznym współrzędne wszystkich czterech narożników obrazu, mnożąc `meta["transform"]` przez pary `(kolumna, wiersz)` odpowiadające narożnikom `(0, 0)`, `(width, 0)`, `(width, height)` i `(0, height)`. Wartości zwracane przez `transform * (col, row)` są liczbami zmiennoprzecinkowymi (`float`), a dla tego zbioru danych wychodzą jako wartości całkowite co do metra (np. `423584.0`) — rzutowanie na `int()` usuwa więc wyłącznie nieistotne tu `.0`, nie tracąc żadnej realnej precyzji.

![Panel boczny z metadanymi i współrzędnymi narożników obrazu](simple_cars_detector/images/img1.png)

**Wyniki rzeczywiste:**

| Narożnik | Współrzędne (x, y) w `EPSG:2180` |
|---|---|
| lewy-górny | (423584, 312174) |
| prawy-górny | (424384, 312174) |
| prawy-dolny | (424384, 311374) |
| lewy-dolny | (423584, 311374) |

**Punkt kontrolny spełniony** — różnica współrzędnych `x` między narożnikami lewym i prawym oraz `y` między górnymi i dolnymi wynosi dokładnie 800 m, co zgadza się z wyliczeniem `8000 px × 0,10 m/px = 800 m` z poprzedniego pytania kontrolnego, a obraz nie jest obrócony względem osi układu `EPSG:2180`.

---

## B3. Dodanie modelu

### Krok 3.1. Model YOLO11n-obb

Do detekcji wybrano `yolo11n-obb` z biblioteki Ultralytics — wariant `n` (nano, najszybszy, działa na CPU) z głowicą `obb` (oriented bounding box), zwracającą obrócone prostokąty. Ma to znaczenie praktyczne: samochody na ortofotomapie stoją pod dowolnym kątem względem osi obrazu, więc obrócona ramka przylega do nich znacznie ciaśniej niż standardowy prostokąt osiowy. Model był trenowany na zbiorze DOTA (zdjęcia lotnicze/satelitarne).

Sprawdzono listę klas modelu (atrybut `.names`):

**Wynik rzeczywisty:**

```
{0: 'plane', 1: 'ship', 2: 'storage tank', 3: 'baseball diamond', 4: 'tennis court',
 5: 'basketball court', 6: 'ground track field', 7: 'harbor', 8: 'bridge',
 9: 'large vehicle', 10: 'small vehicle', 11: 'helicopter', 12: 'roundabout',
 13: 'soccer ball field', 14: 'swimming pool'}
```

**Punkt kontrolny spełniony** — 15 klas, w tym dwie istotne dla tego zadania: `small vehicle` i `large vehicle`.

### Krok 3.2. Ładowanie modelu

Model załadowano przez `@st.cache_resource`, a nie `@st.cache_data`: `cache_data` zwraca przy każdym wywołaniu kopię wyniku (dobre dla danych — tablic, tabel), natomiast model to zasób, który powinien istnieć w jednej instancji przez cały czas działania aplikacji.

### Krok 3.3. Pierwsza predykcja na całym obrazie naraz

Ultralytics, podobnie jak OpenCV, oczekuje obrazu w kolejności kanałów BGR, a wczytany obraz jest w RGB — stąd konieczne odwrócenie kolejności kanałów przed predykcją.

**Wynik rzeczywisty** (predykcja na całym obrazie `centrum_10cm.tif` naraz, próg `conf=0.25`, bez podziału na kafelki):

```
small vehicle    46
bridge            1
large vehicle     1
łącznie: 48 wykryć
```

**Punkt kontrolny spełniony** — model zwraca wynik bez błędu i rysuje ramki na obrazie, ale liczba wykryć jest rażąco niska: 48 obiektów (w tym jeden błędny `bridge`) na obrazie, na którym tylko na widocznych parkingach stoją setki pojazdów.

### Krok 3.4. Dlaczego wyników jest tak mało?

Model nie analizuje obrazu w pełnej rozdzielczości — przed predykcją skaluje go do rozmiaru wejścia sieci (rzędu 640–1024 px). Obraz 8000 × 8000 px zmniejszony ośmiokrotnie zamienia samochód o długości ok. 45 px (policzone w B2.2) w plamkę o długości 5–6 px, nierozpoznawalną dla modelu. To dokładnie ten sam mechanizm utraty informacji co przy przeliczaniu współrzędnych w niewłaściwym CRS w części A: operacja "działa" bez błędu, ale ukrywa dane istotne dla wyniku — tam przez niewłaściwą jednostkę, tutaj przez utratę rozdzielczości.

---

## B4. Wykrywanie i zaznaczanie obiektów

### Krok 4.2. Podział na kafelki

Obraz dzielony jest na kafelki 1024 × 1024 px (`TILE`), zachodzące na siebie o 128 px (`OVERLAP`), tak aby samochód leżący na granicy dwóch kafelków nie został w każdym z nich ucięty i pominięty.

**Odpowiedź na pytanie kontrolne — ile kafelków powstaje dla obrazu 8000 × 8000 px?**

Sprawdzono eksperymentalnie:

```
liczba kafelków: 81  (9 × 9)
```

Krok kafelkowania wynosi `TILE - OVERLAP = 896` px, co daje 9 pozycji na każdej osi (`0, 896, …, 7168`), stąd `9 × 9 = 81` kafelków.

### Krok 4.3. Wykrywanie na jednym kafelku i usuwanie duplikatów

Trzy mechanizmy rozwiązują trzy warianty tego samego problemu "ten sam obiekt policzony dwa razy":

- predykcja z `imgsz=TILE` — kafelek trafia do modelu bez dodatkowego zmniejszania, więc samochód zachowuje swoje ok. 45 px (w przeciwieństwie do kroku B3.3),
- `agnostic_nms=True` — bez tego jeden samochód mógłby zostać zwrócony dwukrotnie: jako `small vehicle` i jako `large vehicle`,
- warunek `inner` — samochód w pasie zakładki widzą dwa sąsiednie kafelki; zatrzymywany jest tylko w tym kafelku, w którego wewnętrznej części (z pominięciem połowy zakładki, 64 px od brzegu) leży jego środek.

Współrzędne narożników zwracane przez model są względem kafelka — dodanie położenia kafelka (`col`, `row`) przelicza je na współrzędne pikselowe całego obrazu, analogicznie do tego, jak w kroku B2 `transform` przelicza piksele całego obrazu na metry w `EPSG:2180` (dwa kolejne, niezależne układy odniesienia: kafelek → obraz → mapa).

### Krok 4.4–4.6. Przechowywanie wyników, rysowanie ramek, próg pewności

Wyniki detekcji (lista ramek) są trzymane w `st.session_state`, żeby przesunięcie suwaka progu pewności (`st.slider`) nie wymuszało ponownego uruchomienia modelu na 81 kafelkach — filtrowana jest tylko gotowa lista.

Ramki są rysowane na interaktywnym podglądzie z kroku B2.4 jedną serią punktów łączonych liniami, przerywaną między kolejnymi ramkami (rysowanie tysięcy osobnych serii byłoby zauważalnie wolne), a po najechaniu kursorem na środek ramki wyświetlana jest klasa i pewność detekcji.

![Ogólny widok wykrytych pojazdów przy progu pewności 0,50](simple_cars_detector/images/img2.png)

![Przybliżony fragment z etykietą po najechaniu kursorem oraz tabela wyników](simple_cars_detector/images/img3.png)

![Ten sam obraz przy podniesionym progu pewności do 0,80 — mniej, ale pewniejszych wykryć](simple_cars_detector/images/img4.png)

**Wyniki rzeczywiste (`centrum_10cm.tif`, pełny obraz podzielony na 81 kafelków):**

| Próg pewności (`conf`) | Liczba wykrytych pojazdów |
|---|---|
| 0,10 | 1563 |
| 0,25 | 1422 |
| 0,50 | 1223 |
| 0,80 | 375 |

**Punkt kontrolny spełniony** — przy domyślnym progu 0,25 aplikacja znajduje 1422 pojazdy, czyli niemal trzydziestokrotnie więcej niż 48 wykryć bez kafelkowania (krok B3.3). Podniesienie progu do 0,50 i 0,80 w sposób przewidywalny redukuje liczbę wykryć (odpowiednio do 1223 i 375), zgodnie ze zrzutami ekranu z aplikacji.

### Krok 4.7. Tabela wyników ze współrzędnymi na mapie

Dla każdego wykrytego pojazdu obliczono jego środek w pikselach, a następnie przeliczono go na współrzędne mapy tą samą metodą co w zadaniu z kroku B2 (mnożenie przez `transform`). Rzutowanie środka na `float64` jest tu istotne z innego powodu niż zaokrąglenie `int()` w zadaniu z kroku B2: model zwraca współrzędne jako `float32` (ok. 7 cyfr znaczących), a współrzędne w `EPSG:2180` są liczbami rzędu 6 cyfr przed przecinkiem (np. `423601.67`) — w `float32` środek ramki straciłby dokładność rzędu centymetrów.

**Wyniki rzeczywiste** — przykładowy wiersz tabeli (widoczny na zrzucie ekranu powyżej): klasa `small vehicle`, pewność `0,82`, piksel `(177, 605)` odpowiadający `x = 423601,67`, `y = 312113,49` w `EPSG:2180`.

**Punkt kontrolny spełniony** — kolumny `x`/`y` mieszczą się dokładnie w zakresie wyznaczonym przez narożniki obrazu z zadania w kroku B2 (`x` ∈ [423584, 424384], `y` ∈ [311374, 312174]), co potwierdza spójność przeliczenia piksel → mapa na całej szerokości i wysokości obrazu.

---

## Podsumowanie części B

Ćwiczenie pokazało, że dokładnie ta sama zasada, która rządziła częścią A ("dane przestrzenne = dane + geometria + CRS"), obowiązuje też dla rastra, tylko w innej formie: **obraz GeoTIFF = siatka pikseli + `transform` + `crs`**. Bez `transform` plik `centrum_10cm.tif` byłby nieodróżnialny od zwykłego zdjęcia 8000 × 8000 px — dopiero mnożenie `transform * (kolumna, wiersz)` nadaje pikselom sens fizyczny, identycznie jak `geometry` nadawała go wierszom tabeli CSV w A4. Zadanie z kroku B2 (współrzędne czterech narożników obrazu: lewy-górny `(423584, 312174)`, prawy-dolny `(424384, 311374)`) potwierdziło to wprost — różnica współrzędnych między narożnikami dokładnie odtwarza rozmiar obrazu obliczony z liczby pikseli i rozdzielczości (`8000 px × 0,10 m = 800 m`).

Druga część ćwiczenia (B3–B4) pokazała analogiczny do części A mechanizm "cichej" utraty jakości wyniku bez żadnego błędu programu: predykcja na całym obrazie 8000 × 8000 px naraz zwróciła zaledwie 48 obiektów, mimo że na ortofotomapie widać setki samochodów — nie dlatego, że model się mylił, lecz dlatego, że domyślne skalowanie wejścia sieci zmniejszyło samochody o długości ok. 45 px do nierozróżnialnych plamek 5–6 px. Podział obrazu na 81 zachodzących na siebie kafelków 1024×1024 px i analiza każdego z osobna w natywnej rozdzielczości modelu podniosła liczbę wykryć przy tym samym progu pewności (`conf=0,25`) do 1422 — niemal trzydziestokrotnie, bez zmiany samego modelu ani jego wag.

Końcowy etap (B4.6–B4.7) zamknął pętlę między światem pikseli a światem mapy: wykryte ramki, rysowane i filtrowane w pikselach obrazu, trafiają do tabeli wyników, w której środek każdego pojazdu ma już współrzędne `x`, `y` w `EPSG:2180`, gotowe do dalszego wykorzystania — np. jako warstwa punktowa wczytywalna z powrotem do GeoPandas (część A) albo do QGIS, tym samym spinając w jedną całość pracę z danymi wektorowymi i rastrowymi wykonaną w tym laboratorium.
