'use strict';

// Persistent, content-addressed source index. Source bytes are never copied to
// the catalog; only paths, SHA-256 identities and lexical symbol candidates are.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const INDEX_VERSION = 1;
const SYMBOL_PARSER = 'rea-lexical-symbols-v1';
const FULL_HASH_INTERVAL_MS = 60 * 60 * 1000;
const MAX_FILES = 16000;
const MAX_SOURCE_BYTES = 4 * 1024 * 1024;
const MAX_ASSET_BYTES = 24 * 1024 * 1024;
const MAX_TOTAL_HASH_BYTES = 768 * 1024 * 1024;
const MAX_INDEX_BYTES = 64 * 1024 * 1024;
const MAX_SYMBOLS = 250000;
const MAX_RESULTS = 100;

const PROJECTS = Object.freeze({
  'mu-season6-reference': Object.freeze({
    access: 'read-only',
    capabilities: Object.freeze(['research', 'graphics', 'native-functions', 'protocols', 'season6-compatibility']),
    write: false,
    gitRemote: null,
    gitBranch: null,
  }),
  kantalibre: Object.freeze({
    access: 'controlled',
    capabilities: Object.freeze(['research', 'draft-edit', 'build', 'test', 'git-sync']),
    write: true,
    gitRemote: 'https://github.com/Jcmr5720/kantalibre.git',
    gitBranch: 'rea/development',
  }),
  brawllibre: Object.freeze({
    access: 'controlled',
    capabilities: Object.freeze(['research', 'draft-edit', 'code-analysis', 'git-management', 'local-remote-sync', 'build', 'test', 'opencv', 'evidence-analysis']),
    write: true,
    gitRemote: 'https://github.com/Jcmr5720/brawl-libre.git',
    gitBranch: null,
    gitBranches: Object.freeze(['main', 'integration/vercel']),
  }),
});

const EXCLUDED_DIRS = new Set([
  '.git', '.hg', '.svn', '.vs', '.idea', '.vscode', '.cache', '.turbo',
  'node_modules', 'vendor', 'vendors', 'packages', 'bin', 'obj', 'dist',
  'build', 'target', 'out', 'coverage', 'logs', 'log', 'tmp', 'temp',
  'intermediate', 'generated', 'generated-code', 'storybook-static',
  'playwright-report', 'test-results', '.next', '.nuxt', '.gradle',
]);
const SOURCE_EXT = new Set([
  '.c', '.cc', '.cpp', '.cxx', '.h', '.hh', '.hpp', '.hxx', '.inl', '.ipp',
  '.cs', '.java', '.kt', '.kts', '.rs', '.go', '.py', '.pyi', '.js', '.jsx',
  '.mjs', '.cjs', '.ts', '.tsx', '.sql', '.lua', '.php', '.pas', '.inc',
  '.asm', '.s', '.sh', '.ps1', '.bat', '.cmd', '.md', '.rst', '.toml',
]);
const RESOURCE_EXT = new Set([
  '.bmd', '.att', '.ozj', '.ozt', '.jpg', '.jpeg', '.png', '.bmp', '.tga',
  '.dds', '.wav', '.ogg', '.ini', '.txt', '.xml', '.json', '.yaml', '.yml',
  '.cfg', '.dat', '.pak', '.bin', '.sql',
]);
const BINARY_RESOURCE_EXT = new Set(['.bmd', '.att', '.ozj', '.ozt', '.jpg', '.jpeg', '.png', '.bmp', '.tga', '.dds', '.wav', '.ogg', '.dat', '.pak', '.bin']);
const SECRET_NAME = /(?:^|[._-])(?:secret|secrets|credential|credentials|password|passwd|token|tokens|private[-_]?key)(?:[._-]|$)/i;
const SECRET_EXT = new Set(['.key', '.pem', '.pfx', '.p12', '.keystore', '.jks', '.netrc', '.npmrc', '.pypirc']);
const SOURCE_SECRET_NAMES = new Set(['.env', '.env.local', '.env.production', '.env.development', 'id_rsa', 'id_ed25519', 'authorized_keys']);
const KANTA_TASKS = Object.freeze({
  web: Object.freeze({ build: 'build', test: 'test' }),
  ui: Object.freeze({ build: 'build-storybook' }),
  desktop: Object.freeze({ build: 'build', test: 'test' }),
  bridge: Object.freeze({ build: 'build', test: 'test' }),
});
const BRAWLLIBRE_TASKS = Object.freeze({
  'upstream/brawl-draft/frontend': Object.freeze({ build: 'npm-build' }),
  'upstream/brawl-stars-explorer': Object.freeze({ build: 'npm-build' }),
  'upstream/brawl-draft/backend': Object.freeze({ test: 'brawl-local-ci' }),
  'scripts/local-ci': Object.freeze({ test: 'brawl-local-ci' }),
});

const sha256 = (bytes) => crypto.createHash('sha256').update(bytes).digest('hex');
const safeRelative = (value) => typeof value === 'string' && value.length <= 512 &&
  !value.includes('\0') && !path.isAbsolute(value) &&
  value.split(/[\\/]+/).every((part) => part !== '..' && part !== '.');

function sourceKind(relative) {
  const base = path.basename(relative).toLowerCase();
  const ext = path.extname(relative).toLowerCase();
  const segments = relative.replace(/\\/g, '/').split('/');
  if (segments.some((part) => SECRET_NAME.test(part)) || SOURCE_SECRET_NAMES.has(base) ||
      SECRET_EXT.has(ext) || /^\.env(?:\.|$)/i.test(base) || /^appsettings\.(?:production|local)\.json$/i.test(base) ||
      /(?:^|\.)local\.(?:json|ya?ml|toml)$/i.test(base) || /(?:^|\.)(?:sqlite|db|bak)$/i.test(base)) return null;
  if (SOURCE_EXT.has(ext)) return 'source';
  if (RESOURCE_EXT.has(ext)) return 'resource';
  return null;
}

function lexicalSymbols(text, extension) {
  const ext = extension.toLowerCase();
  const found = [];
  const add = (kind, name, line) => {
    if (name && name.length <= 160 && found.length < 5000)
      found.push({ name, kind, line });
  };
  const rows = text.split(/\r?\n/);
  for (let i = 0; i < rows.length && found.length < 5000; i++) {
    const row = rows[i];
    if (row.length > 8192) continue;
    let m;
    if (['.py', '.pyi'].includes(ext)) {
      if ((m = row.match(/^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(/))) add('function', m[1], i + 1);
      if ((m = row.match(/^\s*class\s+([A-Za-z_]\w*)\b/))) add('type', m[1], i + 1);
    } else if (['.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx'].includes(ext)) {
      if ((m = row.match(/^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)\s*\(/))) add('function', m[1], i + 1);
      if ((m = row.match(/^\s*(?:export\s+)?(?:abstract\s+)?(?:class|interface|enum|type)\s+([A-Za-z_$][\w$]*)\b/))) add('type', m[1], i + 1);
      if ((m = row.match(/^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=.*(?:=>|\bfunction\b)/))) add('function', m[1], i + 1);
    } else if (['.rs'].includes(ext)) {
      if ((m = row.match(/^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*\(/))) add('function', m[1], i + 1);
      if ((m = row.match(/^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait|mod|type)\s+([A-Za-z_]\w*)\b/))) add('type', m[1], i + 1);
    } else if (['.go'].includes(ext)) {
      if ((m = row.match(/^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\(/))) add('function', m[1], i + 1);
      if ((m = row.match(/^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b/))) add('type', m[1], i + 1);
    } else if (['.sql'].includes(ext)) {
      if ((m = row.match(/^\s*CREATE\s+(?:OR\s+ALTER\s+)?(?:PROC(?:EDURE)?|FUNCTION|VIEW|TRIGGER|TABLE)\s+\[?([\w.$#]+)\]?/i))) add('sql-object', m[1], i + 1);
    } else if (['.lua'].includes(ext)) {
      if ((m = row.match(/^\s*(?:local\s+)?function\s+([\w.:]+)\s*\(/))) add('function', m[1], i + 1);
    } else if (['.php'].includes(ext)) {
      if ((m = row.match(/^\s*(?:public|protected|private|static|final|abstract|\s)*function\s+&?([A-Za-z_]\w*)\s*\(/))) add('function', m[1], i + 1);
      if ((m = row.match(/^\s*(?:abstract\s+)?class\s+([A-Za-z_]\w*)\b/))) add('type', m[1], i + 1);
    } else if (['.java', '.kt', '.kts', '.cs'].includes(ext)) {
      if ((m = row.match(/^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized|native|sealed|partial|open|inline|suspend)\s+)*\b(?:class|struct|interface|enum|record|object)\s+([A-Za-z_]\w*)\b/))) add('type', m[1], i + 1);
      if ((m = row.match(/^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized|native|sealed|partial|open|inline|suspend)\s+)+[\w.<>,?\[\]:]+\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:\{|;|=>|$)/))) add('function', m[1], i + 1);
    } else if (['.c', '.cc', '.cpp', '.cxx', '.h', '.hh', '.hpp', '.hxx', '.inl', '.ipp'].includes(ext)) {
      if ((m = row.match(/^\s*#\s*define\s+([A-Za-z_]\w*)/))) add('macro', m[1], i + 1);
      if ((m = row.match(/^\s*(?:template\s*<[^>]*>\s*)?(?:class|struct|union|enum(?:\s+class)?|namespace)\s+([A-Za-z_]\w*(?:::\w+)*)\b/))) add('type', m[1], i + 1);
      if ((m = row.match(/^\s*(?:[\w:*&<>~]+\s+)+([A-Za-z_]\w*(?:::\w*)?)\s*\([^;]*\)\s*(?:const\s*)?(?:noexcept\s*)?(?:\{|;|$)/))) add('function', m[1], i + 1);
    }
  }
  return found;
}

function createSourceCatalog({ home, configPath, now = () => Date.now() }) {
  if (typeof home !== 'string' || !path.isAbsolute(home)) throw new Error('Source catalog home must be absolute');
  const rootDir = path.join(home, 'source-catalog');
  const configFile = configPath || path.join(home, 'source-catalog.json');
  fs.mkdirSync(rootDir, { recursive: true });
  const readConfig = () => {
    const raw = JSON.parse(fs.readFileSync(configFile, 'utf8'));
    if (raw.schema_version !== 1 || !raw.projects || typeof raw.projects !== 'object') throw new Error('Invalid source catalog configuration');
    for (const id of Object.keys(raw.projects)) {
      if (!Object.hasOwn(PROJECTS, id)) throw new Error('Unregistered source project');
      const row = raw.projects[id];
      if (!row || typeof row.root !== 'string' || !path.isAbsolute(row.root)) throw new Error('Source root must be absolute');
    }
    return raw;
  };
  const project = (id) => {
    if (!Object.hasOwn(PROJECTS, id)) throw new Error('Unknown source project');
    const row = readConfig().projects[id];
    if (!row) throw new Error('Source project is not registered');
    const requested = path.resolve(row.root);
    const st = fs.lstatSync(requested);
    if (!st.isDirectory() || st.isSymbolicLink()) throw new Error('Source root must be a real directory');
    const root = fs.realpathSync.native(requested);
    if (!path.isAbsolute(root)) throw new Error('Source root identity is invalid');
    const profile = PROJECTS[id];
    if (profile.gitRemote) {
      const remote = runGit(root, ['remote', 'get-url', '--push', 'origin']);
      if (![profile.gitRemote, profile.gitRemote + '.git'].includes(remote)) throw new Error('Source project Git remote differs from its authorized identity');
    }
    return { id, root, profile };
  };
  const statePath = (id) => path.join(rootDir, id + '.index.json');
  const readState = (id) => {
    try {
      const f = statePath(id), st = fs.statSync(f);
      if (st.size > MAX_INDEX_BYTES) return null;
      const x = JSON.parse(fs.readFileSync(f, 'utf8'));
      return x.version === INDEX_VERSION && x.parser === SYMBOL_PARSER ? x : null;
    } catch { return null; }
  };
  const atomicJson = (file, value) => {
    const temp = file + '.' + crypto.randomUUID() + '.tmp';
    fs.writeFileSync(temp, JSON.stringify(value), { flag: 'wx', mode: 0o600 });
    try { fs.renameSync(temp, file); } finally { if (fs.existsSync(temp)) fs.unlinkSync(temp); }
  };
  const walk = (root) => {
    const files = [], errors = [], excluded = { directories: 0, files: 0, oversized: 0 };
    const pending = [{ abs: root, rel: '', depth: 0 }];
    while (pending.length && files.length < MAX_FILES) {
      const dir = pending.pop();
      let rows;
      try { rows = fs.readdirSync(dir.abs, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name, 'en')); }
      catch { errors.push(dir.rel || '.'); continue; }
      for (const entry of rows) {
        const rel = dir.rel ? dir.rel + '/' + entry.name : entry.name;
        if (entry.name.startsWith('.') || entry.name === 'desktop.ini') { excluded.files++; continue; }
        const lower = entry.name.toLowerCase();
        if (entry.isDirectory()) {
          if (EXCLUDED_DIRS.has(lower) || dir.depth >= 40) { excluded.directories++; continue; }
          pending.push({ abs: path.join(dir.abs, entry.name), rel, depth: dir.depth + 1 });
          continue;
        }
        if (!entry.isFile() || !safeRelative(rel)) { excluded.files++; continue; }
        const kind = sourceKind(rel);
        if (!kind) { excluded.files++; continue; }
        try {
          const st = fs.lstatSync(path.join(root, rel));
          if (!st.isFile() || st.isSymbolicLink()) { excluded.files++; continue; }
          const max = kind === 'source' ? MAX_SOURCE_BYTES : MAX_ASSET_BYTES;
          if (st.size > max) { excluded.oversized++; continue; }
          files.push({ rel, kind, size: st.size, mtimeMs: st.mtimeMs, ino: Number(st.ino || 0) });
          if (files.length >= MAX_FILES) break;
        } catch { errors.push(rel); }
      }
    }
    if (pending.length) errors.push('file-limit');
    files.sort((a, b) => a.rel.localeCompare(b.rel, 'en'));
    return { files, errors, excluded };
  };
  const scan = (id) => {
    const selected = project(id), old = readState(id);
    const sameRoot = old?.root === selected.root;
    const oldFiles = sameRoot ? old.files || {} : {};
    const symbolsByDigest = new Map();
    if (sameRoot) for (const row of Object.values(oldFiles)) if (row.kind === 'source' && row.sha256 && Array.isArray(row.symbols)) symbolsByDigest.set(row.sha256, row.symbols);
    const forceHash = !sameRoot || now() - (old?.lastFullHash || 0) >= FULL_HASH_INTERVAL_MS;
    const found = walk(selected.root), nextFiles = {}, nextSymbols = { ...symbolsByDigest };
    let hashed = 0, reused = 0, parsed = 0, reusedSymbols = 0, hashedBytes = 0;
    let symbolCount = 0, symbolCoverageComplete = true;
    for (const item of found.files) {
      const prior = oldFiles[item.rel];
      let digest, symbols;
      if (!forceHash && prior && prior.size === item.size && prior.mtimeMs === item.mtimeMs && prior.ino === item.ino) {
        digest = prior.sha256; symbols = prior.symbols || [];
        if (item.kind === 'source') symbolsByDigest.set(digest, symbols);
        reused++; reusedSymbols++;
      } else {
        if (hashedBytes + item.size > MAX_TOTAL_HASH_BYTES) { found.errors.push('hash-byte-limit'); continue; }
        const filename = path.join(selected.root, item.rel);
        const before = fs.lstatSync(filename);
        const bytes = fs.readFileSync(filename);
        const after = fs.lstatSync(filename);
        if (!after.isFile() || before.size !== after.size || before.mtimeMs !== after.mtimeMs || bytes.length !== after.size) {
          found.errors.push(item.rel); continue;
        }
        digest = sha256(bytes); hashed++; hashedBytes += bytes.length;
        if (item.kind === 'source') {
          if (symbolsByDigest.has(digest)) { symbols = symbolsByDigest.get(digest); reusedSymbols++; }
          else if (symbolCount >= MAX_SYMBOLS) { symbols = []; symbolCoverageComplete = false; }
          else {
            symbols = lexicalSymbols(bytes.toString('utf8'), path.extname(item.rel));
            parsed++;
          }
        } else symbols = [];
      }
      if (item.kind === 'source') {
        const available = Math.max(0, MAX_SYMBOLS - symbolCount);
        if (symbols.length > available) { symbols = symbols.slice(0, available); symbolCoverageComplete = false; }
        symbolCount += symbols.length;
        symbolsByDigest.set(digest, symbols);
      }
      nextFiles[item.rel] = { kind: item.kind, size: item.size, mtimeMs: item.mtimeMs, ino: item.ino, sha256: digest, symbols };
    }
    const complete = found.errors.length === 0;
    if (!complete && sameRoot) {
      // Keep unobserved prior rows; a denied/failed walk never becomes deletion evidence.
      for (const [rel, value] of Object.entries(oldFiles)) if (!Object.hasOwn(nextFiles, rel)) nextFiles[rel] = value;
    }
    const listing = Object.entries(nextFiles).sort(([a], [b]) => a.localeCompare(b, 'en')).map(([rel, row]) => [rel, row.kind, row.size, row.sha256]);
    const rootSha256 = sha256(Buffer.from(JSON.stringify({ id, listing }), 'utf8'));
    const indexSha256 = sha256(Buffer.from(JSON.stringify({ rootSha256, parser: SYMBOL_PARSER, files: Object.entries(nextFiles).map(([rel, row]) => [rel, row.symbols]) }), 'utf8'));
    const state = {
      version: INDEX_VERSION, parser: SYMBOL_PARSER, project: id, root: selected.root,
      access: selected.profile.access, capabilities: selected.profile.capabilities,
      indexedAt: new Date(now()).toISOString(), lastFullHash: forceHash ? now() : old?.lastFullHash || now(),
      rootSha256, indexSha256, complete, symbolCoverageComplete, files: nextFiles,
      diagnostics: { directoriesExcluded: found.excluded.directories, filesExcluded: found.excluded.files,
        oversizedFilesExcluded: found.excluded.oversized, hashBytesThisCall: hashedBytes,
        unreadablePaths: found.errors.slice(0, 100) },
    };
    if (Buffer.byteLength(JSON.stringify(state), 'utf8') > MAX_INDEX_BYTES) throw new Error('Source index exceeds its 64 MiB storage limit');
    atomicJson(statePath(id), state);
    return { selected, state, delta: { hashed, reused, parsed, reusedSymbols, fileCount: Object.keys(nextFiles).length, complete } };
  };
  const resolve = (pathValue) => {
    if (typeof pathValue !== 'string') return null;
      const m = pathValue.match(/^@(mu-season6-reference|kantalibre|brawllibre)(?:\/(.*))?$/i);
    if (!m) return null;
    const id = m[1].toLowerCase();
    const relative = m[2] || '';
    if (relative && !safeRelative(relative)) throw new Error('Invalid source-relative path');
    return { id, relative: relative.replace(/\\/g, '/') };
  };
  const publicSummary = ({ selected, state, delta }) => ({
    project: selected.id, access: selected.profile.access, capabilities: [...selected.profile.capabilities],
    resolved: true, rootSha256: state.rootSha256, indexSha256: state.indexSha256,
    indexedFiles: Object.keys(state.files).length,
    indexedSymbols: Object.values(state.files).reduce((n, f) => n + f.symbols.length, 0),
    complete: state.complete, symbolCoverageComplete: state.symbolCoverageComplete, indexUpdatedAt: state.indexedAt,
    incremental: delta,
    exclusions: state.diagnostics,
  });
  return {
    projects: () => Object.entries(PROJECTS).map(([id, p]) => ({ id, access: p.access, capabilities: [...p.capabilities] })),
    resolve,
    index(id) { return scan(id); },
    list(pathValue, limit = 200) {
      const r = resolve(pathValue); if (!r) return null;
      const result = scan(r.id), prefix = r.relative ? r.relative.replace(/\/$/, '') + '/' : '';
      const paths = Object.keys(result.state.files).filter((x) => x.startsWith(prefix)).slice(0, Math.min(200, limit));
      return { ...publicSummary(result), paths };
    },
    search(pathValue, query, limit = MAX_RESULTS) {
      const r = resolve(pathValue); if (!r) return null;
      if (typeof query !== 'string' || query.length < 1 || query.length > 128) throw new Error('Symbol query must be 1..128 characters');
      const result = scan(r.id), needle = query.toLocaleLowerCase('en-US');
      const matches = [];
      for (const [file, row] of Object.entries(result.state.files)) {
        if (r.relative && !file.toLowerCase().startsWith(r.relative.toLowerCase())) continue;
        for (const symbol of row.symbols) if (symbol.name.toLocaleLowerCase('en-US').includes(needle)) {
          matches.push({ ...symbol, path: file, sha256: row.sha256 });
          if (matches.length >= Math.min(MAX_RESULTS, limit)) break;
        }
        if (matches.length >= Math.min(MAX_RESULTS, limit)) break;
      }
      matches.sort((a, b) => a.name.localeCompare(b.name, 'en') || a.path.localeCompare(b.path, 'en') || a.line - b.line);
      return { ...publicSummary(result), query, matchCount: matches.length, matches };
    },
    read(pathValue) {
      const r = resolve(pathValue); if (!r) return null;
      if (!r.relative) throw new Error('A source-relative file path is required');
      const selected = project(r.id), kind = sourceKind(r.relative);
      if (!kind) throw new Error('Source path is excluded by policy');
      if (BINARY_RESOURCE_EXT.has(path.extname(r.relative).toLowerCase())) throw new Error('Binary resources are indexed by digest; use a format-specific read-only inspector');
      const full = path.resolve(selected.root, ...r.relative.split('/'));
      const relative = path.relative(selected.root, full);
      if (relative.startsWith('..') || path.isAbsolute(relative)) throw new Error('Source path escaped its project');
      let current = selected.root;
      const parts = r.relative.split('/');
      for (let i = 0; i < parts.length; i++) {
        current = path.join(current, parts[i]);
        let st;
        try { st = fs.lstatSync(current); }
        catch (cause) { if (cause?.code === 'ENOENT' && i === parts.length - 1) return null; throw cause; }
        if (st.isSymbolicLink()) throw new Error('Source symlink is not followed');
      }
      const st = fs.statSync(full);
      if (!st.isFile() || st.size > 256 * 1024) throw new Error('Source read exceeds the 256 KiB limit');
      const bytes = fs.readFileSync(full), after = fs.statSync(full);
      if (st.size !== after.size || st.mtimeMs !== after.mtimeMs || bytes.length !== after.size) throw new Error('Source changed while being read');
      const text = bytes.toString('utf8');
      if (text.includes('\ufffd')) throw new Error('Source is not valid UTF-8');
      return { project: r.id, access: selected.profile.access, path: r.relative, sha256: sha256(bytes), text };
    },
    draft(id, relative, operation, content, expectedSha256) {
      const selected = project(id);
      if (!selected.profile.write) throw new Error('This source is read-only');
      if (!safeRelative(relative) || !sourceKind(relative) || BINARY_RESOURCE_EXT.has(path.extname(relative).toLowerCase())) throw new Error('Source path is outside the editable text-source policy');
      if (!['write', 'patch'].includes(operation)) throw new Error('Unsupported draft operation');
      if (typeof content !== 'string' || content.includes('\0') || Buffer.byteLength(content) > 60000) throw new Error('Draft exceeds the 60 KiB limit');
      let parent = selected.root;
      const parts = relative.split('/');
      for (const part of parts.slice(0, -1)) { parent = path.join(parent, part); const st = fs.lstatSync(parent); if (!st.isDirectory() || st.isSymbolicLink()) throw new Error('Editable parent must be an existing real directory'); }
      const target = path.join(parent, parts.at(-1));
      const exists = fs.existsSync(target);
      if (exists && fs.lstatSync(target).isSymbolicLink()) throw new Error('Source symlink is not editable');
      const original = exists ? this.read('@' + id + '/' + relative) : { sha256: 'absent' };
      if (original.sha256 !== expectedSha256) throw new Error('Source changed; reread before editing');
      const ref = 'refs/heads/rea/development';
      const baseRef = getGitRef(selected.root, ref) || getGitRef(selected.root, 'refs/remotes/origin/rea/development') || runGit(selected.root, ['rev-parse', 'origin/main']);
      const drafts = path.join(rootDir, 'drafts', id);
      fs.mkdirSync(drafts, { recursive: true });
      const file = path.join(drafts, sha256(Buffer.from(relative, 'utf8')) + '.json');
      const value = { version: 1, project: id, path: relative, baseSha256: original.sha256, baseRef, text: content, draftSha256: sha256(Buffer.from(content, 'utf8')) };
      atomicJson(file, value);
      return { project: id, path: relative, baseSha256: original.sha256, draftSha256: value.draftSha256, baseRef, storedOutsideProject: true };
    },
    gitStatus(id) {
      const selected = project(id);
      if (!selected.profile.write || !selected.profile.gitRemote) throw new Error('Git operations are disabled for this source');
      const currentBranch = runGit(selected.root, ['branch', '--show-current']);
      return { project: id, remote: selected.profile.gitRemote, branch: selected.profile.gitBranch || null,
        branches: selected.profile.gitBranches || [selected.profile.gitBranch],
        currentBranch,
        branchHeads: Object.fromEntries((selected.profile.gitBranches || [selected.profile.gitBranch]).map((branch) => [branch, getGitRef(selected.root, 'refs/heads/' + branch) || getGitRef(selected.root, 'refs/remotes/origin/' + branch) || runGit(selected.root, ['ls-remote', '--heads', 'origin', branch]).split(/\s+/)[0] || null])),
        currentHead: getGitRef(selected.root, 'refs/heads/' + currentBranch),
        workingTreePreserved: true };
    },
    gitCommit(id, relative, query, expectedSha256) {
      const selected = project(id);
      if (!selected.profile.write) throw new Error('This source is read-only');
      if (!selected.profile.gitBranch) throw new Error('This source requires an explicit authorized target branch');
      if (!safeRelative(relative) || !sourceKind(relative) || BINARY_RESOURCE_EXT.has(path.extname(relative).toLowerCase())) throw new Error('Commit path is outside the source policy');
      const file = path.join(rootDir, 'drafts', id, sha256(Buffer.from(relative, 'utf8')) + '.json');
      const draft = JSON.parse(fs.readFileSync(file, 'utf8'));
      const ref = 'refs/heads/' + selected.profile.gitBranch;
      const localHead = getGitRef(selected.root, ref);
      const current = localHead || getGitRef(selected.root, 'refs/remotes/origin/rea/development') || runGit(selected.root, ['rev-parse', 'origin/main']);
      if (draft.project !== id || draft.path !== relative || draft.baseRef !== current || query !== current || draft.draftSha256 !== expectedSha256) throw new Error('Draft/base changed; reread and recreate the draft');
      const tmpIndex = path.join(rootDir, 'index-' + crypto.randomUUID());
      const env = { GIT_INDEX_FILE: tmpIndex };
      try {
        const blob = runGit(selected.root, ['hash-object', '-w', '--stdin'], draft.text, env);
        runGit(selected.root, ['read-tree', current], undefined, env);
        runGit(selected.root, ['update-index', '--add', '--cacheinfo', '100644', blob, relative], undefined, env);
        const tree = runGit(selected.root, ['write-tree'], undefined, env);
        const changed = runGit(selected.root, ['diff-tree', '--no-commit-id', '--name-only', '-r', current, tree]).split(/\r?\n/).filter(Boolean);
        if (changed.length !== 1 || changed[0] !== relative) throw new Error('Commit would include an unauthorized path');
        const commit = runGit(selected.root, ['commit-tree', tree, '-p', current, '-m', 'Update ' + relative]);
        runGit(selected.root, ['update-ref', ref, commit, localHead || '0'.repeat(40)]);
        fs.unlinkSync(file);
        return { project: id, commit, ref, changed, workingTreePreserved: true };
      } finally { try { fs.rmSync(tmpIndex, { force: true }); fs.rmSync(tmpIndex + '.lock', { force: true }); } catch {} }
    },
    gitSync(id, query) {
      const selected = project(id);
      if (!selected.profile.write || !selected.profile.gitRemote) throw new Error('Git synchronization is disabled');
      const requestedBranch = typeof query === 'object' && query !== null ? query.branch : selected.profile.gitBranch;
      const expectedHead = typeof query === 'object' && query !== null ? query.head : query;
      const authorizedBranches = selected.profile.gitBranches || [selected.profile.gitBranch];
      const branch = requestedBranch || runGit(selected.root, ['branch', '--show-current']);
      if (!authorizedBranches.includes(branch)) throw new Error('Select an authorized source branch');
      const ref = 'refs/heads/' + branch;
      const head = runGit(selected.root, ['rev-parse', ref]);
      if (expectedHead !== head) throw new Error('Git head changed; reread status before synchronizing');
      if (id === 'brawllibre') {
        if (runGit(selected.root, ['branch', '--show-current']) !== branch) throw new Error('Switch to the authorized branch before incoming synchronization');
        if (runGit(selected.root, ['status', '--porcelain', '--untracked-files=all'])) throw new Error('Working tree is not clean; incoming fast-forward refused');
        runGit(selected.root, ['fetch', '--no-tags', 'origin', branch]);
        const remoteHead = getGitRef(selected.root, 'refs/remotes/origin/' + branch);
        if (!remoteHead) throw new Error('Authorized remote branch is unavailable after fetch');
        const counts = runGit(selected.root, ['rev-list', '--left-right', '--count', head + '...' + remoteHead]).split(/\s+/).map(Number);
        if (counts.length !== 2 || counts.some((n) => !Number.isInteger(n))) throw new Error('Unable to determine fast-forward relationship');
        if (counts[0] > 0 && counts[1] > 0) throw new Error('Local and remote branches diverged; no history was changed');
        if (counts[1] > 0) runGit(selected.root, ['merge', '--ff-only', remoteHead]);
        const currentHead = runGit(selected.root, ['rev-parse', 'HEAD']);
        if (currentHead !== remoteHead) throw new Error('Incoming fast-forward verification failed');
        return { project: id, branch, previousHead: head, head: currentHead, ref, pulled: counts[1] > 0,
          fastForward: true, force: false, workingTreeClean: true };
      }
      const base = getGitRef(selected.root, 'refs/remotes/origin/' + branch);
      if (!base) throw new Error('Authorized remote branch is unavailable; fetch it before synchronizing');
      const changes = runGit(selected.root, ['diff', '--name-only', base, head]).split(/\r?\n/).filter(Boolean);
      if (changes.some((p) => !safeRelative(p) || !sourceKind(p) || BINARY_RESOURCE_EXT.has(path.extname(p).toLowerCase()))) throw new Error('Branch contains unapproved changes');
      runGit(selected.root, ['push', '--no-force', 'origin', ref + ':' + ref]);
      const remoteHead = runGit(selected.root, ['ls-remote', '--heads', 'origin', branch]).split(/\s+/)[0];
      if (remoteHead !== head) throw new Error('Git push readback did not match the authorized head');
      return { project: id, branch, head, ref, pushed: true, force: false, changes };
    },
    draftRead(id, relative) {
      if (!Object.hasOwn(PROJECTS, id)) throw new Error('Unknown source project');
      const file = path.join(rootDir, 'drafts', id, sha256(Buffer.from(relative, 'utf8')) + '.json');
      if (!fs.existsSync(file)) return null;
      const draft = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (draft.project !== id || draft.path !== relative) throw new Error('Draft identity mismatch');
      return draft;
    },
    draftRestore(id, relative) {
      const draft = this.draftRead(id, relative);
      if (!draft) return { project: id, path: relative, restored: false };
      fs.unlinkSync(path.join(rootDir, 'drafts', id, sha256(Buffer.from(relative, 'utf8')) + '.json'));
      return { project: id, path: relative, restored: true, workingTreePreserved: true };
    },
    buildPlan(id, relative, operation, expectedSha256) {
      const selected = project(id);
      if (!['kantalibre', 'brawllibre'].includes(id) || !selected.profile.write || !['build', 'test'].includes(operation)) throw new Error('Build/test is not authorized for this source');
      const tasks = id === 'kantalibre' ? KANTA_TASKS : BRAWLLIBRE_TASKS;
      const packageName = (relative || '').replace(/\\/g, '/').replace(new RegExp('^@' + id + '/?'), '').replace(/\/$/, '');
      if (!Object.hasOwn(tasks, packageName) || !Object.hasOwn(tasks[packageName], operation)) throw new Error('Select an allowlisted project package task');
      if (id === 'brawllibre') {
        const taskKind = tasks[packageName][operation];
        const pythonTask = taskKind === 'brawl-local-ci';
        const manifestName = pythonTask ? 'backend-tests.py' : 'package.json';
        const packageRoot = path.join(selected.root, pythonTask ? 'scripts/local-ci' : packageName);
        const manifestPath = path.join(packageRoot, manifestName);
        for (const candidate of [packageRoot, manifestPath]) {
          const st = fs.lstatSync(candidate);
          if (st.isSymbolicLink() || (!candidate.endsWith(manifestName) && !st.isDirectory()) || (candidate.endsWith(manifestName) && !st.isFile())) throw new Error('Build/test path must contain only real files and directories');
        }
        const realPackage = fs.realpathSync.native(packageRoot);
        const relativePackage = path.relative(selected.root, realPackage);
        if (relativePackage.startsWith('..') || path.isAbsolute(relativePackage)) throw new Error('Build/test path escaped its authorized root');
        const stat = fs.statSync(manifestPath);
        if (stat.size > 65536) throw new Error('Task manifest is too large');
        const bytes = fs.readFileSync(manifestPath), digest = sha256(bytes);
        if (digest !== expectedSha256) throw new Error('Task manifest changed; reread before starting the job');
        if (pythonTask) return { project: id, package: packageName, operation, taskKind, manifestName,
          packageJsonSha256: digest, workingDirectory: packageRoot, launcherPath: manifestPath,
          timeoutSeconds: 1800, networkPolicy: 'project-dependencies-install-when-requested', concurrentWorkers: 1 };
        const manifest = JSON.parse(bytes.toString('utf8'));
        const command = manifest.scripts?.build;
        if (typeof command !== 'string' || command.length > 1024) throw new Error('Allowlisted package build script is not present');
        if (/playwright/i.test(command) && !/(?:^|\s)--workers=1(?:\s|$)/i.test(command)) throw new Error('Playwright tasks require --workers=1');
        const lockPath = path.join(packageRoot, 'package-lock.json'), lockStat = fs.lstatSync(lockPath);
        if (!lockStat.isFile() || lockStat.isSymbolicLink() || lockStat.size > 8 * 1024 * 1024) throw new Error('Pinned npm lockfile is unavailable');
        return { project: id, package: packageName, operation, taskKind, script: 'build', command,
          packageJsonSha256: digest, packageLockSha256: sha256(fs.readFileSync(lockPath)),
          workingDirectory: packageRoot, npmArgs: ['run', 'build'], timeoutSeconds: 1800,
          networkPolicy: 'offline-after-pinned-install', concurrentWorkers: 1 };
      }
      const packagePath = path.join(selected.root, packageName, 'package.json');
      let current = selected.root;
      for (const part of [packageName, 'package.json']) {
        current = path.join(current, part);
        const partStat = fs.lstatSync(current);
        if (partStat.isSymbolicLink()) throw new Error('Package task path may not traverse symlinks');
      }
      const realPackage = fs.realpathSync.native(path.join(selected.root, packageName));
      const relativePackage = path.relative(selected.root, realPackage);
      if (relativePackage.startsWith('..') || path.isAbsolute(relativePackage)) throw new Error('Package task escaped its authorized root');
      const stat = fs.statSync(packagePath);
      if (!stat.isFile() || stat.size > 64 * 1024) throw new Error('Package manifest is unavailable or too large');
      const bytes = fs.readFileSync(packagePath), digest = sha256(bytes);
      if (digest !== expectedSha256) throw new Error('Package manifest changed; reread before starting the job');
      const manifest = JSON.parse(bytes.toString('utf8'));
      const script = tasks[packageName][operation];
      const command = manifest.scripts?.[script];
      if (typeof command !== 'string' || command.length > 1024) throw new Error('Allowlisted package script is not present');
      if (/playwright/i.test(command) && !/(?:^|\s)--workers=1(?:\s|$)/i.test(command)) throw new Error('Playwright tasks require --workers=1');
      return { project: id, package: packageName, operation, script, command, packageJsonSha256: digest,
        workingDirectory: path.join(selected.root, packageName), npmArgs: ['run', script], timeoutSeconds: 1800,
        networkPolicy: 'offline-for-npm-install', concurrentPlaywrightWorkers: 1 };
    },
    summary: publicSummary,
  };
}

function runGit(root, args, input, env = {}) {
  const result = require('node:child_process').spawnSync('git', ['-c', 'core.hooksPath=NUL', '-c', 'core.fsmonitor=false', ...args], {
    cwd: root, input, env: { ...process.env, ...env }, encoding: 'utf8', windowsHide: true,
    timeout: 30000, maxBuffer: 2 * 1024 * 1024,
  });
  if (result.status !== 0) throw new Error('Authorized Git operation failed');
  return result.stdout.trim();
}

function getGitRef(root, ref) {
  const rows = runGit(root, ['for-each-ref', '--format=%(refname)%00%(objectname)', ref]);
  const row = rows.split(/\r?\n/).find((x) => x.startsWith(ref + '\0'));
  return row ? row.slice(ref.length + 1) : null;
}

module.exports = { PROJECTS, createSourceCatalog, lexicalSymbols, sourceKind, runGit };
