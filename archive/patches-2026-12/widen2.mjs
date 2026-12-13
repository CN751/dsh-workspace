// usage: node tools/compat/widen2.mjs <pkg...> — MUTATES profile node_modules manifests (version ranges only)
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const req = createRequire('C:/Users/LENOVO/.dsh/profiles/desktop/package.json')
const semver = req('semver')
const HOST = '0.3.0-rc.1'
const root = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules'

for (const name of process.argv.slice(2)) {
  const pj = path.join(root, name, 'package.json')
  const j = JSON.parse(fs.readFileSync(pj, 'utf8'))
  let changed = 0
  for (const sec of ['dependencies', 'peerDependencies', 'optionalDependencies']) {
    const o = j[sec] || {}
    for (const [k, v] of Object.entries(o)) {
      if (!k.startsWith('@deepseek-ai/dsh-')) continue
      if (typeof v !== 'string' || v.includes('0.3.0-rc.1')) continue
      let ok = true
      try { ok = semver.satisfies(HOST, v, { includePrerelease: true }) } catch {}
      if (!ok) { o[k] = `${v} || 0.3.0-rc.1`; changed++ }
    }
  }
  if (j.engines?.dsh && !j.engines.dsh.includes('0.3.0-rc.1')) {
    let ok = true
    try { ok = semver.satisfies(HOST, j.engines.dsh, { includePrerelease: true }) } catch {}
    if (!ok) { j.engines.dsh = `${j.engines.dsh} || 0.3.0-rc.1`; changed++ }
  }
  fs.writeFileSync(pj, JSON.stringify(j, null, 2) + '\n')
  console.log(`${name}: ${changed} requirement(s) widened`)
}
