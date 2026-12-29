// DSH 0.3.0-rc.3. Observe the foreground Messages transport and its exclusive MCP batch.
// The CLI's public step_end also includes all tool execution, so it cannot time inference.
const fs = require('node:fs')
const { now, write, fail, rpc, patch, track } = require('./node_probe.cjs')
const receipts = fs.openSync(process.env.GIB_PROBE_RECEIPTS, 'a', 0o600)
const tools = new Set(JSON.parse(process.env.GIB_DSH_TOOLS).map(t => 'mcp__robot__' + t))
let attempt, active, last, batch = [], ordinal = 0

function begin(id, request) {
  if (attempt || batch.length || request.provider !== 'deepseek-official')
    fail('Unexpected DSH request or unresolved tool batch')
  attempt = { id, session: request.sessionId }
}

function sent(url, body, options, models) {
  const effort = body.thinking?.type === 'disabled' ? 'off' : body.output_config?.effort
  if (!attempt || active || options.sessionId !== attempt.session || options.purpose === 'compaction'
      || url !== process.env.GIB_DSH_ROOT + '/v1/messages' || body.model !== process.env.GIB_DSH_MODEL
      || body.thinking?.type !== (effort === 'off' ? 'disabled' : 'enabled')
      || effort !== process.env.GIB_DSH_EFFORT || body.stream !== true)
    fail('Unregistered DSH inference, model, endpoint or effort')
  if (!models.some(m => m.id === body.model && m.inputModalities?.includes('image')))
    fail('DSH selected a model without image support')
  const offered = (body.tools ?? []).map(t => t.name)
  if (offered.length !== tools.size || new Set(offered).size !== tools.size || offered.some(t => !tools.has(t)))
    fail('DSH did not offer the approved MCP tools')
  const id = attempt.id + '/' + (++ordinal)
  active = {id, model: body.model, effective_effort: effort, start_ns: now()}
  write('start', {request_id: id, at_ns: active.start_ns})
}

function response({model, usage}) {
  if (!active) fail('Unmeasured DeepSeek response')
  // Messages echoes the requested model ID, not the dated release behind it.
  if (model !== active.model) active.rejection = 'Unexpected DeepSeek response model'
  else active.response_model = model
  if (usage?.service_tier != null) {
    if (usage.service_tier !== 'standard') active.rejection = 'Unexpected DeepSeek service tier'
    else active.tier = usage.service_tier
  }
  // The provider converts parser exceptions to retryable transport errors.
  // Stop consumption here and reject definitively in the outer attempt handler.
  if (active.rejection) throw Error(active.rejection)
}

// DSH can dispatch only after it has assembled the message. Its final list, not
// the order in which provider blocks close, determines the executable batch.
function end(status, live, end_ns = now()) {
  if (!active) fail('DSH attempt ended without a service request')
  const {id, start_ns, model, response_model, tier, effective_effort} = active
  if (status === 'completed') {
    if (!response_model) fail('Missing DeepSeek response identity')
    const calls = live.blocks().filter(b => b.type === 'tool-call')
    if (new Set(calls.map(c => c.id)).size !== calls.length) fail('Repeated DSH call ID')
    batch = calls.filter(c => tools.has(c.name)).map(({id: call_id, name}, index) => {
      write('call', {request_id: id, call_id, tool: name.slice('mcp__robot__'.length),
                     at_ns: end_ns, upper_bound: true, index})
      return {request_id: id, call_id}
    })
  }
  last = {request_id: id, at_ns: end_ns, calls: batch.map(c => c.call_id), outcome: status}
  write('end', last)
  const row = {id, start_ns, end_ns, status, model, response_model, tier, effective_effort, usage: live?.usage ?? {},
               timing_source: 'dsh.messages'}
  fs.writeSync(receipts, JSON.stringify(row, (_, n) => typeof n === 'bigint' ? JSON.rawJSON(String(n)) : n) + '\n')
  active = undefined
}

function finish(kind, live) {
  const at = now()
  if (active?.rejection || kind === 'max-tokens') {
    const reason = active?.rejection ?? 'Truncated DSH response'
    end('failed', live, at)
    fail(reason)
  }
  const status = kind === 'error' ? 'failed' : kind === 'aborted' ? 'cancelled' : 'completed'
  end(status, live, at)
  attempt = undefined
}

function submit(session, reason) {
  if (reason?.kind !== 'completed') return
  if (attempt || !last || last.outcome !== 'completed' || last.calls.length || !last.request_id.startsWith(session + ':'))
    fail('DSH final does not identify a completed answer')
  write('end', {...last, final: true})
}

async function call(id, invoke) {
  const c = batch[0]
  if (!c || c.call_id !== id) fail('Unexpected DSH MCP call')
  const result = await track(c, invoke)
  // A returned isError is still an actionable tool result. A rejected transport never reaches this point.
  write('delivered', {...c, at_ns: now()})
  batch.shift()
  return result
}

function allowed(name) {
  if (!tools.has(name)) fail('Unapproved DSH tool execution')
}

globalThis.__dsh = {begin, sent, response, finish, submit, call, rpc, allowed, retry: () => end('failed')}
patch({
  '../dsh-llm-deepseek/lib/index.js': [
    ['const response = await fetch(messagesURL, {',
     '__dsh.sent(messagesURL, body, options, connection.models); const response = await fetch(messagesURL, {'],
    ['updateUsage(usage, object(event.message).usage);',
     '__dsh.response(object(event.message)); updateUsage(usage, object(event.message).usage);'],
    ['if (await files.retry(detail)) continue;', 'if (await files.retry(detail)) { __dsh.retry(); continue; }'],
  ],
  '../dsh-agent-loop/lib/index.js': [
    ['const stream = preparedCall?.stream(request)', '__dsh.begin(live.attemptId, request); const stream = preparedCall?.stream(request)'],
    ['if (!started) throw error;', '__dsh.finish(signal.aborted ? "aborted" : "error"); if (!started) throw error;'],
    ['const finish = live.finish;', 'const finish = live.finish; __dsh.finish(finish.kind, live);'],
  ],
  '../dsh-tools/lib/shared-DQyaYz78.js': [
    ['state.bodyInvoked = true;', '__dsh.allowed(exec.name); state.bodyInvoked = true;'],
  ],
  '../dsh-mcp-client/lib/index.js': [
    ['result = await client.callTool({', 'result = await __dsh.call(execution.callId, () => client.callTool({'],
    ['toolDefinition: callDefinition\n\t\t\t\t});', 'toolDefinition: callDefinition\n\t\t\t\t}));'],
  ],
  '../../@modelcontextprotocol/client/dist/stdio.mjs': [
    ['if (this._process.stdin.write(json))', '__dsh.rpc(message); if (this._process.stdin.write(json))'],
  ],
  '../dsh-headless/lib/json-stream-Dc3g2Bl1.js': [
    ['finish(text, reason) {\n\t\t\tif (disposed) return;',
     'finish(text, reason) {\n\t\t\tif (disposed) return; __dsh.submit(agent.id, reason);'],
  ],
})
