import test from 'node:test'
import assert from 'node:assert/strict'
import { attributeRows, mcpServerOf, ownerOf, resolveOwners } from '../lib/attribution.js'
import { renderAttribution } from '../lib/render.js'

const attribution = {
  bundles: 39,
  scanned: 39,
  ambiguous: 1,
  tools: new Map([
    ['sql_query', { bundle: 'dsh-sql', file: 'tools.js' }],
    ['bash', { bundle: '@xiaoso/dsh-tool-plus', file: 'index.mjs' }],
    ['clash', { bundle: 'a / b', file: 'x.js', ambiguous: true }],
  ]),
}

test('mcpServerOf reads the server out of mcp tool names', () => {
  assert.equal(mcpServerOf('mcp__github__list_issues'), 'github')
  assert.equal(mcpServerOf('mcp__windows__Snapshot'), 'windows')
  assert.equal(mcpServerOf('mcp__some_server__tool'), 'some-server'.replace('-', '_'))
  assert.equal(mcpServerOf('bash'), null)
})

test('ownerOf prefers mcp server, then the declaring bundle, then unknown', () => {
  assert.equal(ownerOf('mcp__github__list_issues', attribution), 'mcp:github')
  assert.equal(ownerOf('sql_query', attribution), 'dsh-sql')
  assert.equal(ownerOf('bash', attribution), '@xiaoso/dsh-tool-plus')
  assert.equal(ownerOf('run_code', attribution), 'unknown')
})

test('attributeRows folds tools into owners sorted by result text', () => {
  const tools = [
    { name: 'bash', calls: 4, errors: 1, totalChars: 800, argsChars: 40 },
    { name: 'sql_query', calls: 2, errors: 0, totalChars: 200, argsChars: 10 },
    { name: 'run_code', calls: 1, errors: 0, totalChars: 2000, argsChars: 5 },
  ]
  const owners = new Map([
    ['bash', '@xiaoso/dsh-tool-plus'],
    ['sql_query', 'dsh-sql'],
    ['run_code', 'host'],
  ])
  const { rows, totalOut, totalCalls } = attributeRows(tools, owners)
  assert.equal(totalOut, 3000)
  assert.equal(totalCalls, 7)
  assert.deepEqual(rows.map((row) => row.owner), ['host', '@xiaoso/dsh-tool-plus', 'dsh-sql'])
  assert.equal(rows[0].out, 2000)
  assert.equal(rows[1].errors, 1)
  assert.ok(Math.abs(rows[1].share - 800 / 3000) < 1e-9)
})

test('resolveOwners keeps mcp and static owners, falls back without IO', async () => {
  process.env.DSH_TOOL_TELEMETRY_NO_DYNAMIC = '1'
  try {
    const owners = await resolveOwners({ tools: { get: () => null } }, {}, ['mcp__github__list_issues', 'sql_query', 'run_code'], attribution)
    assert.equal(owners.get('mcp__github__list_issues'), 'mcp:github')
    assert.equal(owners.get('sql_query'), 'dsh-sql')
    assert.equal(owners.get('run_code'), 'unknown')
  } finally {
    delete process.env.DSH_TOOL_TELEMETRY_NO_DYNAMIC
  }
})

test('renderAttribution prints owner table, detail and mapping note', () => {
  const value = {
    sessions: 2,
    since: Date.UTC(2026, 11, 1),
    until: Date.UTC(2026, 11, 2),
    scope: 'scope: 2 of 4 sessions matched the filters',
    bundles: 39,
    mapped: 2,
    totalTools: 3,
    ambiguous: 1,
    owners: [
      { owner: 'host', calls: 5, errors: 1, out: 2200, share: 2200 / 3000, avgOut: 440, tools: ['run_code', 'snapshot'] },
      { owner: 'dsh-sql', calls: 2, errors: 0, out: 800, share: 800 / 3000, avgOut: 400, tools: ['sql_query'] },
    ],
    map: [{ tool: 'sql_query', owner: 'dsh-sql', file: 'tools.js', ambiguous: false }],
  }
  const text = renderAttribution(value, { cwd: 'DSH' }, { limit: 10, map: true })
  assert.match(text, /tool attribution · 2 session\(s\)/)
  assert.match(text, /scope: 2 of 4 sessions matched the filters/)
  assert.match(text, /host\s+5\s+1\s+2\.2k\s+73\.3%/)
  assert.match(text, /mapping \(tool → declared by\)/)
  assert.match(text, /note: owner is inferred/)
  assert.match(text, /owner detail \(top tools\)/)
  const widths = text.split('\n').filter((line) => line.startsWith('host')).map((line) => line.length)
  assert.ok(widths.length >= 1)
})

test('renderAttribution reports an empty window', () => {
  const text = renderAttribution({ sessions: 1, owners: [], bundles: 0, mapped: 0, totalTools: 0 }, {}, {})
  assert.match(text, /no tool calls found/)
})
