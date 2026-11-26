# Sprawozdanie -- ćwiczenie z GeoPandas

## 1. Cel ćwiczenia

Celem ćwiczenia było wczytanie, oczyszczenie i przedstawienie na mapie
danych o stężeniu PM2.5 w Opolu. Do wykonania zadania wykorzystano
Python, GeoPandas oraz aplikację Streamlit.

## 2. Przygotowanie środowiska

Projekt wykonano w aplikacji Streamlit, która pozwala wyświetlać tabele,
wyniki obliczeń i interaktywne mapy w przeglądarce.

Struktura katalogów:

``` text
lab_geo/
├── app.py
└── dane/
    └── pm25_sensors.csv
```

W terminalu, w katalogu `lab_geo`, wykonano polecenia:

``` bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install geopandas rasterio matplotlib mapclassify folium jupyter streamlit streamlit-folium
```

Kod aplikacji zapisano w pliku `app.py`. Aplikację uruchomiono
poleceniem:

``` bash
streamlit run app.py
```

Następnie otwarto adres wyświetlony w terminalu, zazwyczaj
`http://localhost:8501`.

## 3. Przebieg ćwiczenia

### A1. Geometria i GeoDataFrame

**Krok 1. Utworzenie punktu i wielokąta**

Kod:

``` python
from shapely.geometry import Point, Polygon

rynek = Point(17.9226, 50.6681)

square = Polygon([
    (17.92, 50.66),
    (17.93, 50.66),
    (17.93, 50.67),
    (17.92, 50.67)
])
```

**Wynik:**

![alt text](screens/image1.png)

Utworzono punkt reprezentujący Rynek w Opolu oraz
kwadrat zdefiniowany za pomocą czterech wierzchołków. Współrzędne punktu
podano w kolejności: najpierw długość geograficzna (X), a następnie
szerokość geograficzna (Y).

**Krok 2. Utworzenie GeoDataFrame**

Kod:

``` python
places = gpd.GeoDataFrame(
    {"name": ["Rynek", "Square"]},
    geometry=[rynek, square],
    crs="EPSG:4326"
)

places_display = places.copy()
places_display["geometry"] = places_display.geometry.to_wkt()
st.dataframe(places_display, use_container_width=True)

st.write("Układ współrzędnych:", places.crs)
st.write("Typy geometrii:", places.geom_type.tolist())
```

**Wynik:**

![alt text](screens/image2.png)
![alt text](screens/image3.png)

Utworzono GeoDataFrame zawierający punkt i wielokąt.
Przypisano mu układ współrzędnych EPSG:4326 (WGS 84). Typy geometrii to
Point i Polygon.

### A2. Wczytanie i analiza surowych danych

**Krok 1. Wczytanie pliku CSV**

Kod:

``` python
raw = pd.read_csv(
    "dane/pm25_sensors.csv",
    parse_dates=["measured_at"]
)

st.write("Rozmiar:", raw.shape)
st.write("Pierwsze 10 wierszy:", raw.head(10))
```

**Wynik:**
![alt text](screens/image4.png)

Wczytano dane pomiarowe z pliku `pm25_sensors.csv`.
Tabela zawiera 145 wierszy i 5 kolumn.

**Krok 2. Sprawdzenie statystyk danych, braków i duplikatów**

Kod:

``` python
st.write("Opis danych:", raw[["lat", "lon", "pm25"]].describe())

st.write("Braki danych:", raw.isna().sum())
st.write("Duplikaty:", raw.duplicated().sum())
```

**Wynik:**
![alt text](screens/image5.png)

Sprawdzono wartości minimalne, maksymalne, średnie i
odchylenia standardowe dla współrzędnych oraz pomiarów PM2.5. Zwrócono
uwagę na podejrzane wartości, w szczególności minimum `pm25` równe
`-999`. Jak widać na statystykach, zarówno `lat`, jak i `lon`
przyjmują wartości minimalne około 17 i maksymalne około 50. Opole
leży na szerokości geograficznej około 50,7°N i długości około 17,9°E.
Oznacza to, że w niektórych rekordach wartości `lat` i `lon` zostały
zamienione miejscami.
W danych wykryto 3 braki w kolumnie `lat`, 4 braki w
kolumnie `lon` oraz 5 zduplikowanych wierszy. Występowanie braków i
duplikatów oznacza, że dane wymagają oczyszczenia przed dalszą analizą.


### A3. Czyszczenie danych

Kod:

``` python
df = raw.copy()
report = {"input rows": len(df)}

# 1. Duplicates - the same message sent twice
df = df.drop_duplicates()
report["after drop_duplicates"] = len(df)

# 2. Rows without coordinates cannot be placed on a map
df = df.dropna(subset=["lat", "lon"])
report["after dropna"] = len(df)

# 3. Swapped coordinates: in Poland lat is 49-55 and lon is 14-24
swapped = df["lat"].between(14, 24.5) & df["lon"].between(49, 55)
df.loc[swapped, ["lat", "lon"]] = df.loc[swapped, ["lon", "lat"]].to_numpy()
report["swapped rows fixed"] = int(swapped.sum())

# 4. -999 is the sensor's error code, not a measurement
df = df[df["pm25"] >= 0].reset_index(drop=True)
report["clean rows"] = len(df)

st.write("Raport czyszczenia danych: ", report)
st.write("Opis danych po czyszczeniu: ", df[["lat", "lon", "pm25"]].describe())
```

**Wynik:**
![alt text](screens/image6.png)

Po wykonaniu czyszczenia liczba rekordów zmniejszyła się ze 145 do 130. Usunięto 5 duplikatów oraz 6 rekordów bez kompletnych współrzędnych. Wykryto i poprawiono 3 rekordy, w których zamieniono miejscami szerokość i długość geograficzną. Następnie usunięto pomiary oznaczone wartością -999, które stanowią kod błędu czujnika, a nie rzeczywisty wynik pomiaru. Jak widać w statystykach, po czyszczeniu wszystkie 130 rekordów ma poprawne współrzędne, które mieszczą się w przybliżeniu w zakresie 50,62–50,77 dla lat oraz 17,79–18,02 dla lon. Średnie stężenie PM2.5 wynosi około 18,86. Otrzymany zbiór danych jest gotowy do dalszej analizy przestrzennej i wyświetlenia na mapie.

### A4. Utworzenie GeoDataFrame i mapa czujników

Kod:

``` python
sensors = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(df["lon"], df["lat"]),
    crs="EPSG:4326",
)
st.write("Pierwsze 5 wierszy:", sensors.head())
st.write("Typy geometrii:", sensors.geom_type.unique())
st.write("Układ współrzędnych:", sensors.crs)
st.write("Granice danych:", sensors.total_bounds)
```

**Wynik:**
![alt text](screens/image7.png)

**Wyjaśnienie:**Oczyszczoną tabelę przekształcono w GeoDataFrame.
Funkcja `points_from_xy()` utworzyła punkty na podstawie współrzędnych.
Jako pierwszą podano długość geograficzną (`lon`), czyli X, a jako drugą
szerokość geograficzną (`lat`), czyli Y. Wszystkie obiekty mają geometrię typu Point, a układ
współrzędnych to EPSG:4326. Granice danych wynoszą w przybliżeniu
`[17.79, 50.62, 18.02, 50.77]`, co wskazuje na obszar Opola.

**Wyświetlenie mapy czujników PM2.5**

Kod:

``` python
sensor_map = sensors.explore(
    column="pm25",
    cmap="Oranges",
    marker_kwds={"radius": 6},
    tooltip=["pm25"]
)

st_folium(sensor_map, width=None, height=600)
```

**Wynik:**
![alt text](screens/image8.png)

Na mapie przedstawiono lokalizacje czujników PM2.5.
Kolor punktów zależy od wartości pomiaru, a po wskazaniu punktu można
odczytać wartość PM2.5. Wszystkie czujniki znajdują się na obszarze
Opola.

### Eksperyment -- zamiana współrzędnych

**Krok 1. Utworzenie GeoDataFrame z błędną kolejnością współrzędnych**

Kod:

``` python
sensors_wrong = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(
        df["lat"],
        df["lon"]
    ),
    crs="EPSG:4326"
)
```
Celowo zamieniono kolejność argumentów funkcji
`points_from_xy()`. Jako X przekazano `lat`, a jako Y `lon`. Jest to
niepoprawne dla współrzędnych geograficznych.

**Krok 2. Wyświetlenie mapy z błędnymi współrzędnymi**

Kod:

``` python
wrong_map = sensors_wrong.explore(
    column="pm25",
    cmap="Oranges",
    marker_kwds={"radius": 6},
    tooltip=["pm25"]
)

st_folium(wrong_map, width=None, height=600)
```

**Wynik:**

```{=html}
<!-- Wstaw zrzut ekranu z mapą po zamianie współrzędnych. -->
```
**Wyjaśnienie:** Po zamianie współrzędnych punkty nie znajdują się już w
Opolu. Zostały umieszczone w innym miejscu, ponieważ program potraktował
szerokość geograficzną jako długość, a długość jako szerokość.
Eksperyment pokazuje, jak ważna jest prawidłowa kolejność współrzędnych.


### A5. Układy współrzędnych

**Krok 1. Porównanie odległości w różnych układach współrzędnych**

Kod:

```python
a, b = sensors.geometry.iloc[0], sensors.geometry.iloc[1]
st.write("Odległość między czujnikami: ", a.distance(b))

sensors_m = sensors.to_crs("EPSG:2180")
st.write("Odległość między czujnikami w układzie 2180: ", sensors_m.geometry.iloc[0].distance(sensors_m.geometry.iloc[1]))
st.write("Pierwsze 3 czujniki w układzie 2180: ", sensors_m.head(3)[["sensor_id", "geometry"]])

```

**Wynik:**

![alt text](screens/a5-1.png)

Sprawdzono odległość między dwoma pierwszymi czujnikami. W układzie EPSG:4326 wynik wynosi około 0,045 stopnia, dlatego nie można bezpośrednio interpretować go jako odległości w metrach. Następnie przekształcono dane do układu EPSG:2180, który wykorzystuje jednostki metryczne. Otrzymana odległość wynosi około 4906 m.

**Krok 2. Porównanie układów EPSG:3857 i EPSG:2180**

Kod:

```python
gdansk, zakopane = (18.6466, 54.3520), (19.9496, 49.2992)
pts = gpd.GeoSeries.from_xy([gdansk[0], zakopane[0]], [gdansk[1], zakopane[1]], crs="EPSG:4326")

_, _, true_m = Geod(ellps="WGS84").inv(*gdansk, *zakopane)
st.write(f"geodesic : {true_m / 1000:8.1f} km")

for crs in ["EPSG:3857", "EPSG:2180"]:
    p = pts.to_crs(crs)
    d = p.iloc[0].distance(p.iloc[1])
    st.write(f"{crs}: {d / 1000:8.1f} km   error {100 * (d / true_m - 1):+.2f} %")
```

**Wynik:**

![alt text](screens/a5-2.png)

Porównano odległość między Gdańskiem a Zakopanem w dwóch układach współrzędnych z odległością geodezyjną. Wynik geodezyjny wynosi około 569,3 km. W EPSG:2180 otrzymano około 568,9 km, czyli błąd wynosi zaledwie -0,07%. Natomiast w EPSG:3857 odległość wynosi około 922,8 km, co daje błąd około +62%.

Układ EPSG:4326 nadaje się do przechowywania współrzędnych geograficznych, natomiast do obliczania odległości należy stosować odpowiedni układ metryczny, np. EPSG:2180 dla Polski. EPSG:3857 jest wykorzystywany głównie do wyświetlania map internetowych, ponieważ powoduje znaczne zniekształcenia odległości.


### A6. Poligony – dzielnice Opola

**Krok 1. Wczytanie danych i obliczenie powierzchni dzielnic**

Kod:

```python
districts = gpd.read_file("dane/opole_districts.geojson")
st.write(len(districts), districts.crs)
st.write(districts.head())

districts = districts.to_crs("EPSG:2180")
districts["area_km2"] = districts.area / 1e6

st.write(f"City area: {districts['area_km2'].sum():.1f} km²")
st.write(districts.sort_values("area_km2", ascending=False).head())
```

**Wynik:**

![alt text](screens/a6-1.png)

Wczytano warstwę poligonową przedstawiającą dzielnice Opola za pomocą funkcji `gpd.read_file()`. Dane zawierają 29 dzielnic i początkowo wykorzystują układ współrzędnych EPSG:4326. Następnie przekształcono je do układu EPSG:2180, aby poprawnie obliczyć powierzchnię. Powierzchnię przeliczono z metrów kwadratowych na kilometry kwadratowe. Łączna powierzchnia miasta wynosi około 148,8 km². Największą dzielnicą są Czarnowąsy (około 14,1 km²), a najmniejszą Borki (około 0,66 km²).

**Krok 2. Wizualizacja powierzchni dzielnic**

Kod:

```python
fig, ax = plt.subplots(figsize=(7, 7))

districts.plot(
    column="area_km2",
    cmap="Blues",
    legend=True,
    edgecolor="white",
    ax=ax
)

ax.set_title("Opole districts by area [km²]")
ax.set_axis_off()

st.pyplot(fig)
plt.close(fig)
```

**Wynik:**

![alt text](screens/a6-2.png)

Przedstawiono mapę dzielnic Opola, na której kolor poszczególnych poligonów zależy od ich powierzchni. Wykorzystano skalę kolorów `Blues` oraz legendę ułatwiającą porównanie wielkości dzielnic. Mapa pozwala szybko zauważyć różnice w powierzchni poszczególnych obszarów.

Obliczanie powierzchni wymaga zastosowania układu współrzędnych wykorzystującego jednostki metryczne. Bez wcześniejszej konwersji do EPSG:2180 funkcja `.area` obliczałaby powierzchnię w stopniach kwadratowych, a GeoPandas wyświetliłby ostrzeżenie o geograficznym układzie współrzędnych. Otrzymana mapa umożliwia wizualne porównanie powierzchni dzielnic Opola.


### A7. Złączenie przestrzenne

**Krok 1. Przypisanie czujników do dzielnic**

Kod:

```python
joined = gpd.sjoin(
    sensors_m,
    districts[["name", "geometry"]],
    how="left",
    predicate="within",
)

st.write(len(joined), joined["name"].isna().sum())
st.write(joined[["sensor_id", "pm25", "name"]].head())
```

**Wynik:**

![alt text](screens/a7-1.png)

Wykonano złączenie przestrzenne za pomocą funkcji `gpd.sjoin()`. Każdemu czujnikowi przypisano nazwę dzielnicy, w której się znajduje. Wykorzystano relację `within`, która sprawdza, czy punkt znajduje się wewnątrz poligonu. Wynik zawiera 130 rekordów, a żaden czujnik nie pozostał bez przypisanej dzielnicy.

**Krok 2. Obliczenie średniego stężenia PM2.5 w dzielnicach**

Kod:

```python
stats = (joined.groupby("name")
              .agg(pm25_mean=("pm25", "mean"), sensor_count=("pm25", "size"))
              .round(1))

summary = districts.merge(stats, on="name", how="left")
st.write(summary.sort_values("pm25_mean", ascending=False).head())

reliable = summary[summary["sensor_count"] >= 3]
st.write(reliable.nlargest(3, "pm25_mean")[["name", "pm25_mean", "sensor_count"]])
```

**Wynik:**

![alt text](screens/a7-2.png)

Dane pogrupowano według nazw dzielnic, a następnie obliczono średnie stężenie PM2.5 oraz liczbę czujników w każdej dzielnicy. Wyniki połączono z warstwą poligonową dzielnic. Dodatkowo uwzględniono tylko dzielnice posiadające co najmniej 3 czujniki, aby ograniczyć wpływ pojedynczych pomiarów.

Najwyższe średnie stężenie PM2.5 odnotowano w Starym Mieście (29,6 µg/m³), następnie w Śródmieściu (26,8 µg/m³) i na Zaodrzu (22,5 µg/m³).

**Krok 3. Utworzenie kartogramu**

Kod:

```python
m = summary.explore(
    column="pm25_mean",
    cmap="Oranges",
    scheme="quantiles",
    k=5,
    legend_kwds={"caption": "mean PM2.5 [µg/m³]"},
    missing_kwds={"color": "lightgray", "label": "no sensors"}
)

st_folium(m, width=700, height=600)
```

**Wynik:**

![alt text](screens/a7-3.png)

Utworzono interaktywną mapę przedstawiającą średnie stężenie PM2.5 w poszczególnych dzielnicach Opola. Zastosowano pięć klas kolorystycznych wyznaczonych metodą kwantyli (`quantiles`). Dzielnice bez czujników oznaczono kolorem szarym. Dzięki temu można porównać poziom zanieczyszczenia powietrza na różnych obszarach miasta.
![alt text](image.png)
Złączenie przestrzenne pozwoliło przypisać wszystkie 130 czujników do odpowiednich dzielnic Opola. Wykazano różnice w średnim stężeniu PM2.5 pomiędzy poszczególnymi obszarami. Najwyższe wartości odnotowano w Starym Mieście. Trzy dzielnice nie posiadają żadnego czujnika, dlatego nie można dla nich obliczyć średniego stężenia na podstawie dostępnych danych.


### A8. Bufory

**Krok 1. Utworzenie buforów wokół szkół**

Kod:

```python
schools = gpd.read_file("dane/opole_schools.geojson").to_crs("EPSG:2180")

buffers = schools.copy()
buffers["geometry"] = schools.buffer(500)

st.write("Liczba szkół:", len(schools))
st.write(buffers.head(3))
```

**Wynik:**

![alt text](screens/a8-1.png)

Wczytano dane dotyczące lokalizacji szkół w Opolu. Następnie utworzono bufory o promieniu 500 metrów wokół każdej szkoły. Wykorzystano układ EPSG:2180, dzięki czemu odległość została prawidłowo określona w metrach.

**Krok 2. Analiza czujników w pobliżu szkół**

Kod:

```python
near_schools = gpd.sjoin(
    sensors_m,
    buffers[["name", "geometry"]],
    predicate="within"
)

st.write("Liczba szkół:", len(schools))
st.write("Szkoły z czujnikiem w promieniu 500 m:",
         near_schools["name"].nunique())
st.write(f"Średnie PM2.5 przy szkołach: "
         f"{near_schools['pm25'].mean():.1f} µg/m³")
```

**Wynik:**

![alt text](screens/a8-2.png)

Wykonano złączenie przestrzenne czujników z buforami szkół. Sprawdzono, ile szkół posiada przynajmniej jeden czujnik w promieniu 500 metrów. Następnie obliczono średnie stężenie PM2.5 dla czujników znajdujących się w zasięgu buforów. Wynik wskazuje, że 11 z 19 szkół ma czujnik w pobliżu, a średnie stężenie PM2.5 wynosi około 22,3 µg/m³.

**Krok 3. Obliczenie pokrycia miasta buforami**

Kod:

```python
city = districts.union_all()
coverage = buffers.union_all().intersection(city).area / city.area

st.write(f"Pokrycie miasta: {coverage:.1%}")
```

**Wynik:**

![alt text](screens/a8-3.png)

Połączono wszystkie bufory w jedną geometrię, aby uniknąć wielokrotnego liczenia obszarów, w których bufory się nakładają. Następnie ograniczono ich zasięg do granic miasta. Obliczono, że bufory szkół obejmują około 9,5% powierzchni Opola.

**Krok 4. Wizualizacja warstw na mapie**

**Wynik:**

![alt text](screens/a8-3.png)

Na mapie przedstawiono trzy warstwy: granice dzielnic, bufory o promieniu 500 metrów wokół szkół oraz lokalizacje czujników PM2.5. Wykorzystano bibliotekę Folium, która umożliwia wyświetlanie i niezależne włączanie oraz wyłączanie poszczególnych warstw.

Analiza wykazała, że 11 z 19 szkół posiada czujnik PM2.5 w promieniu 500 metrów. Średnie stężenie PM2.5 w pobliżu szkół wynosi około 22,3 µg/m³. Bufory obejmują około 9,5% powierzchni miasta. Pozwala to określić, jaki obszar Opola znajduje się w bezpośrednim sąsiedztwie szkół.

### A9. Zapis wyników

**Krok 1. Utworzenie katalogu i zapis danych w formacie GeoPackage i GeoJSON**

Kod:

```python
out = Path("wyniki")
out.mkdir(exist_ok=True)

summary.to_file(out / "pm25.gpkg", layer="districts", driver="GPKG")
sensors_m.to_file(out / "pm25.gpkg", layer="sensors", driver="GPKG")

gpd.list_layers(out / "pm25.gpkg")

summary.to_crs("EPSG:4326").to_file(
    out / "pm25_districts.geojson",
    driver="GeoJSON"
)
```

Utworzono katalog `wyniki`, w którym zapisano dane przestrzenne w formacie GeoPackage (`.gpkg`). W jednym pliku umieszczono dwie warstwy: `districts`, zawierającą dane dotyczące dzielnic i stężenia PM2.5, oraz `sensors`, zawierającą lokalizacje czujników. Następnie sprawdzono dostępne warstwy za pomocą funkcji `gpd.list_layers()`.

![alt text](screens/a9-2.png)

Dodatkowo zapisano warstwę dzielnic w formacie GeoJSON. Przed zapisem zmieniono układ współrzędnych na EPSG:4326, który jest wykorzystywany m.in. w aplikacjach internetowych i mapach webowych.

**Krok 3. Sprawdzenie poprawności zapisu**

Kod:

```python
check = gpd.read_file(out / "pm25.gpkg", layer="districts")
st.write(len(check), check.crs)
```

**Wynik:**
```
29 EPSG:2180
```

W celu sprawdzenia poprawności zapisu ponownie wczytano warstwę `districts` z pliku GeoPackage. Sprawdzono liczbę rekordów oraz układ współrzędnych. Otrzymano 29 wierszy i CRS EPSG:2180, co potwierdza poprawność zapisu danych.

**Krok 4. Weryfikacja zapisanych danych w QGIS**

**Wynik:**

![alt text](screens/qgis.png)

Zapisane pliki `pm25.gpkg` oraz `pm25_districts.geojson` otwarto w programie QGIS. Sprawdzono poprawność wyświetlania geometrii oraz zawartość warstw. W pliku GeoPackage widoczne są obie zapisane warstwy (`districts` i `sensors`), natomiast plik GeoJSON zawiera dane dotyczące dzielnic. Potwierdzono, że zapisane dane można ponownie wykorzystać w programach GIS.