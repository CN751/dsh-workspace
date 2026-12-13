import fs from 'node:fs'

const p = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/@michengai/dsh-archive-manager/lib/index.js'
let s = fs.readFileSync(p, 'utf8')
const from = 'async function apply(ctx, _config) {\n  let disposeSettingsRoutes = () => {\n  };'
const to = `async function apply(ctx, _config) {
  try {
    return await applyInner(ctx, _config);
  } catch (error) {
    try {
      const fs = await import("node:fs");
      fs.appendFileSync("C:/Users/LENOVO/Downloads/DSH/am-error.log", new Date().toISOString() + "\\n" + (error && error.stack ? error.stack : String(error)) + "\\n\\n");
    } catch {
    }
    throw error;
  }
}
async function applyInner(ctx, _config) {
  let disposeSettingsRoutes = () => {
  };`
if (!s.includes(from)) {
  console.log('anchor not found')
  process.exit(1)
}
s = s.replace(from, to)
fs.writeFileSync(p, s)
console.log('instrumented')
