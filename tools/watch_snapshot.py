"""Write web/data/reports.json: DEQ's public overflow reports from the last 90 days, from one query.

    python3 tools/watch_snapshot.py

The feed is NC DEQ's Survey123 layer of reported discharges (the same layer web/app.js links for Coats).
It also carries the names of the people who submitted and reported each record. This script, like
web/watch.js's "Refresh from DEQ", names every field it asks for in outFields and asks for none of those:
OUT_FIELDS below is the whole list, and tests/web/watch_page.test.mjs greps this file, web/watch.js and
the snapshot for the field names it must never contain. services2.arcgis.com/robots.txt answers 403 with no
rules; Eric OK'd one keyless query per run (2026-11-28). Nothing is routed here: web/watch.js routes and snaps
each report in the page, so the snapshot and a refresh go through the same code.
"""
import datetime as dt
import json
import pathlib
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "data" / "reports.json"
LAYER = ("https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/"
         "survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query")
# Keep in step with OUT_FIELDS in web/watch.js (tests/web/watch_page.test.mjs compares them).
OUT_FIELDS = ["incident_number", "program", "county", "municipality", "waterbody", "volume", "volume_waterbody",
              "start_date", "report_date", "CreationDate", "latitude", "longitude"]
DAYS = 90


def query_url(today: dt.date) -> str:
    since = today - dt.timedelta(days=DAYS)
    q = {"where": f"start_date >= DATE '{since.isoformat()}'", "outFields": ",".join(OUT_FIELDS),
         "returnGeometry": "false", "orderByFields": "start_date DESC", "f": "json"}
    return LAYER + "?" + urllib.parse.urlencode(q)


def main() -> None:
    now = dt.datetime.now(dt.timezone.utc)
    url = query_url(now.date())
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "first-call-watch-snapshot"}), timeout=60) as r:
        body = json.load(r)
    if "error" in body or "features" not in body:
        raise SystemExit(f"DEQ's feed answered without features: {str(body)[:300]}")
    if body.get("exceededTransferLimit"):
        raise SystemExit("DEQ's feed cut the answer short (exceededTransferLimit); narrow DAYS")
    reports = [{k: f["attributes"].get(k) for k in OUT_FIELDS} for f in body["features"]]
    OUT.write_text(json.dumps({"read": now.isoformat(timespec="seconds"), "days": DAYS, "layer": LAYER,
                               "out_fields": OUT_FIELDS, "reports": reports}, indent=1) + "\n")
    print(f"{len(reports)} reports started since {(now.date() - dt.timedelta(days=DAYS)).isoformat()} -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
