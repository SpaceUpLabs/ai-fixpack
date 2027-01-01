import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { deflateSync, inflateSync } from 'node:zlib';

const cli = fileURLToPath(new URL('../plugins/ai-fixpack/scripts/imagelock.mjs', import.meta.url));
const signature = Buffer.from('89504e470d0a1a0a', 'hex');

// Independent test fixture encoder using the bit-by-bit PNG checksum.
function chunk(name, bytes) {
  const data = Buffer.from(bytes);
  const bytesToCheck = Buffer.concat([Buffer.from(name), data]);
  let crc = 0xffffffff;
  for (const byte of bytesToCheck) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  const out = Buffer.alloc(data.length + 12);
  out.writeUInt32BE(data.length);
  bytesToCheck.copy(out, 4);
  out.writeUInt32BE(~crc >>> 0, out.length - 4);
  return out;
}

function fixture(rows, { w = 3, h = 1, type = 6, depth = 8, interlace = 0, before = [], suffix = [] } = {}) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(w, 0);
  header.writeUInt32BE(h, 4);
  header.set([depth, type, 0, 0, interlace], 8);
  const compressed = Buffer.concat([deflateSync(Buffer.from(rows)), Buffer.from(suffix)]);
  return Buffer.concat([signature, chunk('IHDR', header), ...before,
    chunk('IDAT', compressed.subarray(0, 4)), chunk('IDAT', compressed.subarray(4)), chunk('IEND', [])]);
}

// Inspect the tool's RGBA output directly, including bytes hidden by zero alpha.
function resultRows(path) {
  const data = readFileSync(path);
  assert.deepEqual(data.subarray(0, 8), signature);
  assert.deepEqual(Array.from(data.subarray(24, 29)), [8, 6, 0, 0, 0]);
  const blocks = [];
  for (let i = 8; i < data.length;) {
    const n = data.readUInt32BE(i);
    const name = data.toString('ascii', i + 4, i + 8);
    const content = data.subarray(i + 8, i + 8 + n);
    assert.deepEqual(data.subarray(i, i + 12 + n), chunk(name, content));
    if (name === 'IDAT') blocks.push(content);
    i += n + 12;
  }
  return Array.from(inflateSync(Buffer.concat(blocks)));
}

const original = fixture([0, 1,2,3,0, 4,5,6,255, 7,8,9,10]);
const changed = fixture([0, 11,12,13, 14,15,16, 17,18,19], {type: 2});

function setup(t, src = original, edit = changed) {
  const cwd = mkdtempSync(join(tmpdir(), 'imagelock-'));
  t.after(() => rmSync(cwd, { force: true, recursive: true }));
  const file = name => join(cwd, name);
  const save = (name, data) => writeFileSync(file(name), data);
  save('in.png', src);
  save('edit.png', edit);
  const call = (...args) => spawnSync(process.execPath, [cli, ...args], { cwd, encoding: 'utf8' });
  const run = (...args) => call('--original', 'in.png', '--edited', 'edit.png', '--out', 'out.png', ...args);
  const fail = (...args) => {
    const result = run(...args);
    assert.equal(result.status, 1, String(args));
    assert(result.stderr && !result.stdout);
    assert(!existsSync(file('out.png')));
    return result.stderr;
  };
  return { file, save, run, call, fail };
}

test('overlapping rectangles form a union, with exact RGBA outside and stable counts', t => {
  const { run, file } = setup(t);
  const r = run('--rect', '1,0,2,1', '--rect', '1,0,1,1', '--json');
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(JSON.parse(r.stdout), {
    output: 'out.png', width: 3, height: 1, allowedPixels: 2, protectedPixels: 1,
    changedInside: 2, discardedOutside: 1, changedOutside: 0, verified: true
  });
  assert.deepEqual(resultRows(file('out.png')), [0, 1,2,3,0, 14,15,16,255, 17,18,19,255]);
  assert.deepEqual(readFileSync(file('in.png')), original);
  assert.deepEqual(readFileSync(file('edit.png')), changed);
});

test('grayscale mask, RGB transparency key, alpha replacement, original color tagging', t => {
  const src = fixture([0, 1,2,3, 5,6,7, 8,9,10], {
    type: 2, before: [chunk('sRGB',[0]), chunk('tRNS',[0,1,0,2,0,3]), chunk('tEXt',Buffer.from('Key\0discarded'))]
  });
  const { run, save, file } = setup(t, src, fixture([0, 51,0, 52,61, 53,62], {type: 4}));
  save('mask.png', fixture([0,0,255,0], {type: 0}));
  const r = run('--mask', 'mask.png', '--lang', 'ru');
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /Изменено снаружи 0/);
  assert.deepEqual(resultRows(file('out.png')), [0, 1,2,3,0, 52,52,52,61, 8,9,10,255]);
  assert(readFileSync(file('out.png')).includes('sRGB'));
  assert(!readFileSync(file('out.png')).includes('discarded'));
});

test('every row filter, including Paeth, and an off-center rectangle across rows', t => {
  // First raw gray row is [20,30,40]. Every later row increases by five.
  const source = fixture([0,20,30,40, 1,25,10,10, 2,5,5,5, 3,20,8,8, 4,5,5,5], {type: 0, h: 5});
  const edit = fixture(Array(20).fill(0), {type: 0, h: 5});
  const { run, file } = setup(t, source, edit);
  const r = run('--rect', '1,1,1,2', '--json');
  assert.equal(r.status, 0, r.stderr);
  const rows = [[20,30,40],[25,0,45],[30,0,50],[35,45,55],[40,50,60]];
  assert.deepEqual(resultRows(file('out.png')), rows.flatMap(row => [0, ...row.flatMap(x => [x,x,x,255])]));
  assert.equal(JSON.parse(r.stdout).discardedOutside, 13);
});

test('all black and all white masks report their actual coverage', t => {
  for (const v of [0, 255]) {
    const { run, save } = setup(t, original, original);
    save('mask.png', fixture([0,v,v,v], {type: 0}));
    const r = run('--mask', 'mask.png', '--json');
    assert.equal(r.status, 0, r.stderr);
    const report = JSON.parse(r.stdout);
    assert.equal(report.allowedPixels, v ? 3 : 0);
    assert.equal(report.changedInside, 0);
    assert.equal(report.discardedOutside, 0);
  }
});

test('rejects ambiguous masks and mismatched dimensions', t => {
  const { save, fail } = setup(t);
  for (const data of [
    fixture([0,0,1,255], {type: 0}),
    fixture([0,0,0,255,255,0,255], {type: 4}),
    fixture([0,255,0,0, 0,0,0, 255,255,255], {type: 2}),
    fixture([0,0,255], {type: 0, w: 2})
  ]) {
    save('mask.png', data);
    fail('--mask', 'mask.png');
  }
  save('edit.png', fixture([0,1,2], {type: 0, w: 2}));
  assert.match(fail('--rect','0,0,1,1'), /dimensions/);
});

test('rectangles are mandatory without a mask and must be positive in-bounds integers', t => {
  const { fail, call } = setup(t);
  fail();
  fail('--mask','in.png','--rect','0,0,1,1');
  fail('--mask','in.png','--mask','edit.png');
  for (const bad of ['0,0,1', '0,0,3.1,1', '0,0,-1,1', '2,0,2,1', '0,0,1,0', '1,1,1,1']) fail('--rect',bad);
  assert.match(call('--lang','ru','--help').stdout, /прямоугольники/);
  assert.match(JSON.parse(fail('--lang=ru','--json','--bad')).error, /аргументах/);
});

test('does not replace existing output or source files', t => {
  const { run, save, file, call } = setup(t);
  save('out.png', 'keep');
  const r = run('--rect','0,0,1,1');
  assert.equal(r.status, 1);
  assert.match(r.stderr, /exists/);
  assert.equal(readFileSync(file('out.png'), 'utf8'), 'keep');
  assert.equal(call('--original','in.png','--edited','edit.png','--out','in.png','--rect','0,0,1,1').status, 1);
  assert.deepEqual(readFileSync(file('in.png')), original);
});

test('rejects malformed, oversized, animated and unsupported inputs before writing', t => {
  const { fail, save } = setup(t);
  const corrupt = Buffer.from(original);
  corrupt[32] ^= 1;
  for (const invalid of [
    Buffer.from('not PNG'), corrupt, original.subarray(0, -1), Buffer.concat([original, Buffer.from([1])]),
    fixture([], {depth:16}), fixture([], {type:3}), fixture([], {interlace:1}),
    fixture([], {w:8193}), fixture([], {w:4097, h:4096}), fixture([], {w:0}),
    fixture([], {before: [chunk('acTL',[0,0,0,1,0,0,0,0])]}),
    fixture([0, ...Array(12).fill(0)], {before: [chunk('iCCP',[97,0,0,19,23])]}),
    fixture([5,0,0,0], {type:0}), fixture([0], {type:0}),
    fixture([0,1,2,3], {type:0,suffix:[1]}), fixture(Buffer.alloc(1024 * 1024))
  ]) {
    save('in.png', invalid);
    fail('--rect','0,0,1,1');
  }
});
