/**
 * Attribute tool names to the plugin that declares them.
 *
 * The session log only records tool names, and the tool registry exposes no
 * owner, so attribution is derived from the installed profile:
 *  - `mcp__<server>__...` tools belong to that MCP server;
 *  - a tool whose definition literal (`name:` + `description:` + `parameters:`
 *    or `output:`) appears in exactly one installed bundle belongs to it;
 *  - `host` when the definition ships inside DSH itself, else `unknown`.
 *
 * The scan is cached for `SCAN_TTL_MS` because it reads every installed bundle.
 */

import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import { basename, dirname, join } from 'node:path'

const SCAN_TTL_MS = 10 * 60 * 1000
const MAX_FILE_BYTES = 2 * 1024 * 1024
const MAX_BUNDLE_BYTES = 8 * 1024 * 1024
const SKIP_DIRS = new Set(['node_modules', 'test', 'tests', 'docs', 'dist-test', '.git'])
const SKIP_FILE = /(?:^|[._-])(?:test|tests|spec|verify)(?:[._-]|$)/i

let cache = null
let cacheAt = 0

/** Locate the profile that installed this plugin. */
export function findProfileDir() {
  const override = process.env.DSH_TOOL_TELEMETRY_PROFILE
  if (override) return override
  const root = join(homedir(), '.dsh', 'profiles')
  if (!existsSync(root)) return null
  let names
  try {
    names = readdirSync(root)
  } catch {
    return null
  }
  let fallback = null
  for (const name of names) {
    const dir = join(root, name)
    try {
      if (!statSync(dir).isDirectory()) continue
      const pkg = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8'))
      const bundles = pkg && pkg.dsh && pkg.dsh.profile && pkg.dsh.profile.bundles
      if (!Array.isArray(bundles)) continue
      if (bundles.includes('dsh-tool-telemetry')) return dir
      fallback = fallback ?? dir
    } catch {
      continue
    }
  }
  return fallback
}

export function readBundles(profileDir) {
  try {
    const pkg = JSON.parse(readFileSync(join(profileDir, 'package.json'), 'utf8'))
    const bundles = pkg && pkg.dsh && pkg.dsh.profile && pkg.dsh.profile.bundles
    return Array.isArray(bundles) ? bundles.filter((name) => typeof name === 'string') : []
  } catch {
    return []
  }
}

function collectFiles(dir, out, depth = 0) {
  if (depth > 4 || out.length > 400) return
  let entries
  try {
    entries = readdirSync(dir, { withFileTypes: true })
  } catch {
    return
  }
  for (const entry of entries) {
    if (SKIP_DIRS.has(entry.name)) continue
    const full = join(dir, entry.name)
    if (entry.isDirectory()) {
      collectFiles(full, out, depth + 1)
      continue
    }
    if (SKIP_FILE.test(entry.name)) continue
    if (!/\.(?:mjs|cjs|js)$/i.test(entry.name)) continue
    try {
      const stat = statSync(full)
      if (stat.size > 0 && stat.size <= MAX_FILE_BYTES) out.push(full)
    } catch {
      // Unreadable file: keep scanning.
    }
  }
}

/**
 * Tool names declared by one bundle: a `name:` literal followed by a
 * description, a parameters/inputSchema field and an execution surface.
 */
/** Tool names declared inside one source text. */
function extractToolNames(text) {
  const found = new Set()
  if (!text.includes('description')) return found
  for (const match of text.matchAll(/name\s*:\s*['"]([a-z][a-z0-9_.-]{2,})['"]\s*,/g)) {
    const start = match.index
    if (!/description\s*:/.test(text.slice(start, start + 500))) continue
    if (!/(?:parameters|inputSchema|schema)\s*:/.test(text.slice(start, start + 1300))) continue
    if (!/(?:async\s+)?execute\s*\(|execute\s*:|output\s*:/.test(text.slice(start, start + 7000))) continue
    found.add(match[1])
  }
  return found
}

function scanBundle(dir) {
  const files = []
  collectFiles(dir, files)
  const found = new Map()
  let budget = MAX_BUNDLE_BYTES
  for (const file of files) {
    if (budget <= 0) break
    let text
    try {
      text = readFileSync(file, 'utf8')
    } catch {
      continue
    }
    budget -= text.length
    for (const name of extractToolNames(text)) if (!found.has(name)) found.set(name, basename(file))
  }
  return found
}

/** Build (or reuse) the tool → declaring bundle map for a profile. */
export function buildAttribution(profileDir, { fresh = false } = {}) {
  const now = Date.now()
  if (!fresh && cache && now - cacheAt < SCAN_TTL_MS) return cache
  const bundles = readBundles(profileDir)
  const tools = new Map()
  const owners = new Map()
  let scanned = 0
  for (const bundle of bundles) {
    const dir = join(profileDir, 'node_modules', bundle)
    if (!existsSync(dir)) continue
    let found
    try {
      found = scanBundle(dir)
    } catch {
      continue
    }
    scanned += 1
    for (const [tool, file] of found) {
      if (!owners.has(tool)) owners.set(tool, [])
      owners.get(tool).push({ bundle, file })
    }
  }
  for (const [tool, entries] of owners) {
    if (entries.length === 1) tools.set(tool, entries[0])
    else tools.set(tool, { bundle: entries.map((entry) => entry.bundle).join(' / '), file: entries[0].file, ambiguous: true })
  }
  cache = { tools, bundles: bundles.length, scanned, ambiguous: [...tools.values()].filter((entry) => entry.ambiguous).length }
  cacheAt = now
  return cache
}

/** MCP tools carry their server in the name: `mcp__github__list_issues`. */
export function mcpServerOf(toolName) {
  const match = /^mcp__([a-zA-Z0-9_-]+?)__/.exec(String(toolName))
  return match ? match[1] : null
}

/** Owner label for one tool name: bundle name, `mcp:<server>`, host or unknown. */
export function ownerOf(toolName, attribution) {
  const server = mcpServerOf(toolName)
  if (server) return 'mcp:' + server
  const entry = attribution && attribution.tools.get(toolName)
  return entry ? entry.bundle : 'unknown'
}

/** Candidate locations of the host bundle inside an installed DSH. */
function asarPath() {
  const override = process.env.DSH_TOOL_TELEMETRY_ASAR
  if (override) return override
  const candidates = []
  if (process.resourcesPath) candidates.push(join(process.resourcesPath, 'app.asar'))
  candidates.push(join(dirname(process.execPath), 'resources', 'app.asar'))
  for (const candidate of candidates) {
    try {
      if (existsSync(candidate)) return candidate
    } catch {
      // keep looking
    }
  }
  return null
}

function walkAsar(node, prefix, out) {
  for (const [name, entry] of Object.entries((node && node.files) || {})) {
    const path = prefix + '/' + name
    if (entry && entry.files) walkAsar(entry, path, out)
    else if (entry && Number.isFinite(Number(entry.size))) out.push({ path, size: Number(entry.size), offset: Number(entry.offset) })
  }
}

function bundleDefinesSnippet(profileDir, bundles, snippet) {
  for (const bundle of bundles) {
    const dir = join(profileDir, 'node_modules', bundle)
    if (!existsSync(dir)) continue
    const files = []
    collectFiles(dir, files)
    for (const file of files) {
      let text
      try {
        text = readFileSync(file, 'utf8')
      } catch {
        continue
      }
      if (text.includes(snippet)) return bundle
    }
  }
  return null
}

async function readAsarBuffer(path) {
  try {
    // Electron patches node:fs so the .asar path resolves as a virtual folder;
    // original-fs reads the archive file itself.
    const original = await import('original-fs')
    if (original && typeof original.readFileSync === 'function') return original.readFileSync(path)
  } catch {
    // Not running inside Electron: fall back to the regular fs.
  }
  return readFileSync(path)
}

const HOST_LIB_FILE = /^\/dsh\/node_modules\/@deepseek-ai\/[^/]+\/(?:lib|dist)\//
const HOST_TOOL_PACKAGE = /^\/dsh\/node_modules\/@deepseek-ai\/dsh-[^/]*(?:tool|ptc|registry|runner)[^/]*\/(?:lib|dist)\//i
const SCRIPT_FILE = /\.(?:mjs|cjs|js)$/i

function listAsarFiles(header) {
  const files = []
  walkAsar(header, '', files)
  return files
}

/** Opens app.asar once per resolution pass; null when unavailable. */
async function openAsar() {
  const path = asarPath()
  if (!path) return null
  try {
    const buf = await readAsarBuffer(path)
    const jsonLength = buf.readUInt32LE(12)
    const header = JSON.parse(buf.slice(16, 16 + jsonLength).toString('utf8'))
    return { buf, files: listAsarFiles(header), dataStart: 8 + buf.readUInt32LE(4) }
  } catch {
    return null
  }
}

let hostNames = null

/** Tool names declared by host bundles inside app.asar (cached per process). */
async function hostToolNames(archive) {
  if (hostNames) return hostNames
  const found = new Set()
  const source = archive || (await openAsar())
  if (source) {
    let budget = 80 * 1024 * 1024
    for (const file of source.files) {
      if (budget <= 0) break
      if (!HOST_LIB_FILE.test(file.path)) continue
      if (!SCRIPT_FILE.test(file.path) || file.size <= 0 || file.size > 1.5 * 1024 * 1024) continue
      budget -= file.size
      const text = source.buf.slice(source.dataStart + file.offset, source.dataStart + file.offset + file.size).toString('utf8')
      for (const name of extractToolNames(text)) found.add(name)
    }
  }
  hostNames = found
  return found
}

/** Which description fingerprints ship inside the host bundle. */
async function hostSnippetSet(archive, snippets) {
  const found = new Set()
  if (!archive || !snippets.length) return found
  const needles = snippets.map((snippet) => [snippet, Buffer.from(snippet, 'utf8')])
  for (const file of archive.files) {
    if (!SCRIPT_FILE.test(file.path) || file.size <= 0 || file.size > 1.5 * 1024 * 1024) continue
    const text = archive.buf.slice(archive.dataStart + file.offset, archive.dataStart + file.offset + file.size).toString('utf8')
    for (const [snippet, needle] of needles) if (text.includes(needle)) found.add(snippet)
  }
  return found
}

/** Computed tool names (e.g. run_code) surface as quoted literals in host tool packages. */
async function hostQuotedSet(archive, names) {
  const found = new Set()
  if (!archive || !names.length) return found
  const patterns = names.map((name) => [name, new RegExp('["\']' + name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '["\']')])
  for (const file of archive.files) {
    if (!HOST_TOOL_PACKAGE.test(file.path) || !SCRIPT_FILE.test(file.path)) continue
    if (file.size <= 0 || file.size > 2 * 1024 * 1024) continue
    const text = archive.buf.slice(archive.dataStart + file.offset, archive.dataStart + file.offset + file.size).toString('utf8')
    for (const [name, pattern] of patterns) if (pattern.test(text)) found.add(name)
  }
  return found
}

function liveDefinition(ctx, exec, name) {
  try {
    if (!ctx || !ctx.tools) return null
    if (typeof ctx.tools.get === 'function') {
      const definition = ctx.tools.get(name)
      if (definition) return definition
    }
    if (typeof ctx.tools.getAll === 'function') {
      const list = exec && exec.agent ? ctx.tools.getAll(exec.agent) : ctx.tools.getAll()
      if (list && typeof list.then !== 'function' && typeof list[Symbol.iterator] === 'function') {
        for (const definition of list) if (definition && definition.name === name) return definition
      }
    }
  } catch {
    // Definition lookup is best effort.
  }
  return null
}

const dynamicOwners = new Map()

/**
 * Resolve an owner for every observed tool name.
 * Fast paths (MCP prefix, static bundle declaration) come first; names that
 * stay unresolved are matched against their live definition text so tools
 * registered dynamically (constant names, composed descriptions) still land on
 * the right bundle, or on `host` when the text ships inside DSH.
 *
 * @param {object} ctx Cordis context (uses ctx.tools.get / getAll)
 * @param {object} exec tool execution context (agent gives the tool scope)
 * @param {string[]} names observed tool names
 * @param {{tools: Map<string, object>}} attribution
 * @returns {Promise<Map<string, string>>} name → owner label
 */
export async function resolveOwners(ctx, exec, names, attribution, { fresh = false } = {}) {
  if (fresh) {
    dynamicOwners.clear()
    hostNames = null
  }
  const owners = new Map()
  const pending = []
  for (const name of names) {
    const server = mcpServerOf(name)
    if (server) {
      owners.set(name, 'mcp:' + server)
      continue
    }
    const entry = attribution && attribution.tools ? attribution.tools.get(name) : null
    if (entry && !entry.ambiguous) {
      owners.set(name, entry.bundle)
      continue
    }
    pending.push(name)
  }
  if (!pending.length) return owners
  const profileDir = process.env.DSH_TOOL_TELEMETRY_NO_DYNAMIC === '1' ? null : findProfileDir()
  const bundles = profileDir ? readBundles(profileDir) : []
  const snippets = new Map()
  const rest = []
  for (const name of pending) {
    if (dynamicOwners.has(name)) {
      owners.set(name, dynamicOwners.get(name))
      continue
    }
    const definition = liveDefinition(ctx, exec, name)
    const flat = definition && typeof definition.description === 'string' ? definition.description.replace(/\s+/g, ' ').trim() : ''
    const snippet = flat.length >= 24 ? flat.slice(0, 48) : null
    if (snippet) snippets.set(name, snippet)
    const bundle = snippet && profileDir ? bundleDefinesSnippet(profileDir, bundles, snippet) : null
    if (bundle) {
      owners.set(name, bundle)
      dynamicOwners.set(name, bundle)
      continue
    }
    rest.push(name)
  }
  if (!rest.length) return owners
  const archive = await openAsar()
  const hostSnippets = await hostSnippetSet(archive, [...new Set(snippets.values())])
  const remaining = []
  for (const name of rest) {
    const snippet = snippets.get(name)
    if (snippet && hostSnippets.has(snippet)) {
      owners.set(name, 'host')
      dynamicOwners.set(name, 'host')
      continue
    }
    remaining.push(name)
  }
  if (!remaining.length) return owners
  const known = await hostToolNames(archive)
  const unresolved = []
  for (const name of remaining) {
    if (known.has(name)) {
      owners.set(name, 'host')
      dynamicOwners.set(name, 'host')
    } else {
      unresolved.push(name)
    }
  }
  if (unresolved.length) {
    const quoted = await hostQuotedSet(archive, unresolved)
    for (const name of unresolved) {
      const owner = quoted.has(name) ? 'host' : 'unknown'
      owners.set(name, owner)
      dynamicOwners.set(name, owner)
    }
  }
  return owners
}

export function attributeRows(tools, owners) {
  const grouped = new Map()
  for (const tool of tools) {
    const owner = owners.get(tool.name) ?? 'unknown'
    const row = grouped.get(owner) ?? { owner, calls: 0, errors: 0, out: 0, args: 0, tools: [] }
    row.calls += tool.calls ?? 0
    row.errors += tool.errors ?? 0
    row.out += tool.totalChars ?? tool.resultChars ?? 0
    row.args += tool.argsChars ?? 0
    row.tools.push(tool.name)
    grouped.set(owner, row)
  }
  const rows = [...grouped.values()].sort((a, b) => b.out - a.out || b.calls - a.calls)
  const totalOut = rows.reduce((sum, row) => sum + row.out, 0)
  const totalCalls = rows.reduce((sum, row) => sum + row.calls, 0)
  for (const row of rows) {
    row.share = totalOut > 0 ? row.out / totalOut : 0
    row.callShare = totalCalls > 0 ? row.calls / totalCalls : 0
    row.avgOut = row.calls > 0 ? row.out / row.calls : 0
  }
  return { rows, totalOut, totalCalls }
}
