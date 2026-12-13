// usage: node tools/compat/widen-req.mjs <pkg...> — MUTATES profile node_modules manifests; writes backups under archive/evidence/ext/
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const req = createRequire('C:/Users/LENOVO/.dsh/profiles/desktop/package.json')
const semver = req('semver')
const HOST = '0.3.0-rc.1'
const root = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules'

const names = process.argv.slice(2)
for (const name of names) {
  const dir = path.join(root, name)
  const pj = path.join(dir, 'package.json')
  const before = fs.readFileSync(pj, 'utf8')
  const j = JSON.parse(before)
  const changes = []
  const widen = (obj) => {
    for (const [k, v] of Object.entries(obj || {})) {
      if (!k.startsWith('@deepseek-ai/') && k !== 'cordis' && k !== '@deepseek-ai/cordis') continue
      if (typeof v !== 'string' || v.includes('*') || v === 'latest') continue
      let ok = false
      try { ok = semver.satisfies(HOST, v, { includePrerelease: true }) } catch { ok = true }
      if (!ok) {
        const nv = v.includes('0.3.0-rc.1') ? v : `${v} || 0.3.0-rc.1`
        obj[k] = nv
        changes.push(`${k}: ${v} -> ${nv}`)
      }
    }
  }
  widen(j.dependencies)
  widen(j.peerDependencies)
  widen(j.optionalDependencies)
  if (j.engines?.dsh) {
    const e = j.engines.dsh
    let ok = false
    try { ok = semver.satisfies(HOST, e, { includePrerelease: true }) } catch { ok = true }
    if (!ok) {
      const ne = `${e} || 0.3.0-rc.1`
      j.engines.dsh = ne
      changes.push(`engines.dsh: ${e} -> ${ne}`)
    }
  }
  // bump patch to bust caches
  const parts = String(j.version).split('.')
  parts[2] = String(Number(parts[2] || 0) + 1)
  const oldVersion = j.version
  j.version = parts.join('.')
  changes.push(`version: ${oldVersion} -> ${j.version}`)
  fs.writeFileSync(pj, JSON.stringify(j, null, 2) + '\n')
  console.log(`## ${name}@${oldVersion}\n` + changes.join('\n'))
  fs.writeFileSync(`C:/Users/LENOVO/Downloads/DSH/archive/evidence/ext/widen-${name.replace(/[@/]/g, '_')}.json`, before)
}
