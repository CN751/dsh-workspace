/**
 * Pure ranking and report-building logic for dsh-tool-search-lite.
 *
 * This module deliberately imports nothing, so `node --test` can exercise it
 * without a DSH runtime. The plugin adapter in ../index.js only registers the
 * tool and delegates every decision to these functions.
 */

/** Default number of matches when the caller omits `limit`. */
export const DEFAULT_LIMIT = 12

/** Hard upper bound for `limit`, so one call cannot dump the whole catalog. */
export const MAX_LIMIT = 50

/** Summary descriptions are truncated to this many characters. */
export const MAX_DESCRIPTION = 200

/** Detailed descriptions are truncated to this many characters. */
export const MAX_DETAIL_DESCRIPTION = 1200

/** Parameter names of a tool, for both the shorthand and full JSON Schema forms. */
export function parameterNames(tool) {
  const parameters = tool.parameters ?? {}
  if (parameters.properties !== undefined && typeof parameters.properties === 'object') {
    return Object.keys(parameters.properties)
  }
  return Object.keys(parameters).filter(name => !['type', 'properties', 'required', 'items', 'additionalProperties', 'description'].includes(name))
}

/** Parameter entry of a tool, for both the shorthand and full JSON Schema forms. */
export function parameterEntry(tool, name) {
  const parameters = tool.parameters ?? {}
  const properties = parameters.properties ?? {}
  return parameters.properties !== undefined ? (properties[name] ?? {}) : (parameters[name] ?? {})
}

/** Match a token against one tool, returning a score contribution. */
export function scoreToken(tool, token) {
  const name = tool.name.toLowerCase()
  const description = String(tool.description ?? '').toLowerCase()
  const params = parameterNames(tool).join(' ').toLowerCase()
  if (name === token) return 100
  if (name.startsWith(token)) return 80
  if (name.includes(token)) return 60
  if (description.includes(token)) return 40
  if (params.includes(token)) return 20
  return 0
}

/** Rank tools for a query; every token must match somewhere (AND), score sums. */
export function rankTools(tools, query) {
  const tokens = String(query ?? '')
    .toLowerCase()
    .split(/[\s,;|]+/)
    .filter(Boolean)
  const scored = []
  for (const tool of tools) {
    if (tokens.length === 0) {
      scored.push({ tool, score: 0 })
      continue
    }
    let total = 0
    let matchedAll = true
    for (const token of tokens) {
      const part = scoreToken(tool, token)
      if (part === 0) {
        matchedAll = false
        break
      }
      total += part
    }
    if (matchedAll) scored.push({ tool, score: total })
  }
  scored.sort((a, b) => b.score - a.score || a.tool.name.localeCompare(b.tool.name))
  return scored
}

/** Clamp a caller-supplied limit to an integer in [1, MAX_LIMIT]; 0 and NaN mean "default". */
export function clampLimit(value) {
  const number = Number(value) || DEFAULT_LIMIT
  return Math.min(Math.max(Math.trunc(number), 1), MAX_LIMIT)
}

/** One-line summary for a tool. */
export function summarize(tool) {
  const description = String(tool.description ?? '').replace(/\s+/g, ' ').trim()
  const short = description.length > MAX_DESCRIPTION ? `${description.slice(0, MAX_DESCRIPTION)}…` : description
  const params = parameterNames(tool)
  return `- ${tool.name}${params.length ? `(${params.join(', ')})` : ''}${short ? `: ${short}` : ''}`
}

/** Detailed view for a tool. */
export function describe(tool) {
  const lines = [`## ${tool.name}`]
  const description = String(tool.description ?? '').replace(/\s+/g, ' ').trim()
  if (description) lines.push(description.length > MAX_DETAIL_DESCRIPTION ? `${description.slice(0, MAX_DETAIL_DESCRIPTION)}…` : description)
  const names = parameterNames(tool)
  if (names.length) {
    lines.push('Parameters:')
    for (const name of names) {
      const parameter = parameterEntry(tool, name)
      lines.push(`- ${name}: ${parameter.type ?? 'any'}${parameter.description ? ` — ${parameter.description}` : ''}`)
    }
  }
  return lines.join('\n')
}

/** Build the model-facing report for one search. */
export function searchReport(tools, query, limit, detail) {
  const capped = clampLimit(limit)
  if (String(query ?? '').trim() === '') {
    const names = tools.map(tool => tool.name).sort()
    const lines = []
    let line = ''
    for (const name of names) {
      if (line.length + name.length + 2 > 100) { lines.push(line); line = name }
      else line = line ? `${line}, ${name}` : name
    }
    if (line) lines.push(line)
    return [`All ${tools.length} tools:`, ...lines].join('\n')
  }
  const rankedAll = rankTools(tools, query)
  const ranked = rankedAll.slice(0, capped)
  const matched = rankedAll.length
  if (ranked.length === 0) {
    const names = tools.map(tool => tool.name).sort()
    return [
      `No tool matched "${query}". ${tools.length} tools are available:`,
      names.join(', '),
    ].join('\n')
  }
  const header = `Matched ${matched} of ${tools.length} tools for "${query}"${matched > ranked.length ? ` (showing ${ranked.length})` : ''}.`
  if (detail) return [header, ...ranked.map(({ tool }) => describe(tool))].join('\n\n')
  return [header, ...ranked.map(({ tool }) => summarize(tool))].join('\n')
}
