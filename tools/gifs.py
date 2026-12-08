"""The Devpost gallery GIFs: five short loops recorded from the page with tools/film.py's machinery.

    /usr/bin/python3 tools/gifs.py [--out DIR] [--port N] [--only g1,g3]
    python3 tools/gifs.py --dry-run          # the GIFs and the text each one asserts; no browser, no ffmpeg

film.py records each beat by screencast, frames it with its camera and checks every number it asserts; here the frame
is 3:2 at 1200x800 (Devpost recommends 3:2; gallery files are 5 MB at most), the viewport 1200x800 so the page's own
text lands large in the crop, and there are no lower-thirds: each frame's numbers are the page's own, asserted.
Each clip then becomes a GIF (ffmpeg palettegen/paletteuse, 12 fps, looping, the last frame held 2 s), with three
stills pulled from it (start, middle, end) and a contact sheet of the middles and ends, FOR-ERIC-gifs.png.

g0-route: the route (wave 13 V7), Replay from the lit hold frame back to it: each intake at its hour with its row number,
the sale lines from each seller, the readout to 77 systems and 1,322,885 people served. Opens on the hold frame.
g1-river: Asheboro's story, within a radius, down the river, through water sales, to 77 systems and 1,322,885 people.
g2-strike: one sale record away (Harnett Regional to Johnston Co-West), 77 to 61, and the 16 that leave.
g3-ranthis: the any-graph page's "Relate ran this" on NC: one statement, 77 rows, the walk's 157; the Cypher; the plan.
g4-fixes: the race page (web/upstream.html), the four reported shapes on npm 1.5.0 and npm 1.6.0 (released Dec 8),
with film.py's race beat.
g5-handoff: the sample handoff (gallery 3): the panel's "exercise ... nothing is sent or dialed" line, then shift 1's
replies, the sale record set aside, and the closing Harnett line; the first frame reads on its own.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import film  # noqa: E402

GW, GH, LIMIT = 1200, 800, 5_000_000  # Devpost: 5 MB at most; decimal, to be safe
READY = "document.body.dataset.ready === 'true'"


def park(ctx, x=40, y=None):
    """Where the pointer rests before a beat: off every card, so no hover shade sits in the frame."""
    ctx.mouse = (x, film.H - 40 if y is None else y)


def setup_strike(ctx):
    film.setup_asheboro(ctx)
    park(ctx)


def run_strike(ctx, ok):
    """film.py's strike, paced for a loop: the cut, 77 to 61, then the grey rows of the 16 that leave."""
    page = ctx.page
    film.cam(ctx, [".purpose", "#caption"], 0, text="#caption .line", pad=40, minw=560, within=".right")
    film.hold(ctx, 0.5)
    film.glide(ctx, "#caption [data-cut]", freeze=True)
    page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('61 ')", timeout=30000)
    ok(0)
    ok(1)
    page.wait_for_timeout(200)
    film.cam(ctx, "#caption", 0.9, text="#caption .cutline", pad=24, within=".right")
    film.hold(ctx, 1.8)
    film.glide(ctx, "#caption [data-show-struck]", freeze=True)  # the page scrolls the first grey row to the middle
    page.wait_for_timeout(150)
    film.cam(ctx, "#sheet li.struck > .buyer", 0, text="#sheet li.struck > .buyer", n=4, pad=30, minw=640, within=".right")
    film.hold(ctx, 1.4)


def setup_story(ctx):
    park(ctx)
    ctx.page.goto(ctx.base + "?arrive=0")  # a cold load lands on the finished 77, no route; "Play it step by step" plays the story
    ctx.page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
    ctx.page.add_style_tag(content="#__cur, .__pulse { display: none !important; }")  # no pointer: the press is not the subject


def run_river(ctx, ok):
    """The whole page while the story plays (1200x800 is already 3:2), then in on the finished caption."""
    page = ctx.page
    film.cam(ctx, (15, 0, 1170, 780), 0)  # 3:2, ending above the proof cards' second row (the purpose line pushed it to the frame's edge)
    film.hold(ctx, 0.8)  # the finished answer first (gallery 6): the loop reads answer, how, answer
    page.click("#caption [data-play]")
    page.wait_for_function("document.body.dataset.stage === 'radius'", timeout=90000)
    ok(0)
    page.wait_for_function(film.DONE, timeout=90000)
    ok(1)
    ok(2)
    film.hold(ctx, 1.2)
    film.cam(ctx, [".purpose", "#caption"], 1.0, text="#caption .line", pad=28, within=".right")  # from the purpose line, so no half sentence tops the frame
    film.hold(ctx, 2.2)  # the push lands, then the answer holds (the GIF adds 2 s more on the last frame)


def setup_route(ctx):
    """The route (wave 13 V7) with ?arrive=hold: the load's own run and every Replay stop on the lit frame, so the clip
    ends there and end_first opens the GIF on it."""
    park(ctx)
    ctx.page.goto(ctx.base + "?arrive=hold")
    ctx.page.wait_for_function("document.body.dataset.arrive === 'hold'", timeout=90000)
    ctx.page.add_style_tag(content="#__cur, .__pulse { display: none !important; }")


def run_route(ctx, ok):
    """The lit frame, then Replay: the route from the rows, in arrival order, to the same frame."""
    page = ctx.page
    film.cam(ctx, (15, 0, 1170, 780), 0)  # 3:2, the plate and the headline numbers
    film.hold(ctx, 0.6)
    page.evaluate("document.querySelector('[data-arrive-replay]').click()")
    page.wait_for_function("document.body.dataset.arrive === 'run'", timeout=10000)
    page.wait_for_function("document.body.dataset.arrive === 'hold'", timeout=10000)
    ok(0)
    ok(1)
    ok(2)
    film.hold(ctx, 0.4)


def setup_upstream(ctx):
    """The race page as the site serves it: both lanes from npm (web/vendor), no build of our own."""
    ctx.page.goto(ctx.base + "upstream.html")
    ctx.page.wait_for_function("document.body.dataset.state === 'ready'", timeout=120000)
    ctx.page.evaluate("document.fonts.ready")
    park(ctx)


# film.py's race checks, with the right lane the npm release (1.6.0) instead of a build from source
RACE_WANT = [("#h-b", "relate-wasm 1.6.0, the npm release") if sel == "#h-b" else (sel, text) for sel, text in film.RACE_WANT]


def run_fixes(ctx, ok):
    """film.py's race, held 1 s longer: the loop's last frame must show the left lane's "Stopped at 5 s", not its count."""
    film.run_race(ctx, ok)
    film.hold(ctx, 1.0)


def setup_handoff(ctx):
    """The drill's box has no size until Play, grows to its shift-1 end state, and the strike mid-drill scrolls the list pane
    back to the headline, which leaves the box at y 515 to 780 at 1200 x 800 (measured on main 7584e95). Press start off camera."""
    film.setup_asheboro(ctx)
    park(ctx)
    ctx.page.evaluate("document.querySelector('[data-sample-start]').click()")  # the list tools' "Play a sample handoff"
    ctx.page.wait_for_function("document.getElementById('sample-drill').getBoundingClientRect().height > 0", timeout=30000)


def run_handoff(ctx, ok):
    """Shift 1 at the page's own pace (0.8 s a reply) in one fixed 3:2 frame around where the box ends: top at y 430 (between
    lines at 416 and 446), bottom at 790 (between the box's 780 and the list tools' 795). end_first puts the end state at frame 0."""
    page = ctx.page
    rect = (648, 430, 540, 360)
    film.cam(ctx, rect, 0)
    ctx.moves[-1] = (ctx.moves[-1][0], 0, rect)  # keep this frame: snap() fits the start state, and the box grows after
    ok(0)
    page.wait_for_function("window.__firstCall.sample?.step === 'shift1'", timeout=60000)
    ok(1)
    ok(2)
    film.hold(ctx, 2.0)


def setup_ranthis(ctx):
    ctx.page.goto(ctx.base + "anygraph.html?graph=nc-water")
    ctx.page.wait_for_function(READY, timeout=120000)
    ctx.page.evaluate("document.getElementById('ran').scrollIntoView({ block: 'center' })")
    ctx.page.wait_for_timeout(500)
    park(ctx)


def run_ranthis(ctx, ok):
    page = ctx.page
    ok(0)
    ok(1)
    film.cam(ctx, ["#cards", "#ran"], 0, text="#ran-sum", pad=18)
    film.hold(ctx, 2.0)
    film.glide(ctx, "#ran > summary", freeze=True)
    page.wait_for_function("document.getElementById('ran').open")
    page.evaluate("document.activeElement.blur()")  # the click came from the DOM: no keyboard ring in the frame
    page.evaluate("document.getElementById('ran').scrollIntoView({ block: 'start' })")
    page.wait_for_timeout(250)
    px = page.evaluate("parseFloat(getComputedStyle(document.getElementById('ran-cypher')).fontSize)")
    film.cam(ctx, ["#ran > summary", "#ran-cypher"], 0, text="#ran-cypher", top=True, pad=14, maxw=px * film.OW / film.MIN_TEXT, hsnap=False)
    film.hold(ctx, 2.6)
    page.evaluate("document.getElementById('ran-plan-box').scrollIntoView({ block: 'start' })")
    film.glide(ctx, "#ran-plan-box > summary", freeze=True)  # the plan opens under this framing: hold until the cut
    page.wait_for_function("/\\(\\d+ rows\\)/.test(document.getElementById('ran-plan').textContent)", timeout=30000)
    page.evaluate("document.activeElement.blur()")
    ok(2)
    page.wait_for_timeout(150)
    film.cam(ctx, ["#ran-plan-box > summary", "#ran-plan"], 0, text="#ran-plan", top=True, pad=14, maxw=px * film.OW / film.MIN_TEXT, hsnap=False)
    film.hold(ctx, 2.0)


BEATS = [
    # Dec 8 (V7): the route; Devpost slot 2 and docs/img/route.gif. Frame 0 is the lit hold frame (end_first).
    {"name": "g0-route", "secs": 7, "setup": setup_route, "run": run_route, "end_first": 1.2, "want": [
        (".arrive-tag.first", "First call"),
        (".arrive-read .n", "77 systems"),
        (".arrive-read .n", "1,322,885 people served")]},
    {"name": "g1-river", "secs": 13, "setup": setup_story, "run": run_river, "want": [
        ("#caption", "The circle holds 2 of the 10 systems the notice named."),
        ("#answer-head", "77 water systems · 1,322,885 people served"),
        ("#caption", "The notice named 10 of these systems. The other 67 are reached through water sales.")]},
    {"name": "g2-strike", "secs": 8, "setup": setup_strike, "run": run_strike, "want": [
        ("#caption", "77 to 61 systems"),
        ("#caption", "HARNETT REGIONAL WATER: 16 systems leave the list.")]},
    {"name": "g3-ranthis", "secs": 11, "setup": setup_ranthis, "run": run_ranthis, "want": [
        ("#ran-sum", "Relate ran this: one statement, 77 rows"),
        ("#ran-sum", "Same 77 rows, each at the same depth, as the walk's 157 statements."),
        ("#ran-plan", "ProduceResults (77 rows)")]},
    # frame 0 is the finished race (end_first): "Can't", "Stopped at 5 s", "Refused" against main's milliseconds
    {"name": "g4-fixes", "secs": 6, "setup": setup_upstream, "run": run_fixes, "want": RACE_WANT, "end_first": 1.2},
    # checked against main e0f7524 (the drill merged): the panel's text, the start button, sample.step
    {"name": "g5-handoff", "secs": 8, "setup": setup_handoff, "run": run_handoff, "end_first": 1.2, "want": [
        ("#sample-drill", "Sample handoff. An exercise with two shifts. The script picks who replies and when; nothing is sent or dialed."),
        ("#sample-drill", "54 of 61 systems have not acknowledged."),
        ("#sample-drill", "HARNETT REGIONAL WATER has acknowledged. 15 systems on this list that buy water from it have not.")]},
]


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,nb_read_frames:format=duration", "-of", "json", path], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    return {"bytes": os.path.getsize(path), "width": s["width"], "height": s["height"], "frames": int(s["nb_read_frames"]),
            "seconds": round(float(j["format"]["duration"]), 2)}


# No dither: the page is flat colour, and a dither's noise on the river map costs more bytes than it adds.
# fps first, then width (the brief's order), with one rung of fewer colors before the last cut in width.
# Widths with whole 3:2 heights (1110x740, 990x660, 900x600).
LADDER = ((12, GW, 128), (10, GW, 128), (10, 1110, 128), (10, 990, 128), (10, 990, 96), (10, 900, 128), (10, 900, 96), (8, 900, 96), (8, 840, 96))  # the last three: polish4's busier page


def end_first(mp4, secs):
    """A copy of the clip that opens on its own last frame, held `secs`: Devpost shows a GIF's frame 0 as a still and plays it only
    on a click, so frame 0 has to be the finished state (checked logged out, Dec 7). Returns the new clip's path."""
    last, led = mp4[:-4] + "-last.png", mp4[:-4] + "-endfirst.mp4"
    film.ffmpeg(["-sseof", "-0.2", "-i", mp4, "-frames:v", "1", "-update", "1", last])
    film.ffmpeg(["-loop", "1", "-t", str(secs), "-i", last, "-i", mp4, "-filter_complex",
                 "[0:v]fps=30,format=yuv420p,setsar=1[a];[1:v]fps=30,format=yuv420p,setsar=1[b];[a][b]concat=n=2:v=1:a=0", "-an", led])
    return led


def to_gif(mp4, gif):
    """Palette GIF, looping, the last frame held 2 s; down the ladder until it is 5 MB or less (Devpost's gallery cap)."""
    for fps, width, colors in LADDER:
        film.ffmpeg(["-i", mp4, "-vf", f"fps={fps},scale={width}:-1:flags=lanczos,tpad=stop_mode=clone:stop_duration=2,split[a][b];"
                     f"[a]palettegen=max_colors={colors}:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                     "-loop", "0", gif])
        if os.path.getsize(gif) <= LIMIT:
            return fps, width, colors
    raise RuntimeError(f"{gif}: {os.path.getsize(gif)} bytes even at {LADDER[-1][0]} fps and {LADDER[-1][1]} px")


def stills(gif, info):
    """start, middle and end frames as PNGs beside the GIF."""
    base = gif[:-4]
    out = []
    for name, t in (("start", 0.1), ("middle", info["seconds"] / 2), ("end", max(0, info["seconds"] - 0.2))):
        png = f"{base}-{name}.png"
        film.ffmpeg(["-ss", f"{t:.2f}", "-i", gif, "-frames:v", "1", png])
        out.append(png)
    return out


def contact(out, gifs):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 24)
    pad, lab, w, h = 24, 40, GW // 2, GH // 2
    sheet = Image.new("RGB", (pad * 3 + w * 2, pad + len(gifs) * (lab + h + pad)), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for i, gif in enumerate(gifs):
        y = pad + i * (lab + h + pad)
        for j, part in enumerate(("middle", "end")):
            x = pad + j * (w + pad)
            d.text((x, y), f"{os.path.basename(gif)}, {part}, at {w}x{h}", fill="white", font=font)
            sheet.paste(Image.open(f"{gif[:-4]}-{part}.png").convert("RGB").resize((w, h), Image.LANCZOS), (x, y + lab))
    path = os.path.join(out, "FOR-ERIC-gifs.png")
    sheet.save(path)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.expanduser("~/Desktop/Projects/relate-hackathon/build-2026-12-05/gifs"))
    ap.add_argument("--port", type=int, default=9030)
    ap.add_argument("--only", help="comma-separated GIFs, e.g. g1,g3")
    ap.add_argument("--dry-run", action="store_true", help="list the GIFs and what each asserts; record nothing")
    args = ap.parse_args()
    beats = [b for b in BEATS if not args.only or b["name"].split("-")[0] in args.only.split(",")]
    if args.dry_run:
        print(json.dumps([{"gif": f"gif-{b['name'][1]}-{b['name'].split('-')[1]}.gif", "secs": b["secs"],
                           "asserts": [{"in": s, "text": t} for s, t in b["want"]]} for b in beats], indent=1, ensure_ascii=False))
        return 0
    # film.py's machinery at the gallery's shape: a 1200x800 page, frames at twice that, cropped 3:2 to 1200x800.
    film.W, film.H, film.SCALE = GW, GH, 2
    film.OW, film.OH, film.AR = GW, GH, GW / GH
    film.MIN_TEXT = 26  # px tall in the 800 px frame: 13 px when the gallery shows it at 600x400
    film.BEATS = beats
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    rc = film.record(argparse.Namespace(out=out, port=args.port, only=",".join(b["name"].split("-")[0] for b in beats), voice=None, notice=None,
                                         race_engine=None))
    if rc:
        return rc
    made = []
    for b in beats:
        mp4 = os.path.join(out, f"clip-{b['name']}.mp4")
        gif = os.path.join(out, f"gif-{b['name'][1]}-{b['name'].split('-')[1]}.gif")
        fps, width, colors = to_gif(end_first(mp4, b["end_first"]) if b.get("end_first") else mp4, gif)
        info = probe(gif)
        stills(gif, info)
        made.append(gif)
        print(f"{os.path.basename(gif)}: {info['bytes'] / 1048576:.2f} MB, {info['width']}x{info['height']}, {info['frames']} frames, "
              f"{info['seconds']} s at {fps} fps, {colors} colors", flush=True)
    if len(made) == len(BEATS):
        print(f"contact sheet: {contact(out, made)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
