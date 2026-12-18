"""Check published map memberships, typed edge counts and source locators.

Read only. No model or database is contacted. This compares published
representations of the same source, not independent measurements of farm truth.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import gzip
import json
import zipfile


ROOT = Path(__file__).resolve().parents[3]
PLATFORM = ROOT / 'ontology-platform'
DATA = PLATFORM / 'datasets'
DOCS = PLATFORM / 'docs'
FISH = DOCS / 'fish' / 'ontology-review' / 'data'
RELEASE = DOCS / 'status' / '2026-12-10-l4-publication.json'
EVIDENCE = ROOT / 'experiments/ontology-llm-pilot/output/live-api/live-api-evidence.zip'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, expected=None):
    raw = path.read_bytes()
    if expected:
        check(sha256(raw).hexdigest() == expected, f'Unexpected file hash for {path.name}')
    return json.loads(raw)


def map_inventory(class_ids):
    folder = DATA / 'cad-gis'
    manifest = read(folder / 'manifest.json')

    def export(name):
        return read(folder / name, manifest['files'][name]['sha256'])

    view = export('map.json')
    objects = export('objects.json')['objects']
    index = {obj['iri']: obj for obj in objects}
    projected = view['features'] + view['unlocated']
    check(len(projected) == len(index) == len(objects)
          and {o['iri'] for o in projected} == set(index), 'Inconsistent CAD identities')
    for obj in projected:
        master = index[obj['iri']]
        check(obj['class_iri'] in class_ids and obj['class_iri'] == master['class_iri']
              and obj['source_refs'] and obj['source_refs'] == master['source_refs'],
              'Map class or provenance mismatch')
    polygons = {o['iri'] for o in view['features'] if o['geometry']['type'] == 'Polygon'}
    faces = view['display_features']
    check(len({f['id'] for f in faces}) == len(faces), 'Duplicate face')
    links = set()
    for face in faces:
        ids = face['object_iris']
        check(ids and len(set(ids)) == len(ids) and face['conflict'] == (len(ids) > 1),
              'Check face membership')
        links.update((face['id'], iri) for iri in ids)
    check({iri for _, iri in links} == polygons, 'Check polygon coverage')
    # One owner per displayed face is a structural counterfactual, not an actual UI.
    largest = max(view['quality']['conflict_faces'], key=lambda r: r['area_m2'])
    check(all((largest['id'], iri) in links for iri in largest['object_iris']),
          'Area report inconsistent with face links')
    return dict(cad_objects=len(index), positioned=len(view['features']),
                cad_unlocated=len(view['unlocated']), polygons=len(polygons), faces=len(faces),
                ambiguous_faces=sum(f['conflict'] for f in faces), memberships=len(links),
                links_lost_if_one_per_face=len(links) - len(faces),
                largest_conflict_m2=round(largest['area_m2'], 2),
                candidates=[index[i]['id'] for i in largest['object_iris']])


def ledger_inventory(graph, nodes):
    manifest = read(FISH / 'manifest.json')
    batch = manifest['active_csv_batch']
    prefix = 'urn:lzo:csv-batch:v1:' + batch + ':'
    projected = {}
    roles = defaultdict(set)
    for edge in graph['edges']:
        if edge['kind'] != 'observed' or not edge['predicate'].startswith(prefix):
            continue
        s, p, t = edge['source'], edge['predicate'], edge['target']
        check((s, p, t) not in projected, 'Duplicate edge group')
        projected[s, p, t] = edge['count']
        roles[s, t].add(p)

    actual, class_counts = Counter(), Counter()
    ids, locators, target_ids = set(), set(), set()
    unresolved = multi_role = distinct_targets = 0
    example = {}
    for file in sorted((FISH / 'details').glob('csv_*/*.json.gz')):
        with gzip.open(file, 'rt', encoding='utf-8') as stream:
            items = json.load(stream)['instances']
        for item in items:
            src, prov = item['class_iri'], item['provenance']
            check(batch == item['batch_id'] == prov['package_sha256']
                  and src == prefix + 'class:' + prov['table']
                  and item['table'] == file.parent.name == 'csv_' + prov['table']
                  and prov['row_number'] > 0, 'Source metadata mismatch')
            class_counts[src] += 1
            ids.add(item['iri'])
            locators.add((prov['source_file'], prov['row_number']))
            unresolved += len(item['unresolved_relations'])
            check(len(item['outgoing']) == item['outgoing_count'], 'Incomplete forward edges')
            # Each instance triple counted once. No inverse expansion.
            outgoing = set()
            local_roles = defaultdict(dict)
            for rel in item['outgoing']:
                if rel['resolution'] != 'resolved':
                    continue
                pred, target, dst = rel['iri'], rel['target_iri'], rel['target_class_iri']
                target_ids.add(target)
                if (pred, target) not in outgoing:
                    actual[src, pred, dst] += 1
                    outgoing.add((pred, target))
                local_roles[dst].setdefault(pred, set()).add(target)
                if item['table'] == 'csv_transfer_allocations' and item['id'] == 'TRA000001':
                    if rel['field'] in ('source_pond_id', 'target_pond_id',
                                        'source_cohort_id', 'target_cohort_id'):
                        example[rel['field']] = rel['target_id']
            for predicates in local_roles.values():
                if len(predicates) > 1:
                    multi_role += 1
                    if len({frozenset(v) for v in predicates.values()}) > 1:
                        distinct_targets += 1

    check(len(ids) == len(locators) == sum(class_counts.values()) == manifest['counts']['csv_rows'],
          'Duplicated or missing instance or locator')
    check(target_ids <= ids, 'Unresolved target in resolved graph')
    check(all(nodes[k]['instance_count'] == n for k, n in class_counts.items()),
          'Class count mismatch')
    check(dict(actual) == projected, 'Typed relation counts differ between ledger and network')
    ambiguous = {key for key, values in roles.items() if len(values) > 1}
    return dict(tables=len(class_counts), source_rows=len(locators),
                unresolved_rows_of_relations=unresolved, unique_resolved_triples=sum(actual.values()),
                typed_edge_groups=len(actual), class_pairs=len(roles), multi_role_pairs=len(ambiguous),
                triples_in_multi_role_pairs=sum(n for (s, p, t), n in actual.items() if (s, t) in ambiguous),
                instance_target_class_groups_with_multiple_roles=multi_role,
                groups_with_different_target_sets=distinct_targets, transfer_example=example)


def controls(path, release_id):
    if not path.is_file():
        return {'status': 'not checked (archive absent)'}
    with zipfile.ZipFile(path) as z:
        cases = json.loads(z.read('api-controls.json'))
        summary = json.loads(z.read('study-summary.json'))
        trials = [json.loads(row) for row in z.read('live-api-trials.jsonl').splitlines() if row]
    check(summary['release'] == release_id and all(t['release'] == release_id for t in trials),
          'Check trial version')
    check(len({r['case'] for r in cases}) == len(cases) == summary['api_questions']
          and len(trials) == len({(t['case'], t['seed']) for t in trials})
          and {(t['case'], t['seed']) for t in trials} ==
          {(r['case'], seed) for r in cases for seed in summary['seeds']}, 'Check trial coverage')
    return dict(fixed_paths_passed=sum(r['passed'] for r in cases), tasks=len(cases),
                skipped=summary['skipped_questions'], trials=len(trials),
                strict_passes_from_archived_summary=summary['overall']['passed'])


def figure_data():
    """Only the fields needed to reproduce the ledger walkthrough."""
    from inventory import BATCH, indexed, rows

    sales, items = indexed('sales'), indexed('sale_items')
    harvests = indexed('harvests')
    occupancy = {x['cohort_id']: x for x in rows('pond_cohort_occupancy')}
    split = {x['target_cohort_id']: x for x in rows('transfer_allocations')}
    ledgers, by_harvest, by_item = {}, Counter(), Counter()
    for sale_id, sale in sorted(sales.items()):
        names = {x['original_commercial_name'] for x in items.values() if x['sale_id'] == sale_id}
        check(len(names) == 1, 'Check sale species')
        ledgers[sale_id] = dict(fish=names.pop(), kg=sale['net_weight_kg'],
                                date=sale['occurred_at'][:10], groups={})
    for a in rows('harvest_sale_allocations'):
        sale, hid, sid, c = (a[k] for k in ('sale_id', 'harvest_id', 'sale_item_id', 'cohort_id'))
        h, occ, dest = harvests[hid], occupancy[c], items[sid]
        pond, at = h['pond_id'], h['occurred_at']
        check(c == h['cohort_id'] and pond == a['pond_id'] == occ['pond_id']
              and occ['entered_at'] <= at <= occ['left_at'] and at <= sales[sale]['occurred_at']
              and dest['sale_id'] == sale and dest['grade'] == a['grade']
              and dest['species_id'] == h['species_id'], 'Broken sale linkage')
        group = ledgers[sale]['groups'].setdefault(c, dict(
            pond=pond, harvest=hid, at=at[:16], stay=occ['id'],
            start=occ['entered_at'][:10], end=occ['left_at'][:10],
            parent=split[c]['source_cohort_id'] if c in split else '', parts=[]))
        check(group['harvest'] == hid, 'Multiple harvests per cohort and sale')
        kg = Decimal(a['allocated_net_weight_kg'])
        by_harvest[hid] += kg
        by_item[sid] += kg
        group['parts'].append([a['id'], sid, a['grade'], str(kg)])
    check(all(by_harvest[k] == Decimal(h['saleable_weight_kg']) for k, h in harvests.items())
          and all(by_item[k] == Decimal(s['net_weight_kg']) for k, s in items.items()),
          'Harvest or item weight mismatch')
    required = set()
    for sale in ledgers.values():
        total = Decimal(0)
        for group in sale['groups'].values():
            mass = sum(Decimal(p[3]) for p in group['parts'])
            total += mass
            group['kg'] = str(mass)
            check(group['at'].endswith('T14:00') and group['start'] < group['at'][:10],
                  'Revisit the displayed pre-harvest interval')
            required.add((group['pond'], group['at'][:10]))
        check(total == Decimal(sale['kg']), 'Sale weight mismatch')
    series = {}
    for path in sorted((FISH / 'details/csv_water_observations').glob('*.json.gz')):
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            water = json.load(stream)['instances']
        for item in water:
            w = {p['field']: p['value'] for p in item['properties']}
            pond, day, hour = w['pond_id'], w['observed_at'][:10], int(w['observed_at'][11:13])
            if (pond, day) not in required or hour >= 14:
                continue
            check(item['batch_id'] == BATCH and w['measurement_context'] == 'pond'
                  and w['observed_at'][13:19] == ':00:00', 'Unexpected water context or time')
            values = series.setdefault(day + pond, [None] * 14)
            check(values[hour] is None, 'Duplicate observation')
            values[hour] = [w['id'], w['do_mg_l'], item['provenance']['row_number']]
    check(len(series) == len(required) and all(all(v) for v in series.values()), 'Missing data')
    return dict(batch=BATCH, sales=ledgers, water=series)


def equal_weights(data):
    """Count unordered cohort pairs within one sale, never across distinct sales."""
    affected, periods, pairs, differing, hours = set(), set(), 0, 0, Counter()
    for sale_id, sale in data['sales'].items():
        for (i, a), (j, b) in combinations(sale['groups'].items(), 2):
            if Decimal(a['kg']) != Decimal(b['kg']) or a['pond'] == b['pond']:
                continue
            check(a['at'] == b['at'], 'Different harvest times in the same pair')
            day = a['at'][:10]
            pairs += 1
            affected.update([(sale_id, i), (sale_id, j)])
            periods.add((day, *sorted((a['pond'], b['pond']))))
            left, right = [data['water'][day + g['pond']] for g in (a, b)]
            diff = [h for h, (x, y) in enumerate(zip(left, right)) if Decimal(x[1]) != Decimal(y[1])]
            differing += bool(diff)
            hours.update(diff)
    return dict(sales=len(data['sales']), sales_with_pairs=len({s for s, _ in affected}),
                sale_cohorts=sum(len(s['groups']) for s in data['sales'].values()),
                affected_sale_cohorts=len(affected), equal_mass_pairs=pairs,
                pond_pair_dates=len(periods), harvest_days=len({r[0] for r in periods}),
                pairs_with_different_curves=differing, different_at_0600=hours[6])


def audit(archive=EVIDENCE):
    net = DATA / 'ontology-network'
    meta = read(net / 'manifest.json')
    network = read(net / 'network.json', meta['sha256'])
    nodes = {n['iri']: n for n in network['nodes']}
    publication = read(RELEASE)
    browser = read(DOCS / 'local-server/gis-sphere-browser.json')
    check(network['release_id'] == meta['release_id'] == browser['release_id']
          == publication['expected_parent'], 'Mismatched published snapshots')
    return dict(network_release=network['release_id'], cad=map_inventory(nodes),
                csv=ledger_inventory(network, nodes), later_release=publication['release_id'],
                archived_http_checks=publication['verification_http'],
                archived_agent=controls(archive, publication['release_id']))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--check-figure', action='store_true', help='Rebuild and check embedded data')
    parser.add_argument('--evidence', type=Path, default=EVIDENCE,
                        help='Optional path to the published live-api-evidence.zip')
    args = parser.parse_args()
    result = audit(args.evidence)
    if args.check_figure:
        page = Path(__file__).with_name('figure.html').read_text(encoding='utf-8')
        embedded = page.split('<script type="application/json" id="evidence">', 1)[1].split('</script>', 1)[0]
        rebuilt = figure_data()
        check(json.loads(embedded) == rebuilt, 'Figure data differs from snapshot')
        result['equal_weights'] = equal_weights(rebuilt)
        result['figure_data'] = 'matched'
    print(json.dumps(result, indent=2, ensure_ascii=False))
