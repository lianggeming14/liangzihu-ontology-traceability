"""Small real navigation fixtures; no database or native service needed."""
import copy
import gzip
import importlib
import json
from pathlib import Path

import pytest
from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS


def compose(*args, **kwargs):
    try:
        module = importlib.import_module("local_server.l4_navigation")
    except ModuleNotFoundError:
        pytest.fail("L4 navigation composition is not implemented")
    return module.compose_l4_navigation(*args, **kwargs)


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False).encode()
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def object_row(namespace, table, key):
    return dict(iri=namespace+"instance:"+key, id=key, label=key, class_iri=namespace+"class:"+table,
                table="csv_"+table, outgoing=[], incoming=[], unresolved_relations=[])


def edge(source, target, number):
    return dict(iri="urn:l4:relation:"+str(number), edge_iri="urn:l4:edge:"+str(number),
                target_iri=target["iri"], target_class_iri=target["class_iri"],
                target_id=target["id"], target_label=target["label"], resolution="resolved")


def incoming(source, outgoing):
    return {**{k:v for k,v in outgoing.items() if not k.startswith("target_")},
            "source_iri":source["iri"], "source_id":source["id"],
            "source_label":source["label"], "source_class_iri":source["class_iri"]}


def snapshot(root, rows):
    concepts = [{"iri":"urn:shared:Root", "label":"Root", "parent_iri":None,
                 "children":[], "instance_count":0, "total_instance_count":len(rows)}]
    for row in rows:
        table = row["table"]
        detail_path = "details/"+table+"/00001.json.gz"
        row["detail_path"] = detail_path
        save(root/"data"/detail_path, {"class_iri":row["class_iri"], "instances":[row]})
        summary = {k:row[k] for k in ("iri","id","label","class_iri","table","detail_path")}
        path = "classes/"+table+".json.gz"
        save(root/"data"/path, {"class_iri":row["class_iri"], "instances":[summary]})
        concepts.append(dict(iri=row["class_iri"], label=table, table=table, parent_iri="urn:shared:Root",
                             children=[], instance_count=1, total_instance_count=1, instances_path=path))
        concepts[0]["children"].append(row["class_iri"])
    manifest = {"concepts":concepts, "root_iri":"urn:shared:Root", "counts":{"instances":len(rows),"relations":0,"map_objects":9,"triples":100},
                "rdf_graphs":["urn:parent:graph"], "custom":{"keep":True}}
    save(root/"data/manifest.json", manifest)
    return manifest


@pytest.fixture
def fixture(tmp_path):
    parent, child = tmp_path/"parent", tmp_path/"child"
    pond, partner, old = [object_row("urn:old:", table, key) for table,key in (("ponds","P01"),("partners","B01"),("old_sales","old"))]
    old_edge = edge(old, pond, "old")
    old["outgoing"] = [old_edge]
    old_page = "relations/csv_ponds/P01/incoming-00001.json.gz"
    pond.update(incoming_count=1, incoming_page_size=1, incoming_pages=[old_page])
    save(parent/"data"/old_page, {"instance_iri":pond["iri"],"direction":"incoming","edges":[incoming(old,old_edge)]})
    parent_manifest = snapshot(parent, [pond,partner,old])
    parent_manifest["counts"]["relations"] = parent_manifest["counts"]["resolved_relations"] = 1
    save(parent/"data/map-features.json", {"immutable_map":[1,2,3]})
    alias, partner_alias, sale = [object_row("urn:l4:", table, key) for table,key in (("ponds","trialP"),("partners","trialB"),("sales","S001"))]
    sale["outgoing"] = [edge(sale,alias,1)]
    part = "relations/csv_sales/S001/outgoing-00001.json.gz"
    sale.update(outgoing_count=2,outgoing_page_size=1,outgoing_pages=[part])
    save(child/"data"/part, {"instance_iri":sale["iri"],"direction":"outgoing","edges":[edge(sale,partner_alias,2)]})
    alias["incoming"] = [incoming(sale,sale["outgoing"][0])]
    partner_alias["incoming"] = [incoming(sale,edge(sale,partner_alias,2))]
    child_manifest = snapshot(child,[alias,partner_alias,sale])
    child_manifest.update(namespace="urn:l4:",batch_id="trial",graph_iri="urn:l4:raw-graph")
    bindings = {a["iri"]:{k:c[k] for k in ("iri","class_iri","id","label","table")}
                for a,c in ((alias,pond),(partner_alias,partner))}
    schema=Graph()
    for number,target in ((1,pond),(2,partner)):
        predicate=URIRef("urn:l4:relation:"+str(number))
        schema.add((predicate,RDF.type,OWL.ObjectProperty))
        schema.add((predicate,RDFS.domain,URIRef(sale["class_iri"])))
        schema.add((predicate,RDFS.range,URIRef(target["class_iri"])))
    return parent,parent_manifest,child,child_manifest,bindings,schema


def run(fixture, output):
    parent,pm,child,cm,bindings,schema=fixture
    return compose(parent,pm,child,cm,bindings,output,schema_graph=schema,
                   overlay_graph_iri="urn:l4:overlay",rdf_graphs=["urn:parent:graph","urn:l4:overlay"])


def test_aliases_rebind_edges_and_preserve_parent_files_and_paged_incoming(fixture,tmp_path):
    parent,pm,child,cm,_,_=fixture
    before,child_before=files(parent),files(child)
    result=run(fixture,tmp_path/"out")
    out=Path(result["data_dir"]); manifest=result["manifest"]
    assert files(parent)==before and files(child)==child_before
    assert (out/"data/map-features.json").read_bytes()==before["data/map-features.json"]
    assert (out/"data/classes/csv_ponds.json.gz").read_bytes()==before["data/classes/csv_ponds.json.gz"]
    old_page="data/relations/csv_ponds/P01/incoming-00001.json.gz"
    assert (out/old_page).read_bytes()==before[old_page]
    assert manifest["counts"]["instances"]==4 and manifest["counts"]["relations"]==3
    assert manifest["counts"]["resolved_relations"]==3 and manifest["counts"]["map_objects"]==9
    assert "triples" not in manifest["counts"]
    assert manifest["rdf_graphs"]==["urn:parent:graph","urn:l4:overlay"]
    assert result["aliases_removed"]==2 and result["network"]["counts"]["instances"]==4
    concepts={c["iri"]:c for c in manifest["concepts"]}
    assert concepts["urn:l4:class:ponds"]["instance_count"]==0
    assert not concepts["urn:l4:class:ponds"].get("instances_path")
    assert concepts["urn:l4:class:sales"]["instances_path"]=="classes/csv_l4_sales.json.gz"
    sale=read(out/"data/details/csv_l4_sales/00001.json.gz")["instances"][0]
    assert sale["outgoing"][0]["target_iri"]=="urn:old:instance:P01"
    assert sale["outgoing"][0]["target_class_iri"]=="urn:old:class:ponds"
    assert sale["outgoing_pages"][0].startswith("relations/csv_l4_sales/")
    page=read(out/"data"/sale["outgoing_pages"][0])
    assert page["edges"][0]["target_id"]=="B01"
    pond=read(out/"data/details/csv_ponds/00001.json.gz")["instances"][0]
    assert pond["incoming_count"]==2 and len(pond["incoming_pages"])==2
    added=read(out/"data"/pond["incoming_pages"][-1])
    assert added["instance_iri"]==pond["iri"] and added["direction"]=="incoming"
    assert added["edges"][0]["source_iri"]==sale["iri"]
    partner=read(out/"data/details/csv_partners/00001.json.gz")["instances"][0]
    assert partner["incoming_count"]==1 and partner["incoming"][0]["source_iri"]==sale["iri"]
    assert concepts["urn:shared:Root"]["total_instance_count"]==4
    assert all(e["target"]!="urn:l4:class:ponds" for e in result["network"]["edges"] if e["kind"]=="observed")


def test_composition_is_deterministic_and_refuses_existing_destination(fixture,tmp_path):
    run(fixture,tmp_path/"one");run(fixture,tmp_path/"two")
    assert files(tmp_path/"one")==files(tmp_path/"two")
    with pytest.raises(ValueError,match="exist"):
        run(fixture,tmp_path/"one")


def test_new_shard_graph_is_overlay_but_parent_shards_keep_their_graph(fixture,tmp_path):
    parent,_,child,_,_,_=fixture
    for root,graph in ((parent,"urn:parent:graph"),(child,"urn:l4:hidden-generic")):
        for folder in ("classes","details"):
            for path in (root/"data"/folder).rglob("*.json.gz"):
                value=read(path);value["graph_iri"]=graph;save(path,value)
    result=run(fixture,tmp_path/"out")
    out=Path(result["data_dir"])
    assert read(out/"data/classes/csv_l4_sales.json.gz")["graph_iri"]=="urn:l4:overlay"
    assert read(out/"data/details/csv_l4_sales/00001.json.gz")["graph_iri"]=="urn:l4:overlay"
    assert read(out/"data/details/csv_ponds/00001.json.gz")["graph_iri"]=="urn:parent:graph"


def test_canonical_relation_count_does_not_include_demo_assignments(fixture,tmp_path):
    parent=fixture[0]
    path=parent/"data/details/csv_old_sales/00001.json.gz"
    value=read(path);row=value["instances"][0]
    demo=copy.deepcopy(row["outgoing"][0]);demo.update(edge_iri="urn:old:assignment:demo",direction="outgoing")
    row["demo_assignments"]=[demo];save(path,value)
    result=run(fixture,tmp_path/"out")
    assert result["counts"]["relations"]==3
    assert result["counts"]["resolved_relations"]==3
    assert result["network"]["counts"]["unique_record_count"]==4
    assert result["network"]["counts"]["demo_assignment_record_count"]==1


def test_partial_alias_class_keeps_remaining_instances_in_shared_detail_shard(fixture,tmp_path):
    child,manifest=fixture[2:4]
    member=object_row("urn:l4:","partners","newB")
    member["detail_path"]="details/csv_partners/00001.json.gz"
    detail_path=child/"data"/member["detail_path"]
    details=read(detail_path);details["instances"].append(member);save(detail_path,details)
    index_path=child/"data/classes/csv_partners.json.gz"
    index=read(index_path)
    index["instances"].append({k:member[k] for k in ("iri","id","label","class_iri","table","detail_path")})
    save(index_path,index)
    next(c for c in manifest["concepts"] if c["iri"]==member["class_iri"])["instance_count"]=2
    result=run(fixture,tmp_path/"out")
    out=Path(result["data_dir"])
    retained=read(out/"data/details/csv_l4_partners/00001.json.gz")["instances"]
    assert [row["iri"] for row in retained]==[member["iri"]]
    assert result["counts"]["instances"]==5
    concept=next(c for c in result["manifest"]["concepts"] if c["iri"]==member["class_iri"])
    assert concept["instance_count"]==concept["total_instance_count"]==1


def test_alias_as_relation_source_moves_outgoing_to_canonical_parent(fixture,tmp_path):
    child=fixture[2]
    alias_path=child/"data/details/csv_ponds/00001.json.gz"
    sale_path=child/"data/details/csv_sales/00001.json.gz"
    aliases,sales=read(alias_path),read(sale_path)
    alias,sale=aliases["instances"][0],sales["instances"][0]
    outgoing=edge(alias,sale,3)
    alias["outgoing"]=[outgoing]
    sale["incoming"]=[incoming(alias,outgoing)]
    save(alias_path,aliases);save(sale_path,sales)
    result=run(fixture,tmp_path/"out")
    out=Path(result["data_dir"])
    pond=read(out/"data/details/csv_ponds/00001.json.gz")["instances"][0]
    child_sale=read(out/"data/details/csv_l4_sales/00001.json.gz")["instances"][0]
    assert pond["outgoing_count"]==1 and pond["outgoing"][0]["target_iri"]==sale["iri"]
    assert child_sale["incoming"][0]["source_iri"]==pond["iri"]
    assert child_sale["incoming"][0]["source_class_iri"]==pond["class_iri"]
    assert result["counts"]["relations"]==4


@pytest.mark.parametrize("failure",["missing_target","wrong_class","missing_alias","escaping_path"])
def test_invalid_binding_or_navigation_is_rejected_before_copy(fixture,tmp_path,failure):
    parent,pm,child,cm,bindings,schema=fixture
    if failure=="missing_target":bindings["urn:l4:instance:trialP"]["iri"]="urn:old:instance:absent"
    elif failure=="wrong_class":bindings["urn:l4:instance:trialP"]["class_iri"]="urn:old:class:partners"
    elif failure=="missing_alias":bindings["urn:l4:instance:absent"]=bindings.pop("urn:l4:instance:trialP")
    else:cm["concepts"][1]["instances_path"]="../escape.json"
    with pytest.raises(ValueError):run(fixture,tmp_path/"invalid")
    assert not (tmp_path/"invalid").exists()
