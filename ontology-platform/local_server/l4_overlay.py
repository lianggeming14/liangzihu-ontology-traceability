"""Create an L4 RDF overlay without restating authoritative existing objects.

The caller supplies a previously fully verified generic projection and checks
that every binding target exists in the captured parent release. This module
does not contact a database, load a graph, publish a release, or certify those
external targets. Raw SourceRecord evidence remains private in the new graph.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import sqlite3

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS
from rdflib.plugins.parsers.ntriples import W3CNTriplesParser, r_literal, unquote
from rdflib.plugins.serializers.nt import _quoteLiteral

from .importer import file_hash
from .rdf import save_json
from fish_rdf_sample import C, PROV, triple_digest


def _iri(value):
    if not isinstance(value, (str, URIRef)) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9+.-]*:[^\s<>"{}|\\^`]*', str(value)):
        raise ValueError("Binding must contain absolute RDF IRIs")
    return URIRef(value)


def _one(graph, subject, predicate, *, optional=False):
    values = list(graph.objects(subject, predicate))
    if optional and not values:
        return None
    if len(values) != 1:
        raise ValueError("Expected one RDF identity, relation endpoint, or provenance value")
    return values[0]


def _is_subclass(graph, child, parent):
    pending, seen = [child], set()
    while pending:
        item = pending.pop()
        if item == parent:
            return True
        if item not in seen:
            seen.add(item)
            pending.extend(graph.objects(item, RDFS.subClassOf))
    return False


def _binding_domain(graph, cls):
    domains = [domain for domain in (C.Pond, C.Organization) if _is_subclass(graph, cls, domain)]
    if len(domains) != 1:
        raise ValueError("Only unambiguous Pond or Organization identity bindings are supported")
    return domains[0]


def _read_exact(path):
    # Retain RDF term lexical identity without changing process-global literal
    # normalization, which could affect a concurrently running generic worker.
    graph = Graph()

    class ExactParser(W3CNTriplesParser):
        def literal(self):
            match = r_literal.match(self.line) if self.peek('"') else None
            parsed = super().literal()
            if match is None:
                return parsed
            return Literal(unquote(match.group(1)), lang=parsed.language,
                           datatype=parsed.datatype, normalize=False)

    class Sink:
        def triple(self, s, p, o):
            if not isinstance(s, URIRef) or not isinstance(p, URIRef):
                raise ValueError("Generic source RDF must not contain blank subjects or predicates")
            if (s, p, o) in graph:
                raise ValueError("Verified generic source RDF must contain unique triples")
            graph.add((s, p, o))

    with Path(path).open(encoding="utf-8") as stream:
        ExactParser(sink=Sink()).parse(stream)
    return graph


def generate_overlay(source_nt, namespace, bindings, directory, *, package_sha256,
                     source_nt_sha256=None, target_vocabulary=None, progress=None):
    """Return the exact ``rdf.generate_rdf`` artifact contract plus overlay facts.

    ``bindings`` maps trial instance IRIs to dictionaries containing ``iri``,
    ``class_iri``, ``id``, ``label``, and ``table`` from the authoritative parent.
    ``target_vocabulary`` is that release's verified schema Graph or Turtle path;
    it is needed when target classes are leaves rather than shared domain IRIs.
    This L4-sized operation retains the small trial graph in memory, never the
    existing parent data graph. The returned vocabulary contains schema only.
    """
    namespace = str(namespace)
    if not re.fullmatch(r"urn:lzo:local-server:v1:[0-9a-f]{64}:", namespace):
        raise ValueError("Overlay requires the verified generic batch namespace")
    if not re.fullmatch(r"[0-9a-f]{64}", str(package_sha256)):
        raise ValueError("Overlay requires the source package SHA256")
    source, directory = Path(source_nt).resolve(), Path(directory).resolve()
    if directory == source.parent or source == directory / "batch.nt":
        raise ValueError("Overlay output directory must preserve archived source artifacts")
    for name in ("batch.nt", "term-inventory.sqlite3", "vocabulary.ttl", "generation.json"):
        artifact = directory / name
        if artifact.is_symlink() or (artifact.exists() and artifact.samefile(source)):
            raise ValueError("Overlay artifact must not alias an archived source file")
    source_digest = file_hash(source)
    if source_nt_sha256 is not None and source_digest != source_nt_sha256:
        raise ValueError("Verified source NT SHA256 changed")
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("Overlay requires explicit identity bindings")
    emit = progress or (lambda value: None)
    original = _read_exact(source)
    V = Namespace(namespace)
    if {str(value) for value in original.objects(None, V.packageSHA256)} != {package_sha256}:
        raise ValueError("Overlay package SHA256 does not match all source RDF evidence")
    classes = {}
    for subject, cls in original.subject_objects(RDF.type):
        if str(subject).startswith(namespace + "instance:"):
            if not str(cls).startswith(namespace + "class:") or subject in classes:
                raise ValueError("Generic instances require exactly one source class")
            classes[subject] = cls
    if not classes:
        raise ValueError("Overlay source contains no generic instances")
    parents = Graph() if target_vocabulary is None else target_vocabulary
    if not isinstance(parents, Graph):
        parents = Graph().parse(str(parents), format="turtle")
    targets, domains, evidence, target_ids = {}, {}, [], set()
    for key, info in sorted(bindings.items()):
        trial = _iri(key)
        if trial not in classes or not isinstance(info, dict):
            raise ValueError("Binding source must be a verified generic instance")
        if any(name not in info or not isinstance(info[name], str) or not info[name] for name in ("iri", "class_iri", "id", "label", "table")):
            raise ValueError("Binding requires authoritative IRI, class, id, label, and table")
        target, target_class = _iri(info["iri"]), _iri(info["class_iri"])
        if target in target_ids or target in classes or str(target).startswith(namespace):
            raise ValueError("Bindings require distinct external authoritative targets")
        domain = _binding_domain(original, classes[trial])
        if not _is_subclass(parents, target_class, domain):
            raise ValueError("Authoritative target class is incompatible with the trial domain")
        raw_source = _one(original, trial, PROV.wasDerivedFrom)
        if (raw_source, RDF.type, V.SourceRecord) not in original:
            raise ValueError("Bound source instance has no private source evidence")
        targets[trial], domains[trial] = target, domain
        target_ids.add(target)
        evidence.append({"trial_iri": str(trial), "source_iri": str(raw_source), **info, "domain_iri": str(domain)})

    replacement, relation_triples, resolved, matched = {}, set(), [], 0

    def replace_property(predicate, dimension, domain):
        key = (predicate, dimension)
        if key in replacement and replacement[key] != domain:
            raise ValueError("Identity bindings require incompatible relationship domains")
        replacement[key] = domain

    for statement in original.subjects(RDF.type, V.RelationRecord):
        subject, predicate = _one(original, statement, RDF.subject), _one(original, statement, RDF.predicate)
        if subject not in classes or (predicate, RDF.type, OWL.ObjectProperty) not in original:
            raise ValueError("Relationship source or predicate is not in the generic source")
        target = _one(original, statement, RDF.object, optional=True)
        resolution = str(_one(original, statement, V.resolution))
        if resolution != "resolved":
            if target is not None:
                raise ValueError("Unresolved source relation must not have an RDF object")
            continue
        if target not in classes:
            raise ValueError("Resolved source relation has a dangling endpoint")
        inverse = _one(original, predicate, OWL.inverseOf)
        forward_triple, inverse_triple = (subject, predicate, target), (target, inverse, subject)
        if forward_triple not in original or inverse_triple not in original:
            raise ValueError("Source relation is missing its forward or inverse RDF assertion")
        relation_triples.update((forward_triple, inverse_triple))
        resolved.append((subject, predicate, target, inverse))
        if subject in targets or target in targets:
            matched += 1
        if subject in targets:
            replace_property(predicate, RDFS.domain, domains[subject])
            replace_property(inverse, RDFS.range, domains[subject])
        if target in targets:
            replace_property(predicate, RDFS.range, domains[target])
            replace_property(inverse, RDFS.domain, domains[target])
    for subject, predicate, target, inverse in resolved:
        for dimension, endpoint in ((RDFS.domain, subject), (RDFS.range, target)):
            domain = replacement.get((predicate, dimension))
            if domain is not None and not _is_subclass(original, classes[endpoint], domain):
                raise ValueError("Mixed relationship endpoints are incompatible with the shared domain")

    output, removed, rewritten = Graph(), 0, 0
    for s, p, o in original:
        if s in targets and (s, p, o) not in relation_triples:
            removed += 1
            continue
        before = (s, p, o)
        if before in relation_triples or p in (RDF.subject, RDF.object):
            s, o = targets.get(s, s), targets.get(o, o)
        if (s, p) in replacement:
            o = replacement[(s, p)]
        after = (s, p, o)
        if any(term in targets for term in after):
            raise ValueError("Overlay would leave a reference to a removed trial identity")
        if s in target_ids and before not in relation_triples:
            raise ValueError("Overlay must not assert existing master data")
        rewritten += before != after
        output.add(after)
    for subject, predicate, target, inverse in resolved:
        subject, target = targets.get(subject, subject), targets.get(target, target)
        if (subject, predicate, target) not in output or (target, inverse, subject) not in output:
            raise ValueError("Overlay lost a complete source relationship")
    for trial, target in targets.items():
        for raw_source in original.objects(trial, PROV.wasDerivedFrom):
            if set(original.triples((raw_source, None, None))) != set(output.triples((raw_source, None, None))):
                raise ValueError("Overlay changed private physical source evidence")
    if file_hash(source) != source_digest:
        raise ValueError("Verified source NT changed during overlay generation")

    directory.mkdir(parents=True, exist_ok=True)
    path, inventory, vocabulary_path = directory / "batch.nt", directory / "term-inventory.sqlite3", directory / "vocabulary.ttl"
    vocabulary_subjects = {s for s, p, o in output if p == RDF.type and o in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.Ontology)}
    vocabulary = Graph()
    lines = []
    for s, p, o in output:
        lines.append((s.n3() + " " + p.n3() + " " + (_quoteLiteral(o) if isinstance(o, Literal) else o.n3()) + " .\n", triple_digest(s, p, o)))
        if s in vocabulary_subjects or str(s).startswith(str(C)):
            vocabulary.add((s, p, o))
    with sqlite3.connect(inventory) as index, path.open("w", encoding="utf-8", newline="\n") as stream:
        index.execute("CREATE TABLE IF NOT EXISTS terms (digest BLOB PRIMARY KEY, seen INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID")
        index.execute("DELETE FROM terms")
        for number, (line, digest) in enumerate(sorted(lines), 1):
            index.execute("INSERT INTO terms(digest) VALUES (?)", (digest,))
            stream.write(line)
            if number % 1000 == 0:
                emit({"stage": "l4_overlay_generation", "triples": number})
        hasher = hashlib.sha256()
        for (digest,) in index.execute("SELECT digest FROM terms ORDER BY digest"):
            hasher.update(digest)
        termset = hasher.hexdigest()
    vocabulary.serialize(destination=str(vocabulary_path), format="turtle")
    result = {"nt_path": str(path), "inventory_path": str(inventory), "vocabulary_path": str(vocabulary_path),
              "nt_sha256": file_hash(path), "nt_bytes": path.stat().st_size, "triple_count": len(output),
              "termset_sha256": termset, "graph_iri": namespace + "graph:" + termset,
              "namespace": namespace, "package_sha256": package_sha256,
              "overlay_contract": "local-server-l4-overlay/1", "source_nt_sha256": source_digest,
              "source_triple_count": len(original), "bound_instance_count": len(targets),
              "matched_edge_count": matched, "resolved_relation_count": len(resolved),
              "removed_master_triple_count": removed, "rewritten_triple_count": rewritten,
              "source_evidence": evidence, "external_target_existence_verification": "caller_required"}
    save_json(directory / "generation.json", result)
    emit({"stage": "l4_overlay_generated", "triples": len(output), "matched_edge_count": matched})
    return result
