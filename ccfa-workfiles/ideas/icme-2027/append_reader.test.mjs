// Synthetic contract tests. No server or archive required.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import test from 'node:test';

const source = readFileSync(new URL('./append_reader.mjs', import.meta.url), 'utf8');
const moduleText = source + '\nexport {csv,l4,graph,validateParts}';
const {csv,l4,graph,validateParts} = await import(
  'data:text/javascript;base64,' + Buffer.from(moduleText).toString('base64'));

function fixture() {
  const id = '11111111-1111-1111-1111-111111111111';
  const row = {class_iri: csv + ':class:ponds', iri: csv + ':instance:' + id,
    incoming_page_size: 4, incoming_count: 2, incoming_pages: [
      'relations/csv_ponds/' + id + '/incoming-00001.json.gz',
      'relations/csv_l4_bindings/' + 'e'.repeat(64) + '/incoming.json.gz']};
  const parts = [csv,l4].map((scope, index) => ({
    contract: 'fish-rdf-relations/1', direction: 'incoming', instance_iri: row.iri,
    ...(index ? {graph_iri: graph} : {}),
    edges: [{resolution: 'resolved', source_iri: scope + ':instance:' + id,
      source_class_iri: scope + ':class:cohorts', edge_iri: scope + ':edge:1'}]
  }));
  return {row, parts};
}

const run = ({row, parts}) => validateParts(row, async path => parts[row.incoming_pages.indexOf(path)]);
test('valid short base and append', async () => {
  assert.deepEqual((await run(fixture())).map(chunk => chunk.start), [0, 1]);
});
const corruptions = {
  basePath: f => f.row.incoming_pages[0] += '..',
  appendPath: f => f.row.incoming_pages[1] = 'other.json.gz',
  pondClass: f => f.row.class_iri += 'x',
  total: f => f.row.incoming_count++,
  instance: f => f.parts[0].instance_iri += 'x',
  graph: f => f.parts[1].graph_iri += 'x',
  direction: f => f.parts[1].direction = 'outgoing',
  contract: f => f.parts[0].contract = 'other',
  sourceClass: f => f.parts[1].edges[0].source_class_iri = csv + ':class:cohorts',
  duplicateEdge: f => {
    f.parts[1].edges.push(f.parts[1].edges[0]);
    f.row.incoming_count++;
  }
};
for (const [name, change] of Object.entries(corruptions)) {
  test('rejects ' + name, async () => {
    const f = fixture();
    change(f);
    await assert.rejects(run(f), /Invalid appended/);
  });
}
