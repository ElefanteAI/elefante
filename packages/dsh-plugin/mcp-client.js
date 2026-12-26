/**
 * Small Streamable HTTP MCP client for the Elefante daemon.
 *
 * Only POST is used for JSON-RPC. This avoids opening an SSE stream for a
 * synchronous tool call and keeps the plugin independent of Harness packages.
 */

import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const DEFAULT_TIMEOUT_MS = 75_000
const PROTOCOL_VERSION = '2025-06-18'

function defaultDaemonTokenFile() {
  return join(homedir(), '.elefante', 'daemon.token')
}

function abortReason(signal) {
  return signal?.reason instanceof Error
    ? signal.reason
    : new DOMException('The operation was aborted', 'AbortError')
}

function decodeBody(text, response, expectedId) {
  if (!text.trim()) return null
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('text/event-stream')) {
    const messages = []
    for (const block of text.split(/\r?\n\r?\n/)) {
      const data = block
        .split(/\r?\n/)
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trimStart())
        .join('\n')
      if (!data || data === '[DONE]') continue
      try {
        messages.push(JSON.parse(data))
      } catch {
        // Ignore an unrelated event; a response matching this request is required.
      }
    }
    return messages.find((message) => message?.id === expectedId) ?? messages.at(-1) ?? null
  }
  return JSON.parse(text)
}

export class ElefanteMcpClient {
  constructor({
    url = 'http://127.0.0.1:8765/mcp/',
    timeoutMs = DEFAULT_TIMEOUT_MS,
    fetchImpl = fetch,
    token = '',
    tokenFile,
  } = {}) {
    if (typeof url !== 'string' || !url.trim()) {
      throw new Error('Elefante daemon URL must be a non-empty string')
    }
    this.url = url
    this.timeoutMs = timeoutMs
    this.fetchImpl = fetchImpl
    this.token = typeof token === 'string' ? token.trim() : ''
    // null explicitly disables token-file lookup (useful for isolated tests).
    this.tokenFile = tokenFile === undefined ? defaultDaemonTokenFile() : tokenFile
    this.sessionId = null
    this.connecting = null
    this.nextId = 1
  }

  _authorization() {
    if (this.token) return this.token
    const environmentToken = (process.env.ELEFANTE_DAEMON_TOKEN ?? '').trim()
    if (environmentToken) return environmentToken
    if (!this.tokenFile) return ''
    try {
      return readFileSync(this.tokenFile, 'utf8').trim()
    } catch (error) {
      if (error?.code === 'ENOENT') return ''
      throw new Error(
        `Elefante daemon token file could not be read at ${this.tokenFile}.`,
        { cause: error },
      )
    }
  }

  async _post(message, { sessionId, signal } = {}) {
    if (signal?.aborted) throw abortReason(signal)
    const timeout = AbortSignal.timeout(this.timeoutMs)
    const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout
    const headers = {
      'content-type': 'application/json',
      accept: 'application/json, text/event-stream',
      'x-elefante-client-tool': 'deepseek-harness',
    }
    const authorization = this._authorization()
    if (authorization) headers.authorization = `Bearer ${authorization}`
    if (sessionId) headers['mcp-session-id'] = sessionId

    let response
    try {
      response = await this.fetchImpl(this.url, {
        method: 'POST',
        headers,
        body: JSON.stringify(message),
        signal: requestSignal,
      })
    } catch (error) {
      if (signal?.aborted) throw abortReason(signal)
      if (error?.name === 'TimeoutError') {
        throw new Error(`Elefante daemon timed out after ${this.timeoutMs} ms`)
      }
      throw new Error(
        `Elefante daemon unavailable at ${this.url}. Check that Elefante is running. (${error?.message ?? error})`,
        { cause: error },
      )
    }

    let text
    try {
      text = await response.text()
    } catch (error) {
      if (signal?.aborted) throw abortReason(signal)
      if (error?.name === 'TimeoutError') {
        throw new Error(`Elefante daemon timed out after ${this.timeoutMs} ms`)
      }
      throw error
    }

    if (!response.ok) {
      const failure = new Error(
        response.status === 401
          ? 'Elefante daemon rejected the request (HTTP 401). The plugin must read the same local bearer token as the daemon (~/.elefante/daemon.token, or the configured daemonTokenFile).'
          : `Elefante daemon rejected the request (HTTP ${response.status})`,
      )
      failure.httpStatus = response.status
      failure.responseBody = text.slice(0, 500)
      throw failure
    }

    return {
      response,
      message: decodeBody(text, response, message.id),
    }
  }

  async _initialize() {
    const id = this.nextId++
    const initialized = await this._post({
      jsonrpc: '2.0',
      id,
      method: 'initialize',
      params: {
        protocolVersion: PROTOCOL_VERSION,
        capabilities: {},
        clientInfo: { name: 'deepseek-harness', version: '0.1.0' },
      },
    })
    if (initialized.message?.error) {
      throw new Error(`Elefante initialize failed: ${initialized.message.error.message ?? 'unknown error'}`)
    }
    const sessionId = initialized.response.headers.get('mcp-session-id')
    if (!sessionId) throw new Error('Elefante daemon did not return an MCP session id')

    await this._post(
      { jsonrpc: '2.0', method: 'notifications/initialized' },
      { sessionId },
    )
    this.sessionId = sessionId
    return sessionId
  }

  async _ensureSession(signal) {
    if (this.sessionId) return this.sessionId
    if (signal?.aborted) throw abortReason(signal)
    if (!this.connecting) {
      const pending = this._initialize()
      const connecting = pending.finally(() => {
        if (this.connecting === connecting) this.connecting = null
      })
      // A caller deadline may abandon the shared handshake while another
      // request (or the next prompt) can still use it. Mark the stored promise
      // handled so an abandoned connection failure does not surface as an
      // unhandled rejection; waiters still receive the real rejection.
      connecting.catch(() => {})
      this.connecting = connecting
    }
    const connecting = this.connecting
    if (!signal) return connecting
    return await new Promise((resolve, reject) => {
      if (signal.aborted) {
        reject(abortReason(signal))
        return
      }
      const onAbort = () => {
        cleanup()
        reject(abortReason(signal))
      }
      const cleanup = () => signal.removeEventListener('abort', onAbort)
      signal.addEventListener('abort', onAbort, { once: true })
      connecting.then(
        (value) => {
          cleanup()
          resolve(value)
        },
        (error) => {
          cleanup()
          reject(error)
        },
      )
    })
  }

  _invalidate(sessionId) {
    if (this.sessionId === sessionId) this.sessionId = null
  }

  reset() {
    this.sessionId = null
    this.connecting = null
  }

  async callTool(name, args = {}, { signal } = {}) {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      const sessionId = await this._ensureSession(signal)
      if (signal?.aborted) throw abortReason(signal)
      const id = this.nextId++
      try {
        const { message } = await this._post(
          {
            jsonrpc: '2.0',
            id,
            method: 'tools/call',
            params: { name, arguments: args },
          },
          { sessionId, signal },
        )
        if (!message) throw new Error('Elefante returned an empty MCP response')
        if (message.error) {
          throw new Error(`Elefante ${name} failed: ${message.error.message ?? 'unknown error'}`)
        }
        const result = message.result
        if (!result || typeof result !== 'object') {
          throw new Error(`Elefante ${name} returned no tool result`)
        }
        const text = Array.isArray(result.content)
          ? result.content
            .filter((block) => block?.type === 'text' && typeof block.text === 'string')
            .map((block) => block.text)
            .join('\n')
          : ''
        if (result.isError) {
          throw new Error(text || `Elefante ${name} failed`)
        }
        if (result.structuredContent !== undefined) return result.structuredContent
        if (text) {
          try {
            return JSON.parse(text)
          } catch {
            return text
          }
        }
        return null
      } catch (error) {
        if (attempt === 0 && error?.httpStatus === 404) {
          this._invalidate(sessionId)
          continue
        }
        if (error?.httpStatus !== undefined) {
          const wrapped = new Error(
            `Elefante daemon rejected ${name} (HTTP ${error.httpStatus})`,
            { cause: error },
          )
          wrapped.httpStatus = error.httpStatus
          throw wrapped
        }
        throw error
      }
    }
    throw new Error(`Elefante ${name} failed after reconnecting`)
  }
}
