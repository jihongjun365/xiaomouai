/**
 * utils/sse.ts —— 微信小程序端的 SSE（Server-Sent Events）流式请求封装。
 *
 * -----------------------------------------------------------------------
 * 【背景 & 技术限制说明】
 * 后端 POST /api/conversations/{id}/messages 返回 `Content-Type: text/event-stream`
 * 的分块流（每个事件形如 `data: {"delta": "xxx"}\n\n`，结束时发送
 * `event: done\ndata: {}\n\n`）。浏览器端通常会用 `EventSource` 或 `fetch` 的
 * ReadableStream 处理，但微信小程序环境**不提供** `EventSource`、也不提供
 * 标准 `fetch` 的流式 body（小程序的 `wx.request` 默认会等整包响应完成才回调
 * `success`，无法做到边收边渲染）。
 *
 * 微信基础库 2.32.3 起，`wx.request` 增加了实验性的分块接收能力：
 *   1. 调用 `wx.request` 时传入 `enableChunked: true`；
 *   2. 返回的 `RequestTask` 对象上调用 `.onChunkReceived(callback)`，
 *      回调参数为 `{ data: ArrayBuffer }`，是尚未解码的二进制分片；
 *   3. 这是微信目前官方推荐的"流式/AI 对话打字机效果"实现方案
 *      （小程序官方文档 "分片传输" / chunked transfer 章节）。
 *
 * 限制与注意事项：
 *   - `enableChunked` 依赖基础库版本（>= 2.32.3），低版本客户端会降级为
 *     一次性返回整包响应；本封装里做了自动降级处理（见下方 `fail/complete`
 *     兜底逻辑 + `onChunkReceived` 不触发时的整包解析）。
 *   - 小程序 JSCore 环境不保证提供 `TextDecoder`，因此不能直接
 *     `new TextDecoder().decode(arrayBuffer)`；分片又可能把一个多字节 UTF-8
 *     字符切断在两个 chunk 之间。本文件手写了一个「增量 UTF-8 解码器」，
 *     把每次收到的字节在内部缓冲，只有解码出完整字符才输出，不完整的尾部
 *     字节留到下一个 chunk 继续拼接，避免出现乱码。
 *   - uni-app 的 `uni.request` 跨端抽象目前对 `enableChunked` /
 *     `onChunkReceived` 的支持并不稳定（不同编译目标、不同 HBuilderX 版本
 *     行为不一致），因此本文件在编译到微信小程序时使用
 *     `#ifdef MP-WEIXIN` 条件编译，直接调用全局 `wx.request` 原生 API，
 *     跳过 uni 的封装层，以保证分片回调一定可用；在其他平台（H5 等）则走
 *     「等待完整响应 -> 本地模拟打字机逐字输出」的兼容降级路径。
 * -----------------------------------------------------------------------
 */
import { BASE_URL, REQUEST_TIMEOUT } from './config'
import { getToken } from './request'

export interface SseEvent {
  /** SSE 的 event 字段，未显式指定时为 'message' */
  event: string
  /** data 字段的原始字符串（未 JSON.parse） */
  raw: string
}

export interface StreamChatHandlers {
  /** 收到一段增量文本（即后端 {"delta": "..."} ）*/
  onDelta: (delta: string) => void
  /** 流正常结束（收到 event: done）*/
  onDone: () => void
  /** 流被后端判定失败/内容被拒绝（{"error": "...", "message": "..."}）*/
  onError: (code: string, message: string) => void
  /** 网络层失败（连接失败、超时等），与业务 onError 区分 */
  onNetworkError?: (message: string) => void
}

/** 可用于中途取消请求的句柄 */
export interface StreamTask {
  abort: () => void
}

/**
 * 增量 UTF-8 解码器：管理跨 chunk 的半截字节，逐步吐出完整字符串。
 * 不依赖 TextDecoder，手写实现以保证在微信小程序 JSCore 中可用。
 */
function createUtf8Decoder() {
  let pending: number[] = []

  function decodeChunk(bytes: Uint8Array): string {
    const all = pending.length ? pending.concat(Array.from(bytes)) : Array.from(bytes)
    let i = 0
    let out = ''
    let lastCompleteIndex = 0

    while (i < all.length) {
      const byte = all[i]
      let charLen = 1
      if ((byte & 0x80) === 0) {
        charLen = 1
      } else if ((byte & 0xe0) === 0xc0) {
        charLen = 2
      } else if ((byte & 0xf0) === 0xe0) {
        charLen = 3
      } else if ((byte & 0xf8) === 0xf0) {
        charLen = 4
      }
      if (i + charLen > all.length) {
        // 该字符的字节还没收全，留给下一次 chunk 继续拼接
        break
      }
      i += charLen
      lastCompleteIndex = i
    }

    const completeBytes = all.slice(0, lastCompleteIndex)
    pending = all.slice(lastCompleteIndex)
    out = bytesToUtf8String(completeBytes)
    return out
  }

  function flush(): string {
    // 流结束时，若仍有残留字节（理论上不应发生），尽量解码输出，避免丢字。
    const out = pending.length ? bytesToUtf8String(pending) : ''
    pending = []
    return out
  }

  return { decodeChunk, flush }
}

/** 将完整的 UTF-8 字节数组解码为 JS 字符串（手写版，兼容无 TextDecoder 环境）。*/
function bytesToUtf8String(bytes: number[]): string {
  let result = ''
  let i = 0
  while (i < bytes.length) {
    const b0 = bytes[i]
    if (b0 < 0x80) {
      result += String.fromCharCode(b0)
      i += 1
    } else if ((b0 & 0xe0) === 0xc0) {
      const b1 = bytes[i + 1] ?? 0
      const code = ((b0 & 0x1f) << 6) | (b1 & 0x3f)
      result += String.fromCharCode(code)
      i += 2
    } else if ((b0 & 0xf0) === 0xe0) {
      const b1 = bytes[i + 1] ?? 0
      const b2 = bytes[i + 2] ?? 0
      const code = ((b0 & 0x0f) << 12) | ((b1 & 0x3f) << 6) | (b2 & 0x3f)
      result += String.fromCharCode(code)
      i += 3
    } else if ((b0 & 0xf8) === 0xf0) {
      const b1 = bytes[i + 1] ?? 0
      const b2 = bytes[i + 2] ?? 0
      const b3 = bytes[i + 3] ?? 0
      let code = ((b0 & 0x07) << 18) | ((b1 & 0x3f) << 12) | ((b2 & 0x3f) << 6) | (b3 & 0x3f)
      // 转换为代理对以在 UTF-16 字符串中正确表示（emoji 等 4 字节字符）
      code -= 0x10000
      const high = 0xd800 + (code >> 10)
      const low = 0xdc00 + (code & 0x3ff)
      result += String.fromCharCode(high, low)
      i += 4
    } else {
      // 非法字节，跳过避免死循环
      i += 1
    }
  }
  return result
}

/**
 * 解析 SSE 文本缓冲区，按 "\n\n" 切分事件块，返回解析出的完整事件数组，
 * 并把尚未凑成完整事件的尾部文本作为剩余 buffer 返回。
 */
function parseSseBuffer(buffer: string): { events: SseEvent[]; rest: string } {
  const events: SseEvent[] = []
  const blocks = buffer.split('\n\n')
  // 最后一块可能是不完整事件，留到下一次拼接
  const rest = blocks.pop() ?? ''

  for (const block of blocks) {
    if (!block.trim()) continue
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) {
        eventName = line.slice('event:'.length).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice('data:'.length).trim())
      }
    }
    events.push({ event: eventName, raw: dataLines.join('\n') })
  }
  return { events, rest }
}

/** 统一处理一个解析出的 SSE 事件，分发给业务回调。*/
function dispatchEvent(evt: SseEvent, handlers: StreamChatHandlers): boolean {
  // 返回 true 表示流应当结束
  if (evt.event === 'done') {
    handlers.onDone()
    return true
  }
  if (!evt.raw) return false
  try {
    const payload = JSON.parse(evt.raw) as { delta?: string; done?: boolean; error?: string; message?: string }
    if (typeof payload.delta === 'string') {
      handlers.onDelta(payload.delta)
    }
    if (payload.error) {
      handlers.onError(payload.error, payload.message || 'AI 生成失败')
    }
    if (payload.done) {
      // 部分实现里 done 信号会先于 "event: done" 到达，这里不强制结束，
      // 真正的结束以 "event: done" 为准，避免重复触发。
    }
  } catch (e) {
    console.warn('[sse] 解析事件数据失败', evt.raw, e)
  }
  return false
}

/**
 * 发起一次流式对话请求。
 * @param conversationId 会话 ID
 * @param body 请求体，对齐后端 MessageCreate { content, skill_id?, style_params? }
 */
export function streamChatMessage(
  conversationId: number | string,
  body: { content: string; skill_id?: number | null; style_params?: Record<string, unknown> | null },
  handlers: StreamChatHandlers,
): StreamTask {
  const url = `${BASE_URL}/api/conversations/${conversationId}/messages`
  const token = getToken()
  const header: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (token) header.Authorization = `Bearer ${token}`

  // #ifdef MP-WEIXIN
  // ------- 微信小程序：优先尝试基础库分片接收（打字机效果的核心实现） -------
  const decoder = createUtf8Decoder()
  let finished = false
  let sawAnyChunk = false

  // wx 为微信小程序运行时注入的全局对象，TS 类型声明交由 @dcloudio/types 提供；
  // 这里用 any 兜底以兼容低版本 @dcloudio/types 中尚未补全 enableChunked 类型的情况。
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const wxAny = wx as any

  const task = wxAny.request({
    url,
    method: 'POST',
    data: body,
    header,
    timeout: REQUEST_TIMEOUT,
    responseType: 'arraybuffer', // 以二进制方式接收，避免小程序对非 JSON Content-Type 的解析报错
    enableChunked: true, // 关键参数：开启分片传输（基础库 >= 2.32.3）
    success: (res: { statusCode: number; data: ArrayBuffer }) => {
      // 仅当从未收到过分片回调时才走这里（说明基础库不支持 enableChunked，
      // 服务器把完整响应体一次性返回了），此时对完整内容做一次性解析。
      if (sawAnyChunk || finished) return
      if (res.statusCode >= 200 && res.statusCode < 300) {
        const text = bytesToUtf8String(Array.from(new Uint8Array(res.data)))
        replayFullText(text, handlers)
      } else {
        handlers.onNetworkError?.(`请求失败（${res.statusCode}）`)
      }
    },
    fail: (err: { errMsg?: string }) => {
      if (finished) return
      finished = true
      handlers.onNetworkError?.(err?.errMsg || '网络连接失败')
    },
  })

  let sseBuffer = ''
  if (typeof task.onChunkReceived === 'function') {
    task.onChunkReceived((chunk: { data: ArrayBuffer }) => {
      sawAnyChunk = true
      if (finished) return
      const text = decoder.decodeChunk(new Uint8Array(chunk.data))
      sseBuffer += text
      const { events, rest } = parseSseBuffer(sseBuffer)
      sseBuffer = rest
      for (const evt of events) {
        const shouldStop = dispatchEvent(evt, handlers)
        if (shouldStop) {
          finished = true
          break
        }
      }
    })
  }

  return {
    abort: () => {
      finished = true
      task.abort?.()
    },
  }
  // #endif

  // #ifndef MP-WEIXIN
  // ------- 非微信小程序平台（H5 / App 调试等）兜底方案 -------
  // 该路径下没有分片 API，只能等待完整响应后再本地模拟"逐字输出"，
  // 用户体验上仍有打字机效果，但不是真正意义上的网络流式。
  let aborted = false
  uni.request({
    url,
    method: 'POST',
    data: body,
    header,
    timeout: REQUEST_TIMEOUT,
    success: (res) => {
      if (aborted) return
      if (res.statusCode >= 200 && res.statusCode < 300) {
        const text = typeof res.data === 'string' ? res.data : JSON.stringify(res.data)
        replayFullText(text, handlers)
      } else {
        handlers.onNetworkError?.(`请求失败（${res.statusCode}）`)
      }
    },
    fail: (err) => {
      if (aborted) return
      handlers.onNetworkError?.(err?.errMsg || '网络连接失败')
    },
  })
  return {
    abort: () => {
      aborted = true
    },
  }
  // #endif
}

/**
 * 兜底路径：拿到完整 SSE 文本后，先完整解析出所有 delta 拼接为全文，
 * 再用定时器模拟逐字吐出，呈现与真流式一致的打字机视觉效果。
 */
function replayFullText(fullSseText: string, handlers: StreamChatHandlers): void {
  const { events } = parseSseBuffer(`${fullSseText}\n\n`)
  let fullText = ''
  let errorInfo: { code: string; message: string } | null = null
  for (const evt of events) {
    if (evt.event === 'done') continue
    if (!evt.raw) continue
    try {
      const payload = JSON.parse(evt.raw) as { delta?: string; error?: string; message?: string }
      if (typeof payload.delta === 'string') fullText += payload.delta
      if (payload.error) errorInfo = { code: payload.error, message: payload.message || 'AI 生成失败' }
    } catch {
      // ignore
    }
  }

  if (errorInfo) {
    handlers.onError(errorInfo.code, errorInfo.message)
    return
  }

  if (!fullText) {
    handlers.onDone()
    return
  }

  let index = 0
  const timer = setInterval(() => {
    // 每次吐出 1~2 个字符，兼顾速度与效果
    const step = fullText.slice(index, index + 2)
    index += 2
    handlers.onDelta(step)
    if (index >= fullText.length) {
      clearInterval(timer)
      handlers.onDone()
    }
  }, 30)
}
