'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const cp = require('node:child_process');
const { createSourceCatalog, lexicalSymbols, sourceKind } = require('../scripts/source_catalog.cjs');
const develop = require('../scripts/rea_develop.cjs');

function temp() { return fs.mkdtempSync(path.join(os.tmpdir(), 'rea-source-catalog-')); }
function write(root, relative, text) {
  const file = path.join(root, relative);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  return file;
}
function git(root, ...args) {
  const p = cp.spawnSync('git', args, { cwd: root, encoding: 'utf8', windowsHide: true });
  assert.equal(p.status, 0, p.stderr);
  return p.stdout.trim();
}

test('resolves project aliases and incrementally reuses hashes and lexical symbols', () => {
  const base = temp();
  try {
    const root = path.join(base, 'reference');
    fs.mkdirSync(root);
    const source = write(root, 'Source/Game/JoinServer.cpp', 'class JoinServer {\nvoid JoinServer::Start() { }\n};\n');
    write(root, 'Data/Items.bmd', 'binary-resource-fixture');
    write(root, 'build/Generated.cpp', 'class ShouldNotAppear {};');
    write(root, 'cache.tmp', 'not indexed');
    write(root, '.env', 'TOKEN=fixture-secret');
    write(root, 'Source/Game/JoinServer.obj', 'generated object');
    const home = path.join(base, 'state'); fs.mkdirSync(home);
    fs.writeFileSync(path.join(home, 'source-catalog.json'), JSON.stringify({ schema_version: 1, projects: { 'mu-season6-reference': { root } } }));
    const catalog = createSourceCatalog({ home });

    const first = catalog.list('@mu-season6-reference');
    assert.equal(first.resolved, true);
    assert.equal(first.access, 'read-only');
    assert.equal(first.complete, true);
    assert.ok(first.paths.includes('Source/Game/JoinServer.cpp'));
    assert.ok(first.paths.includes('Data/Items.bmd'));
    assert.ok(!first.paths.some((p) => /(?:Generated|\.obj|\.env|cache)/i.test(p)));
    assert.equal(first.incremental.hashed, 2);

    const found = catalog.search('@mu-season6-reference/Source', 'JoinServer');
    assert.ok(found.matches.some((m) => m.name === 'JoinServer' && m.kind === 'type'));
    assert.ok(found.matches.some((m) => m.name === 'JoinServer::Start' && m.kind === 'function'));
    const second = catalog.search('@mu-season6-reference/Source', 'JoinServer');
    assert.equal(second.incremental.hashed, 0);
    assert.ok(second.incremental.reused >= 2);
    assert.equal(second.rootSha256, found.rootSha256);
    assert.equal(second.indexSha256, found.indexSha256);

    fs.writeFileSync(source, 'class JoinServer {\nvoid JoinServer::Open() { }\n};\n');
    fs.utimesSync(source, new Date(), new Date(Date.now() + 2000));
    const changed = catalog.search('@mu-season6-reference', 'Open');
    assert.equal(changed.incremental.parsed, 1);
    assert.ok(changed.matches.some((m) => m.name === 'JoinServer::Open'));
    assert.ok(!changed.matches.some((m) => m.name === 'Start'));
    assert.throws(() => catalog.draft('mu-season6-reference', 'Source/Game/JoinServer.cpp', 'write', 'x', 'absent'), /read-only/);
    assert.equal(fs.readFileSync(source, 'utf8').includes('Open'), true);
  } finally { fs.rmSync(base, { recursive: true, force: true }); }
});

test('excludes dependency, generated, credential and cache paths; skips symlinks', () => {
  const base = temp();
  try {
    const root = path.join(base, 'reference'); fs.mkdirSync(root);
    write(root, 'src/main.cpp', 'int run() { return 1; }');
    write(root, 'node_modules/pkg/index.js', 'function hidden() {}');
    write(root, 'obj/generated.cpp', 'int hidden() {}');
    write(root, 'secrets/token.txt', 'secret');
    write(root, '.cache/index.ts', 'const hidden = () => 1;');
    const linkTarget = write(root, 'outside.cpp', 'int outside() {}');
    try { fs.symlinkSync(linkTarget, path.join(root, 'src', 'linked.cpp')); } catch { /* symlink creation may require elevation on Windows */ }
    const home = path.join(base, 'state'); fs.mkdirSync(home);
    fs.writeFileSync(path.join(home, 'source-catalog.json'), JSON.stringify({ schema_version: 1, projects: { 'mu-season6-reference': { root } } }));
    const result = createSourceCatalog({ home }).list('@mu-season6-reference');
    assert.deepEqual(result.paths.filter((p) => p.endsWith('.cpp')), ['outside.cpp', 'src/main.cpp']);
    assert.ok(!result.paths.includes('src/linked.cpp'));
    assert.equal(sourceKind('secrets/token.txt'), null);
    assert.equal(sourceKind('build/cache.obj'), null);
  } finally { fs.rmSync(base, { recursive: true, force: true }); }
});

test('kantalibre drafts stay outside the project and commit through an isolated index', () => {
  const base = temp();
  try {
    const root = path.join(base, 'kantalibre'); fs.mkdirSync(root);
    const source = write(root, 'src/app.ts', 'export function oldName() { return 1; }\n');
    write(root, 'web/package.json', JSON.stringify({ scripts: { build: 'node build.mjs', test: 'node --test --test-concurrency=1 tests/*.test.mjs' } }));
    git(root, 'init', '-b', 'main');
    git(root, 'config', 'user.name', 'REA Catalog Test');
    git(root, 'config', 'user.email', 'rea-catalog-test@example.invalid');
    git(root, 'remote', 'add', 'origin', 'https://github.com/Jcmr5720/kantalibre.git');
    git(root, 'add', 'src/app.ts', 'web/package.json');
    git(root, 'commit', '-m', 'catalog fixture');
    git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD');
    const head = git(root, 'rev-parse', 'HEAD');
    const home = path.join(base, 'state'); fs.mkdirSync(home);
    fs.writeFileSync(path.join(home, 'source-catalog.json'), JSON.stringify({ schema_version: 1, projects: { kantalibre: { root } } }));
    const catalog = createSourceCatalog({ home });
    const before = catalog.read('@kantalibre/src/app.ts');
    const draft = catalog.draft('kantalibre', 'src/app.ts', 'patch', 'export function newName() { return 1; }\n', before.sha256);
    assert.equal(draft.storedOutsideProject, true);
    assert.equal(fs.readFileSync(source, 'utf8'), before.text);
    const plan = catalog.buildPlan('kantalibre', 'web', 'test', catalog.read('@kantalibre/web/package.json').sha256);
    assert.deepEqual(plan.npmArgs, ['run', 'test']);
    assert.equal(plan.timeoutSeconds, 1800);
    assert.equal(plan.concurrentPlaywrightWorkers, 1);
    const result = catalog.gitCommit('kantalibre', 'src/app.ts', draft.baseRef, draft.draftSha256);
    assert.equal(result.ref, 'refs/heads/rea/development');
    assert.equal(fs.readFileSync(source, 'utf8'), before.text);
    assert.equal(git(root, 'rev-parse', 'main'), head);
    assert.equal(git(root, 'show', 'rea/development:src/app.ts').includes('newName'), true);
  } finally { fs.rmSync(base, { recursive: true, force: true }); }
});

test('symbol parser reports lexical candidates for common source languages', () => {
  assert.ok(lexicalSymbols('class C {}; void Start() { }', '.cpp').some((x) => x.name === 'C'));
  assert.ok(lexicalSymbols('export async function signIn() {}', '.ts').some((x) => x.name === 'signIn'));
  assert.ok(lexicalSymbols('def inspect_source(path): pass', '.py').some((x) => x.name === 'inspect_source'));
  assert.ok(lexicalSymbols('CREATE PROCEDURE dbo.LoadUser AS SELECT 1', '.sql').some((x) => x.name === 'dbo.LoadUser'));
});

test('existing development adapter routes source aliases and supervises only allowlisted plans', () => {
  const base = temp();
  try {
    const reference = path.join(base, 'reference'); fs.mkdirSync(reference);
    write(reference, 'Source/Protocol.cpp', 'void JoinServerProtocolCore() {}\n');
    const kanta = path.join(base, 'kantalibre'); fs.mkdirSync(kanta);
    write(kanta, 'bridge/package.json', JSON.stringify({ scripts: { build: 'tsc --noEmit && vite build', test: 'node --test --test-concurrency=1 tests/*.test.js' } }));
    git(kanta, 'init', '-b', 'main');
    git(kanta, 'config', 'user.name', 'REA Catalog Test');
    git(kanta, 'config', 'user.email', 'rea-catalog-test@example.invalid');
    git(kanta, 'remote', 'add', 'origin', 'https://github.com/Jcmr5720/kantalibre.git');
    git(kanta, 'add', 'bridge/package.json'); git(kanta, 'commit', '-m', 'catalog fixture');
    git(kanta, 'update-ref', 'refs/remotes/origin/main', 'HEAD');
    const home = path.join(base, 'state'); fs.mkdirSync(home);
    fs.writeFileSync(path.join(home, 'source-catalog.json'), JSON.stringify({ schema_version: 1, projects: {
      'mu-season6-reference': { root: reference }, kantalibre: { root: kanta }
    } }));
    const common = { home, fs, path, hash: (v) => require('node:crypto').createHash('sha256').update(v).digest('hex'),
      check: (ok) => { if (!ok) throw new Error('precondition'); }, git: () => { throw new Error('Git-blob route must not be used'); },
      audit: () => {}, launch: () => { throw new Error('Source script execution is not allowed'); },
      launchProject: (plan) => ({ supervised: true, package: plan.package, operation: plan.operation, script: plan.script }) };
    const list = develop({ repo: 'mu-libre-dev', operation: 'list', path: '@mu-season6-reference' }, common);
    assert.equal(list.access, 'read-only');
    const search = develop({ repo: 'mu-libre-dev', operation: 'search', path: '@mu-season6-reference/Source', query: 'JoinServerProtocolCore' }, common);
    assert.ok(search.matches.some((x) => x.name === 'JoinServerProtocolCore'));
    const referenceFile = develop({ repo: 'mu-libre-dev', operation: 'read', path: '@mu-season6-reference/Source/Protocol.cpp' }, common);
    const manifest = develop({ repo: 'mu-libre-dev', operation: 'read', path: '@kantalibre/bridge/package.json' }, common);
    const job = develop({ repo: 'mu-libre-dev', operation: 'build', path: '@kantalibre/bridge', expectedSha256: manifest.sha256 }, common);
    assert.deepEqual(job, { supervised: true, package: 'bridge', operation: 'build', script: 'build' });
    assert.throws(() => develop({ repo: 'mu-libre-dev', operation: 'write', path: '@mu-season6-reference/Source/Protocol.cpp', expectedSha256: referenceFile.sha256, content: 'x' }, common), /read-only/);
    assert.throws(() => develop({ repo: 'mu-libre-dev', operation: 'run', path: '@mu-season6-reference/Source/Protocol.cpp' }, common), /not supported/);
    assert.throws(() => develop({ repo: 'mu-libre-dev', operation: 'run', path: '@kantalibre/bridge/package.json' }, common), /not supported/);
    assert.equal(fs.existsSync(path.join(home, 'source-catalog', 'drafts', 'mu-season6-reference')), false);
  } finally { fs.rmSync(base, { recursive: true, force: true }); }
});
