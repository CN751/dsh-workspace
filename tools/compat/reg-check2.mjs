// usage: node tools/compat/reg-check2.mjs — inspect pinned versions of four plugins on npmjs (read-only, network)
const targets = [
  ['dsh-plugin-health', ['4.0.0-beta.3', '4.0.0-beta.2', '4.0.0-beta.1']],
  ['dsh-union-search', ['0.41.5-compat.1', '0.41.5', '0.41.4']],
  ['dshmarket', ['1.88.1']],
  ['dsh-pet', ['0.4.14']],
]
for (const [n, vers] of targets) {
  const r = await fetch(`https://registry.npmjs.org/${encodeURIComponent(n)}`, { headers: { accept: 'application/json' }, signal: AbortSignal.timeout(25000) })
  const j = await r.json()
  const all = Object.keys(j.versions ?? {})
  console.log(`### ${n} (${all.length} versions, last: ${all.slice(-6).join(', ')})`)
  for (const v of vers) {
    const m = j.versions?.[v]
    if (!m) { console.log(`  ${v}: NOT FOUND`); continue }
    const dshPeers = Object.entries(m.peerDependencies ?? {}).filter(([k]) => k.includes('@deepseek-ai/'))
    console.log(`  ${v}: engines.dsh=${m.engines?.dsh ?? '-'} peers=${dshPeers.length}`)
    for (const [k, val] of dshPeers.slice(0, 30)) console.log(`     ${k}: ${String(val).slice(0, 160)}`)
  }
}
