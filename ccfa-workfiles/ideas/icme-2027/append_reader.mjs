// Browser experiment only. verify_links.py appends this to a hash-checked copy of
// model.mjs in memory, with its original loader renamed to publishedLoader.
const csv = 'urn:lzo:csv-batch:v1:a4d78be79a83ac2516ac2742a17222589940c85e3dd9190134c3e0ff799b4524';
const l4 = 'urn:lzo:local-server:v1:61c1d0bbe8383d95c0599759151d4689453c4d6265cc1b472eff334862e3ac30';
const graph = l4 + ':graph:953562a55d9339db9e7bbaf238e904e5dd1c019b874859528bff534329e10f4f';
const append = /^relations\/csv_l4_bindings\/[a-f0-9]{64}\/incoming\.json\.gz$/;
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;

function requireValid(condition) {
  if (!condition) throw Error('Invalid appended incoming relations');
}

async function validateParts(row, read) {
  const paths = row.incoming_pages, capacity = row.incoming_page_size;
  const id = row.iri.split(':').at(-1);
  requireValid(row.class_iri === csv + ':class:ponds' && uuid.test(id) &&
               row.iri === csv + ':instance:' + id && Number.isSafeInteger(capacity) &&
               capacity > 0 && Number.isSafeInteger(row.incoming_count) &&
               paths.length >= 2 && paths.length <= Math.ceil(row.incoming_count / capacity) + 1);
  const baseCount = paths.length - 1;
  for (let i = 0; i < baseCount; i++) {
    const filename = 'incoming-' + String(i + 1).padStart(5, '0') + '.json.gz';
    requireValid(paths[i] === 'relations/csv_ponds/' + id + '/' + filename);
  }
  requireValid(typeof paths.at(-1) === 'string' && append.test(paths.at(-1)));
  const chunks = [], seen = new Set();
  let count = 0;
  for (const [i, path] of paths.entries()) {
    const data = await read(path);
    const isAppend = i === baseCount, scope = isAppend ? l4 : csv;
    requireValid(data?.contract === 'fish-rdf-relations/1' && data.instance_iri === row.iri &&
      data.direction === 'incoming' && (isAppend ? data.graph_iri === graph : !('graph_iri' in data)) &&
      Array.isArray(data.edges) && data.edges.length > 0 && data.edges.length <= capacity &&
      (i >= baseCount - 1 || data.edges.length === capacity));
    for (const edge of data.edges) {
      requireValid(edge.resolution === 'resolved' && edge.source_iri.startsWith(scope + ':instance:') &&
        uuid.test(edge.source_iri.split(':instance:')[1]) && edge.source_class_iri.startsWith(scope + ':class:') &&
        edge.edge_iri.startsWith(scope + ':edge:') && !seen.has(edge.edge_iri));
      seen.add(edge.edge_iri);
    }
    chunks.push({start: count, edges: data.edges});
    count += data.edges.length;
  }
  requireValid(count === row.incoming_count);
  return chunks;
}

export function createSnapshotLoader(read) {
  const original = publishedLoader(read);
  const cache = new WeakMap();
  return {...original, async relations(row, direction, page = 1, pageSize = 12) {
    const paths = row.incoming_pages;
    if (direction !== 'incoming' || !Array.isArray(paths) || !append.test(paths.at(-1))) {
      return original.relations(row, direction, page, pageSize);
    }
    requireValid(Number.isSafeInteger(pageSize) && pageSize > 0 && Number.isSafeInteger(page));
    if (!cache.has(row)) cache.set(row, validateParts(row, read));
    const parts = await cache.get(row);
    const total = row.incoming_count, pages = Math.ceil(total / pageSize);
    page = Math.max(1, Math.min(page, pages));
    const lo = (page - 1) * pageSize, hi = Math.min(total, lo + pageSize), items = [];
    for (const {start, edges} of parts) {
      if (start < hi && start + edges.length > lo) {
        items.push(...edges.slice(Math.max(0, lo - start), hi - start));
      }
    }
    requireValid(items.length === hi - lo);
    return {items, page, pages, total};
  }};
}
