// usage: node tools/compat/reg-check.mjs — query a fixed plugin list on npmjs for tags/engines (read-only, network)
const names = ['dsh-pet', 'dshmarket', 'dsh-agent-compare', 'dsh-tool-search', 'dsh-our-free-model', 'dsh-union-search', 'dsh-plugin-health']
for (const n of names) {
  try {
    const r = await fetch(`https://registry.npmjs.org/${encodeURIComponent(n).replace('%40', '@')}`, { headers: { accept: 'application/vnd.npm.install-v1+json' }, signal: AbortSignal.timeout(20000) })
    if (!r.ok) { console.log(n, 'HTTP', r.status); continue }
    const j = await r.json()
    const tags = j['dist-tags'] ?? {}
    const vers = Object.keys(j.versions ?? {})
    const latest = tags.latest
    const meta = j.versions?.[latest] ?? {}
    const eng = meta.engines?.dsh ?? '-'
    const compat = JSON.stringify(meta.dsh?.compatibility?.dsh ?? meta.dsh?.compatibility?.dshReleases ?? null)
    console.log(`${n} latest=${latest} vercount=${vers.length}\n  engines.dsh=${eng}\n  dshCompat=${compat}`)
    if (tags.next || tags.compat || tags.beta) console.log('  tags:', JSON.stringify(tags))
  } catch (e) {
    console.log(n, 'ERR', e.message)
  }
}
