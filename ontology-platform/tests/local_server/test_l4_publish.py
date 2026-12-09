import gzip
import json

import pytest

from local_server.l4_publish import local_bindings


def node(table, source_id, number, kind=None):
    return {'table_name':table,'node_id':f'{number:032x}','source_pk':f'trial_{source_id.lower()}',
            'properties':{'source_id':source_id,'partner_type':kind}}


def parent_fixture(directory, table, rows):
    shard = directory/'data'/'details'/f'csv_{table}'/'00001.json.gz'
    shard.parent.mkdir(parents=True)
    shard.write_bytes(gzip.compress(json.dumps({'instances':rows}).encode()))
    return {'iri':f'urn:old:class:{table}','table':f'csv_{table}'}


def local_row(table, source_id, kind=None, iri=None):
    return {'id':source_id,'iri':iri or f'urn:old:instance:{table}:{source_id}','class_iri':f'urn:old:class:{table}',
            'label':'Local name','table':f'csv_{table}','properties':[{'field':'partner_type','value':kind}]}


def test_local_identity_reused_and_role_checked(tmp_path):
    concepts=[parent_fixture(tmp_path,'ponds',[local_row('ponds','P01')]),
              parent_fixture(tmp_path,'partners',[local_row('partners','SUP01','seed_supplier')])]
    records=[node('ponds','P01',1),node('partners','SUP01',2,'supplier'),node('partners','CUST01',3,'customer')]
    bindings=local_bindings({'namespace':'urn:trial:', 'snapshot':{'nodes':records}}, tmp_path, {'concepts':concepts})
    assert len(bindings)==2
    assert bindings[f'urn:trial:instance:{1:032x}']['iri']=='urn:old:instance:ponds:P01'
    assert bindings[f'urn:trial:instance:{2:032x}']['id']=='SUP01'
    records[1]['properties']['partner_type']='customer'
    with pytest.raises(ValueError,match='role'):
        local_bindings({'namespace':'urn:trial:', 'snapshot':{'nodes':records}},tmp_path,{'concepts':concepts})


def test_refuses_ambiguous_and_missing_ponds(tmp_path):
    concepts=[parent_fixture(tmp_path,'ponds',[local_row('ponds','P01'),local_row('ponds','P01',iri='urn:old:instance:other')]),
              parent_fixture(tmp_path,'partners',[local_row('partners','SUP01','seed_supplier')])]
    batch={'namespace':'urn:trial:', 'snapshot':{'nodes':[node('ponds','P01',1)]}}
    with pytest.raises(ValueError,match='Ambiguous'):
        local_bindings(batch,tmp_path,{'concepts':concepts})
    batch['snapshot']['nodes'][0]['properties']['source_id']='P02'
    with pytest.raises(ValueError,match='Local pond'):
        local_bindings(batch,tmp_path,{'concepts':concepts})
