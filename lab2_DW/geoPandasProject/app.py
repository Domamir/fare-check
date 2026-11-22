import streamlit as st
import geopandas as gpd
import rasterio
import shapely
from shapely.geometry import Point, Polygon
import pandas as pd
import streamlit.components.v1 as components
from pyproj import Geod
import matplotlib.pyplot as plt
from streamlit_folium import st_folium
from pathlib import Path

st.title("Lab 2 – GeoPandas")

rynek = Point(17.9226, 50.6681)          # (x, y) = (longitude, latitude)
square = Polygon([(17.92, 50.66), (17.93, 50.66), (17.93, 50.67), (17.92, 50.67)])

places = gpd.GeoDataFrame(
    {"name": ["Rynek", "Square"]},
    geometry=[rynek, square],
    crs="EPSG:4326",                     # WGS 84 - longitude/latitude in degrees
)

raw = pd.read_csv("dane/pm25_sensors.csv", parse_dates=["measured_at"])
st.write("Rozmiar danych:", raw.shape)

st.subheader("Pierwsze 10 wierszy")
st.dataframe(raw.head(10))

st.subheader("Statystyki opisowe")
st.dataframe(raw[["lat", "lon", "pm25"]].describe())

st.subheader("Braki danych")
st.dataframe(raw.isna().sum())

st.subheader("Duplikaty")
st.write("Liczba zduplikowanych wierszy:", raw.duplicated().sum())

# Czyszczenie danych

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

st.subheader("Dane po czyszczeniu")
st.write(report)

st.subheader("Statystyki opisowe po czyszczeniu")
st.dataframe(df[["lat", "lon", "pm25"]].describe())

df[["lat", "lon", "pm25"]].describe().round(2)

# Wizualizacja

sensors = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(df["lon"], df["lat"]),   # x = lon, y = lat!
    crs="EPSG:4326",
)

st.subheader("Sensors")
st.write(sensors.head())

st.subheader("Typ geometryczny")
st.write(sensors.geom_type.unique())

st.subheader("CRS")
st.write(sensors.crs)

st.subheader("Total bounds")
st.write(sensors.total_bounds)         # [minx, miny, maxx, maxy]

st.subheader("Interaktywna mapa")
m = sensors.explore(column="pm25", cmap="Oranges", marker_kwds={"radius": 6})
components.html(m.get_root().render(), height=500)

# Układy współrzędnych

a, b = sensors.geometry.iloc[0], sensors.geometry.iloc[1]
opole_length = a.distance(b)

st.subheader("Odległość w stopniach")
st.write(opole_length)

sensors_m = sensors.to_crs("EPSG:2180")

st.subheader("Poprawna odległość po przeskalowaniu")
st.write(sensors_m.geometry.iloc[0].distance(sensors_m.geometry.iloc[1]))

sensors_m.head(3)[["sensor_id", "geometry"]]


gdansk, zakopane = (18.6466, 54.3520), (19.9496, 49.2992)
pts = gpd.GeoSeries.from_xy([gdansk[0], zakopane[0]], [gdansk[1], zakopane[1]], crs="EPSG:4326")

_, _, true_m = Geod(ellps="WGS84").inv(*gdansk, *zakopane)

st.subheader("Odległość Zakopne-Gdańsk")
st.write(f"WGS84 - geodesic: {true_m / 1000:8.1f} km")

for crs in ["EPSG:3857", "EPSG:2180"]:
    p = pts.to_crs(crs)
    d = p.iloc[0].distance(p.iloc[1])
    st.write(f"{crs}: {d / 1000:8.1f} km | error {100 * (d / true_m - 1):+.2f} %")


# Poligony: dzielnice Opola

districts = gpd.read_file("dane/opole_districts.geojson")
st.subheader("Dzielnice Opola")
st.write(len(districts), districts.crs)
st.write(districts.head())

districts = districts.to_crs("EPSG:2180")
districts["area_km2"] = districts.area / 1e6        # m² -> km²,

st.subheader("Opole, dane metryczne")
st.write(f"City area: {districts['area_km2'].sum():.1f} km²")
st.write(districts.sort_values("area_km2", ascending=False).head())

st.subheader("Mapa")
ax = districts.plot(column="area_km2", cmap="Blues", legend=True,
                    edgecolor="white", figsize=(7, 7))
ax.set_title("Opole districts by area [km²]")
ax.set_axis_off()
st.pyplot(ax.get_figure())

# Złączenie przestrzenne

joined = gpd.sjoin(
    sensors_m,                                   # left: points
    districts[["name", "geometry"]],             # right: polygons (only the columns we need)
    how="left",
    predicate="within",                          # point lies within polygon
)

st.subheader("Punkty w poligonach")
st.write(len(joined), joined["name"].isna().sum())
st.write(joined[["sensor_id", "pm25", "name"]].head())

stats = (joined.groupby("name")
               .agg(pm25_mean=("pm25", "mean"), sensor_count=("pm25", "size"))
               .round(1))

summary = districts.merge(stats, on="name", how="left")
summary.sort_values("pm25_mean", ascending=False).head()

reliable = summary[summary["sensor_count"] >= 3]

st.subheader("Średnia z sensorów dla danych dzielnic")
st.write(reliable.nlargest(3, "pm25_mean")[["name", "pm25_mean", "sensor_count"]])

map = summary.explore(column="pm25_mean", cmap="Oranges", scheme="quantiles", k=5,
                legend_kwds={"caption": "mean PM2.5 [µg/m³]"},
                missing_kwds={"color": "lightgray", "label": "no sensors"})

st.subheader("Mapa interaktywna - średnia PM2.5")
st_folium(map, width=700, height=500)

# Bufory

schools = gpd.read_file("dane/opole_schools.geojson").to_crs("EPSG:2180")

buffers = schools.copy()
buffers["geometry"] = schools.buffer(500)          # metres, because EPSG:2180

st.subheader("Buffers")
st.write(buffers.head(3))

near_schools = gpd.sjoin(sensors_m, buffers[["name", "geometry"]], predicate="within")

st.subheader("Szkoły w Opolu")
st.write("schools:", len(schools))
st.write("schools with a sensor within 500 m:", near_schools["name"].nunique())
st.write(f"mean PM2.5 near schools: {near_schools['pm25'].mean():.1f} µg/m³")

city = districts.union_all()
coverage = buffers.union_all().intersection(city).area / city.area
st.subheader("Jaka część miasta leży 500 m od jakiejś szkoły?")
st.write(f"{coverage:.1%} of the city")

school_map = districts.explore(color="gray", style_kwds={"fillOpacity": 0.05}, name="districts")
buffers.explore(m=school_map, color="orange", name="500 m buffers")
sensors_m.explore(m=school_map, color="black", marker_kwds={"radius": 3}, name="sensors")

st.subheader("Mapa interaktywna - szkoły i czujniki PM2.5")
st_folium(school_map, width=700, height=500)

# Zapis wyników

out = Path("wyniki")
out.mkdir(exist_ok=True)

# GeoPackage: many layers in one file, any CRS - the default choice
summary.to_file(out / "pm25.gpkg", layer="districts", driver="GPKG")
sensors_m.to_file(out / "pm25.gpkg", layer="sensors", driver="GPKG")

# GeoJSON: for web applications - always save it in EPSG:4326
summary.to_crs("EPSG:4326").to_file(out / "pm25_districts.geojson", driver="GeoJSON")

gpd.list_layers(out / "pm25.gpkg")

check = gpd.read_file(out / "pm25.gpkg", layer="districts")

st.subheader("Sprawdzamy poprawność ekportu danych")
st.write(len(check), check.crs)