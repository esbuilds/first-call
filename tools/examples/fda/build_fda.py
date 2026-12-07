"""Build the FDA predicate lineage bundle in web/data/examples/fda-predicates/.

Three recall events are starts. Each names clearances (openFDA device/recall k_numbers); later
clearances cite them as predicates in their 510(k) summary PDFs. A citation is a candidate when
its K number sits within 3 lines of "predicate" or "substantial equivalence" in pdftotext output.
Only candidates read by hand and listed in checked.json with verdict "predicate" become
CITES_PREDICATE. A recall with any candidate on a reached path still unread is left out of the bundle.

Recall ids on the command line pick the starts, in picker order; the first is the default. Clearances
only a left-out recall reaches leave the bundle with it. After a rebuild with fewer recalls, remove
the left-out ids from HAND in tests/examples/test_fda.py.

  python3 -I tools/examples/fda/build_fda.py                      # build the bundle with every recall in RECALLS
  python3 -I tools/examples/fda/build_fda.py 48963 29978          # build with fewer recalls (here AVEA 46215 left out)
  python3 -I tools/examples/fda/build_fda.py todo                 # candidates still to read
  python3 -I tools/examples/fda/build_fda.py context K061090 K051263   # lines around a citation

Raw inputs (outside the repo): the scout's raw/ and pdfs/ under RAW, openFDA responses cached in
RAW/d2-raw/openfda/. Generic user agent, one request at a time, cached, never re-fetched.
"""
import json, os, re, subprocess, sys, time, urllib.error, urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RAW = os.path.expanduser(os.environ.get('FDA_RAW', '~/Desktop/Projects/relate-hackathon/moonshot-2026-12-03'))
SCOUT = os.path.join(RAW, 'scout-records')
CACHE = os.path.join(RAW, 'd2-raw', 'openfda')
OUT = os.path.join(ROOT, 'web', 'data', 'examples', 'fda-predicates')
CHECKED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checked.json')
CODES = ['BZD', 'CBK', 'MNS', 'MNT', 'NOU']
# Picker order; the first is the default. A recall is listed only once every link it reaches is read.
RECALLS = ['48963', '46215', '29978']
FROZEN = '2026-12-03'
CAVEAT = 'Cites as a predicate. Not a finding about this device.'
# Spelling variants of one applicant name only ("Draeget" is openFDA's own spelling, kept in applicant).
# Successor companies (Bird, Viasys, Cardinal Health, CareFusion, Vyaire) stay separate: no claim about corporate history.
SPELLING = [(r'^dr(a|ä|ae)g', 'Draeger'), (r'^resmed', 'ResMed'), (r'^covidien', 'Covidien'), (r'^datex', 'Datex-Ohmeda'),
            (r'^flight medical', 'Flight Medical'), (r'^care ?fusion', 'CareFusion'), (r'^respironics', 'Respironics')]


def firm(applicant):
    """The applicant name for counting firms: spelling variants joined, else the name before its first comma."""
    for pat, name in SPELLING:
        if re.match(pat, applicant.lower()):
            return name
    return applicant.split(',')[0].strip()
# K plus six digits, with the stray spaces pdftotext leaves ("K 010093", "K01 3642", "K081 837").
KRE = re.compile(r'\b[Kk]\s?(\d(?:\s?\d){5})\b')
NEAR = int(os.environ.get("FDA_NEAR", 3))  # lines either side of "predicate" (the brief's rule); FDA_NEAR widens it


def pdf_url(k):
    yy = int(k[1:3])
    return 'https://www.accessdata.fda.gov/cdrh_docs/%s/%s.pdf' % ('pdf' if yy > 50 or yy < 2 else 'pdf%d' % yy, k)


def lines_of(k):
    p = os.path.join(SCOUT, 'pdfs', k + '.pdf')
    if not os.path.exists(p):
        return None
    t = subprocess.run(['pdftotext', '-l', '12', p, '-'], capture_output=True).stdout.decode('utf8', 'ignore')
    return t.splitlines() if len(t.strip()) >= 200 else None


def candidates(k):
    """K numbers within NEAR lines of 'predicate' or 'substantial equivalen' in k's summary."""
    ls = lines_of(k)
    if not ls:
        return set()
    hits = set()
    for i, ln in enumerate(ls):
        low = ln.lower()
        if 'predicate' in low or 'substantial equivalen' in low:
            for j in range(max(0, i - NEAR), min(len(ls), i + NEAR + 1)):
                hits |= {'K' + re.sub(r'\s', '', m) for m in KRE.findall(ls[j])}
    return hits - {k}


def load_raw():
    k510 = json.load(open(os.path.join(SCOUT, 'raw', 'k510_BZD_MNS_MNT_CBK_NOU.json')))
    recalls = defaultdict(list)
    for c in CODES:
        for r in json.load(open(os.path.join(SCOUT, 'raw', 'devrecall_%s_0.json' % c)))['results']:
            if r.get('k_numbers'):
                recalls[r['res_event_number']].append(r)
    children = defaultdict(set)  # predicate -> citers (candidates)
    for k, r in k510.items():
        if r['statement_or_summary'] == 'Summary' and re.match(r'K\d{6}$', k):
            for p in candidates(k):
                children[p].add(k)
    return k510, recalls, children


def walk(named, kids):
    """Breadth-first from the named clearances: {k: depth}, each at its shallowest depth."""
    depth = {k: 0 for k in named}
    frontier = sorted(named)
    while frontier:
        nxt = []
        for p in frontier:
            for c in sorted(kids(p)):
                if c not in depth:
                    depth[c] = depth[p] + 1
                    nxt.append(c)
        frontier = nxt
    return depth


def load_checked():
    return {(c['citer'], c['predicate']): c for c in json.load(open(CHECKED))['links']} if os.path.exists(CHECKED) else {}


def read_links(checked):
    """predicate -> citers, from links read and judged predicate (including any found by hand outside the candidates)."""
    citers = defaultdict(set)
    for (c, p), v in checked.items():
        if v['verdict'] == 'predicate':
            citers[p].add(c)
    return lambda p: citers[p]


def todo(recalls, children, checked):
    """Candidate links on paths reached through links already read, not yet read."""
    out = set()
    for ev in RECALLS:
        named = {k for r in recalls[ev] for k in r['k_numbers']}
        ok = read_links(checked)
        for p in walk(named, ok):
            out |= {(c, p) for c in children[p] if (c, p) not in checked}
    return sorted(out)


def fetch(url):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, re.sub(r'[^A-Za-z0-9]+', '_', url.split('api.fda.gov/')[1]) + '.json')
    if not os.path.exists(f):
        req = urllib.request.Request(url, headers={'User-Agent': 'records-research/1.0'})
        try:
            body = urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            body = e.read()  # openFDA answers a search with no match as 404 with a JSON body
        open(f, 'wb').write(body)
        time.sleep(0.5)  # ponytail: one request at a time, well under openFDA's keyless limit
    return json.load(open(f))


# The source check fills these templates and looks the result up in recorded.json, so keys match them byte for byte.
K510_URL = 'https://api.fda.gov/device/510k.json?search=k_number:{a}'
RECALL_URL = 'https://api.fda.gov/device/recall.json?search=product_res_number:%22{a}%22'


def k510_url(k):
    return K510_URL.replace('{a}', k)


def recall_url(z):
    return RECALL_URL.replace('{a}', z)


def build(listed):
    k510, recalls, children = load_raw()
    checked = load_checked()
    left = todo(recalls, children, checked)
    open_events = {ev for ev in RECALLS if any(walk_has(ev, recalls, children, checked, c, p) for c, p in left)}
    starts = [ev for ev in listed if ev not in open_events]
    if not starts:
        sys.exit('no recall has every reached link read; run todo')
    events, products, clearances, names, cites, depths = {}, {}, set(), [], {}, {}
    for ev in starts:
        rs = sorted(recalls[ev], key=lambda r: r['product_res_number'])
        r0 = rs[0]
        events[ev] = {'id': ev, 'name': '%s recall, %s' % (r0['recalling_firm'], r0['event_date_initiated']),
                      'firm': r0['recalling_firm'], 'initiated': r0['event_date_initiated'],
                      'terminated': r0.get('event_date_terminated'), 'status': r0['recall_status'],
                      'reason': r0['reason_for_recall'].strip(), 'products': len(rs)}
        for r in rs:
            products[r['product_res_number']] = {'id': r['product_res_number'], 'name': r['product_res_number'],
                                                 'event': ev, 'code': r['product_code'], 'status': r['recall_status']}
            for k in r['k_numbers']:
                names.append({'a': r['product_res_number'], 'b': k})
        named = {k for r in rs for k in r['k_numbers']}
        kids = read_links(checked)
        d = walk(named, kids)
        depths[ev] = d
        clearances |= set(d)
        for c, p in checked:
            if p in d and checked[(c, p)]['verdict'] == 'predicate' and c in d:
                cites[(c, p)] = checked[(c, p)]
    nodes = {
        'RecallEvent': [events[e] for e in starts],
        'RecallProduct': [products[z] for z in sorted(products)],
        'Clearance': [{'k': k, 'name': k510.get(k, {}).get('device_name') or k, 'applicant': k510.get(k, {}).get('applicant'),
                       'firm': firm(k510.get(k, {}).get('applicant') or ''),
                       'date': k510.get(k, {}).get('decision_date'), 'code': k510.get(k, {}).get('product_code')}
                      for k in sorted(clearances)],
    }
    rels = {
        'INCLUDES': [{'a': p['event'], 'b': z} for z, p in sorted(products.items())],
        'NAMES': sorted(names, key=lambda r: (r['a'], r['b'])),
        'CITES_PREDICATE': [{'a': c, 'b': p, 'p': {'pdf': pdf_url(c), 'quote': v['quote']}} for (c, p), v in sorted(cites.items())],
    }
    schema = {'nodes': {'RecallEvent': 'id', 'RecallProduct': 'id', 'Clearance': 'k'},
              'rels': {'INCLUDES': ['RecallEvent', 'RecallProduct'], 'NAMES': ['RecallProduct', 'Clearance'],
                       'CITES_PREDICATE': ['Clearance', 'Clearance']},
              'fulltext': {'Clearance': 'name'}}
    load = {'indexes': ['CREATE INDEX %s_%s IF NOT EXISTS FOR (n:%s) ON (n.%s)' % (l.lower(), k, l, k) for l, k in schema['nodes'].items()]
            + ['CREATE FULLTEXT INDEX clearance_name_ft IF NOT EXISTS FOR (n:Clearance) ON EACH [n.name]'],
            'nodes': {l: 'UNWIND $rows AS r CREATE (n:%s) SET n = r' % l for l in schema['nodes']},
            'rels': {t: 'UNWIND $rows AS r MATCH (a:%s {%s: r.a}) MATCH (b:%s {%s: r.b}) CREATE (a)-[x:%s]->(b)%s'
                     % (a, schema['nodes'][a], b, schema['nodes'][b], t, ' SET x = r.p' if t == 'CITES_PREDICATE' else '')
                     for t, (a, b) in schema['rels'].items()}}
    graph = {'version': 1, 'schema': schema,
             'counts': {'nodes': sum(map(len, nodes.values())), 'relationships': sum(map(len, rels.values()))},
             'load': load, 'nodes': nodes, 'rels': rels}

    profile = {
        'profile': 1,
        'title': 'FDA predicate lineage: later clearances that cite a recalled clearance',
        'nodes': {'RecallEvent': {'key': 'id', 'name': 'name'}, 'RecallProduct': {'key': 'id', 'name': 'name'},
                  'Clearance': {'key': 'k', 'name': 'name'}},
        'start': {'label': 'RecallEvent', 'default': starts[0]},
        'target': 'Clearance',
        'carries': [
            {'type': 'INCLUDES', 'from': 'RecallEvent', 'to': 'RecallProduct', 'along': 'out'},
            {'type': 'NAMES', 'from': 'RecallProduct', 'to': 'Clearance', 'along': 'out',
             'words': {'one': 'recall listing', 'many': 'recall listings', 'hop': '{a} lists {b}'}},
            {'type': 'CITES_PREDICATE', 'from': 'Clearance', 'to': 'Clearance', 'along': 'in', 'max': 20, 'removable': True,
             'words': {'one': 'predicate citation', 'many': 'predicate citations', 'hop': '{b} cites {a} as a predicate'}}  # {a} walked from, {b} walked to,
        ],
        'sourceCheck': [
            # The citing clearance ({b}, walked to) is the one openFDA can show exists; it has no predicate field,
            # so the check confirms the record only and the page shows the hand-read quote.
            {'carry': 'CITES_PREDICATE', 'authority': 'openFDA 510(k)', 'url': K510_URL.replace('{a}', '{b}'),
             'rows': 'results', 'match': {'k_number': '{b}'}, 'confirms': 'record',
             'note': "openFDA has no predicate field, so the citation itself is quoted from the citing clearance's "
                     'summary PDF, read by hand.'},
            {'carry': 'NAMES', 'authority': 'openFDA device recall', 'url': RECALL_URL, 'rows': 'results',
             'match': {'product_res_number': '{a}', 'k_numbers': '{b}'}},
        ],
        'snapshots': 'snapshots.json',
    }

    recorded = {}
    for k in sorted(clearances):
        recorded[k510_url(k)] = fetch(k510_url(k))
    for z in sorted(products):
        recorded[recall_url(z)] = fetch(recall_url(z))

    # Snapshots: Dec 31 of each year from the first decision date, then the frozen date.
    dated = {k: k510.get(k, {}).get('decision_date') or FROZEN for k in clearances}
    years = range(int(min(dated.values())[:4]), int(FROZEN[:4]))
    dates = ['%d-12-31' % y for y in years] + [FROZEN]
    since = lambda day: [i for i, x in enumerate(dates) if x >= day]
    snap_nodes = {k: since(d) for k, d in sorted(dated.items())}
    snap_nodes.update({e: since(v['initiated']) for e, v in events.items()})
    snap_nodes.update({z: since(events[p['event']]['initiated']) for z, p in products.items()})
    snap_rels = {'CITES_PREDICATE:%s>%s' % (r['a'], r['b']): since(dated[r['a']]) for r in rels['CITES_PREDICATE']}
    snapshots = {'dates': dates, 'nodes': snap_nodes, 'rels': snap_rels}

    stats = {}
    for ev in starts:
        d = depths[ev]
        stats[ev] = {'named': sum(1 for v in d.values() if v == 0), 'found': sum(1 for v in d.values() if v > 0),
                     'depth': max(d.values())}
    first = recalls[starts[0]][0]
    about = {
        'title': 'FDA predicate lineage under a device recall',
        'notice': {'named': stats[starts[0]]['named'], 'source': recall_url(sorted(r['product_res_number'] for r in recalls[starts[0]])[0]),
                   'date': first['event_date_initiated']},
        'starts': [{'key': ev, 'title': events[ev]['name'], 'named': stats[ev]['named'], 'found': stats[ev]['found'],
                    'date': events[ev]['initiated']} for ev in starts],
        'frozen': FROZEN,
        'caveat': CAVEAT,
        'floorShort': 'A floor, not a census: five product codes, and only summaries with readable text.',
        'floor': ('Clearances in product codes BZD, CBK, MNS, MNT and NOU only; citations read from '
                  'summary PDFs with a text layer (scanned summaries and Statements not read); predicates listed more than '
                  '3 lines from the word "predicate" or "substantial equivalence" are not followed; a citation counts only '
                  'when the summary names it as a predicate. A whole-summary read finds more. Applicants are counted by '
                  'name, with spelling variants of one name joined; successor companies count separately.'),
        'noun': {'one': 'clearance', 'many': 'clearances'},
        'from': 'the recall',
        'figures': [{'v': 'named', 'unit': 'clearances the recall names'},
                    {'v': 'reached', 'unit': 'later clearances cite them as predicates'}],
        'headline': ('The recall names {named} clearances. {reached} later clearances cite them as predicates, '
                     '{depth:1} directly and the rest through another clearance, filed by {firms} applicants.'),
        'counts': {'firms': {'kind': 'reached', 'distinct': 'firm'}},
        'credits': ['openFDA device/510k and device/recall, CC0 (https://open.fda.gov/)',
                    'FDA 510(k) summary PDFs (https://www.accessdata.fda.gov/cdrh_docs/)'],
        'depth0': 'Named in the recall',
        # "Relate ran this" (wave 9 R1): the walk as one quantified-path statement, and Remove one as one statement
        # with the cut refused inside the quantifier. tests/web/statement.test.mjs checks both against the engine.
        'statement': {'cypher': ('MATCH (s:RecallEvent {id: $k})-[:INCLUDES]->(:RecallProduct)-[:NAMES]->(c0:Clearance)\n'
                                 'MATCH p = ANY SHORTEST (c0)<-[:CITES_PREDICATE]-{0,20}(c:Clearance)\n'
                                 'RETURN c.k AS key, min(length(p)) AS depth')},
        # The cut names each hop's two clearances inside the quantified group: startNode() there is a type error on
        # relate-wasm 1.5.1, and this form gives removeOne's list on 1.5.0 and 1.5.1 alike.
        'cutStatement': ('MATCH (s:RecallEvent {id: $k})-[:INCLUDES]->(:RecallProduct)-[:NAMES]->(c0:Clearance)\n'
                         "MATCH p = ANY SHORTEST (c0)((a:Clearance)<-[:CITES_PREDICATE]-(b:Clearance) WHERE NOT ('CITES_PREDICATE:' + b.k + '>' + a.k) IN $cut){0,20}(c:Clearance)\n"
                         'RETURN c.k AS key, min(length(p)) AS depth'),
    }

    os.makedirs(OUT, exist_ok=True)
    rec = {'recorded': FROZEN, 'note': 'openFDA responses for every clearance and recall product in the bundle.', 'responses': recorded}
    for name, obj in [('graph', graph), ('profile', profile), ('recorded', rec), ('snapshots', snapshots), ('about', about)]:
        with open(os.path.join(OUT, name + '.json'), 'w') as f:
            json.dump(obj, f, indent=None if name in ('graph', 'recorded', 'snapshots') else 1, separators=None if name in ('profile', 'about') else (',', ':'))
            f.write('\n')
    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print(json.dumps({'starts': stats, 'clearances': len(clearances), 'cites': len(cites), 'bytes': size}, indent=1))
    if open_events:
        print('not listed yet (links left to read):', sorted(open_events))


def walk_has(ev, recalls, children, checked, c, p):
    named = {k for r in recalls[ev] for k in r['k_numbers']}
    ok = read_links(checked)
    return p in walk(named, ok)


def context(citer, pred):
    ls = lines_of(citer) or []
    print(pdf_url(citer))
    for i, ln in enumerate(ls):
        if pred in {'K' + re.sub(r'\s', '', m) for m in KRE.findall(ln)}:
            print('--- line %d' % i)
            for j in range(max(0, i - 6), min(len(ls), i + 7)):
                print('%s %4d  %s' % ('>' if j == i else ' ', j, ls[j]))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['context']:
        context(a[1], a[2])
    elif a[:1] == ['todo']:
        _, recalls, children = load_raw()
        checked = load_checked()
        for c, p in todo(recalls, children, checked):
            print(c, p, ' '.join(ev for ev in RECALLS if walk_has(ev, recalls, children, checked, c, p)))
    else:
        build(a or RECALLS)
