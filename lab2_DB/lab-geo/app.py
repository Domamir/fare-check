import streamlit as st
import geopandas as gpd
import shapely
import folium
import pandas as pd
from streamlit_folium import st_folium  
from pyproj import Geod
import matplotlib.pyplot as plt
from pathlib import Path



from shapely.geometry import Point, Polygon

st.set_page_config(
    page_title="Laboratorium GIS",
    layout="wide"
)


#------------------------------------------------------------------------------
st.header("A1. Geometria i GeoDataFrame od zera")

# Tworzenie punktu - Rynek w Opolu
rynek = Point(17.9226, 50.6681)

square = Polygon([
    (17.92, 50.66),
    (17.93, 50.66),
    (17.93, 50.67),
    (17.92, 50.67)
])


st.write("Lokalizacja Rynku:", rynek)
st.write("Utworzony wielokąt:", square)
st.write("Pole wielokąta:", square.area)
st.write("Czy Rynek znajduje się w wielokącie?", square.contains(rynek))

places = gpd.GeoDataFrame(
    {"name": ["Rynek", "Square"]},
    geometry=[rynek, square],
    crs="EPSG:4326"
)

st.write("tabela przestrzenna:")

places_display = places.copy()
places_display["geometry"] = places_display.geometry.to_wkt()
st.dataframe(places_display, use_container_width=True)


#st.write("Typ obiektu:", type(places))
st.write("Układ współrzędnych:", places.crs)
st.write("Typy geometrii:", places.geom_type.tolist())

#------------------------------------------------------------------------------
st.header("A2. Wczytanie surowych danych")

raw = pd.read_csv("dane/pm25_sensors.csv", parse_dates=["measured_at"])
st.write("Rozmiar:", raw.shape)
st.write("Pierwsze 10 wierszy:", raw.head(10))


st.write("Opis danych:", raw[["lat", "lon", "pm25"]].describe())
st.write("NA:", raw.isna().sum())
st.write("Dublikaty:", raw.duplicated().sum())

#------------------------------------------------------------------------------
st.header("A3. Czyszczenie danych")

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

#------------------------------------------------------------------------------
st.header("A4. Z tabeli do GeoDataFrame")

sensors = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(df["lon"], df["lat"]),   # x = lon, y = lat!
    crs="EPSG:4326",
)
st.write("Pierwsze 5 wierszy:", sensors.head())
st.write("Typy geometrii:", sensors.geom_type.unique())
st.write("Układ współrzędnych:", sensors.crs)
st.write("Granice danych:", sensors.total_bounds)              # [minx, miny, maxx, maxy]

st.header("4. Mapa czujników PM2.5")

sensor_map = sensors.explore(
    column="pm25",
    cmap="Oranges",
    marker_kwds={"radius": 6},
    tooltip=["pm25"]
)

st_folium(
    sensor_map,
    width=None,
    height=600
)
#------------------------------------------------------------------------------
st.header("5. Eksperyment – zamiana współrzędnych")

sensors_wrong = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(
        df["lat"],  # BŁĘDNIE: latitude jako X
        df["lon"]   # BŁĘDNIE: longitude jako Y
    ),
    crs="EPSG:4326"
)

st.subheader("Mapa po zamianie współrzędnych")

wrong_map = sensors_wrong.explore(
    column="pm25",
    cmap="Oranges",
    marker_kwds={"radius": 6},
    tooltip=["pm25"]
)

st_folium(
    wrong_map,
    width=None,
    height=600
)

st.subheader("A5. Układy współrzędnych")

a, b = sensors.geometry.iloc[0], sensors.geometry.iloc[1]
st.write("Odległość między czujnikami: ", a.distance(b))

sensors_m = sensors.to_crs("EPSG:2180")
st.write("Odległość między czujnikami w układzie 2180: ", sensors_m.geometry.iloc[0].distance(sensors_m.geometry.iloc[1]))
st.write("Pierwsze 3 czujniki w układzie 2180: ", sensors_m.head(3)[["sensor_id", "geometry"]])

gdansk, zakopane = (18.6466, 54.3520), (19.9496, 49.2992)
pts = gpd.GeoSeries.from_xy([gdansk[0], zakopane[0]], [gdansk[1], zakopane[1]], crs="EPSG:4326")

_, _, true_m = Geod(ellps="WGS84").inv(*gdansk, *zakopane)
st.write(f"geodesic : {true_m / 1000:8.1f} km")

for crs in ["EPSG:3857", "EPSG:2180"]:
    p = pts.to_crs(crs)
    d = p.iloc[0].distance(p.iloc[1])
    st.write(f"{crs}: {d / 1000:8.1f} km   error {100 * (d / true_m - 1):+.2f} %")


#------------------------------------------------------------------------------

st.header("A6. Poligony: dzielnice Opola")

districts = gpd.read_file("dane/opole_districts.geojson")
st.write(len(districts), districts.crs)
st.write(districts.head())

districts = districts.to_crs("EPSG:2180")
districts["area_km2"] = districts.area / 1e6        # m² -> km²

st.write(f"City area: {districts['area_km2'].sum():.1f} km²")
st.write(districts.sort_values("area_km2", ascending=False).head())

fig, ax = plt.subplots(figsize=(5, 5))

districts.plot(
    column="area_km2",
    cmap="Blues",
    legend=True,
    edgecolor="white",
    ax=ax
)

ax.set_title("Opole districts by area [km²]")
ax.set_axis_off()
st.pyplot(fig, use_container_width=True)
plt.close(fig)

#------------------------------------------------------------------------------

st.header("A7. Złączenie przestrzenne")
joined = gpd.sjoin(
    sensors_m,                                   # left: points
    districts[["name", "geometry"]],             # right: polygons (only the columns we need)
    how="left",
    predicate="within",                          # point lies within polygon
)
st.write(len(joined), joined["name"].isna().sum())
st.write(joined[["sensor_id", "pm25", "name"]].head())

stats = (joined.groupby("name")
               .agg(pm25_mean=("pm25", "mean"), sensor_count=("pm25", "size"))
               .round(1))

summary = districts.merge(stats, on="name", how="left")
st.write(summary.sort_values("pm25_mean", ascending=False).head())

reliable = summary[summary["sensor_count"] >= 3]
st.write(reliable.nlargest(3, "pm25_mean")[["name", "pm25_mean", "sensor_count"]])

m = summary.explore(
    column="pm25_mean",
    cmap="Oranges",
    scheme="quantiles",
    k=5,
    legend_kwds={"caption": "mean PM2.5 [µg/m³]"},
    missing_kwds={"color": "lightgray", "label": "no sensors"}
)

st_folium(m, width=700, height=600)

#------------------------------------------------------------------------------

st.header("A8. Bufory")
schools = gpd.read_file("dane/opole_schools.geojson").to_crs("EPSG:2180")

buffers = schools.copy()
buffers["geometry"] = schools.buffer(500)          # metres, because EPSG:2180
st.write(buffers.head(3))

near_schools = gpd.sjoin(sensors_m, buffers[["name", "geometry"]], predicate="within")

st.write("liczba szkół:", len(schools))
st.write("szkoły z czujnikiem w odległości 500 m:", near_schools["name"].nunique())
st.write(f"średnia wartość PM2.5 w pobliżu szkółS: {near_schools['pm25'].mean():.1f} µg/m³")

city = districts.union_all()
coverage = buffers.union_all().intersection(city).area / city.area
st.write(f"{coverage:.1%} of the city")

districts_map = districts.to_crs("EPSG:4326")
buffers_map = buffers.to_crs("EPSG:4326")
sensors_map = sensors_m.to_crs("EPSG:4326")

# Utworzenie mapy
m = folium.Map(
    location=[50.67, 17.92],
    zoom_start=12
)

# Warstwa dzielnic
folium.GeoJson(
    districts_map,
    name="Dzielnice",
    style_function=lambda x: {
        "fillColor": "gray",
        "color": "gray",
        "fillOpacity": 0.05,
        "weight": 1
    }
).add_to(m)

# Warstwa buforów szkół
folium.GeoJson(
    buffers_map,
    name="Bufory 500 m",
    style_function=lambda x: {
        "fillColor": "orange",
        "color": "orange",
        "fillOpacity": 0.3,
        "weight": 1
    }
).add_to(m)

# Warstwa czujników
for _, row in sensors_map.iterrows():
    point = row.geometry

    folium.CircleMarker(
        location=[point.y, point.x],
        radius=3,
        color="black",
        fill=True,
        fill_color="black",
        fill_opacity=1,
        tooltip=f"PM2.5: {row['pm25']}"
    ).add_to(m)

# Kontrola warstw
folium.LayerControl().add_to(m)

st.subheader("Mapa szkół, buforów i czujników")
st_folium(m, width=None, height=600)


st.header("A9. Zapis wyników")

out = Path("wyniki")
out.mkdir(exist_ok=True)

# GeoPackage: many layers in one file, any CRS - the default choice
summary.to_file(out / "pm25.gpkg", layer="districts", driver="GPKG")
sensors_m.to_file(out / "pm25.gpkg", layer="sensors", driver="GPKG")

# GeoJSON: for web applications - always save it in EPSG:4326
summary.to_crs("EPSG:4326").to_file(out / "pm25_districts.geojson", driver="GeoJSON")
gpd.list_layers(out / "pm25.gpkg")

check = gpd.read_file(out / "pm25.gpkg", layer="districts")
st.write(len(check), check.crs)