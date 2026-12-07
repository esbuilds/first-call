"""Kill test for the FDA predicate lineage bundle: its numbers equal the hand-read ones.

HAND holds, per listed recall, the clearances the recall names (N) and the later clearances that
reach them through predicate citations read by hand in the summary PDFs (M, the full closure).
The walk here is independent of the build script and of web/engine.js.
"""
import json, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = os.path.join(ROOT, 'web', 'data', 'examples', 'fda-predicates')
CHECKED = os.path.join(ROOT, 'tools', 'examples', 'fda', 'checked.json')
# recall: (N named, M found, applicants among the M, M at depth 1)
HAND = {'48963': (2, 15, 6, 6), '46215': (3, 37, 17, 3), '29978': (5, 23, 7, 5)}
CAVEAT = 'Cites as a predicate. Not a finding about this device.'


def load(name):
    return json.load(open(os.path.join(B, name + '.json')))


def closure(g, ev):
    prods = {r['b'] for r in g['rels']['INCLUDES'] if r['a'] == ev}
    named = {r['b'] for r in g['rels']['NAMES'] if r['a'] in prods}
    citers = defaultdict(set)
    for r in g['rels']['CITES_PREDICATE']:
        citers[r['b']].add(r['a'])
    seen, frontier = set(named), set(named)
    direct = {c for p in named for c in citers[p]} - named
    while frontier:
        frontier = {c for p in frontier for c in citers[p]} - seen
        seen |= frontier
    return named, seen - named, direct


def test_n_and_m_match_the_hand_read_numbers():
    g, about = load('graph'), load('about')
    assert sorted(s['key'] for s in about['starts']) == sorted(HAND)
    firm = {c['k']: c['firm'] for c in g['nodes']['Clearance']}
    assert all(firm.values())
    for s in about['starts']:
        named, found, direct = closure(g, s['key'])
        assert (len(named), len(found), len({firm[k] for k in found}), len(direct)) == HAND[s['key']], s['key']
        assert (s['named'], s['found']) == HAND[s['key']][:2], s['key']
    assert about['counts'] == {'firms': {'kind': 'reached', 'distinct': 'firm'}}
    assert load('profile')['start']['default'] == about['starts'][0]['key'] == '48963'


def test_every_citation_was_read_and_quoted():
    g = load('graph')
    checked = {(c['citer'], c['predicate']): c for c in json.load(open(CHECKED))['links']}
    keys = {c['k'] for c in g['nodes']['Clearance']}
    have = {(r['a'], r['b']) for r in g['rels']['CITES_PREDICATE']}
    assert have == {k for k, v in checked.items() if v['verdict'] == 'predicate' and k[0] in keys and k[1] in keys}
    for r in g['rels']['CITES_PREDICATE']:
        assert r['p']['quote'] == checked[(r['a'], r['b'])]['quote'] and r['b'] in r['p']['quote'].replace(' ', '')  # pdftotext splits some K numbers: "K0705 13"
        assert r['p']['pdf'].startswith('https://www.accessdata.fda.gov/cdrh_docs/') and r['p']['pdf'].endswith(r['a'] + '.pdf')


def test_recorded_answers_every_source_check_url():
    g, prof, rec = load('graph'), load('profile'), load('recorded')
    tpl = {s['carry']: s['url'] for s in prof['sourceCheck']}
    # The citing clearance is {b} in walk order (CITES_PREDICATE is walked against the arrow); either end is a K number.
    urls = {tpl['CITES_PREDICATE'].replace('{a}', c['k']).replace('{b}', c['k']) for c in g['nodes']['Clearance']}
    urls |= {tpl['NAMES'].replace('{a}', p['id']) for p in g['nodes']['RecallProduct']}
    assert set(rec['responses']) == urls
    for u, body in rec['responses'].items():
        assert body['meta']['results']['total'] == 1, u
    by_k = {c['k']: c for c in g['nodes']['Clearance']}
    for u, body in rec['responses'].items():
        r = body['results'][0]
        if 'k_number' in r and 'product_res_number' not in r:
            assert r['applicant'] == by_k[r['k_number']]['applicant']  # kept as openFDA gives it


def test_bundle_size_caveat_and_no_gmdn():
    files = os.listdir(B)
    assert sum(os.path.getsize(os.path.join(B, f)) for f in files) < 1_000_000
    assert load('about')['caveat'] == CAVEAT
    for f in files:
        assert 'gmdn' not in open(os.path.join(B, f)).read().lower(), f
    assert any(c['applicant'] == 'Draeget Medical AG & Co. Kgaa' for c in load('graph')['nodes']['Clearance'])
