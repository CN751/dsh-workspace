// usage: node tools/asar/asar-find.mjs [needle] — find matching lines; default needle "cannot get property"
import fs from 'node:fs';

const asarPath = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar';
const needle = process.argv[2] ?? 'cannot get property';
const fd = fs.openSync(asarPath, 'r');
const sizeBuf = Buffer.alloc(8);
fs.readSync(fd, sizeBuf, 0, 8, 0);
const headerSize = sizeBuf.readUInt32LE(4);
const header = Buffer.alloc(headerSize);
fs.readSync(fd, header, 0, headerSize, 8);
const json = JSON.parse(header.toString('utf8').replace(/\u0000+$/, ''));
const base = 8 + headerSize;

const hits = [];
function walk(node, prefix) {
  if (node.files) {
    for (const [name, child] of Object.entries(node.files)) walk(child, prefix + '/' + name);
    return;
  }
  if (node.size === undefined || node.size > 4_000_000) return;
  const buf = Buffer.alloc(node.size);
  fs.readSync(fd, buf, 0, node.size, base + Number(node.offset));
  const text = buf.toString('utf8');
  let idx = text.indexOf(needle);
  while (idx >= 0) {
    hits.push({ file: prefix, line: text.slice(0, idx).split('\n').length, snippet: text.slice(Math.max(0, idx - 260), idx + 260).replace(/\n/g, ' ') });
    idx = text.indexOf(needle, idx + 1);
    if (hits.length > 40) return;
  }
}
walk(json, '');
fs.closeSync(fd);
console.log('hits', hits.length);
for (const h of hits) console.log(`${h.file}:${h.line}\n  ${h.snippet}\n`);
