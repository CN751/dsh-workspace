// usage: node tools/compat/check-specific.mjs <pkg[@version]...> — check engines/peer compatibility (read-only, network)
import { pathToFileURL } from 'node:url'
const semver = (await import(pathToFileURL('C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/semver/index.js').href)).default

const DSH = '0.3.0-rc.1'
const PREFIXES = ['@deepseek-ai/dsh', '@deepseek-ai/cordis', 'cordis', '@cordisjs/']
const targets = process.argv.slice(2)

function reqs(m) {
  const list = []
  const eng = m.engines
  if (eng && typeof eng.dsh === 'string' && eng.dsh.trim()) list.push([`engines.dsh`, eng.dsh])
  for (const [k, v] of Object.entries(m.peerDependencies || {})) {
    if (PREFIXES.some((p) => k.startsWith(p))) list.push([`peer ${k}`, v])
  }
  return list
}

async function fetchPack(name) {
  const res = await fetch(`https://registry.npmjs.org/${name}`, { headers: { accept: 'application/json' } })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

for (const spec of targets) {
  const at = spec.lastIndexOf('@')
  const name = at > 0 ? spec.slice(0, at) : spec
  const version = at > 0 ? spec.slice(at + 1) : (await fetchPack(name))['dist-tags'].latest
  try {
    const pack = await fetchPack(name)
    const m = pack.versions[version]
    if (!m) { console.log(`${name}@${version}: version not in registry`); continue }
    const list = reqs(m)
    const bad = list.filter(([, r]) => !semver.satisfies(DSH, r, { includePrerelease: true }))
    console.log(`${name}@${m.version || version} ${bad.length === 0 ? 'COMPAT' : 'INCOMPAT'} :: ${list.map(([k, v]) => `${k}=${v}`).join(' | ') || '(no dsh requirements)'}`)
    console.log(`   published=${pack.time?.[version] || '?'} deprecated=${m.deprecated || 'no'}`)
  } catch (e) {
    console.log(`${spec}: ERROR ${e.message}`)
  }
}
