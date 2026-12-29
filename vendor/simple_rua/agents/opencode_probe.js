// Session-private OpenCode 2.6.3 plugin. Only the foreground Chat Completions route.
// Bun's process.hrtime is process-relative. Use the same host clock as Python.
import { dlopen, ptr } from "bun:ffi"
import { appendFileSync } from "node:fs"

const libc = dlopen("libc.so.6", {clock_gettime: {args: ["i32", "ptr"], returns: "i32"}})
const ts = new BigInt64Array(2)
function now() {
  if (libc.symbols.clock_gettime(1, ptr(ts))) throw Error("CLOCK_MONOTONIC unavailable")
  return ts[0] * 1000000000n + ts[1]
}
const {parse, stringify} = JSON
const model = process.env.GIB_OPENCODE_MODEL
function emit(kind, fields, time) {
  let line = stringify({kind, ...fields})
  if (time !== undefined) {
    const key = kind === "bind" ? "sent_ns" : "at_ns"
    line = line.slice(0, -1) + ',"' + key + '":' + time + '}'
  }
  appendFileSync(process.env.GIB_OPENCODE_PROBE, line + "\n")
}
function requireFact(ok, reason) {
  if (ok) return
  emit("error", {reason})
  throw Error(reason)
}

function receipt(a, status) {
  const record = stringify({id: a.request_id, model, status, usage: a.usage, timing_source: "opencode.chat"})
  const times = ',"start_ns":' + a.start + ',"end_ns":' + a.end + '}\n'
  appendFileSync(process.env.GIB_OPENCODE_REQUESTS, record.slice(0, -1) + times)
}

// Tap reads made by OpenCode itself. Do not pull, tee or buffer the HTTP body.
// The server can leave the body open after the protocol terminator.
function observeResponse(body, attempt) {
  const get = body.getReader.bind(body)
  body.getReader = (...args) => {
    const reader = get(...args)
    const read = reader.read.bind(reader)
    const decoder = new TextDecoder()
    let pending = ""
    reader.read = async (...params) => {
      const r = await read(...params)
      const at = now()
      if (attempt.rejected) {
        // The CLI drains the error body before deciding whether to retry.
        if (r.done) attempt.end = at
        return r
      }
      if (!attempt.end) {
        pending += decoder.decode(r.value, {stream: !r.done})
        const frames = pending.split(/\r?\n\r?\n/)
        pending = r.done ? "" : frames.pop()
        for (const frame of frames) {
          const data = frame.split(/\r?\n/).filter(x => x.startsWith("data:"))
            .map(x => x.slice(5).trimStart()).join("\n").trim()
          if (!data) continue
          if (data === "[DONE]") {
            attempt.end = at
            break
          }
          const chunk = parse(data)
          requireFact(!chunk.error && chunk.choices?.length <= 1, "Invalid OpenCode response")
          if (chunk.usage) {
            const {prompt_tokens, completion_tokens} = chunk.usage
            if (prompt_tokens != null) attempt.usage.input_tokens = prompt_tokens
            if (completion_tokens != null) attempt.usage.output_tokens = completion_tokens
          }
          const finish = chunk.choices[0]?.finish_reason
          if (finish) attempt.finish = finish
        }
        if (r.done) attempt.end = at
      }
      return r
    }
    return reader
  }
}

export default {
  id: "gib-timing",
  async setup({session, tool, event}) {
    const requests = []
    let sid, active, last
    await session.hook("http.request", e => {
      const at = now()
      sid ??= e.sessionID
      requireFact(e.sessionID === sid && e.kind === "primary" && e.model.providerID === "gib"
        && e.model.id === model.slice(model.indexOf("/") + 1) && e.request.method === "POST"
        && e.request.url.endsWith("/chat/completions"), "Unsupported OpenCode inference source")
      requireFact(!active || active.end, "Overlapping OpenCode inferences")
      active = {request_id: "opencode-" + (requests.length + 1), start: at, usage: {}, names: new Map(), calls: []}
      requests.push(active)
      emit("start", {request_id: active.request_id}, at)
    })
    await session.hook("http.response", e => {
      requireFact(e.response.body, "OpenCode model response has no body")
      active.rejected = e.response.status !== 200
      observeResponse(e.response.body, active)
    })

    // The decoded argument object is passed unchanged from the native tool to
    // the SDK. Object identity links identical concurrent calls without exposing
    // a correlation field to the model or modifying the robot's wire protocol.
    const identity = new WeakMap()
    const pending = new Map()
    const received = new Map()
    await tool.transform(editor => {
      for (const item of editor.list()) {
        if (!item.id.startsWith("robot_")) continue
        editor.update(item.id, entry => {
          const execute = entry.execute
          entry.execute = (args, ctx) => {
            requireFact(ctx.sessionID === sid && active?.end && !identity.has(args),
                        "Unidentified OpenCode tool invocation")
            identity.set(args, {request_id: active.request_id, call_id: ctx.id, tool: item.id.slice(6)})
            return execute(args, ctx)
          }
        })
      }
    })
    // v2.6.3 stdio uses JSON.stringify and JSON.parse at the client boundary.
    // Observe only matching JSON-RPC envelopes. Never serialize inputs to the probe.
    JSON.stringify = (value, ...args) => {
      const wire = stringify(value, ...args)
      if (value?.jsonrpc === "2.0" && value.method === "tools/call") {
        const at = now()
        const {id, params} = value
        const ref = identity.get(params.arguments)
        requireFact(ref && ref.tool === params.name && !pending.has(id), "Missing OpenCode RPC identity")
        pending.set(id, ref)
        emit("bind", {request_id: ref.request_id, call_id: ref.call_id, rpc_id: id}, at)
      }
      return wire
    }
    JSON.parse = (...args) => {
      const value = parse(...args)
      if (value?.jsonrpc === "2.0" && pending.has(value.id)) {
        const at = now()
        const ref = pending.get(value.id)
        requireFact(!value.error && Array.isArray(value.result?.content), "OpenCode MCP transport failure")
        pending.delete(value.id)
        received.set(ref.call_id, {request_id: ref.request_id, at, error: value.result.isError === true})
      }
      return value
    }
    await tool.hook("execute.after", e => {
      const receipt = received.get(e.id)
      requireFact(receipt && receipt.request_id === active.request_id && e.sessionID === sid
        && (e.status === "completed" || receipt.error), "Unconfirmed OpenCode MCP result")
      received.delete(e.id)
      emit("delivered", {request_id: receipt.request_id, call_id: e.id}, receipt.at)
    })

    // The event subscription can lag. Match the native accepted call list and
    // confirmation to the one ordered foreground source, retaining its read time.
    async function observe() {
      let index = 0
      for await (const {type, data} of event.subscribe()) {
        if (!type.startsWith("session.") || !sid || data.sessionID !== sid) continue
        const a = requests[index]
        if (type === "session.step.started") {
          requireFact(a && !a.mid, "Unmatched OpenCode step")
          a.mid = data.assistantMessageID
        } else if (type === "session.tool.input.started") {
          requireFact(a?.mid === data.assistantMessageID && data.name.startsWith("robot_"),
                      "Unexpected OpenCode tool")
          a.names.set(data.id, data.name.slice(6))
        } else if (type === "session.tool.called") {
          requireFact(a?.mid === data.assistantMessageID && !data.executed && a.names.has(data.id),
                      "Unexpected OpenCode tool dispatch")
          a.calls.push(data.id)
        } else if (type === "session.step.streamed" ||
                   (type === "session.retry.scheduled" && a?.rejected && a.mid)) {
          requireFact(a?.mid === data.assistantMessageID && a.end, "Missing OpenCode stream boundary")
          const valid = a.finish === "stop" || a.finish === "tool_calls"
          requireFact(valid || !a.calls.length, "Invalid OpenCode attempt ran a tool")
          if (valid) requireFact(a.calls.length === a.names.size, "Incomplete OpenCode tool list")
          const {request_id, calls} = a
          calls.forEach((call_id, index) => emit("call",
            {request_id, call_id, tool: a.names.get(call_id), index, upper_bound: true}, a.end))
          const outcome = valid ? "completed" : "failed"
          receipt(a, outcome)
          emit("end", {request_id, calls, outcome}, a.end)
          last = a
          index++
        } else if (type === "session.step.ended" && data.finish === "stop") {
          requireFact(last?.mid === data.assistantMessageID && last.finish === "stop" && !last.calls.length,
                      "Inconsistent OpenCode stop")
          last.stopped = true
        } else if (type === "session.execution.succeeded") {
          requireFact(last?.stopped && last === active && !pending.size && !received.size,
                      "Unconfirmed OpenCode submission")
          emit("end", {request_id: last.request_id, calls: [], final: true}, last.end)
        }
      }
    }
    observe().catch(() => emit("error", {reason: "OpenCode native event stream failed"}))
  }
}
