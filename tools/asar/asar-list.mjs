// usage: node tools/asar/asar-list.mjs [pathRegex] — list ASAR entries (read-only)
import fs from 'node:fs'

const asar = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const fd = fs.openSync(asar, 'r')
const buf = Buffer.alloc(16)
fs.readSync(fd, buf, 0, 16, 0)
const headerSize = buf.readUInt32LE(12)
const headerBuf = Buffer.alloc(headerSize)
fs.readSync(fd, headerBuf, 0, headerSize, 16)
const header = JSON.parse(headerBuf.toString('utf8').replace(/\0+$/, ''))
const files = []
function walk(node, path) {
  for (const [name, v] of Object.entries(node.files || {})) {
    const p = path + '/' + name
    if (v.files) walk(v, p)
    else files.push({ path: p, size: v.size, offset: Number(v.offset) })
  }
}
walk(header, '')
const filter = process.argv[2] ? new RegExp(process.argv[2]) : null
for (const f of files) if (!filter || filter.test(f.path)) console.log(f.path, Number.isFinite(f.size) ? f.size : 'unpacked')
