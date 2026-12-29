// Kimi Code 2.11.1. Observe the official stream and native MCP client in one clock domain.
const fs = require('node:fs')
const { now, write, fail, track, rpc, patch } = require('./node_probe.cjs')
const receipts = fs.openSync(process.env.GIB_PROBE_RECEIPTS, 'a', 0o600)
const tools = JSON.parse(process.env.GIB_KIMI_TOOLS).sort()
const images = JSON.parse(process.env.GIB_KIMI_IMAGES).map(file => ({
  type: 'image_url', imageUrl: { url: 'data:image/png;base64,' + fs.readFileSync(file).toString('base64') }
}))

let serial = 0, active, end, submitted = false
let pending = [], batch = []

function start(request, body, stream, endpoint) {
  if (active || pending.length || submitted || request.attributes?.kind !== 'loop')
    fail('Unsupported Kimi source or overlapping request')
  if (!stream || endpoint.baseUrl !== process.env.GIB_KIMI_ENDPOINT || body.model !== process.env.GIB_KIMI_MODEL)
    fail('Unexpected Kimi provider or model')
  const offered = (body.tools ?? []).map(tool => tool.function?.name).sort()
  if (JSON.stringify(offered) !== JSON.stringify(tools)) fail('Unexpected Kimi tool surface')
  if (batch.length) {
    const results = body.messages.filter(m => m.role === 'tool').slice(-batch.length)
    if (batch.some((id, i) => results[i]?.tool_call_id !== id))
      fail('Kimi did not include every robot result in the next request')
  }
  if (serial === 0) {
    const parts = body.messages.filter(m => m.role === 'user').flatMap(m => m.content)
    const actual = parts.filter(p => p.type === 'image_url')
    if (actual.length !== images.length || actual.some((p, i) => p.image_url.url !== images[i].imageUrl.url))
      fail('Kimi opening images differ from supplied observations (count ' + actual.length + ')')
  }
  const request_id = 'kimi-' + ++serial
  active = { request_id, model: body.model, ids: new Map(), start_ns: now() }
  write('start', { request_id, at_ns: active.start_ns })
}

function chunk(row) {
  if (row.model && row.model !== active.model) fail('Kimi response model mismatch')
  if (row.model) active.responseModel = row.model
  const raw = row.usage ?? row.choices?.[0]?.usage
  if (raw) active.usage = { input_tokens: raw.prompt_tokens, output_tokens: raw.completion_tokens }
  for (const part of row.choices?.[0]?.delta?.tool_calls ?? []) {
    if (!part.id) continue
    if (active.ids.has(part.index) && active.ids.get(part.index) !== part.id)
      fail('Kimi provider changed a tool identity while streaming')
    active.ids.set(part.index, part.id)
  }
}

function finish(outcome, calls) {
  if (!active?.end_ns) fail('Kimi request lacks a measured native stream boundary')
  const { request_id, start_ns, end_ns, model, usage } = active
  const status = outcome.type === 'done' ? 'completed' : outcome.type === 'aborted' ? 'cancelled' : 'failed'
  const ids = calls.map(c => c.id)
  const row = { id: request_id, start_ns, end_ns, model, usage, status, timing_source: 'kimi.native_stream' }
  if (status === 'completed') {
    const reason = outcome.finish?.finishReason
    if (!active.responseModel || reason !== (calls.length ? 'tool_calls' : 'completed'))
      fail('Uncertified Kimi completion or missing provider receipt')
    if (active.ids.size !== calls.length || new Set(ids).size !== ids.length ||
        calls.some((c, i) => !tools.includes(c.name) || active.ids.get(i) !== c.id))
      fail('Unexpected Kimi tool or ambiguous provider call identity')
    const native = outcome.usage
    if (!usage || !native || (native.source ?? 'remote') !== 'remote' ||
        Object.values(usage).some(n => !Number.isSafeInteger(n) || n < 0))
      fail('Missing Kimi provider usage')
    row.native_usage = { input_tokens: native.inputOther + (native.inputCacheRead ?? 0) + native.inputCacheCreation,
                         output_tokens: native.output }
    if (usage.input_tokens !== row.native_usage.input_tokens || usage.output_tokens !== row.native_usage.output_tokens)
      fail('Kimi usage differs from provider receipts')
    batch = ids
  }
  fs.writeSync(receipts, JSON.stringify(row, (_, v) => typeof v === 'bigint' ? JSON.rawJSON(v.toString()) : v) + '\n')
  end = { request_id, at_ns: end_ns, calls: ids, outcome: status }
  // This version executes the whole batch after completeRequest, in provider order.
  pending = calls.map(({ id: call_id, name }, index) => {
    write('call', { request_id, call_id, tool: name.slice('mcp__robot__'.length), index,
                    at_ns: end_ns, upper_bound: true })
    return { request_id, call_id, name }
  })
  write('end', end)
  active = undefined
}

async function invoke(ctx, name, send) {
  const item = pending[0]
  if (!item || item.call_id !== (ctx.call ?? ctx.toolCall)?.id || item.name !== name)
    fail('Kimi MCP invocation differs from the sealed batch')
  const result = await track(item, send)
  write('delivered', { request_id: item.request_id, call_id: item.call_id, at_ns: now() })
  pending.shift()
  return result
}

function submit(outcome) {
  if (outcome.cause || submitted || active || !end || end.outcome !== 'completed' || end.calls.length)
    fail('Kimi turn did not explicitly submit a final answer')
  submitted = true
  write('end', { ...end, final: true })
}

globalThis.__gibKimi = { images, start, chunk, rpc, invoke, submit,
  consumed() { if (active) active.end_ns = now() },
  settled(result) { if (result.type !== 'done' && active) finish(result, []) },
  seal(outcome, calls) { if (outcome.type === 'done') finish(outcome, calls) }
}

patch({ 'dist/main.mjs': [
  // Feed the same ordered multimodal input as an ACP prompt to the print-mode loop.
  ['text: prompt\n\t\t\t}],\n\t\t\tattributes: { origin: { kind: "user" } }',
   'text: prompt\n\t\t\t}, ...__gibKimi.images],\n\t\t\tattributes: { origin: { kind: "user" } }'],
  ['attemptClock.sent();', '__gibKimi.start(request,encodedRequest.params,stream,endpoint);attemptClock.sent();'],
  ['decoder.push(chunk);\n\t\t\tconst failure = sink.failure();',
   '__gibKimi.chunk(chunk);decoder.push(chunk);\n\t\t\tconst failure = sink.failure();'],
  ['const timing = attemptClock.timing();', '__gibKimi.consumed();const timing = attemptClock.timing();'],
  ['const result = rejection ?? settled;', 'const result = rejection ?? settled;__gibKimi.settled(result);'],
  ['step.batch.calls.push(...toolCalls.map', '__gibKimi.seal(outcome,toolCalls);step.batch.calls.push(...toolCalls.map'],
  ['result = await callWithReconnect(client, args, ctx, options, callTool, qualifiedName);',
   'result = await __gibKimi.invoke(ctx,qualifiedName,()=>callWithReconnect(client,args,ctx,options,callTool,qualifiedName));'],
  ['else this._transport.send(jsonrpcRequest, {', 'else (__gibKimi.rpc(jsonrpcRequest),this._transport).send(jsonrpcRequest, {'],
  ['if (event.outcome.type === "done") finishTurnOutcome({',
   'if (event.outcome.type === "done") __gibKimi.submit(event.outcome), finishTurnOutcome({']
] })
