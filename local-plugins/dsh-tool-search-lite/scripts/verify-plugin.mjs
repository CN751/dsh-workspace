/**
 * Smoke test for the plugin adapter: it registers `search_tools` against a fake
 * Cordis context and exercises list / match / detail calls without a DSH runtime.
 *
 * Run: node scripts/verify-plugin.mjs
 */
import assert from 'node:assert/strict'
import { apply, inject } from '../index.js'

const catalog = [
  { name: 'live2d', description: 'Control the desktop Live2D character.', parameters: { kind: { type: 'string' } } },
  { name: 'web_search', description: 'Search the web.', parameters: { queries: { type: 'array' } } },
  { name: 'read_file', description: 'Read a file.', parameters: { type: 'object', properties: { path: { type: 'string' } } } },
]

assert.deepEqual(inject, ['tools'])

let registered
const ctx = {
  tools: { getAll: () => catalog, register: tool => { registered = tool } },
  logger: { debug: () => {} },
}

await apply(ctx, { defineTool: spec => spec })

assert.equal(registered?.name, 'search_tools', 'search_tools was not registered')
assert.deepEqual(Object.keys(registered.parameters), ['query', 'limit', 'detail'])
assert.equal(registered.output.schema.type, 'string')

const matched = await registered.execute({ query: 'live2d' }, { agent: {} })
assert.match(matched, /^Matched 1 of 3 tools for "live2d"\./)
assert.match(matched, /- live2d\(kind\)/)

const all = await registered.execute({}, { agent: {} })
assert.match(all, /^All 3 tools:/)

const detailed = await registered.execute({ query: 'file', detail: true }, { agent: {} })
assert.match(detailed, /^Matched 1 of 3 tools for "file"\./)
assert.match(detailed, /## read_file/)

console.log('verify-plugin: ok (search_tools registered; list/match/detail calls passed)')
