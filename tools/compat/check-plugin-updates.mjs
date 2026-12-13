// usage: node tools/compat/check-plugin-updates.mjs — compare installed plugin versions with the npm registry (read-only, network)
import { pathToFileURL } from 'node:url';
const semver = (await import(pathToFileURL('C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/semver/index.js').href)).default;

const running = '0.3.0-rc.1';
const targets = [
  ['@goodandready/dsh-plugin-notify', '0.4.10'],
  ['@michengai/dsh-archive-manager', '1.5.3'],
  ['@xiaoso/dsh-tool-plus', '0.3.0'],
  ['dsh-agent-compare', '3.6.1'],
  ['dsh-context', '0.88.0'],
  ['dsh-cost-meter', '1.9.104'],
  ['dsh-deeptutor', '0.4.0'],
  ['dsh-fish-home', '0.1.6'],
  ['dsh-git-bar', '1.5.5'],
  ['dsh-our-free-model', '2.1.0'],
  ['dsh-pet', '0.4.12'],
  ['dsh-plugin-health', '3.3.0'],
  ['dsh-plugin-trim', '0.5.11'],
  ['dsh-tool-search', '0.1.11'],
  ['dsh-union-search', '0.41.2'],
  ['dshmarket', '1.86.1'],
  ['dsh-undo-savepoint', '0.5.3'],
  ['dsh-auto-memory', '1.13.0'],
  ['billion-context', '0.1.219'],
  ['deep-view', '0.1.2'],
  ['@vectorize-io/hindsight-coding-agents', '0.9.1'],
  ['@wxg-prc-cpg/dsh-weknora', '0.1.0'],
];

function reqsOf(v) {
  const out = [];
  const engines = v.engines?.dsh;
  if (engines) out.push(['engines.dsh', engines]);
  const peers = Object.entries(v.peerDependencies || {});
  const dshPeers = peers.filter(([n]) => n.startsWith('@deepseek-ai/dsh') || n.startsWith('@deepseek-ai/cordis'));
  if (!engines && dshPeers.length) out.push(...dshPeers);
  return out;
}

function compatible(v) {
  const reqs = reqsOf(v);
  if (!reqs.length) return true;
  return reqs.every(([, r]) => {
    try {
      const ok = semver.satisfies(running, r, { includePrerelease: true });
      return ok;
    } catch {
      return false;
    }
  });
}

const results = [];
for (const [name, installed] of targets) {
  try {
    const res = await fetch(`https://registry.npmjs.org/${encodeURIComponent(name).replace('%40', '@')}`, {
      headers: { accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const p = await res.json();
    const versions = Object.keys(p.versions || {});
    const candidates = versions
      .filter((v) => semver.valid(v) && semver.gt(v, installed))
      .sort(semver.rcompare);
    const good = candidates.filter((v) => compatible(p.versions[v]));
    const latest = p['dist-tags']?.latest;
    const tagGood = Object.entries(p['dist-tags'] || {})
      .filter(([, v]) => semver.valid(v) && compatible(p.versions[v]))
      .map(([t, v]) => `${t}=${v}`);
    results.push({
      name,
      installed,
      latest,
      latestCompatible: compatible(p.versions[latest]) ? 'YES' : 'no',
      bestCompatible: good.slice(0, 3),
      tagsCompatible: tagGood,
      reqInstalled: JSON.stringify(p.versions[installed] ? reqsOf(p.versions[installed]) : 'n/a'),
      reqLatest: JSON.stringify(latest ? reqsOf(p.versions[latest]) : 'n/a'),
    });
  } catch (e) {
    results.push({ name, installed, error: String(e).slice(0, 120) });
  }
}
for (const r of results) {
  if (r.error) console.log(`${r.name}: ERROR ${r.error}`);
  else console.log(`${r.name}: installed ${r.installed} latest ${r.latest} (compat:${r.latestCompatible}) best=${JSON.stringify(r.bestCompatible)} tags=${r.tagsCompatible.join(',')}`);
}
