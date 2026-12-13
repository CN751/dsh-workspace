import fs from 'node:fs'

const p = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/@deepseek-ai/dsh-typert-protocol/lib/index.js'
const s = fs.readFileSync(p, 'utf8')
const from = `function provideInvocationAccessor(ctx) {
\tif (Object.hasOwn(ctx.root.reflect.props, "invocation")) return;
\tctx.root.accessor("invocation", { get: () => void 0 });
}`
const to = `function provideInvocationAccessor(ctx) {
\tlet root;
\ttry {
\t\troot = ctx.root;
\t} catch {
\t\troot = void 0;
\t}
\tif (!root || typeof root.reflect !== "object" || !root.reflect.props) return;
\tif (Object.hasOwn(root.reflect.props, "invocation")) return;
\ttry {
\t\troot.accessor("invocation", { get: () => void 0 });
\t} catch {
\t}
}`
if (!s.includes(from)) {
  console.log('anchor not found')
  process.exit(1)
}
fs.writeFileSync(p + '.bak-invocation', s)
fs.writeFileSync(p, s.replace(from, to))
console.log('patched typert-protocol')
