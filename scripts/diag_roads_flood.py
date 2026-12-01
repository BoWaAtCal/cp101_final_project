"""Why do no road segments close? Run: python scripts/diag_roads_flood.py 2>&1 | tee outputs/diag_log.txt"""
import numpy as np, geopandas as gpd, osmnx as ox, shapely
import access_routing as ar
D = ar.DATA
G = ox.load_graphml(D / "raw/osm/drive_network.graphml")
nodes, edges = ox.graph_to_gdfs(G)
print("edge CRS as loaded:", edges.crs, "| columns:", [c for c in edges.columns][:20])
nodes, edges = nodes.to_crs(ar.PROJ), edges.reset_index().to_crs(ar.PROJ)
print("edge bounds:", [round(x) for x in edges.total_bounds])
print("null/empty edge geometries:", int(edges.geometry.isna().sum()), int(edges.geometry.is_empty.sum()))
for col in ("bridge", "tunnel"):
    if col in edges.columns:
        print(col, "values:", edges[col].astype(str).value_counts().head(6).to_dict())
fe = ar.load_flood(D / "CA_SFBay_slr_final_dist.gpkg", 2.5, tuple(nodes.total_bounds))
print("flood type:", fe.geom_type, "valid:", fe.is_valid, "bounds:", [round(x) for x in fe.bounds])
net = ar.prepare_network(edges, nodes)
print("edges in network:", len(net["u"]), "span edges:", int(net["span"].sum()))
hit = net["geom"].sindex.query(fe, predicate="intersects")
print("edges intersecting flood (sindex.query):", len(hit))
box_hit = net["geom"].sindex.query(shapely.box(*fe.bounds), predicate="intersects")
print("edges intersecting the flood's bounding box:", len(box_hit))
shapely.prepare(fe)
mid = net["geom"].interpolate(0.5, normalized=True)
inside = shapely.contains_xy(fe, mid.x.to_numpy(), mid.y.to_numpy())
print("edges whose midpoint is inside flood:", int(inside.sum()))
nin = shapely.contains_xy(fe, nodes.geometry.x.to_numpy(), nodes.geometry.y.to_numpy())
print("nodes inside flood:", int(nin.sum()), "of", len(nodes))
# where is the flood relative to the roads? sample
print("flood polygons, area-weighted check: sum acres of the 2.5 ft layer clipped to the road bbox")
ib = shapely.box(*edges.total_bounds)
print("  acres inside road bbox:", round(fe.intersection(ib).area / 4046.86))
