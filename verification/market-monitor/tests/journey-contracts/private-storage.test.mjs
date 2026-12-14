import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { readRecipe } from '../../../../vendor/workspace/terminalpro/src/lib/exploration/recipe.ts';
import { savedTree } from './examples.ts';
import { boundaryTree, boundedPayload, legacy } from './private-fixtures.mjs';

const backend = fileURLToPath(new URL('../../../../vendor/workspace/backend-api/backend/', import.meta.url));
const probe = fileURLToPath(new URL('./private_storage_probe.py', import.meta.url));

test('private dashboard transport preserves both recipes and the tested UTF-8 bound', () => {
  const tree = boundaryTree(savedTree);
  assert.equal(Buffer.byteLength(boundedPayload(tree)), 16 * 1024);
  const oversized = structuredClone(tree);
  oversized.steps.at(-1).selectionKeys[0] = oversized.steps.at(-1).selectionKeys[0].replace('m', 'é');
  assert.equal(Buffer.byteLength(JSON.stringify(oversized)), 16 * 1024 + 1);
  assert.throws(() => boundedPayload(oversized), /16384/);
  const directory = mkdtempSync(join(tmpdir(), 'journey-storage-'));
  try {
    writeFileSync(join(directory, 'input.json'), JSON.stringify([legacy, savedTree, tree]));
    const result = spawnSync(join(backend, '.venv/bin/python'), [join(backend, 'tests_sqlite/run.py'), probe,
      '-k', 'test_private_journey_transport', '--tb=line', '-s'],
    { input: directory + '\n', encoding: 'utf8', timeout: 60_000 });
    assert.ifError(result.error);
    const summary = result.stdout.split('\n').filter(line => /^FAILED |^ERROR /.test(line));
    assert.equal(result.status, 0, `Disposable SQLite probe failed. ${summary.join('\n')}`);
    const recovered = JSON.parse(readFileSync(join(directory, 'receipt.json'), 'utf8'));
    assert.deepEqual(readRecipe(recovered[0]), legacy);
    assert.deepEqual(recovered.slice(1), [savedTree, tree]);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});
