// A private side channel. Never write tool inputs, model text or credentials.
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { registerHooks } = require('node:module')
const { AsyncLocalStorage } = require('node:async_hooks')
const context = new AsyncLocalStorage()
const log = fs.openSync(process.env.GIB_PROBE_LOG, 'a', 0o600)
const now = () => process.hrtime.bigint()

function write(kind, fields) {
  const line = JSON.stringify({ kind, ...fields }, (_, v) =>
    typeof v === 'bigint' ? JSON.rawJSON(v.toString()) : v)
  fs.writeSync(log, line + '\n')
}

function fail(reason) {
  write('error', { reason })
  throw Error(reason)
}

function rpc(msg) {
  if (msg.method !== 'tools/call') return
  const call = context.getStore()
  if (msg.jsonrpc !== '2.0' || !(typeof msg.id === 'string' && msg.id || Number.isSafeInteger(msg.id))
      || !call?.request_id || !call.call_id) fail('Unidentified MCP dispatch')
  write('bind', { request_id: call.request_id, call_id: call.call_id, rpc_id: msg.id, sent_ns: now() })
}

function patch(files) {
  const pending = new Map(Object.entries(files).map(([file, rules]) =>
    [pathToFileURL(fs.realpathSync(path.resolve(process.env.GIB_NODE_ROOT, file))).href, rules]))
  registerHooks({ load(url, ctx, next) {
    const result = next(url, ctx)
    const rules = pending.get(url)
    if (!rules) return result
    let source = Buffer.from(result.source).toString()
    for (const [match, replacement] of rules) {
      const pos = source.indexOf(match)
      if (pos === -1 || source.lastIndexOf(match) !== pos) fail('Missing or ambiguous native probe point')
      source = source.replace(match, () => replacement)
    }
    pending.delete(url)
    return { ...result, source }
  } })
  process.on('exit', code => {
    if (!code && pending.size) fail('Some native probe modules were never loaded')
  })
}

if (process.env.GIB_NODE_LOOPBACK === '1') {
  const socket = require('node:net').Socket.prototype
  const connect = socket.connect
  socket.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0]
    const host = typeof options === 'object' ? options?.host : args[1]
    if (typeof host === 'string' && !['127.0.0.1', 'localhost', '::1'].includes(host))
      throw Error('Network access outside the loopback fixture')
    return connect.apply(this, args)
  }
}

module.exports = { now, write, fail, rpc, patch, track: (call, fn) => context.run(call, fn),
                   current: () => context.getStore() }
