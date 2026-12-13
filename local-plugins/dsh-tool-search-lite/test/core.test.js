import test from 'node:test'
import assert from 'node:assert/strict'
import {
  DEFAULT_LIMIT,
  MAX_LIMIT,
  MAX_DESCRIPTION,
  MAX_DETAIL_DESCRIPTION,
  parameterNames,
  parameterEntry,
  scoreToken,
  rankTools,
  clampLimit,
  summarize,
  describe,
  searchReport,
} from '../lib/core.js'

const shorthand = {
  name: 'web_search',
  description: 'Search the web for current information.',
  parameters: {
    queries: { type: 'array', description: 'Search queries' },
    maxResults: { type: 'number' },
  },
}

const schemaForm = {
  name: 'read_file',
  description: 'Read a file from disk.',
  parameters: {
    type: 'object',
    properties: {
      path: { type: 'string', description: 'File path' },
      limit: { type: 'number' },
    },
    required: ['path'],
  },
}

const bare = { name: 'now', description: 'Current time' }
const catalog = [shorthand, schemaForm, bare]

test('parameterNames reads shorthand and JSON Schema forms', () => {
  assert.deepEqual(parameterNames(shorthand), ['queries', 'maxResults'])
  assert.deepEqual(parameterNames(schemaForm), ['path', 'limit'])
  assert.deepEqual(parameterNames(bare), [])
})

test('parameterEntry distinguishes shorthand from JSON Schema properties', () => {
  assert.deepEqual(parameterEntry(shorthand, 'queries'), { type: 'array', description: 'Search queries' })
  assert.deepEqual(parameterEntry(schemaForm, 'path'), { type: 'string', description: 'File path' })
  assert.deepEqual(parameterEntry(bare, 'missing'), {})
})

test('scoreToken prefers exact name, then prefix, substring, description, parameters', () => {
  assert.equal(scoreToken(shorthand, 'web_search'), 100)
  assert.equal(scoreToken(shorthand, 'web'), 80)
  assert.equal(scoreToken(shorthand, 'search'), 60)
  assert.equal(scoreToken(shorthand, 'current'), 40)
  assert.equal(scoreToken(shorthand, 'queries'), 20)
  assert.equal(scoreToken(shorthand, 'zzz'), 0)
})

test('rankTools combines tokens with AND and drops partial matches', () => {
  const web = rankTools(catalog, 'web current')
  assert.deepEqual(web.map(entry => entry.tool.name), ['web_search'])
  assert.equal(web[0].score, 120)
  assert.deepEqual(rankTools(catalog, 'web path'), [])
})

test('rankTools orders exact name above prefix above substring', () => {
  const tools = [
    { name: 'research', description: '' },
    { name: 'search_tools', description: '' },
    { name: 'search', description: '' },
  ]
  assert.deepEqual(rankTools(tools, 'search').map(entry => entry.tool.name), ['search', 'search_tools', 'research'])
})

test('rankTools with no query returns every tool sorted by name', () => {
  const ranked = rankTools(catalog, '')
  assert.deepEqual(ranked.map(entry => entry.tool.name), ['now', 'read_file', 'web_search'])
  assert.ok(ranked.every(entry => entry.score === 0))
})

test('clampLimit bounds and defaults', () => {
  assert.equal(clampLimit(undefined), DEFAULT_LIMIT)
  assert.equal(clampLimit(0), DEFAULT_LIMIT)
  assert.equal(clampLimit(-3), 1)
  assert.equal(clampLimit(3.7), 3)
  assert.equal(clampLimit(99), MAX_LIMIT)
  assert.equal(clampLimit('5'), 5)
})

test('summarize lists parameters and truncates at 200 characters', () => {
  assert.match(summarize(shorthand), /^- web_search\(queries, maxResults\): Search the web/)
  const long = summarize({ name: 'long', description: 'x'.repeat(MAX_DESCRIPTION + 20) })
  assert.equal(long.endsWith('…'), true)
  assert.equal(long.length, '- long: '.length + MAX_DESCRIPTION + 1)
})

test('describe truncates detailed description at 1200 and renders parameters', () => {
  const text = describe(schemaForm)
  assert.match(text, /^## read_file/)
  assert.match(text, /Parameters:/)
  assert.match(text, /- path: string — File path/)
  const long = describe({ name: 'long', description: 'y'.repeat(MAX_DETAIL_DESCRIPTION + 50) })
  assert.equal(long.endsWith('…'), true)
  assert.equal(long.length, '## long\n'.length + MAX_DETAIL_DESCRIPTION + 1)
})

test('searchReport lists all tools when query is empty', () => {
  const report = searchReport(catalog, '', 12, false)
  assert.match(report, /^All 3 tools:/)
  assert.match(report, /now, read_file, web_search/)
})

test('searchReport reports no match with the available names', () => {
  const report = searchReport(catalog, 'zzz', 12, false)
  assert.match(report, /^No tool matched "zzz"\. 3 tools are available:/)
  assert.match(report, /now, read_file, web_search/)
})

test('searchReport honors the limit and notes truncation in the header', () => {
  const many = Array.from({ length: 3 }, (_, index) => ({ name: `tool_${index}`, description: 'tool' }))
  const report = searchReport(many, 'tool', 1, false)
  assert.match(report, /^Matched 3 of 3 tools for "tool" \(showing 1\)\./)
  assert.equal(report.split('\n').length, 2)
})

test('searchReport detail mode renders full sections', () => {
  const report = searchReport(catalog, 'read', 5, true)
  assert.match(report, /^Matched 1 of 3 tools for "read"\./)
  assert.match(report, /## read_file/)
  assert.match(report, /Read a file from disk\./)
})
