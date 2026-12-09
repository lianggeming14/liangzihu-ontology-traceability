"""Add the reviewed L4 trial to a verified, locally owned parent release."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import gzip
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from rdflib import Graph, URIRef
from rdflib.namespace import RDF

from .config import contained_path
from .importer import build_batch, canonical_hash, file_hash, load_mapping
from .query import QueryService, checked_iri, release_path
from .rdf import build_navigation, generate_rdf, load_and_verify, save_json, verify_files
from .store import Store
from .worker import store_batch


REVIEWED_BATCH = '61c1d0bbe8383d95c0599759151d4689453c4d6265cc1b472eff334862e3ac30'
FORMAL_PARENT = '16c6ce16-e28c-5e9c-a766-874fca309c5f'


def _read_json(path):
    with (gzip.open(path, 'rt', encoding='utf-8') if path.suffix == '.gz' else path.open(encoding='utf-8')) as stream:
        return json.load(stream)


def _family(role):
    value = str(role or '').casefold()
    if value == 'supplier' or value.endswith('_supplier'):
        return 'supplier'
    return value


def local_bindings(batch, parent_dir, manifest):
    """Resolve explicit source keys within the established CSV master classes."""
    parents = defaultdict(lambda: defaultdict(list))
    for table in ('ponds', 'partners'):
        key = 'csv_' + table
        concepts = [row for row in manifest['concepts'] if row.get('table') == key]
        if len(concepts) != 1:
            raise ValueError('Expected exactly one established local master class per table')
        directory = contained_path(Path(parent_dir) / 'data', 'details', key)
        for path in sorted(directory.glob('*.json.gz')):
            for row in _read_json(path)['instances']:
                if row['class_iri'] != concepts[0]['iri']:
                    raise ValueError('Local master detail references another class')
                parents[table][row['id']].append(row)

    result = {}
    for node in batch['snapshot']['nodes']:
        table = node['table_name']
        if table not in parents:
            continue
        source_id = node['properties']['source_id']
        matches = parents[table].get(source_id, [])
        if len(matches) > 1:
            raise ValueError('Ambiguous local master ID')
        if not matches:
            if table == 'ponds':
                raise ValueError('Local pond mapping is missing')
            continue
        row = matches[0]
        if table == 'partners':
            kind = next((item['value'] for item in row['properties'] if item.get('field') == 'partner_type'), None)
            if not _family(kind) or _family(kind) != _family(node['properties']['partner_type']):
                raise ValueError('Local partner role differs from the source role')
        local = {f:row[f] for f in ('iri', 'class_iri', 'id', 'label', 'table')}
        checked_iri(local['iri'])
        checked_iri(local['class_iri'])
        result[batch['namespace'] + 'instance:' + node['node_id']] = local
    if len({row['iri'] for row in result.values()}) != len(result):
        raise ValueError('Two source objects bind to one local master')
    return result


def _assert_anchors(query, bindings):
    expected = {(row['iri'], row['class_iri']) for row in bindings.values()}
    values = ' '.join(f'(<{iri}> <{cls}>)' for iri, cls in sorted(expected))
    rows = query.query('SELECT DISTINCT ?entity ?class ' + query.dataset() +
                       f' WHERE {{ VALUES (?entity ?class) {{ {values} }} ?entity <{RDF.type}> ?class }}')
    actual = {(row['entity']['value'], row['class']['value']) for row in rows}
    if actual != expected:
        raise ValueError('Local RDF anchor type does not match the verified navigation')


def _assert_native(config, store):
    from .lifecycle import NativeServices
    services = NativeServices(config)
    services.validate()
    if not services.managed_pg or not services.managed_rdf or services.status() != {'postgres':'running','fuseki':'running'}:
        raise ValueError('An owned running PostgreSQL and Fuseki deployment is required')
    with store.connect() as connection:
        row = connection.execute("SELECT current_setting('data_directory') AS dir, inet_server_port() AS port").fetchone()
        if Path(row['dir']).resolve() != services.pg_data or row['port'] != services.pg_port:
            raise ValueError('SQL identity differs from the declared owned deployment')
        queue = connection.execute("SELECT count(*) AS count FROM lzo_local.jobs WHERE status IN ('queued','running')").fetchone()
        if queue['count']:
            raise ValueError('An unrelated import is queued or running')


def verify_overlay_shapes(readback_nt, batch, effective_schema, bindings):
    from pyshacl import validate
    from fish_rdf_validation import SH, shapes
    from .l4_overlay import _read_exact

    graph = _read_exact(readback_nt) + effective_schema
    # These types are recorded here as validation context only, after their
    # exact membership was checked in the active parent named graphs.
    for anchor in bindings.values():
        graph.add((URIRef(anchor['iri']), RDF.type, URIRef(anchor['class_iri'])))
    shacl_graph = shapes(batch['snapshot']['schema'],effective_schema,namespace=batch['namespace'])
    conforms, results, _ = validate(graph,shacl_graph=shacl_graph,inference='none',advanced=False)
    violations = len(set(results.subjects(RDF.type, SH.ValidationResult)))
    if not conforms or violations:
        raise ValueError(f'Composite L4 SHACL found {violations} violations')
    return {'status':'passed','violations':0,'scope':'L4 overlay using verified local master types'}


def stage_composite(config, source, mapping_path, *, expected_parent_id, progress=None):
    """Write only new schemas and layers, then build and verify a candidate.

    No release is registered or activated here. The original input graph is
    loaded only in private staging; the release exposes its rebound overlay.
    """
    from .l4_navigation import compose_l4_navigation
    from .l4_overlay import generate_overlay
    emit = progress or (lambda _message: None)
    store = Store(config, 'admin')
    _assert_native(config, store)
    parent = store.active_release()
    if not parent or parent['release_id'] != expected_parent_id or parent.get('job_id'):
        raise ValueError('Expected parent is not active or cannot be reactivated by admin')
    if len(parent.get('rdf_graphs', [])) != 6:
        raise ValueError('This L4 adaptation targets the verified six-graph parent')
    parent_dir = release_path(config,parent,parent['navigation_dir'])
    parent_receipt = parent['navigation']['files']
    verify_files(parent_dir,parent_receipt)
    parent_query = QueryService(config,parent)
    if not parent_query.status()['available']:
        raise ValueError('The parent RDF graphs are unavailable')
    parent_map = parent_dir/'data'/'map-features.json'
    if not parent_map.is_file():
        raise ValueError('The parent GIS snapshot is missing')

    work = contained_path(config.data_dir,'imports','l4-trade-50-'+REVIEWED_BATCH[:16],str(uuid4()))
    work.mkdir(parents=True,exist_ok=False)
    mapping = load_mapping(mapping_path)
    batch = build_batch(source,work/'input',mapping,config.limits)
    model=batch['model']
    if batch['batch_id'] != REVIEWED_BATCH or any(model.get(k)!=v for k,v in
            {'source_tables':13,'instances':593,'relations':833,'resolved_relations':833}.items()):
        raise ValueError('Only the reviewed L4 trial source and mapping are accepted')
    bindings=local_bindings(batch,parent_dir,parent_query.manifest)
    if len(bindings)!=9:
        raise ValueError('Expected six local ponds and three local suppliers')
    _assert_anchors(parent_query,bindings)
    save_json(work/'local-id-bindings.json',bindings)

    schema = Graph().parse(parent_dir/'cad-schema.ttl',format='turtle')
    emit('sql_and_private_source_graph')
    sql_proof=store_batch(config,store,batch)
    staged=generate_rdf(batch,work/'source-rdf')
    source_proof=load_and_verify(config,staged)
    source_navigation=build_navigation(batch,staged,source_proof,work/'source-navigation')
    verify_files(source_navigation['data_dir'],source_navigation['files'])
    emit('overlay')
    source_nt=work/'source-rdf'/'readback.nt'
    overlay=generate_overlay(source_nt,batch['namespace'],bindings,work/'overlay',
                             package_sha256=staged['package_sha256'],source_nt_sha256=file_hash(source_nt),target_vocabulary=schema)
    overlay_proof=load_and_verify(config,overlay)
    effective_schema=schema+Graph().parse(overlay['vocabulary_path'],format='turtle')
    overlay_shacl=verify_overlay_shapes(work/'overlay/readback.nt',batch,effective_schema,bindings)
    save_json(work/'overlay-shacl.json',overlay_shacl)

    emit('composite_navigation')
    graphs=list(parent['rdf_graphs'])+[overlay['graph_iri']]
    staging=work/'navigation'
    navigation=compose_l4_navigation(parent_dir,parent_query.manifest,source_navigation['data_dir'],
                                     source_navigation['manifest'],bindings,staging,
                                     schema_graph=effective_schema,overlay_graph_iri=overlay['graph_iri'],rdf_graphs=graphs)
    manifest_path=Path(navigation['manifest_path'])
    if not manifest_path.resolve().is_relative_to(staging.resolve()):
        raise ValueError('Composite manifest escaped candidate')
    new_manifest=navigation['manifest']
    if file_hash(staging/'data'/'map-features.json') != file_hash(parent_map):
        raise ValueError('Composite changes the parent GIS map')
    expected_instances=parent_query.manifest['counts']['instances']+593-len(bindings)
    if new_manifest['counts']['instances']!=expected_instances:
        raise ValueError('Composite instance count includes duplicate local masters')
    new_manifest['counts']['triples']=parent_query.manifest['counts']['triples']+overlay_proof['triple_count']
    for path in {manifest_path, staging/'manifest.json'}:
        if path.is_file():
            save_json(path,new_manifest)
            navigation['files'][path.relative_to(staging).as_posix()]={'bytes':path.stat().st_size,'sha256':file_hash(path)}
    verify_files(staging,navigation['files'])
    verify_files(parent_dir,parent_receipt)
    relative_manifest=manifest_path.resolve().relative_to(staging.resolve())
    release_key='lzo-l4-composite:'+parent['release_id']+':'+overlay['graph_iri']+':'+canonical_hash(navigation['files'])
    release_id=str(uuid5(NAMESPACE_URL,release_key))
    destination=contained_path(config.data_dir,'releases',release_id)
    if destination.exists():
        verify_files(destination,navigation['files'])
    else:
        staging.rename(destination)

    def relative(path):
        return contained_path(config.data_dir,path).relative_to(config.data_dir).as_posix()

    existing=parent.get('metadata') or {k:v for k,v in parent.items() if k not in (
        'id','release_id','job_id','lease_token','status','created_at','published_at','metadata')}
    metadata=deepcopy(existing)
    node = next(row for row in batch['snapshot']['nodes'] if row['table_name']=='sales' and row['properties']['source_id']=='S001')
    pond = next(row for row in batch['snapshot']['nodes'] if row['table_name']=='ponds' and row['properties']['source_id']=='P01')
    ns = batch['namespace']
    probe={'sale':ns+'instance:'+node['node_id'],'class':ns+'class:sales',
           'pond':bindings[ns+'instance:'+pond['node_id']]['iri'],'predicate':ns+'relation:sales:pond_id:ponds'}
    metadata.update(release_id=release_id,parent_release_id=expected_parent_id,path_base='data',
        rdf_graphs=graphs,sql_schemas=list(dict.fromkeys(parent['sql_schemas']+[sql_proof['schema']])),
        navigation_dir=relative(destination),manifest_path=relative(destination/relative_manifest),
        navigation={'data_dir':relative(destination),'manifest_path':relative(destination/relative_manifest),'files':navigation['files']},
        counts=new_manifest['counts'],l4_batch_id=batch['batch_id'],raw_payload_public=False,
        l4={'source_sha256':staged['package_sha256'],'overlay_graph_iri':overlay['graph_iri'],'master_binding_path':relative(work/'local-id-bindings.json'),
            'new_instances':593-len(bindings),'reused_local_instances':len(bindings),'nature':'synthetic',
            'sql_status':sql_proof['status'],'source_rdf_status':source_proof['status'],
            'source_shacl_status':source_navigation['shacl']['status'],'overlay_rdf_status':overlay_proof['status'],
            'overlay_shacl':overlay_shacl,
            'overlay_triples':overlay_proof['triple_count'],'mapped_relationships':overlay['matched_edge_count'],'probe':probe})
    verify_composite(config,metadata)
    return metadata,bindings,work


def verify_composite(config, metadata):
    query=QueryService(config,metadata)
    if not query.status()['available']:
        raise ValueError('L4 candidate RDF is unavailable')
    probe={key:checked_iri(value) for key,value in metadata['l4']['probe'].items()}
    page=query.instances(probe['class'],limit=51)
    if page['next_cursor'] or len(page['items'])!=50 or probe['sale'] not in {row['iri'] for row in page['items']}:
        raise ValueError('L4 candidate sale population differs')
    sale=query.resource(probe['sale'],limit=100)
    if not any(row['predicate']==probe['predicate'] and row['object'].get('value')==probe['pond'] for row in sale['outgoing']):
        raise ValueError('L4 sale does not resolve to the established local pond')
    s,p,o=probe['sale'],probe['predicate'],probe['pond']
    reverse=query.query(f'SELECT ?sale {query.dataset()} WHERE {{ <{o}> <{p}:inverse> ?sale . FILTER(?sale=<{s}>) }} LIMIT 1')
    if not reverse:
        raise ValueError('Local pond cannot trace the reverse L4 relation')


def activate_composite(config, metadata, *, expected_parent_id):
    """CAS activation with post-switch verification and fenced rollback."""
    store=Store(config,'admin')
    _assert_native(config,store)
    parent=store.active_release()
    if not parent or parent['release_id']!=expected_parent_id or parent.get('job_id'):
        raise ValueError('Active parent changed before L4 activation')
    verify_files(release_path(config,metadata,metadata['navigation_dir']),metadata['navigation']['files'])
    verify_composite(config,metadata)
    result=store.register_release(metadata)
    store.publish_release(result['release_id'],expected_active_release_id=expected_parent_id)
    try:
        current=Store(config,'api').active_release()
        if current['release_id']!=result['release_id']:
            raise ValueError('L4 activation failed its post-switch readback')
        verify_composite(config,current)
        return current
    except Exception:
        store.publish_release(expected_parent_id,expected_active_release_id=result['release_id'])
        raise
