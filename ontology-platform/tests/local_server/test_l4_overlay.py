"""L4 identity bindings must preserve evidence without restating old entities."""
from pathlib import Path
import hashlib
import sys

import pytest
import rdflib
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

NAMESPACE = "urn:lzo:local-server:v1:" + "a" * 64 + ":"
V = Namespace(NAMESPACE)
C = Namespace("https://w3id.org/lzo/ontology/")
PROV = Namespace("http://www.w3.org/ns/prov#")
PACKAGE = "b" * 64
OLD_POND = URIRef("urn:lzo:csv:existing:instance:pond")
OLD_PARTNER = URIRef("urn:lzo:csv:existing:instance:partner")


def source_fixture(tmp_path):
    graph, parent = Graph(), Graph()
    pond, partner = V["instance:pond"], V["instance:partner"]
    sale, other_sale, other_pond = V["instance:sale"], V["instance:other-sale"], V["instance:other-pond"]
    classes = {"ponds": C.Pond, "partners": C.Organization, "sales": C.FinancialRecord}
    for table, domain in classes.items():
        cls = V["class:" + table]
        graph.add((cls, RDF.type, OWL.Class))
        graph.add((cls, RDFS.subClassOf, domain))
    for iri, table, pk in ((pond, "ponds", "p1"), (partner, "partners", "o1"),
                           (sale, "sales", "s1"), (other_sale, "sales", "s2"), (other_pond, "ponds", "p2")):
        source = V["source:" + table + ":" + pk]
        graph.add((iri, RDF.type, V["class:" + table]))
        graph.add((iri, RDFS.label, Literal("trial " + pk)))
        graph.add((iri, PROV.wasDerivedFrom, source))
        graph.add((source, RDF.type, V.SourceRecord))
        graph.add((source, V.packageSHA256, Literal(PACKAGE)))
        graph.add((source, V["raw:" + table + ":id"], Literal(pk)))
    graph.add((V["source:ponds:p1"], V["raw:ponds:name"], Literal("conflicting private source assertion")))
    graph.add((sale, V["property:sales:amount"], Literal("123456789012345678.123456789", datatype=XSD.decimal, normalize=False)))
    graph.add((sale, V["property:sales:sold_at"], Literal("2024-02-28 12:30:00", datatype=XSD.string, normalize=False)))
    for number, source, field, target, target_table in ((1, sale, "pond_id", pond, "ponds"),
                                                       (2, other_sale, "pond_id", other_pond, "ponds"),
                                                       (3, sale, "customer_id", partner, "partners")):
        predicate = V["relation:sales:" + field + ":" + target_table]
        inverse, edge = URIRef(str(predicate) + ":inverse"), V["edge:" + str(number)]
        for triple in ((predicate, RDF.type, OWL.ObjectProperty), (predicate, RDFS.domain, V["class:sales"]),
                       (predicate, RDFS.range, V["class:" + target_table]), (predicate, OWL.inverseOf, inverse),
                       (inverse, RDF.type, OWL.ObjectProperty), (inverse, RDFS.domain, V["class:" + target_table]),
                       (inverse, RDFS.range, V["class:sales"]), (edge, RDF.type, V.RelationRecord),
                       (edge, RDF.subject, source), (edge, RDF.predicate, predicate), (edge, RDF.object, target),
                       (edge, V.resolution, Literal("resolved")),
                       (edge, PROV.wasDerivedFrom, V["source:sales:s" + ("2" if number == 2 else "1")]),
                       (source, predicate, target), (target, inverse, source)):
            graph.add(triple)
    bindings = {
        str(pond): {"iri": str(OLD_POND), "class_iri": "urn:old:class:ponds", "id": "old-pond", "label": "local pond", "table": "csv_ponds"},
        str(partner): {"iri": str(OLD_PARTNER), "class_iri": "urn:old:class:partners", "id": "old-partner", "label": "local partner", "table": "csv_partners"},
    }
    parent.add((URIRef("urn:old:class:ponds"), RDFS.subClassOf, C.Pond))
    parent.add((URIRef("urn:old:class:partners"), RDFS.subClassOf, C.Organization))
    path = tmp_path / "source.nt"
    graph.serialize(destination=path, format="nt", encoding="utf-8")
    return path, graph, parent, bindings


def parse_exact(path):
    prior = rdflib.NORMALIZE_LITERALS
    try:
        rdflib.NORMALIZE_LITERALS = False
        return Graph().parse(path, format="nt")
    finally:
        rdflib.NORMALIZE_LITERALS = prior


def test_rebinds_complete_edges_preserves_sources_and_never_restates_old_data(tmp_path):
    from local_server.l4_overlay import generate_overlay
    from local_server.rdf import verify_readback
    source, original, parent, bindings = source_fixture(tmp_path)
    original_bytes = source.read_bytes()
    result = generate_overlay(source, NAMESPACE, bindings, tmp_path / "overlay", package_sha256=PACKAGE,
                              source_nt_sha256=hashlib.sha256(original_bytes).hexdigest(), target_vocabulary=parent)
    graph = parse_exact(result["nt_path"])
    pond_predicate = V["relation:sales:pond_id:ponds"]
    partner_predicate = V["relation:sales:customer_id:partners"]
    assert (V["instance:sale"], pond_predicate, OLD_POND) in graph
    assert (OLD_POND, URIRef(str(pond_predicate) + ":inverse"), V["instance:sale"]) in graph
    assert (V["edge:1"], RDF.object, OLD_POND) in graph
    assert (V["instance:sale"], partner_predicate, OLD_PARTNER) in graph
    assert (V["instance:other-sale"], pond_predicate, V["instance:other-pond"]) in graph
    assert (pond_predicate, RDFS.range, C.Pond) in graph
    assert (URIRef(str(pond_predicate) + ":inverse"), RDFS.domain, C.Pond) in graph
    assert (partner_predicate, RDFS.range, C.Organization) in graph
    assert not list(graph.triples((OLD_POND, RDF.type, None)))
    assert not list(graph.triples((OLD_PARTNER, RDFS.label, None)))
    assert set(graph.triples((V["source:ponds:p1"], None, None))) == set(original.triples((V["source:ponds:p1"], None, None)))
    for removed in bindings:
        assert not any(URIRef(removed) in triple for triple in graph)
    assert b'"123456789012345678.123456789"^^' in Path(result["nt_path"]).read_bytes()
    assert b'"2024-02-28 12:30:00"^^' in Path(result["nt_path"]).read_bytes()
    assert source.read_bytes() == original_bytes
    assert result["matched_edge_count"] == 2
    assert result["resolved_relation_count"] == 3
    assert result["bound_instance_count"] == 2
    assert result["package_sha256"] == PACKAGE
    assert result["graph_iri"] == NAMESPACE + "graph:" + result["termset_sha256"]
    assert result["vocabulary_path"] and Path(result["vocabulary_path"]).is_file()
    assert verify_readback(result, result["nt_path"])["full_terms_equal"] is True
    second = generate_overlay(source, NAMESPACE, bindings, tmp_path / "again", package_sha256=PACKAGE, target_vocabulary=parent)
    assert second["nt_sha256"] == result["nt_sha256"]
    assert second["termset_sha256"] == result["termset_sha256"]


@pytest.mark.parametrize("problem", ["source_class", "target_class", "missing_binding", "duplicate_target", "bad_hash", "wrong_package", "dangling", "missing_inverse"])
def test_rejects_incompatible_or_incomplete_identity_rewrites(tmp_path, problem):
    from local_server.l4_overlay import generate_overlay
    source, graph, parent, bindings = source_fixture(tmp_path)
    options = {}
    if problem == "source_class":
        graph.set((V["class:ponds"], RDFS.subClassOf, C.FinancialRecord))
    elif problem == "target_class":
        parent.set((URIRef("urn:old:class:ponds"), RDFS.subClassOf, C.Organization))
    elif problem == "missing_binding":
        bindings[NAMESPACE + "instance:absent"] = bindings.pop(NAMESPACE + "instance:pond")
    elif problem == "duplicate_target":
        bindings[NAMESPACE + "instance:partner"]["iri"] = str(OLD_POND)
    elif problem == "bad_hash":
        options["source_nt_sha256"] = "0" * 64
    elif problem == "wrong_package":
        graph.set((V["source:ponds:p1"], V.packageSHA256, Literal("0" * 64)))
    elif problem == "dangling":
        graph.set((V["edge:2"], RDF.object, V["instance:absent"]))
    else:
        graph.remove((V["instance:pond"], V["relation:sales:pond_id:ponds:inverse"], V["instance:sale"]))
    graph.serialize(destination=source, format="nt", encoding="utf-8")
    with pytest.raises(ValueError):
        generate_overlay(source, NAMESPACE, bindings, tmp_path / "overlay", package_sha256=PACKAGE,
                         target_vocabulary=parent, **options)


def test_does_not_overwrite_archived_source_artifacts(tmp_path):
    from local_server.l4_overlay import generate_overlay
    source, _, parent, bindings = source_fixture(tmp_path)
    before = source.read_bytes()
    with pytest.raises(ValueError, match="source|directory"):
        generate_overlay(source, NAMESPACE, bindings, source.parent, package_sha256=PACKAGE, target_vocabulary=parent)
    assert source.read_bytes() == before


def test_preserves_typed_lexical_forms_without_global_rdflib_changes(tmp_path):
    from local_server.l4_overlay import generate_overlay
    source, _, parent, bindings = source_fixture(tmp_path)
    lexical_lines = [
        '<' + NAMESPACE + 'instance:sale> <urn:test:integer> "0007"^^<http://www.w3.org/2001/XMLSchema#integer> .\n',
        '<' + NAMESPACE + 'instance:sale> <urn:test:decimal> "1.2300"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n',
        '<' + NAMESPACE + 'instance:sale> <urn:test:boolean> "1"^^<http://www.w3.org/2001/XMLSchema#boolean> .\n',
        '<' + NAMESPACE + 'instance:sale> <urn:test:time> "2024-02-28T12:30:00+00:00"^^<http://www.w3.org/2001/XMLSchema#dateTime> .\n',
    ]
    with source.open("a", encoding="utf-8", newline="\n") as stream:
        stream.writelines(lexical_lines)
    prior = rdflib.NORMALIZE_LITERALS
    result = generate_overlay(source, NAMESPACE, bindings, tmp_path / "overlay", package_sha256=PACKAGE, target_vocabulary=parent)
    output = Path(result["nt_path"]).read_text(encoding="utf-8")
    assert all(line in output for line in lexical_lines)
    assert rdflib.NORMALIZE_LITERALS is prior


def test_rejects_an_output_hardlink_to_the_archived_source(tmp_path):
    from local_server.l4_overlay import generate_overlay
    source, _, parent, bindings = source_fixture(tmp_path)
    before = source.read_bytes()
    directory = tmp_path / "overlay"
    directory.mkdir()
    (directory / "batch.nt").hardlink_to(source)
    with pytest.raises(ValueError, match="source|artifact"):
        generate_overlay(source, NAMESPACE, bindings, directory, package_sha256=PACKAGE, target_vocabulary=parent)
    assert source.read_bytes() == before


def test_accepts_real_generic_projection_and_its_readback_contract(tmp_path):
    import json
    import zipfile
    from local_server.importer import build_batch, load_mapping
    from local_server.l4_overlay import generate_overlay
    from local_server.rdf import generate_rdf, verify_readback
    source = tmp_path / "input.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("ponds.csv", "id,name\np1,source pond\n")
        archive.writestr("partners.csv", "id,name\no1,source partner\n")
        archive.writestr("sales.csv", "id,pond_id,customer_id\ns1,p1,o1\n")
    mapping_path = tmp_path / "mapping.json"
    mapping_path.write_text(json.dumps({"version": "local-server-mapping/1", "relations": [
        {"kind": "scalar", "source_table": "sales", "field": "pond_id", "target_table": "ponds"},
        {"kind": "scalar", "source_table": "sales", "field": "customer_id", "target_table": "partners"}]}), encoding="utf-8")
    batch = build_batch(source, tmp_path / "batch", load_mapping(mapping_path))
    generated = generate_rdf(batch, tmp_path / "source-rdf")
    assert verify_readback(generated, generated["nt_path"])["full_terms_equal"] is True
    bindings = {}
    for row in batch["snapshot"]["nodes"]:
        if row["table_name"] in ("ponds", "partners"):
            bindings[batch["namespace"] + "instance:" + row["node_id"]] = {
                "iri": str(OLD_POND if row["table_name"] == "ponds" else OLD_PARTNER),
                "class_iri": str(C.Pond if row["table_name"] == "ponds" else C.Organization),
                "id": "existing-" + row["table_name"], "label": "existing object", "table": "csv_" + row["table_name"]}
    result = generate_overlay(generated["nt_path"], generated["namespace"], bindings, tmp_path / "overlay",
                              package_sha256=generated["package_sha256"], source_nt_sha256=generated["nt_sha256"])
    assert result["matched_edge_count"] == 2
    assert result["resolved_relation_count"] == 2
    assert result["graph_iri"] != generated["graph_iri"]
    assert verify_readback(result, result["nt_path"])["full_terms_equal"] is True
    graph = parse_exact(result["nt_path"])
    assert len(set(graph.subjects(RDF.type, Namespace(batch["namespace"]).SourceRecord))) == 3
