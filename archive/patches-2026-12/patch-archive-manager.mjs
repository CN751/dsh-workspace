import fs from 'node:fs'
import path from 'node:path'

const d = 'C:/Users/LENOVO/.dsh/profiles/desktop/node_modules/@michengai/dsh-archive-manager/lib'
const helper = `function persistenceRootOf(persistence) {
  try {
    const direct = persistence.root;
    if (typeof direct === "string") return direct;
  } catch {
  }
  try {
    const configured = persistence.config?.root;
    return typeof configured === "string" ? configured : void 0;
  } catch {
    return void 0;
  }
}
`

function patch(file, steps) {
  const p = path.join(d, file)
  let s = fs.readFileSync(p, 'utf8')
  const before = s
  for (const [from, to] of steps) {
    if (!s.includes(from)) {
      console.log(`[skip] ${file}: pattern not found -> ${from.slice(0, 60)}`)
      continue
    }
    s = s.split(from).join(to)
  }
  if (s !== before) {
    fs.writeFileSync(p + '.bak-persistroot', before)
    fs.writeFileSync(p, s)
    console.log(`[patched] ${file}`)
  } else {
    console.log(`[unchanged] ${file}`)
  }
}

patch('workspace.js', [
  ['import { symbols } from "@deepseek-ai/cordis";\n', 'import { symbols } from "@deepseek-ai/cordis";\n' + helper],
  ['const root = persistence.root ?? persistence.config?.root;', 'const root = persistenceRootOf(persistence);'],
  [
    'if (spill === void 0 || typeof spill.root !== "string") return;\n      await rm(sessionDir(spill.root, sessionId), {',
    'let spillRoot;\n      try {\n        spillRoot = spill === void 0 ? void 0 : spill.root;\n      } catch {\n        spillRoot = void 0;\n      }\n      if (typeof spillRoot !== "string") return;\n      await rm(sessionDir(spillRoot, sessionId), {',
  ],
])

patch('session-move.js', [
  ['import { withReleasedSession } from "./session-lifecycle.js";\n', 'import { withReleasedSession } from "./session-lifecycle.js";\n' + helper],
  ['const persistenceRoot = persistence.root ?? persistence.config?.root;', 'const persistenceRoot = persistenceRootOf(persistence);'],
])
