"""
Quick check (a few seconds) before running Enzo's routing and Map 2.
Run from the repo root with the venv active:

    python scripts/check_access_inputs.py

It checks the packages, the input files, the NOAA layers and the internet
connection to OpenStreetMap, and tells you which step to run next.
"""

import importlib
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ok = True


def bad(msg):
    global ok
    ok = False
    print("  PROBLEM:", msg)


print("Packages")
for mod, pin in [("geopandas", ""), ("pyogrio", ""), ("shapely", ""), ("scipy", "scipy==1.18.1"),
                 ("osmnx", "osmnx==2.2.0"), ("folium", "folium==1.0.0")]:
    try:
        m = importlib.import_module(mod)
        print(f"  ok  {mod} {getattr(m, '__version__', '')}")
    except Exception as e:  # noqa: BLE001
        bad(f"{mod} won't import ({e}). Fix: pip install -r requirements.txt"
            + (f"  (or pip install {pin})" if pin else ""))

print("Input files")
files = {
    DATA / "CA_SFBay_slr_final_dist.gpkg": "NOAA flood file (the one you downloaded for Map 1)",
    DATA / "processed" / "block_groups_bayarea.gpkg": "in the repo: git pull",
    DATA / "processed" / "blocks_bayarea.gpkg": "in the repo: git pull (no need to run prep_blocks.py)",
    DATA / "processed" / "fire_stations_bayarea.gpkg": "in the repo: git pull",
    DATA / "processed" / "hospitals_bayarea.gpkg": "in the repo: git pull",
    DATA / "processed" / "olu_primary.gpkg": "in the repo: git pull",
    ROOT / "scripts" / "fetch_osm_inputs.py": "merge main into your branch: git merge origin/main",
    ROOT / "scripts" / "access_routing.py": "merge main into your branch: git merge origin/main",
    ROOT / "scripts" / "make_access_map.py": "copy Map 2 files in (HOW_TO_ADD.md step 1)",
    ROOT / "scripts" / "map_assets" / "access_map.js": "copy Map 2 files in (HOW_TO_ADD.md step 1)",
    ROOT / "scripts" / "map_assets" / "access_map.css": "copy Map 2 files in (HOW_TO_ADD.md step 1)",
}
for f, hint in files.items():
    if f.exists():
        print(f"  ok  {f.relative_to(ROOT)}")
    else:
        bad(f"missing {f.relative_to(ROOT)}  ({hint})")

slr = DATA / "CA_SFBay_slr_final_dist.gpkg"
if slr.exists():
    print("NOAA layers")
    try:
        import pyogrio
        layers = list(pyogrio.list_layers(slr)[:, 0])
        for ft in (1.5, 2.5):
            hit = [n for n in layers if (m := re.search(r"_slr_(\d+)(?:[_.](\d+))?ft", n, re.I))
                   and float(f"{m.group(1)}.{m.group(2) or 0}") == ft]
            print(f"  ok  {ft} ft -> {hit[0]}") if hit else bad(f"no _slr_ layer for {ft} ft in the NOAA file")
    except Exception as e:  # noqa: BLE001
        bad(f"can't read the NOAA file ({e})")

print("Internet (OpenStreetMap Overpass API servers, tiny test query)")
import json, urllib.parse  # noqa: E401,E402
servers = ["https://overpass-api.de/api", "https://overpass.private.coffee/api",
           "https://overpass.kumi.systems/api", "https://maps.mail.ru/osm/tools/overpass/api"]
working = []
for url in servers:
    q = urllib.parse.urlencode({"data": "[out:json][timeout:25];node(1);out;"}).encode()
    req = urllib.request.Request(url + "/interpreter", data=q, headers={"User-Agent": "cp101-final-project"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            json.loads(r.read().decode("utf-8"))["elements"]
        working.append(url)
        print(f"  ok  {url}")
    except Exception as e:  # noqa: BLE001
        print(f"  --  {url} not answering ({type(e).__name__}: {e})")
if not working:
    bad("no Overpass server answered. They're public and sometimes all busy: wait 15-30 min and "
        "try again, or check that a VPN/firewall isn't blocking them")
else:
    print(f"  {len(working)} of {len(servers)} servers answer; fetch_osm_inputs.py picks a working one itself")

print("Already built?")
graph = DATA / "raw" / "osm" / "drive_network.graphml"
res = ROOT / "outputs" / "access_blocks_1p5_2p5ft_fire4min.gpkg"
print(f"  road network: {'yes' if graph.exists() else 'not yet'} ({graph.relative_to(ROOT)})")
print(f"  routing results: {'yes' if res.exists() else 'not yet'} ({res.relative_to(ROOT)})")

print()
if ok:
    print("ALL GOOD. Next: python scripts/fetch_osm_inputs.py --county 041   (quick Marin test)")
else:
    print("Fix the PROBLEM lines above first, then run this check again.")
    sys.exit(1)
