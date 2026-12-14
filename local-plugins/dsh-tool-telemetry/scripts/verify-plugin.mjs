/**
 * Offline verification: registers the three tools against a fake Cordis context
 * and a fake `sessionQuery` service, then runs each tool and checks its output.
 * Run with `node scripts/verify-plugin.mjs` (prints one line per check).
 */

import assert from 'node:assert/strict'
import { apply } from '../index.js'
import { sessionA, sessionB, sessionEmpty } from '../test/fixtures.mjs'

const snapshots = {
  'session-a': sessionA(),
  'session-b': sessionB(),
  'session-empty': sessionEmpty(),
}

function fakeQuery() {
  return {
    listSessions: async () => Object.values(snapshots).map((snapshot) => ({ header: snapshot.header, live: false, persisted: true })),
    readSession: async (id) => {
      const snapshot = snapshots[id]
      if (!snapshot) throw new Error('no such session: ' + id)
      return snapshot
    },
    readTitle: async (id) => ({ title: snapshots[id] ? snapshots[id].title : null }),
  }
}

function fakeCtx(services) {
  const registered = []
  return {
    registered,
    ctx: {
      tools: { register: (tool) => registered.push(tool) },
      get: (name) => services[name],
      logger: { debug() {} },
    },
  }
}

const checks = []
function check(name, fn) {
  checks.push([name, fn])
}

async function main() {
  const { ctx, registered } = fakeCtx({ sessionQuery: fakeQuery() })
  await apply(ctx, { defineTool: (tool) => tool })

  check('registers exactly four tools', () => assert.equal(registered.length, 4))
  const names = registered.map((tool) => tool.name).sort()
  check('tool names', () => assert.deepEqual(names, ['telemetry_outliers', 'telemetry_plugins', 'telemetry_session', 'tool_telemetry']))
  const byName = Object.fromEntries(registered.map((tool) => [tool.name, tool]))
  const exec = { agent: { id: 'session-a' } }
  const run = async (name, args) => byName[name].execute(args, exec)

  const report = await run('tool_telemetry', { sessions: 5 })
  check('tool_telemetry reports both sessions', () => {
    assert.match(report, /tool telemetry · 3 session\(s\)/)
    assert.match(report, /calls 6 · errors 1/)
    assert.match(report, /read +4/)
  })

  const filtered = await run('tool_telemetry', { sessions: 5, cwd: 'project' })
  check('tool_telemetry filters by cwd', () => {
    assert.match(filtered, /2 of 3 sessions matched the filters/)
  })

  const session = await run('telemetry_session', { top: 3 })
  check('telemetry_session defaults to the current session', () => {
    assert.match(session, /^session a {2}"Session A"/)
    assert.match(session, /slowest calls/)
    assert.match(session, /7\.0s/)
  })

  const unknown = await run('telemetry_session', { session: 'nope' })
  check('telemetry_session reports unreadable sessions', () => {
    assert.match(unknown, /cannot read nope/)
  })

  const outliers = await run('telemetry_outliers', { sessions: 5 })
  check('telemetry_outliers finds repeats and long turns', () => {
    assert.match(outliers, /repeated identical calls/)
    assert.match(outliers, /long turns/)
    assert.match(outliers, /MEDIUM|LOW|HIGH/)
  })

  const clean = await run('telemetry_outliers', { sessions: 5, repeat_threshold: 99, big_result: 9000000, long_turn_min: 1440 })
  check('telemetry_outliers honours loose thresholds', () => {
    assert.doesNotMatch(clean, /repeated identical calls/)
  })

  process.env.DSH_TOOL_TELEMETRY_PROFILE = '/nonexistent-profile-for-verify'
  const attribution = await run('telemetry_plugins', { sessions: 5, map: true })
  check('telemetry_plugins groups calls per owner', () => {
    assert.match(attribution, /tool attribution · 3 session\(s\)/)
    assert.match(attribution, /0 bundle\(s\) scanned/)
    assert.match(attribution, /unknown\s+6\s+1\s+/)
    assert.match(attribution, /note: owner is inferred/)
  })
  delete process.env.DSH_TOOL_TELEMETRY_PROFILE

  const bare = fakeCtx({})
  await apply(bare.ctx, { defineTool: (tool) => tool })
  const bareTool = bare.registered.find((tool) => tool.name === 'tool_telemetry')
  const missing = await bareTool.execute({}, {})
  check('tools fail soft when sessionQuery is missing', () => {
    assert.match(missing, /dsh-session-search bundle is not loaded/)
  })

  let failed = 0
  for (const [name, fn] of checks) {
    try {
      fn()
      console.log('ok   ' + name)
    } catch (error) {
      failed += 1
      console.log('FAIL ' + name + ': ' + (error instanceof Error ? error.message : String(error)))
    }
  }
  if (failed) {
    console.log('\n' + failed + ' check(s) failed')
    process.exitCode = 1
    return
  }
  console.log('\nall ' + checks.length + ' checks passed')
}

await main()
