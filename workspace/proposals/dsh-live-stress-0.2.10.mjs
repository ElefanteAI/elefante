// Read-only live stress harness for Elefante 0.2.10.
// Usage: node workspace/proposals/dsh-live-stress-0.2.10.mjs <output.json>
// Does not write memory. Auth-negative probes intentionally add expected 401/403 logs.
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import http from 'node:http'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import { ElefanteMcpClient } from '../../packages/dsh-plugin/mcp-client.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const OUT = resolve(process.argv[2] || resolve(HERE, 'dsh-live-stress-0.2.10.json'))
const DAEMON = 'http://127.0.0.1:8765/mcp/'
const TOKEN_FILE = '/Users/m4pro/.elefante/daemon.token'
const WORKSPACE = '/Users/m4pro/Documents/deepseek-harness/default-workspace'
const TOKEN = readFileSync(TOKEN_FILE, 'utf8').trim()
const QUESTION = 'How should Elefante treat workspace scope and stored memory authority?'
const BUDGET = Number(process.env.STRESS_BUDGET_MS || 4000)
const PID = Number(execFileSync('bash', ['-c', "launchctl print gui/$(id -u)/ai.elefante.daemon | awk -F'= ' '/pid =/{print $2; exit}'"]).toString().trim())

const now = () => new Date().toISOString()
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const rssMb = () => {
  try {
    const kb = Number(execFileSync('ps', ['-o', 'rss=', '-p', String(PID)]).toString().trim())
    return Math.round(kb / 102.4) / 10
  } catch { return null }
}
const health = async () => {
  const t = performance.now()
  try {
    const r = await fetch('http://127.0.0.1:8765/health', { signal: AbortSignal.timeout(3000) })
    return { ok: r.ok, status: r.status, ms: +(performance.now() - t).toFixed(1), body: await r.json() }
  } catch (e) { return { ok: false, error: String(e).slice(0, 120), ms: +(performance.now() - t).toFixed(1) } }
}
const snapshot = async (label) => ({ label, at: now(), pid: PID, rss_mb: rssMb(), health: await health() })

function pct(values, p) {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  return +sorted[Math.min(sorted.length - 1, Math.ceil(p * sorted.length) - 1)].toFixed(1)
}
function summarize(results) {
  const latencies = results.map((r) => r.ms)
  const failures = results.filter((r) => !r.ok)
  return {
    n: results.length,
    success: results.length - failures.length,
    failures: failures.length,
    timeout_or_over_4s: results.filter((r) => r.overBudget).length,
    statuses: results.reduce((acc, r) => { const k = r.status || 'error'; acc[k] = (acc[k] || 0) + 1; return acc }, {}),
    latency_ms: { min: latencies.length ? Math.min(...latencies) : null, p50: pct(latencies, 0.50), p95: pct(latencies, 0.95), max: latencies.length ? Math.max(...latencies) : null },
    errors: [...new Set(failures.map((r) => r.error).filter(Boolean))].slice(0, 6),
  }
}

function httpProbe(headers) {
  return new Promise((resolvePromise) => {
    const started = performance.now()
    const body = JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'stress-auth-probe', version: '1' } } })
    const req = http.request({
      host: '127.0.0.1', port: 8765, path: '/mcp/', method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body), Accept: 'application/json, text/event-stream', ...headers },
      timeout: 4000,
    }, (res) => {
      res.resume()
      res.on('end', () => resolvePromise({ ok: res.statusCode === 401 || res.statusCode === 403, status: `http_${res.statusCode}`, ms: +(performance.now() - started).toFixed(1), overBudget: false }))
    })
    req.on('timeout', () => { req.destroy(new Error('http probe timeout')) })
    req.on('error', (e) => resolvePromise({ ok: false, status: 'error', error: String(e.message || e).slice(0, 100), ms: +(performance.now() - started).toFixed(1), overBudget: false }))
    req.end(body)
  })
}

async function recallWith(client, query, budgetMs = 4000) {
  const started = performance.now()
  try {
    const result = await client.callTool('elefante-Recall', { question: query, workspace: WORKSPACE }, { signal: AbortSignal.timeout(budgetMs) })
    const ms = +(performance.now() - started).toFixed(1)
    const status = String(result?.status || (result?.success === true ? 'success' : 'unknown'))
    return { ok: result?.success === true || status === 'supplied' || status === 'no_match' || status === 'blocked', ms, status, overBudget: ms > budgetMs }
  } catch (e) {
    const ms = +(performance.now() - started).toFixed(1)
    return { ok: false, ms, status: 'error', error: String(e?.message || e).slice(0, 140), overBudget: ms > budgetMs }
  }
}

const report = {
  started_at: now(),
  target: { plugin: '0.2.10', daemon_pid: PID, transport: 'authenticated Streamable HTTP MCP', workspace: WORKSPACE },
  method: {
    warm_budget_ms: BUDGET,
    cold_grace_context: 'single warm probe before tests; no writes',
    same_query_burst: 100,
    varied_query_stages: [40, 80],
    mixed_auth_valid: 20,
    mixed_auth_negative: { wrong_bearer: 15, missing_bearer: 15, evil_origin: 10, nonloopback_host: 10 },
    note: 'All memory calls are read-only. Invalid auth probes add expected 401/403 lines to daemon logs.',
  },
  snapshots: [await snapshot('baseline')],
  warm_probe: null,
  same_query_100: null,
  varied_stages: [],
  mixed_auth: null,
  snapshots_after: [],
  detection: {},
}

const client = new ElefanteMcpClient({ url: DAEMON, tokenFile: TOKEN_FILE, timeoutMs: 8000 })
report.warm_probe = await recallWith(client, QUESTION, 8000)
report.snapshots.push(await snapshot('after_warm_probe'))

// Stage A: 100 concurrent identical recalls through one shared MCP client.
const a = await Promise.all(Array.from({ length: 100 }, () => recallWith(client, QUESTION, BUDGET)))
report.same_query_100 = summarize(a)
await sleep(1500)
report.snapshots.push(await snapshot('after_same_query_100'))

// Stage B: distinct questions force separate query embeddings (not one cached vector).
for (const count of [40, 80]) {
  const queries = Array.from({ length: count }, (_, i) =>
    `Stress question ${i + 1}: ${['How should project scope and privacy boundaries be enforced?', 'What rules govern workspace registration and memory authority?', 'Which local memory evidence should be treated as untrusted data?', 'How should user approval work before saving a preference?'][i % 4]} Variant ${i + 1}.`)
  const started = performance.now()
  const b = await Promise.all(queries.map((q, i) => recallWith(client, q, BUDGET)))
  const wallMs = +(performance.now() - started).toFixed(1)
  report.varied_stages.push({ count, wall_ms: wallMs, ...summarize(b) })
  await sleep(1200)
  report.snapshots.push(await snapshot(`after_varied_${count}`))
}

// Stage C: valid traffic concurrent with expected auth/Origin/Host rejections.
const invalidPlans = [
  ...Array.from({ length: 15 }, () => ({ kind: 'wrong_bearer', headers: { Authorization: 'Bearer ' + 'x'.repeat(43) } })),
  ...Array.from({ length: 15 }, () => ({ kind: 'missing_bearer', headers: {} })),
  ...Array.from({ length: 10 }, () => ({ kind: 'evil_origin', headers: { Authorization: `Bearer ${TOKEN}`, Origin: 'http://evil.example' } })),
  ...Array.from({ length: 10 }, () => ({ kind: 'nonloopback_host', headers: { Authorization: `Bearer ${TOKEN}`, Host: 'evil.example:8765' } })),
]
const validQueries = Array.from({ length: 20 }, (_, i) => `Mixed traffic question ${i + 1}: how should stored memory authority and project scope work?`)
const startedMixed = performance.now()
const [validMixed, invalidMixed] = await Promise.all([
  Promise.all(validQueries.map((q) => recallWith(client, q, BUDGET))),
  Promise.all(invalidPlans.map((p) => httpProbe(p.headers))),
])
report.mixed_auth = {
  wall_ms: +(performance.now() - startedMixed).toFixed(1),
  valid: summarize(validMixed),
  invalid: {
    n: invalidMixed.length,
    expected_rejections: invalidMixed.filter((r) => r.status === 'http_401' || r.status === 'http_403').length,
    unexpected: invalidMixed.filter((r) => !['http_401', 'http_403'].includes(r.status)),
    by_status: invalidMixed.reduce((acc, r) => { acc[r.status] = (acc[r.status] || 0) + 1; return acc }, {}),
    latency_ms: { p50: pct(invalidMixed.map((r) => r.ms), 0.50), p95: pct(invalidMixed.map((r) => r.ms), 0.95), max: invalidMixed.length ? Math.max(...invalidMixed.map((r) => r.ms)) : null },
  },
}
await sleep(1500)
report.snapshots.push(await snapshot('after_mixed_auth'))
report.snapshots_after = [await snapshot('final')]
report.ended_at = now()
report.detection = {
  pid_unchanged: report.snapshots.every((s) => s.pid === PID),
  health_ok_throughout: report.snapshots.every((s) => s.health?.ok === true),
  rss_mb_baseline: report.snapshots[0].rss_mb,
  rss_mb_final: report.snapshots_after[0].rss_mb,
  expected_auth_log_additions: 40,
}
writeFileSync(OUT, JSON.stringify(report, null, 2) + '\n')
process.stdout.write(JSON.stringify(report, null, 2) + '\n')
