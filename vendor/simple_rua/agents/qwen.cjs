// Qwen Code 0.34.0, OpenAI Chat Completions, one foreground client.
// The shared loader checks package hashes and unique source locations.
const fs = require('node:fs')
const {now, write, track, rpc, current, patch, fail} = require('./node_probe.cjs')
const receipts = fs.openSync(process.env.GIB_PROBE_RECEIPTS, 'a', 0o600)
const prefix = 'mcp__robot__'
const tools = new Set(JSON.parse(process.env.GIB_QWEN_TOOLS).map(name => prefix + name))
const model = process.env.GIB_QWEN_MODEL
let sequence = 0, active, sealed, batch = [], delivered = 0

function start(url, body) {
  if (active || delivered !== batch.length || sealed?.final) fail('Unexpected concurrent Qwen request')
  if (String(url) !== process.env.GIB_QWEN_ENDPOINT || body?.model !== model || !body.stream)
    fail('Unexpected Qwen route, model or request mode')
  const names = body.tools.map(t => t.function.name)
  if (names.length !== tools.size || new Set(names).size !== tools.size || names.some(name => !tools.has(name)))
    fail('Unexpected Qwen tool surface')
  if (batch.length) {
    const ids = body.messages.filter(m => m.role === 'tool').slice(-batch.length).map(m => m.tool_call_id)
    if (batch.some((call, i) => call.callId !== ids[i])) fail('Missing Qwen tool response in next request')
  }
  const request_id = 'qwen-' + ++sequence
  active = {request_id, ids: new Map(), start_ns: now()}
  write('start', {request_id, at_ns: active.start_ns})
}

function chunk(value) {
  if (!active || active.end || value.model && value.model !== model)
    fail('Unmatched Qwen response or model')
  if (value.model) active.model = value.model
  if (value.usage) active.usage = {
    input_tokens: value.usage.prompt_tokens, output_tokens: value.usage.completion_tokens
  }
  if (value.service_tier) active.tier = value.service_tier
  const choice = value.choices?.[0]
  if (!choice) return // Optional trailing usage
  if (value.choices.length !== 1 || choice.index !== 0) fail('Unexpected Qwen choice')
  if (choice.finish_reason) active.finish = choice.finish_reason
  if (choice.delta?.content?.trim()) active.text = true
  for (const part of choice.delta?.tool_calls ?? []) {
    const i = part.index
    if (!Number.isSafeInteger(i) || i < 0) fail('Missing Qwen call index')
    if (part.id) {
      if (active.ids.has(i) && active.ids.get(i) !== part.id) fail('Conflicting Qwen call ID')
      active.ids.set(i, part.id)
    }
  }
}

function record(status, end_ns) {
  const {request_id: id, start_ns, usage, tier} = active
  const row = {id, start_ns, end_ns, status, model, usage, tier, timing_source: 'qwen.chat'}
  fs.writeSync(receipts, JSON.stringify(row, (_, v) => typeof v === 'bigint' ? JSON.rawJSON(v.toString()) : v) + '\n')
}

function failed() {
  if (!active) return // HTTP failure already marked at the SDK attempt boundary
  const at_ns = active.end ?? now()
  record('failed', at_ns)
  write('end', {request_id: active.request_id, at_ns, calls: [], outcome: 'failed'})
  active = undefined
}

function exhausted() {
  // The pinned Chat client waits for the end of the response body even after [DONE].
  active.end = now()
  if (!active.finish) failed()
}

function settle(result) {
  // A complete response is still subject to native retry, filtering and termination.
  if (!active?.end || !active.model || result.stop || !['tool_calls', 'stop'].includes(active.finish))
    fail('Unconfirmed Qwen attempt')
  const {request_id, end: at_ns, ids} = active
  batch = result.calls
  delivered = 0
  const calls = batch.map(c => c.callId)
  if (calls.length !== ids.size || new Set(calls).size !== calls.length)
    fail('Qwen accepted call list changed')
  for (const [index, call] of batch.entries()) {
    const call_id = call.callId
    if (!tools.has(call.name) || call.hadIncompleteArguments || call_id !== ids.get(index)
        || call.providerCallId !== call_id) fail('Unverified Qwen tool identity')
    // Robot MCP is never eligible for the speculative built-in read-only path.
    write('call', {request_id, call_id, tool: call.name.slice(prefix.length), index, at_ns, upper_bound: true})
  }
  sealed = {request_id, at_ns, calls}
  record('completed', at_ns)
  write('end', sealed)
  if (active.finish !== 'stop' || !active.text) sealed = {...sealed, nonterminal: true}
  active = undefined
}

function invoke(call, run) {
  if (active || call.tool.kind !== 'other' || call.request.callId !== batch[delivered]?.callId)
    fail('Unexpected Qwen tool or nonserial schedule')
  return track({request_id: sealed.request_id, call_id: call.request.callId}, run)
}

function received() {
  const at_ns = now(), call = current()
  if (!call || call.request_id !== sealed.request_id || call.call_id !== batch[delivered]?.callId)
    fail('Unexpected Qwen MCP response')
  delivered++
  write('delivered', {...call, at_ns})
}

function terminal(result) {
  if (active || !sealed || batch.length || sealed.nonterminal || result.isError ||
      result.terminalReason !== 'completed') fail('Missing explicit Qwen final response')
  sealed.final = true
  write('end', sealed)
}

globalThis.__gib = {start, chunk, failed, exhausted, settle, invoke, rpc, received, terminal}
patch({
  // One record per outbound SDK attempt, including its HTTP-level retries.
  'chunks/chunk-2UOMCYQG.js': [
    ['const response=await this.fetchWithTimeout(url,req,timeout,controller).catch(castToError);',
     '__gib.start(url,options.body);const response=await this.fetchWithTimeout(url,req,timeout,controller).catch(castToError);if(response instanceof Error)__gib.failed();'],
    ['await CancelReadableStream(response.body);', 'await CancelReadableStream(response.body);__gib.failed();'],
    ['const errJSON=safeJSON(errText);', '__gib.failed();const errJSON=safeJSON(errText);']
  ],
  'chunks/chunk-7AT5QTVN.js': [
    ['reportOpenAiChunk(telemetryAttempt,chunk);', '__gib.chunk(chunk);reportOpenAiChunk(telemetryAttempt,chunk);'],
    ['}}}if(context.pendingThinkingTagCandidate&&', '}}}__gib.exhausted();if(context.pendingThinkingTagCandidate&&'],
    ['catch(e){perRequestAc.abort();throw e}', 'catch(e){__gib.failed();perRequestAc.abort();throw e}'],
    ['yield pendingFinishResponse}}catch(error){', 'yield pendingFinishResponse}}catch(error){__gib.failed();']
  ],
  'chunks/chunk-PEMXLWZK.js': [
    ['const hostStop=await host.onRoundEnd?.(round,{calls:model.calls',
     '__gib.settle(model);const hostStop=await host.onRoundEnd?.(round,{calls:model.calls'],
    ['return invocation.execute(execSignal,liveOutputCallback,shellExecutionConfig)}',
     'return __gib.invoke(scheduledCall,()=>invocation.execute(execSignal,liveOutputCallback,shellExecutionConfig))}'],
    ['const transport=this._transport;runInScope(scope,()=>transport.send(outbound,{relatedRequestId',
     'const transport=this._transport;__gib.rpc(outbound);runInScope(scope,()=>transport.send(outbound,{relatedRequestId'],
    ['validateOutput(result);return result}async _callToolSteps',
     'validateOutput(result);__gib.received();return result}async _callToolSteps']
  ],
  'chunks/chunk-ZGDLFBEM.js': [
    ['adapter.emitResult(result);resultEmitted=true;', 'adapter.emitResult(result);__gib.terminal(result);resultEmitted=true;']
  ]
})
