import fs from 'node:fs'
import path from 'node:path'

const d = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/@michengai/dsh-archive-manager/lib'
const hits = []
for (const f of fs.readdirSync(d).filter((x) => x.endsWith('.js'))) {
  const s = fs.readFileSync(path.join(d, f), 'utf8')
  const re = /\b(?:ctx|context|scope|owner|this\.ctx)\s*\.\s*([A-Za-z_$][\w$]*)/g
  let m
  while ((m = re.exec(s))) {
    hits.push(`${f}:${s.slice(0, m.index).split('\n').length}  ${m[0]}`)
  }
}
const counts = new Map()
for (const h of hits) {
  const prop = h.split(/.\./).pop().trim()
  counts.set(prop, (counts.get(prop) ?? 0) + 1)
}
console.log([...counts.entries()].sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k}(${v})`).join(' '))
