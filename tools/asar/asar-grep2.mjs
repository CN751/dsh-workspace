// usage: node tools/asar/asar-grep2.mjs <needle> [max=10] [context=240] — raw byte scan (read-only)
import fs from 'node:fs'

const path = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const needle = process.argv[2]
const max = Number(process.argv[3] || 10)
const ctxLen = Number(process.argv[4] || 240)
const buf = fs.readFileSync(path)
const n = Buffer.from(needle, 'utf8')
let idx = 0
let count = 0
while (count < max) {
  const i = buf.indexOf(n, idx)
  if (i < 0) break
  const start = Math.max(0, i - ctxLen)
  const end = Math.min(buf.length, i + n.length + ctxLen)
  console.log(`--- @${i}\n` + buf.subarray(start, end).toString('latin1').replace(/[^\x09\x0a\x0d\x20-\x7e]/g, '.'))
  idx = i + n.length
  count++
}
console.log(`total shown ${count}`)
