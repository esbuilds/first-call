"""The arms of the eval: what the model may read and the system prompt it gets.

flat                 four file tools confined to seven files in data/raw/
relate               Relate's MCP server (read-only, stdio) on a fresh copy of the committed store,
                     with agent/prompt.md as the system prompt
relate-schema-only   the same server with a short prompt that holds no query templates

Every arm exposes: name, system (str), tools (Anthropic tool definitions), call(name, input)
returning (text, is_error), and close(). A tool never raises into the loop; a refusal or a bad
argument comes back as an error result the model can read.
"""
import csv
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROMPT = ROOT / "agent" / "prompt.md"

# The NC files the pipeline reads to build the graph (pipeline/build_store.py, BBOX and CAPE_FEAR_MOUTH).
FLAT_FILES = (
    "NC_SDWA_PUB_WATER_SYSTEMS.csv",
    "NC_SDWA_FACILITIES.csv",
    "NC_ICIS_PERMITS.csv",
    "NC_ICIS_FACILITIES.csv",
    "nc_surface_intakes.geojson",
    "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson",
    "nldi_npdes_UT_8832748.geojson",
)
MAX_LINE = 2000  # characters per line in grep and read_lines
MAX_GREP_LINES = 200
MAX_READ_LINES = 200
MAX_ROWS = 500
MCP_TIMEOUT = 60


class ToolError(Exception):
    """A refusal or a bad argument; its text goes back to the model as an error result."""


def _cut(line: str) -> str:
    return line if len(line) <= MAX_LINE else line[:MAX_LINE] + f" ...[line cut at {MAX_LINE} of {len(line)} characters]"


def _same(value, want: str) -> bool:
    """Equality for csv_rows: text after trimming, or numbers when both sides parse as numbers."""
    a, b = str("" if value is None else value).strip(), str(want).strip()
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except ValueError:
        return False


def _int(value, default: int, top: int, name: str) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ToolError(f"{name} must be a whole number of 1 or more")
    return min(value, top)


class FlatTools:
    """list_files, grep, read_lines and csv_rows over an allowlist of files in one folder.

    A GeoJSON file is one line on disk, so it is presented one feature per line: the properties,
    lon and lat for a point, and for a line its first and last vertex (rounded to six decimals,
    as pipeline.nhd does) plus every vertex in coords.
    """

    def __init__(self, root: Path = RAW, files: tuple[str, ...] = FLAT_FILES):
        self.root = Path(root)
        self.files = tuple(files)
        self._rows: dict[str, list[dict]] = {}
        self._lines: dict[str, list[str]] = {}

    def resolve(self, file) -> Path:
        """The real path of an allowed file. Anything else is refused, whatever the spelling."""
        if not isinstance(file, str) or not file:
            raise ToolError("file must be one of the names list_files returns")
        base = self.root.resolve()
        try:
            path = (self.root / file).resolve()
        except (OSError, ValueError) as e:
            raise ToolError(f"refused: {file!r} is not a readable path") from e
        if path.parent != base or path.name not in self.files or path.name != file:
            raise ToolError(f"refused: {file!r} is outside the files this arm may read. Call list_files for the names.")
        if not path.is_file():
            raise ToolError(f"{file} is not present in data/raw on this machine")
        return path

    def _features(self, file: str) -> list[dict]:
        if file not in self._rows:
            rows = []
            for f in json.loads(self.resolve(file).read_text())["features"]:
                row = dict(f.get("properties") or {})
                g = f.get("geometry") or {}
                if g.get("type") == "Point":
                    row["lon"], row["lat"] = g["coordinates"][0], g["coordinates"][1]
                elif g.get("type") in ("LineString", "MultiLineString"):
                    lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
                    (a, b) = lines[0][0], lines[-1][-1]
                    row.update(from_lon=round(a[0], 6), from_lat=round(a[1], 6), to_lon=round(b[0], 6), to_lat=round(b[1], 6),
                               coords=[[c[0], c[1]] for line in lines for c in line])
                rows.append(row)
            self._rows[file] = rows
        return self._rows[file]

    def _table(self, file: str) -> list[dict]:
        if file.endswith(".geojson"):
            return self._features(file)
        if file not in self._rows:
            with self.resolve(file).open(newline="", encoding="utf-8") as f:
                self._rows[file] = list(csv.DictReader(f))
        return self._rows[file]

    def _text(self, file: str) -> list[str]:
        if file not in self._lines:
            if file.endswith(".geojson"):
                self._lines[file] = [json.dumps(r, separators=(",", ":")) for r in self._features(file)]
            else:
                self._lines[file] = self.resolve(file).read_text(encoding="utf-8").splitlines()
        return self._lines[file]

    def list_files(self) -> str:
        out = []
        for name in self.files:
            try:
                path = self.resolve(name)
            except ToolError as e:
                out.append(f"{name}: {e}")
                continue
            kind = "GeoJSON, one feature per line" if name.endswith(".geojson") else "CSV, line 1 is the header"
            out.append(f"{name}: {path.stat().st_size:,} bytes on disk, {len(self._text(name)):,} lines ({kind})")
        return "\n".join(out)

    def grep(self, file, pattern, max_lines=None) -> str:
        self.resolve(file)
        top = _int(max_lines, 50, MAX_GREP_LINES, "max_lines")
        if not isinstance(pattern, str) or not pattern:
            raise ToolError("pattern must be a regular expression")
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"bad regular expression: {e}") from e
        hits = [(n, line) for n, line in enumerate(self._text(file), 1) if rx.search(line)]
        head = f"{len(hits):,} matching lines in {file}; showing {min(len(hits), top)}"
        return "\n".join([head, *(f"{n}: {_cut(line)}" for n, line in hits[:top])])

    def read_lines(self, file, start=None, count=None) -> str:
        self.resolve(file)
        first = _int(start, 1, 10**9, "start")
        n = _int(count, 20, MAX_READ_LINES, "count")
        lines = self._text(file)
        chunk = lines[first - 1:first - 1 + n]
        head = f"{file}: lines {first} to {first + len(chunk) - 1} of {len(lines):,}" if chunk else f"{file} has {len(lines):,} lines; nothing at {first}"
        return "\n".join([head, *(f"{first + i}: {_cut(line)}" for i, line in enumerate(chunk))])

    def csv_rows(self, file, column, equals, columns=None, limit=None) -> str:
        self.resolve(file)
        top = _int(limit, 50, MAX_ROWS, "limit")
        rows = self._table(file)
        known = list(rows[0]) if rows else []
        if column not in known:
            raise ToolError(f"{file} has no column {column!r}. Columns: {', '.join(known)}")
        if columns is None:
            keep = [c for c in known if c != "coords"]
        elif isinstance(columns, list) and columns and all(isinstance(c, str) for c in columns):
            bad = [c for c in columns if c not in known]
            if bad:
                raise ToolError(f"{file} has no column {bad[0]!r}. Columns: {', '.join(known)}")
            keep = columns
        else:
            raise ToolError("columns must be a list of column names, or left out for all of them")
        if equals is None:
            raise ToolError("equals is required")
        hits = [r for r in rows if _same(r.get(column), equals)]
        head = f"{len(hits):,} rows in {file} where {column} equals {str(equals).strip()!r}; showing {min(len(hits), top)}"
        return "\n".join([head, *(json.dumps({c: r.get(c) for c in keep}, separators=(",", ":")) for r in hits[:top])])


FLAT_TOOL_DEFS = [
    {"name": "list_files", "description": "List the data files this session may read, with their size and line count.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "grep",
     "description": "Lines of one file that match a Python regular expression (case-sensitive), with line numbers and the total "
                    f"match count. Lines over {MAX_LINE:,} characters are cut. max_lines defaults to 50, at most {MAX_GREP_LINES}.",
     "input_schema": {"type": "object", "properties": {
         "file": {"type": "string"}, "pattern": {"type": "string"}, "max_lines": {"type": "integer"}},
         "required": ["file", "pattern"], "additionalProperties": False}},
    {"name": "read_lines",
     "description": "Consecutive lines of one file, starting at line `start` (1 is the first line; for a CSV that is the header). "
                    f"count defaults to 20, at most {MAX_READ_LINES}. Lines over {MAX_LINE:,} characters are cut.",
     "input_schema": {"type": "object", "properties": {
         "file": {"type": "string"}, "start": {"type": "integer"}, "count": {"type": "integer"}},
         "required": ["file", "start"], "additionalProperties": False}},
    {"name": "csv_rows",
     "description": "Rows of one file whose `column` equals `equals` (compared as trimmed text, or as numbers when both are numbers), "
                    "as one JSON object per row, with the total match count. Works on the CSV files and on the GeoJSON files, "
                    "where the columns are the feature properties plus the derived ones the system prompt lists. `columns` picks "
                    f"which columns come back (default: all except coords). limit defaults to 50, at most {MAX_ROWS}.",
     "input_schema": {"type": "object", "properties": {
         "file": {"type": "string"}, "column": {"type": "string"}, "equals": {"type": ["string", "number"]},
         "columns": {"type": "array", "items": {"type": "string"}}, "limit": {"type": "integer"}},
         "required": ["file", "column", "equals"], "additionalProperties": False}},
]

# Column lists are the files' own headers and property names. tests/eval checks them against data/raw when it is present.
FLAT_COLUMNS = {
    "NC_SDWA_PUB_WATER_SYSTEMS.csv": "SUBMISSIONYEARQUARTER,PWSID,PWS_NAME,PRIMACY_AGENCY_CODE,EPA_REGION,PWS_ACTIVITY_CODE,PWS_DEACTIVATION_DATE,PWS_TYPE_CODE,DBPR_SCHEDULE_CAT_CODE,CDS_ID,GW_SW_CODE,LT2_SCHEDULE_CAT_CODE,OWNER_TYPE_CODE,POPULATION_SERVED_COUNT,POP_CAT_2_CODE,POP_CAT_3_CODE,POP_CAT_4_CODE,POP_CAT_5_CODE,POP_CAT_11_CODE,PRIMACY_TYPE,PRIMARY_SOURCE_CODE,IS_GRANT_ELIGIBLE_IND,IS_WHOLESALER_IND,IS_SCHOOL_OR_DAYCARE_IND,SERVICE_CONNECTIONS_COUNT,SUBMISSION_STATUS_CODE,ORG_NAME,ADMIN_NAME,EMAIL_ADDR,PHONE_NUMBER,PHONE_EXT_NUMBER,FAX_NUMBER,ALT_PHONE_NUMBER,ADDRESS_LINE1,ADDRESS_LINE2,CITY_NAME,ZIP_CODE,COUNTRY_CODE,FIRST_REPORTED_DATE,LAST_REPORTED_DATE,STATE_CODE,SOURCE_WATER_PROTECTION_CODE,SOURCE_PROTECTION_BEGIN_DATE,OUTSTANDING_PERFORMER,OUTSTANDING_PERFORM_BEGIN_DATE,REDUCED_RTCR_MONITORING,REDUCED_MONITORING_BEGIN_DATE,REDUCED_MONITORING_END_DATE,SEASONAL_STARTUP_SYSTEM",
    "NC_SDWA_FACILITIES.csv": "SUBMISSIONYEARQUARTER,PWSID,FACILITY_ID,FACILITY_NAME,STATE_FACILITY_ID,FACILITY_ACTIVITY_CODE,FACILITY_DEACTIVATION_DATE,FACILITY_TYPE_CODE,SUBMISSION_STATUS_CODE,IS_SOURCE_IND,WATER_TYPE_CODE,AVAILABILITY_CODE,SELLER_TREATMENT_CODE,SELLER_PWSID,SELLER_PWS_NAME,FILTRATION_STATUS_CODE,IS_SOURCE_TREATED_IND,FIRST_REPORTED_DATE,LAST_REPORTED_DATE",
    "NC_ICIS_PERMITS.csv": "ACTIVITY_ID,EXTERNAL_PERMIT_NMBR,VERSION_NMBR,FACILITY_TYPE_INDICATOR,PERMIT_TYPE_CODE,MAJOR_MINOR_STATUS_FLAG,PERMIT_STATUS_CODE,TOTAL_DESIGN_FLOW_NMBR,ACTUAL_AVERAGE_FLOW_NMBR,STATE_WATER_BODY,STATE_WATER_BODY_NAME,PERMIT_NAME,AGENCY_TYPE_CODE,ORIGINAL_ISSUE_DATE,ISSUE_DATE,ISSUING_AGENCY,EFFECTIVE_DATE,EXPIRATION_DATE,RETIREMENT_DATE,TERMINATION_DATE,PERMIT_COMP_STATUS_FLAG,DMR_NON_RECEIPT_FLAG,RNC_TRACKING_FLAG,MASTER_EXTERNAL_PERMIT_NMBR,TMDL_INTERFACE_FLAG,EDMR_AUTHORIZATION_FLAG,PRETREATMENT_INDICATOR_CODE,RAD_WBD_HUC12S",
    "NC_ICIS_FACILITIES.csv": "ICIS_FACILITY_INTEREST_ID,NPDES_ID,FACILITY_UIN,FACILITY_TYPE_CODE,FACILITY_NAME,LOCATION_ADDRESS,SUPPLEMENTAL_ADDRESS_TEXT,CITY,COUNTY_CODE,STATE_CODE,ZIP,GEOCODE_LATITUDE,GEOCODE_LONGITUDE,IMPAIRED_WATERS",
    "nc_surface_intakes.geojson": "OBJECTID,System_Name,PWS_ID,Source_Name,Susceptibility,Facility_ID,Source_Availability,DEQ_Region_Name,System_Type,System_Address,System_Address_2,System_City,System_Zip,County,WSW_Class,Intake_Location,SWAP_Report_Link,Federal_ID,Source_System_Type,lon,lat",
    "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson": "COMID,GNIS_NAME,LENGTHKM,TOTMA,VA_MA,Tidal,FTYPE,FromNode,ToNode,from_lon,from_lat,to_lon,to_lat,coords",
    "nldi_npdes_UT_8832748.geojson": "identifier,navigation,name,source,sourceName,comid,type,uri,reachcode,measure,mainstem,lon,lat",
}

FLAT_SYSTEM = """You answer questions about what is downstream of a wastewater outfall in North Carolina's Cape Fear basin. You work from public data files with the four tools you have: `list_files`, `grep`, `read_lines` and `csv_rows`. You cite what the files show. You do not guess.

## The files

The CSV files are read as they are on disk; line 1 is the header. Each GeoJSON file is presented one feature per line as a JSON object: the feature's properties, `lon` and `lat` for a point, and for a river reach `from_lon`, `from_lat`, `to_lon`, `to_lat` (its first and last vertex, rounded to six decimals) plus `coords`, the full list of `[lon, lat]` vertices. `csv_rows` works on every file. It leaves `coords` out unless you name it in `columns`.

**NC_SDWA_PUB_WATER_SYSTEMS.csv** (US EPA SDWIS, North Carolina). One row per public water system.
Columns: {NC_SDWA_PUB_WATER_SYSTEMS.csv}
`PWSID` is the system's id. `PWS_ACTIVITY_CODE` is `A` for an active system. `PWS_TYPE_CODE` is `CWS` for a community water system. `POPULATION_SERVED_COUNT` is people served.

**NC_SDWA_FACILITIES.csv** (US EPA SDWIS, North Carolina). One row per facility of a system. This file holds who buys water from whom.
Columns: {NC_SDWA_FACILITIES.csv}
A sale is a row with `FACILITY_TYPE_CODE` equal to `CC` (consecutive connection), a `SELLER_PWSID` that is not blank and `FACILITY_ACTIVITY_CODE` equal to `A`, whose buyer is an active system of any type. The buyer is the row's `PWSID`; the seller is `SELLER_PWSID`. `AVAILABILITY_CODE` is `P` permanent, `E` emergency, `S` seasonal or `O` other. A buyer and seller pair can have several rows; the pair counts as permanent if any of its rows is `P`.

**NC_ICIS_PERMITS.csv** and **NC_ICIS_FACILITIES.csv** (US EPA ICIS-NPDES, North Carolina). Permit and facility names.
Permit columns: {NC_ICIS_PERMITS.csv}
Facility columns: {NC_ICIS_FACILITIES.csv}
`EXTERNAL_PERMIT_NMBR` and `NPDES_ID` are the permit number, the first nine characters of an outfall id.

**nldi_npdes_UT_8832748.geojson** (USGS NLDI). One point per outfall in the Cape Fear basin.
Columns: {nldi_npdes_UT_8832748.geojson}
`identifier` is the outfall id: the permit number plus a three-digit outfall number, such as NC0026123001. `comid` is the NHDPlus river reach the outfall discharges to.

**nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson** (NHDPlus V2.1 flowlines). One river reach per feature, for a box that holds the Cape Fear basin and parts of its neighbours (the Neuse, Tar, Lumber and Pee Dee).
Columns: {nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson}
`COMID` is the reach id. `GNIS_NAME` is the stream name. `LENGTHKM` is the reach length. `TOTMA` is travel time in days at mean annual flow. `FromNode` and `ToNode` are null in this extract. Water flows from reach A into reach B when A's last vertex (`to_lon`, `to_lat`) equals B's first vertex (`from_lon`, `from_lat`). Nine reaches in the basin end a metre or two short of the next reach; they join the nearest reach start within 5 metres. The Cape Fear basin is every reach with a downstream path to the river's mouth, reach 8832748.

**nc_surface_intakes.geojson** (NC DEQ). One point per surface-water intake in North Carolina.
Columns: {nc_surface_intakes.geojson}
`PWS_ID` is the system that runs the intake; it carries trailing spaces, which `csv_rows` trims. `Source_Name` is the stream or lake. `Source_Availability` is Permanent or Emergency; both kinds are intakes. An intake draws from the reach within 0.3 km of its point: a reach whose `GNIS_NAME` appears in the intake's `Source_Name` is preferred, otherwise the nearest one.

## What a call list is

Start at the outfall's reach and follow the reaches downstream. Every system with an intake on that reach or on any reach below it is on the list, whether or not SDWIS marks it active. Then add buyers: every active system that buys from a listed system through a permanent sale, then the buyers of those, to three sales deep. The system the water reaches first is the one whose intake is the shortest distance down the river from the outfall, adding `LENGTHKM` along the way.

Answer only from what the files show. If you could not finish, give the systems you found and say what is missing."""

SCHEMA_ONLY_SYSTEM = """You answer questions about what is downstream of a wastewater outfall in North Carolina's Cape Fear basin. The data is a graph held in Relate. Call `get_schema` to see its node labels, properties and relationship types, then query it with `read_cypher`. You only read. Answer only from rows a query returned. You do not guess. If you could not finish, give the systems you found and say what is missing."""


def flat_system() -> str:
    text = FLAT_SYSTEM
    for name, cols in FLAT_COLUMNS.items():
        text = text.replace("{" + name + "}", cols.replace(",", ", "))
    return text


class FlatArm:
    name = "flat"

    def __init__(self, root: Path = RAW):
        self.tools_impl = FlatTools(root)
        self.system = flat_system()
        self.tools = FLAT_TOOL_DEFS

    def call(self, name: str, args) -> tuple[str, bool]:
        if name not in {t["name"] for t in FLAT_TOOL_DEFS}:
            return f"unknown tool {name!r}", True
        try:
            return getattr(self.tools_impl, name)(**(args or {})), False
        except ToolError as e:
            return str(e), True
        except TypeError as e:  # a missing or unknown argument
            return f"bad arguments for {name}: {e}", True
        except Exception as e:  # a tool must never take the loop down
            return f"{name} failed: {type(e).__name__}: {e}", True

    def close(self) -> None:
        pass


def _child_env() -> dict:
    """The server's environment, without any Anthropic credential."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("ANTHROPIC")}


class Mcp:
    """Relate's MCP stdio server, driven with newline-delimited JSON-RPC as tests/agent/test_mcp.py does."""

    def __init__(self, db: Path, relate_cli: str):
        self.proc = subprocess.Popen([relate_cli, "serve", "-d", str(db), "--read-only", "--mcp", "stdio"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1, env=_child_env())
        self.pid = self.proc.pid
        self.lines: queue.Queue = queue.Queue()
        threading.Thread(target=lambda: [self.lines.put(x) for x in self.proc.stdout], daemon=True).start()
        self.n = 0
        init = self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                       "clientInfo": {"name": "first-call-eval", "version": "1"}})
        self.server = init["result"]["serverInfo"]
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, obj: dict) -> None:
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def rpc(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        self._send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        while True:
            reply = json.loads(self.lines.get(timeout=MCP_TIMEOUT))
            if reply.get("id") == self.n:
                return reply

    def close(self) -> None:
        """Stop the one server this object started, by its own process handle."""
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=MCP_TIMEOUT)


class RelateArm:
    """Relate's MCP server on a fresh copy of the committed store, so the arm reads exactly what the truth reads."""

    def __init__(self, schema_only: bool = False, store: Path | None = None):
        from pipeline.build_store import RELATE_CLI, STORE

        self.name = "relate-schema-only" if schema_only else "relate"
        self.system = SCHEMA_ONLY_SYSTEM if schema_only else PROMPT.read_text()
        self._dir = tempfile.mkdtemp(prefix="first-call-eval-")
        work = Path(self._dir) / "first-call.work.rl"
        shutil.copy(store or STORE, work)
        self.mcp = None
        try:
            self.mcp = Mcp(work, RELATE_CLI)
            listed = sorted(self.mcp.rpc("tools/list")["result"]["tools"], key=lambda t: t["name"])
        except Exception:
            self.close()
            raise
        self.tools = [{"name": t["name"], "description": t.get("description", ""), "input_schema": t["inputSchema"]} for t in listed]

    def call(self, name: str, args) -> tuple[str, bool]:
        if name not in {t["name"] for t in self.tools}:
            return f"unknown tool {name!r}", True
        try:
            reply = self.mcp.rpc("tools/call", {"name": name, "arguments": args or {}})
        except Exception as e:
            return f"{name} failed: {type(e).__name__}: {e}", True
        if "error" in reply:
            return json.dumps(reply["error"]), True
        res = reply["result"]
        return "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"), bool(res.get("isError"))

    def close(self) -> None:
        if self.mcp is not None:
            self.mcp.close()
            self.mcp = None
        shutil.rmtree(self._dir, ignore_errors=True)


def make_arm(name: str, raw: Path = RAW):
    if name == "flat":
        return FlatArm(raw)
    if name in ("relate", "relate-schema-only"):
        return RelateArm(schema_only=name == "relate-schema-only")
    raise ValueError(f"unknown arm {name!r}")
