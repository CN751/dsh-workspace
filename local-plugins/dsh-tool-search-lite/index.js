/**
 * dsh-tool-search-lite — keyword search over the Agent's own tool catalog.
 *
 * DSH 0.3 removed the `ToolRegistry.schemas()` API that the old `dsh-tool-search`
 * plugin called on every dispatch, which aborted whole turns. This bundle uses
 * the documented `ctx.tools.getAll(scope)` view instead and registers a single
 * read-only tool.
 *
 * The ranking and report formatting live in ./lib/core.js so they can be tested
 * without a DSH runtime; this file is only the tool adapter.
 */

import { searchReport } from './lib/core.js'

export const inject = ['tools']

/**
 * Register the `search_tools` tool.
 *
 * @param {object} ctx Cordis context with `tools.register` and `tools.getAll`.
 * @param {{ defineTool?: Function }} [deps] Optional injection point for tests;
 *   production always resolves `defineTool` from `@deepseek-ai/dsh-tools`.
 */
export function apply(ctx, deps = {}) {
  const register = async () => {
    const defineTool = deps.defineTool ?? (await import('@deepseek-ai/dsh-tools')).defineTool
    ctx.tools.register(defineTool({
      name: 'search_tools',
      description: 'Search the tools this Agent can call by keyword and show their names, parameters and descriptions. Use it when the full tool list is long and you need to find the right tool for a capability, or to confirm how a tool is called before using it. Omit query to list every tool name.',
      parameters: {
        query: { type: 'string', description: 'Keywords to match against tool names, descriptions and parameter names; separate terms with spaces. Omit or leave empty to list all tool names.' },
        limit: { type: 'number', description: 'Maximum number of tools to show, 1-50; defaults to 12.' },
        detail: { type: 'boolean', description: 'Include full descriptions and parameter details for the matches; defaults to false.' },
      },
      output: {
        schema: { type: 'string' },
        render: (_args, value) => [{ type: 'text', text: value }],
      },
      async execute(args, exec) {
        const tools = ctx.tools.getAll(exec.agent)
        return searchReport(tools, args?.query ?? '', args?.limit, args?.detail === true)
      },
    }))
  }
  return register().catch(error => {
    ctx.logger?.debug?.(`[tool-search-lite] tool registration skipped: ${error instanceof Error ? error.message : String(error)}`)
  })
}

export default { name: 'dsh-tool-search-lite', inject, apply }
