"""Compose verified L4 navigation with an immutable parent and explicit aliases.

This module only writes a fresh filesystem snapshot. SQL/RDF verification,
overlay graph construction and the final active-release CAS belong to callers.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat

from .network import write_network
from .rdf import verify_files


def _read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def _path(root, relative):
    if (not isinstance(relative, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+\.json(?:\.gz)?", relative)
            or any(part in ("", ".", "..") for part in relative.split("/"))):
        raise ValueError("Unsafe navigation path")
    path = (root / "data" / relative).resolve()
    if not path.is_relative_to(root / "data"):
        raise ValueError("Navigation path escapes snapshot")
    return path


def _safe_tree(root):
    for path in (root, *root.parents):
        if path.exists() and (path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400):
            raise ValueError("Navigation roots must not use links or junctions")
    for path in root.rglob("*"):
        if stat.S_ISLNK(path.lstat().st_mode) or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("Navigation snapshots must not contain links or junctions")


def _inventory(root, exclude=()):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.relative_to(root).as_posix() not in exclude:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            result[path.relative_to(root).as_posix()] = {"bytes": path.stat().st_size, "sha256": digest}
    return result


def _index(root, manifest):
    """Read bounded class indexes, retaining summaries rather than large details."""
    rows, documents = {}, {}
    for concept in manifest["concepts"]:
        relative = concept.get("instances_path")
        if not relative:
            if concept.get("instance_count", 0):
                raise ValueError("Class with instances has no index path")
            continue
        document = _read(_path(root, relative))
        if document.get("class_iri") != concept["iri"]:
            raise ValueError("Class index owner differs")
        documents[relative] = document
        if len(document["instances"]) != concept["instance_count"]:
            raise ValueError("Class index count differs")
        for row in document["instances"]:
            if row["iri"] in rows or row.get("class_iri") != concept["iri"]:
                raise ValueError("Duplicate or mistyped navigation instance")
            if row.get("detail_path"):
                _path(root, row["detail_path"])
            rows[row["iri"]] = (row, relative)
    return rows, documents


def _rename(relative):
    parts = relative.split("/")
    if len(parts) < 2 or parts[0] not in ("classes", "details", "relations") or not parts[1].startswith("csv_"):
        raise ValueError("L4 navigation must use CSV shard paths")
    parts[1] = "csv_l4_" + parts[1][4:]
    return "/".join(parts)


def _rewrite_edge(edge, bindings):
    result = copy.deepcopy(edge)
    for prefix in ("source", "target"):
        binding = bindings.get(result.get(prefix + "_iri"))
        if binding:
            for field in ("iri", "class_iri", "id", "label"):
                result[prefix + "_" + field] = binding[field]
    return result


def _opposite(edge, source):
    result = {key: copy.deepcopy(value) for key, value in edge.items() if not key.startswith("target_")}
    for field in ("iri", "class_iri", "id", "label"):
        result["source_" + field] = source[field]
    if "direction" in result:
        result["direction"] = "incoming"
    return result


def compose_l4_navigation(parent_dir, parent_manifest, l4_dir, l4_manifest, bindings, destination,
                          *, schema_graph, overlay_graph_iri=None, rdf_graphs=None):
    """Filter aliases, rebind edges and preserve parent assets in a new snapshot.

    ``bindings`` maps trial IRIs to existing parent ``iri/class_iri/id/label/table``.
    Predicates keep their IRI; the supplied schema graph describes canonical
    endpoints. The caller supplies verified RDF graph/triple accounting: the
    returned navigation counts deliberately omit a stale parent ``triples``.
    """
    parent, child, output = map(lambda path: Path(path).absolute(), (parent_dir, l4_dir, destination))
    for root in (parent, child, output):
        _safe_tree(root)
    parent, child, output = parent.resolve(), child.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Composite destination already exists")
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in (parent, child)):
        raise ValueError("Composite destination overlaps an input")
    if schema_graph is None:
        raise ValueError("Verified composite schema graph is required")
    parent_rows, parent_indexes = _index(parent, parent_manifest)
    child_rows, child_indexes = _index(child, l4_manifest)
    bindings = copy.deepcopy(bindings)
    for alias, binding in bindings.items():
        if alias not in child_rows or binding.get("iri") not in parent_rows:
            raise ValueError("Alias or canonical binding target is missing")
        target = parent_rows[binding["iri"]][0]
        if any(binding.get(key) != target.get(key) for key in ("class_iri", "id", "label", "table")):
            raise ValueError("Canonical binding identity differs from parent")
    if (set(child_rows) - set(bindings)) & set(parent_rows):
        raise ValueError("Unbound child instance collides with parent")

    # L4 is the bounded new batch. Read its reachable details/pages before any
    # output is created, and validate ownership and path rewriting together.
    child_docs, child_details, relation_docs = {}, {}, {}
    for iri, (summary, relative) in child_rows.items():
        _rename(relative)
        detail_path = summary.get("detail_path")
        if detail_path:
            _rename(detail_path)
            if detail_path not in child_docs:
                child_docs[detail_path] = _read(_path(child, detail_path))
            matches = [row for row in child_docs[detail_path]["instances"] if row.get("iri") == iri]
            if len(matches) != 1:
                raise ValueError("Child detail instance missing or duplicated")
            detail = matches[0]
        else:
            detail = summary
        if detail.get("class_iri") != summary["class_iri"]:
            raise ValueError("Child detail class mismatch")
        child_details[iri] = detail
        for direction in ("outgoing", "incoming"):
            count = len(detail.get(direction, []))
            for page in detail.get(direction + "_pages", []):
                _rename(page)
                value = _read(_path(child, page))
                if value.get("instance_iri") != iri or value.get("direction") != direction:
                    raise ValueError("Child relation page owner or direction mismatch")
                relation_docs[page] = value
                count += len(value["edges"])
            if detail.get(direction + "_count", count) != count:
                raise ValueError("Child relation count mismatch")

    manifest = copy.deepcopy(parent_manifest)
    concepts = {row["iri"]: row for row in manifest["concepts"]}
    for original in l4_manifest["concepts"]:
        if original["iri"] in concepts:
            if original.get("instance_count", 0) or original.get("instances_path"):
                raise ValueError("Child instance class collides with parent class")
            continue
        row = copy.deepcopy(original)
        if row.get("instances_path"):
            count = sum(item["iri"] not in bindings for item in child_indexes[row["instances_path"]]["instances"])
            row["instance_count"] = count
            if count:
                row["instances_path"] = _rename(row["instances_path"])
            else:
                row.pop("instances_path", None)
            table = row.get("table", "")
            row["table"] = "csv_l4_" + (table[4:] if table.startswith("csv_") else table)
        concepts[row["iri"]] = row

    # Derive additions from outgoing records only, not inverse mirror indexes.
    additions = {}
    new_unresolved = set()
    published_iris = set(parent_rows) | (set(child_rows) - set(bindings))
    for iri, detail in child_details.items():
        outgoing = list(detail.get("outgoing", []))
        outgoing += [edge for page in detail.get("outgoing_pages", []) for edge in relation_docs[page]["edges"]]
        source = bindings.get(iri, detail)
        for edge in outgoing:
            mapped = _rewrite_edge(edge, bindings)
            if (mapped.get("direction", "outgoing") == "outgoing" and not mapped.get("inverse")
                    and (mapped.get("resolution", "resolved") != "resolved" or mapped.get("target_iri") not in published_iris)):
                new_unresolved.add(mapped.get("edge_iri") or json.dumps([source["iri"], mapped], sort_keys=True))
            if edge.get("target_iri") in bindings:
                additions.setdefault((mapped["target_iri"], "incoming"), []).append(_opposite(mapped, source))
            if iri in bindings:
                additions.setdefault((source["iri"], "outgoing"), []).append(mapped)
        for edge in detail.get("unresolved_relations", []):
            new_unresolved.add(edge.get("edge_iri") or json.dumps([source["iri"], edge], sort_keys=True))

    parent_docs, changed_indexes = {}, set()
    for (iri, direction), edges in additions.items():
        summary, index_path = parent_rows[iri]
        detail_path = summary.get("detail_path")
        if detail_path:
            if detail_path not in parent_docs:
                parent_docs[detail_path] = _read(_path(parent, detail_path))
            candidates = [row for row in parent_docs[detail_path]["instances"] if row.get("iri") == iri]
            if len(candidates) != 1:
                raise ValueError("Canonical parent detail missing or duplicated")
            detail = candidates[0]
        else:
            detail = summary
            changed_indexes.add(index_path)
        if detail.get("class_iri") != summary["class_iri"]:
            raise ValueError("Canonical parent detail class differs")
        old_count = len(detail.get(direction, []))
        for page in detail.get(direction + "_pages", []):
            value = _read(_path(parent, page))
            if value.get("instance_iri") != iri or value.get("direction") != direction:
                raise ValueError("Parent relation page owner or direction mismatch")
            old_count += len(value["edges"])
        if detail.get(direction + "_count", old_count) != old_count:
            raise ValueError("Parent relation count mismatch")
        detail[direction + "_count"] = old_count + len(edges)
        # Existing large-page shards remain byte-identical; appended pages have
        # an independent namespace and content identity to prevent collisions.
        if detail.get(direction + "_pages"):
            size = detail.get(direction + "_page_size", 4800)
            if type(size) is not int or size < 1:
                raise ValueError("Invalid parent relation page size")
            for start in range(0, len(edges), size):
                chunk = edges[start:start+size]
                key = hashlib.sha256(json.dumps([iri, direction, chunk], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                relative = f"relations/csv_l4_bindings/{key}/{direction}.json.gz"
                if _path(parent, relative).exists():
                    raise ValueError("Parent already contains this binding page")
                relation_docs[relative] = {"contract":"fish-rdf-relations/1", "instance_iri":iri, "direction":direction, "edges":chunk}
                detail[direction + "_pages"].append(relative)
        else:
            detail.setdefault(direction, []).extend(edges)
        for key in (direction + "_count",):
            if key in summary and detail_path:
                summary[key] = detail[key]
                changed_indexes.add(index_path)

    # All semantic/path validation above precedes copying. Never touch inputs.
    shutil.copytree(parent, output)
    for relative, document in parent_docs.items():
        _save(_path(output, relative), document)
    for relative in changed_indexes:
        _save(_path(output, relative), parent_indexes[relative])

    def transform(row):
        row = copy.deepcopy(row)
        if row.get("detail_path"):
            row["detail_path"] = _rename(row["detail_path"])
        if row.get("table"):
            table = row["table"]
            row["table"] = "csv_l4_" + (table[4:] if table.startswith("csv_") else table)
        for direction in ("outgoing", "incoming"):
            if direction in row:
                row[direction] = [_rewrite_edge(edge, bindings) for edge in row[direction]]
            if direction + "_pages" in row:
                row[direction + "_pages"] = [_rename(path) for path in row[direction + "_pages"]]
        return row

    for relative, document in {**child_indexes, **child_docs}.items():
        rows = [transform(row) for row in document["instances"] if row["iri"] not in bindings]
        if rows:
            target = _path(output, _rename(relative))
            if target.exists():
                raise ValueError("L4 shard path collides with parent")
            _save(target, {**document, "instances": rows,
                           **({"graph_iri":overlay_graph_iri} if overlay_graph_iri else {})})
    for relative, document in relation_docs.items():
        if relative.startswith("relations/csv_l4_bindings/"):
            _save(_path(output, relative), {**document,
                  **({"graph_iri":overlay_graph_iri} if overlay_graph_iri else {})})
        elif document["instance_iri"] not in bindings:
            target = _path(output, _rename(relative))
            if target.exists():
                raise ValueError("L4 relation path collides with parent")
            _save(target, {**document, "edges":[_rewrite_edge(edge, bindings) for edge in document["edges"]],
                           **({"graph_iri":overlay_graph_iri} if overlay_graph_iri else {})})

    for row in concepts.values():
        row["children"] = []
    for iri, row in concepts.items():
        if row.get("parent_iri") in concepts:
            concepts[row["parent_iri"]]["children"].append(iri)
    completed = set()
    def total(iri, ancestors):
        if iri in ancestors:
            raise ValueError("Composite class hierarchy contains a cycle")
        row = concepts[iri]
        row["children"].sort()
        row["total_instance_count"] = row.get("instance_count", 0) + sum(total(child, ancestors | {iri}) for child in row["children"])
        completed.add(iri)
        return row["total_instance_count"]
    for iri, row in concepts.items():
        if row.get("parent_iri") not in concepts:
            total(iri, set())
    if len(completed) != len(concepts):
        raise ValueError("Composite class hierarchy contains a cycle")
    manifest["concepts"] = list(concepts.values())
    parent_graphs = parent_manifest.get("rdf_graphs") or [parent_manifest.get("graph_iri")]
    graphs = rdf_graphs if rdf_graphs is not None else [*parent_graphs, overlay_graph_iri or l4_manifest.get("graph_iri")]
    graphs = list(dict.fromkeys(graph for graph in graphs if graph))
    if any(graph and graph not in graphs for graph in parent_graphs) or (overlay_graph_iri and overlay_graph_iri not in graphs):
        raise ValueError("Composite graph list loses the parent or overlay")
    manifest.update(rdf_graphs=graphs, composite_contract="local-server-composite-navigation/1", raw_payload_public=False)
    manifest.setdefault("l4_batches", []).append({"batch_id":l4_manifest.get("batch_id"), "graph_iri":overlay_graph_iri,
                                                  "aliases_removed":len(bindings), "data_nature":"synthetic"})
    manifest["files"] = _inventory(output, ("manifest.json", "data/manifest.json", "data/ontology-network.json"))
    network = write_network(output, manifest, schema_graph=schema_graph)
    counts = manifest.setdefault("counts", {})
    parent_counts = parent_manifest.get("counts", {})
    unresolved = parent_counts.get("relations", 0) - parent_counts.get("resolved_relations", parent_counts.get("relations", 0)) + len(new_unresolved)
    canonical_count = network["counts"]["canonical_record_count"]
    if not 0 <= unresolved <= canonical_count:
        raise ValueError("Canonical unresolved relation count is inconsistent")
    counts.update(instances=network["counts"]["instances"], classes=len(concepts),
                  source_classes=sum(bool(row.get("table")) for row in concepts.values()),
                  relations=canonical_count, resolved_relations=canonical_count-unresolved,
                  network_unique_record_count=network["counts"]["unique_record_count"],
                  network_demo_assignment_record_count=network["counts"]["demo_assignment_record_count"])
    counts.pop("triples", None)
    manifest["files"] = _inventory(output, ("manifest.json", "data/manifest.json"))
    _save(output/"data/manifest.json", manifest)
    if (output/"manifest.json").exists():
        _save(output/"manifest.json", manifest)
    inventory = _inventory(output)
    verify_files(output, inventory)
    return {"data_dir":str(output), "manifest_path":str(output/"data/manifest.json"), "manifest":manifest,
            "files":inventory, "counts":counts, "network":network, "aliases_removed":len(bindings),
            "binding_changes":sum(len(edges) for edges in additions.values())}
