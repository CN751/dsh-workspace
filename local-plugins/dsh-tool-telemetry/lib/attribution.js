/**
 * Attribute tool names to the plugin that declares them.
 *
 * The session log only records tool names, and the tool registry exposes no
 * owner, so attribution is derived from the installed profile:
 *  - `mcp__<server>__...` tools belong to that MCP server;
 *  - a tool whose definition literal (`name:` + `description:` + `parameters:`
 *    or `output:`) appears in exactly one installed bundle belongs to it;
 *  - everything else is `core` (host-provided or unresolved).
 *
 * The scan is cached for `SCAN_TTL_MS` because it reads every installed bundle.
 */

import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import { basename, join } from 'node:path'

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
    if (!text.includes('description')) continue
    for (const match of text.matchAll(/name\s*:\s*['"]([a-z][a-z0-9_.-]{2,})['"]\s*,/g)) {
      const start = match.index
      if (!/description\s*:/.test(text.slice(start, start + 500))) continue
      if (!/(?:parameters|inputSchema|schema)\s*:/.test(text.slice(start, start + 1300))) continue
      if (!/(?:async\s+)?execute\s*\(|execute\s*:|output\s*:/.test(text.slice(start, start + 7000))) continue
      if (!found.has(match[1])) found.set(match[1], basename(file))
    }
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

/** Owner label for one tool name: bundle name, `mcp:<server>`, or `core`. */
export function ownerOf(toolName, attribution) {
  const server = mcpServerOf(toolName)
  if (server) return 'mcp:' + server
  const entry = attribution && attribution.tools.get(toolName)
  return entry ? entry.bundle : 'core'
}

/**
 * Fold per-tool rows into per-owner rows.
 * @param {Array<{name: string, calls: number, errors: number, resultChars: number, argsChars: number}>} tools
 * @param {{tools: Map<string, object>, bundles: number, scanned: number}} attribution
 */
export function attributeRows(tools, attribution) {
  const owners = new Map()
  for (const tool of tools) {
    const owner = ownerOf(tool.name, attribution)
    const row = owners.get(owner) ?? { owner, calls: 0, errors: 0, out: 0, args: 0, tools: [] }
    row.calls += tool.calls ?? 0
    row.errors += tool.errors ?? 0
    row.out += tool.totalChars ?? tool.resultChars ?? 0
    row.args += tool.argsChars ?? 0
    row.tools.push(tool.name)
    owners.set(owner, row)
  }
  const rows = [...owners.values()].sort((a, b) => b.out - a.out || b.calls - a.calls)
  const totalOut = rows.reduce((sum, row) => sum + row.out, 0)
  const totalCalls = rows.reduce((sum, row) => sum + row.calls, 0)
  for (const row of rows) {
    row.share = totalOut > 0 ? row.out / totalOut : 0
    row.callShare = totalCalls > 0 ? row.calls / totalCalls : 0
    row.avgOut = row.calls > 0 ? row.out / row.calls : 0
  }
  return { rows, totalOut, totalCalls }
}
