
from flask import Flask, request, render_template_string
import pandas as pd
import numpy as np
import folium
import plotly.express as px
import io

app = Flask(__name__)

def demo_data():
    return pd.DataFrame({
        "Region": ["Chennai", "Coimbatore", "Madurai", "Salem",
                   "Trichy", "Erode", "Tirunelveli", "Vellore"],
        "Sales": [95000, 85000, 78000, 62000, 90000, 55000, 72000, 68000],
        "Stores": [12, 3, 2, 5, 8, 1, 2, 4],
        "Latitude": [13.0827, 11.0168, 9.9252, 11.6643,
                     10.7905, 11.3410, 8.7139, 12.9165],
        "Longitude": [80.2707, 76.9558, 78.1198, 78.1460,
                      78.7047, 77.7172, 77.7567, 79.1325]
    })

def analyze(df):
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    aliases = {
        "region": ["region", "city", "area", "location"],
        "sales": ["sales", "revenue", "total_sales", "amount"],
        "stores": ["stores", "store_count", "outlets", "branches"],
        "latitude": ["latitude", "lat"],
        "longitude": ["longitude", "lon", "lng"]
    }

    for target, options in aliases.items():
        if target not in df.columns:
            for option in options:
                if option in df.columns:
                    df.rename(columns={option: target}, inplace=True)
                    break

    required = ["region", "sales", "stores", "latitude", "longitude"]
    missing = [c for c in required if c not in df.columns]

    if missing:
        raise ValueError("Missing columns: " + ", ".join(missing))

    for col in ["sales", "stores", "latitude", "longitude"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=required)

    if df.empty:
        raise ValueError("No valid location records found.")

    df = df.groupby("region", as_index=False).agg({
        "sales": "sum",
        "stores": "sum",
        "latitude": "mean",
        "longitude": "mean"
    })

    # Opportunity score: high sales and fewer stores
    sales_score = df["sales"] / max(df["sales"].max(), 1)
    store_score = 1 - (df["stores"] / max(df["stores"].max(), 1))
    df["opportunity_score"] = (
        (sales_score * 0.7 + store_score * 0.3) * 100
    ).round(1)

    df["status"] = np.where(
        (sales_score >= 0.65) & (store_score >= 0.50),
        "High Opportunity",
        np.where(df["opportunity_score"] >= 45,
                 "Medium Opportunity", "Low Opportunity")
    )

    return df.sort_values("opportunity_score", ascending=False)

HTML = """
<!DOCTYPE html>
<html>
<head>
<title>GeoInsight AI</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f3f5fa;font-family:Arial;color:#20243a}
header{background:#172554;color:white;padding:25px 7%}
header h1{margin:0;font-size:29px}
header p{color:#cbd5e1}
main{max-width:1200px;margin:25px auto;padding:0 18px}
.card{background:white;padding:22px;border-radius:13px;
box-shadow:0 3px 15px #0000000c;margin-bottom:20px}
button{background:#4f46e5;color:white;border:0;padding:12px 22px;
border-radius:7px;cursor:pointer;font-weight:bold}
input{padding:10px;border:1px solid #ddd;border-radius:7px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:15px}
.stat{background:#eef2ff;padding:18px;border-radius:10px}
.stat h2{margin:8px 0;color:#4338ca}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:12px;border-bottom:1px solid #eee}
th{background:#eef2ff}
.map{width:100%;height:480px;border:0;border-radius:10px}
.error{color:#b91c1c;background:#fee2e2;padding:12px;border-radius:8px}
.tag{font-weight:bold;color:#4338ca}
@media(max-width:600px){header{padding:20px}table{font-size:12px}}
</style>
</head>
<body>
<header>
<h1>GeoInsight AI</h1>
<p>Geospatial Data Analysis & Business Expansion Intelligence</p>
</header>
<main>
<div class="card">
<h2>Analyze Your Location Data</h2>
<p>Upload a CSV or Excel file containing region, sales, stores, latitude and longitude.</p>
<form action="/analyse" method="POST" enctype="multipart/form-data">
<input type="file" name="dataset" accept=".csv,.xlsx,.xls" required>
<button type="submit">Analyze Dataset</button>
</form>
<br>
<form action="/demo" method="POST">
<button type="submit">Explore Demo Analytics</button>
</form>
</div>

{% if error %}
<div class="error">{{ error }}</div>
{% endif %}

{% if result %}
<div class="stats">
<div class="stat"><p>Total Regions</p><h2>{{ regions }}</h2></div>
<div class="stat"><p>Total Sales</p><h2>₹{{ sales }}</h2></div>
<div class="stat"><p>Total Stores</p><h2>{{ stores }}</h2></div>
<div class="stat"><p>High Opportunities</p><h2>{{ high }}</h2></div>
</div>

<div class="card">
<h2>Geographical Sales Map</h2>
<p>Locations are marked according to their expansion opportunity.</p>
<iframe class="map" srcdoc="{{ map_html|safe }}"></iframe>
</div>

<div class="card">
<h2>Sales by Region</h2>
<div id="salesChart"></div>
</div>

<div class="card">
<h2>Expansion Opportunity Analysis</h2>
<div id="opportunityChart"></div>
</div>

<div class="card">
<h2>Regional Analysis</h2>
<table>
<tr><th>Region</th><th>Sales</th><th>Stores</th>
<th>Opportunity Score</th><th>Status</th></tr>
{% for r in rows %}
<tr><td>{{ r.region }}</td><td>₹{{ r.sales }}</td>
<td>{{ r.stores }}</td><td>{{ r.opportunity_score }}%</td>
<td class="tag">{{ r.status }}</td></tr>
{% endfor %}
</table>
</div>

<div class="card">
<h2>Business Expansion Recommendations</h2>
{% for r in recommendations %}
<p>• Consider {{ r.region }} for expansion: sales ₹{{ r.sales }},
{{ r.stores }} existing stores, opportunity score {{ r.opportunity_score }}%.</p>
{% endfor %}
</div>

<script>
const names = {{ names|tojson }};
const sales = {{ sales_data|tojson }};
const scores = {{ scores|tojson }};
Plotly.newPlot('salesChart',[{
x:names,y:sales,type:'bar',marker:{color:'#6366f1'}
}],{margin:{t:20},yaxis:{title:'Sales (₹)'},xaxis:{title:'Region'}},
{responsive:true});

Plotly.newPlot('opportunityChart',[{
x:names,y:scores,type:'bar',marker:{color:'#0d9488'}
}],{margin:{t:20},yaxis:{title:'Opportunity Score (%)'},
xaxis:{title:'Region'}},{responsive:true});
</script>
{% endif %}
</main>
</body>
</html>
"""

def dashboard(df=None, error=None):
    if df is None:
        return render_template_string(HTML, result=False, error=error)

    map_obj = folium.Map(
        location=[df["latitude"].mean(), df["longitude"].mean()],
        zoom_start=6
    )

    for _, r in df.iterrows():
        color = {
            "High Opportunity": "green",
            "Medium Opportunity": "orange",
            "Low Opportunity": "red"
        }.get(r["status"], "blue")

        folium.Marker(
            [r["latitude"], r["longitude"]],
            popup=f'{r["region"]} | Sales: ₹{r["sales"]:,.0f} | Stores: {r["stores"]} | Score: {r["opportunity_score"]}%',
            tooltip=r["region"],
            icon=folium.Icon(color=color)
        ).add_to(map_obj)

    rows = df.to_dict(orient="records")
    recommendations = df[df["status"] == "High Opportunity"].head(5)
    if recommendations.empty:
        recommendations = df.head(3)

    return render_template_string(
        HTML,
        result=True,
        error=error,
        regions=len(df),
        sales=f'{df["sales"].sum():,.0f}',
        stores=int(df["stores"].sum()),
        high=int((df["status"] == "High Opportunity").sum()),
        rows=rows,
        recommendations=recommendations.to_dict(orient="records"),
        names=df["region"].tolist(),
        sales_data=df["sales"].tolist(),
        scores=df["opportunity_score"].tolist(),
        map_html=map_obj.get_root().render()
    )

@app.route("/")
def home():
    return dashboard()

@app.route("/demo", methods=["POST"])
def demo():
    try:
        return dashboard(analyze(demo_data()))
    except Exception as e:
        return dashboard(error=str(e))

@app.route("/analyse", methods=["POST"])
def upload():
    file = request.files.get("dataset")
    if not file or not file.filename:
        return dashboard(error="Please select a dataset.")

    try:
        content = file.read()
        if file.filename.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        elif file.filename.lower().endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(content))
        else:
            return dashboard(error="Please upload a CSV or Excel file.")

        return dashboard(analyze(df))
    except Exception as e:
        return dashboard(error=str(e))

if __name__ == "__main__":
    app.run(debug=True)
