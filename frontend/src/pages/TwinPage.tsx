import React, { useEffect, useRef, useState } from 'react'
import {
  Camera,
  Crosshair,
  Eye,
  Hand,
  Keyboard,
  Maximize2,
  Minimize2,
  MousePointerClick,
  Power,
  PowerOff,
  RefreshCw,
  Send,
  Unplug,
} from 'lucide-react'
import { api, wsUrl } from '../api'
import { SESSION_LABELS } from '../types'
import type { SessionTarget, TwinStatus } from '../types'

interface Props {
  twin: TwinStatus | null
  desktop: TwinStatus | null
  onRefreshTwin: () => Promise<void>
  onToast: (msg: string, isErr?: boolean) => void
}

const HOTKEYS: { label: string; payload: Record<string, any> }[] = [
  { label: 'ESC', payload: { type: 'key_press', key: 'ESC' } },
  { label: 'Enter', payload: { type: 'key_press', key: 'ENTER' } },
  { label: 'Space', payload: { type: 'key_press', key: 'SPACE' } },
  { label: 'F1', payload: { type: 'key_press', key: 'F1' } },
  { label: 'F2', payload: { type: 'key_press', key: 'F2' } },
  { label: 'F5', payload: { type: 'key_press', key: 'F5' } },
  { label: 'Win', payload: { type: 'key_press', key: 'WIN' } },
  { label: 'Alt+Enter', payload: { type: 'hotkey', keys: ['ALT', 'ENTER'] } },
  { label: 'Alt+F4', payload: { type: 'hotkey', keys: ['ALT', 'F4'] } },
  { label: '滚轮↑', payload: { type: 'wheel', delta: 240 } },
  { label: '滚轮↓', payload: { type: 'wheel', delta: -240 } },
]

export const TwinPage: React.FC<Props> = ({ twin: child, desktop, onRefreshTwin, onToast }) => {
  const [target, setTarget] = useState<SessionTarget>('twin')
  const twin = target === 'twin' ? child : desktop
  const targetName = SESSION_LABELS[target]
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [previewOn, setPreviewOn] = useState(true)
  const [quality, setQuality] = useState<'eco' | 'balanced' | 'hd'>('balanced')
  const [controlEnabled, setControlEnabled] = useState(false)
  const [touchMode, setTouchMode] = useState<'direct' | 'trackpad'>('direct')
  const [mouseBtn, setMouseBtn] = useState<'left' | 'right'>('left')
  const [fullscreen, setFullscreen] = useState(false)
  const [streamConnected, setStreamConnected] = useState(false)
  const [showKeyboard, setShowKeyboard] = useState(false)
  const [textToSend, setTextToSend] = useState('')

  const [cursor, setCursor] = useState({ x: 0.5, y: 0.5 })
  const trackpadRef = useRef<{ lastX: number; lastY: number; moved: boolean } | null>(null)

  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const inputWsRef = useRef<WebSocket | null>(null)

  const isActive = twin?.state === 'active'
  const sessionId = twin?.session_id

  // Lock background page scroll & allow ESC to exit fullscreen when not controlling
  useEffect(() => {
    if (!fullscreen) return
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !controlEnabled) setFullscreen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [fullscreen, controlEnabled])

  // Stream WebSocket lifecycle with auto-reconnect
  useEffect(() => {
    setStreamConnected(false)
    if (!isActive || !previewOn) return

    let disposed = false
    let socket: WebSocket | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined

    const connect = () => {
      const ws = new WebSocket(wsUrl(`/ws/twin/stream?quality=${quality}&target=${target}`))
      ws.binaryType = 'arraybuffer'
      socket = ws

      const drawFrame = (image: ImageBitmap | HTMLImageElement) => {
        const canvas = canvasRef.current
        if (disposed || ws.readyState !== WebSocket.OPEN || !canvas) return
        if (canvas.width !== image.width || canvas.height !== image.height) {
          canvas.width = image.width
          canvas.height = image.height
        }
        canvas.getContext('2d')?.drawImage(image, 0, 0)
      }

      ws.onopen = () => {
        if (!disposed) setStreamConnected(true)
      }
      ws.onclose = () => {
        if (disposed) return
        setStreamConnected(false)
        retryTimer = setTimeout(connect, 2500)
      }
      ws.onmessage = async (event) => {
        if (disposed || !(event.data instanceof ArrayBuffer) || event.data.byteLength <= 8) return
        const blob = new Blob([event.data.slice(8)], { type: 'image/jpeg' })
        try {
          const bitmap = await createImageBitmap(blob)
          drawFrame(bitmap)
          bitmap.close()
        } catch {
          if (disposed || ws.readyState !== WebSocket.OPEN) return
          const url = URL.createObjectURL(blob)
          const img = new Image()
          img.onload = () => {
            URL.revokeObjectURL(url)
            drawFrame(img)
          }
          img.onerror = () => URL.revokeObjectURL(url)
          img.src = url
        }
      }
    }

    connect()
    return () => {
      disposed = true
      clearTimeout(retryTimer)
      socket?.close()
    }
  }, [isActive, sessionId, previewOn, quality, target])

  useEffect(() => {
    if (!isActive || !controlEnabled) {
      inputWsRef.current?.close()
      inputWsRef.current = null
      return
    }
    const ws = new WebSocket(wsUrl(`/ws/twin/input?target=${target}`))
    inputWsRef.current = ws
    return () => {
      ws.close()
    }
  }, [isActive, sessionId, controlEnabled, target])

  const sendInput = (ev: Record<string, any>) => {
    const ws = inputWsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(ev))
    } else {
      api.sendTwinInput(ev, target).catch(() => {})
    }
  }

  const runAction = async (label: string, fn: () => Promise<any>) => {
    setBusyAction(label)
    try {
      await fn()
      await onRefreshTwin()
      onToast(`${label}完成`)
    } catch (err: any) {
      onToast(err.message || `${label}失败`, true)
    } finally {
      setBusyAction(null)
    }
  }

  const normCoords = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current
    if (!canvas) return null
    const rect = canvas.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) return null
    return {
      x: Math.max(0, Math.min(1, (clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (clientY - rect.top) / rect.height)),
    }
  }

  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!controlEnabled) return
    e.preventDefault()
    if (touchMode === 'trackpad') {
      trackpadRef.current = { lastX: e.clientX, lastY: e.clientY, moved: false }
      return
    }
    const pos = normCoords(e.clientX, e.clientY)
    if (!pos) return
    setCursor(pos)
    const btn = e.button === 2 ? 'right' : mouseBtn
    sendInput({ type: 'click', x: pos.x, y: pos.y, button: btn })
  }

  const handleCanvasPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!controlEnabled || touchMode !== 'trackpad' || !trackpadRef.current) return
    e.preventDefault()
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const dx = (e.clientX - trackpadRef.current.lastX) / Math.max(1, rect.width)
    const dy = (e.clientY - trackpadRef.current.lastY) / Math.max(1, rect.height)
    if (Math.abs(dx) > 0.002 || Math.abs(dy) > 0.002) trackpadRef.current.moved = true
    trackpadRef.current.lastX = e.clientX
    trackpadRef.current.lastY = e.clientY
    setCursor((prev) => {
      const nx = Math.max(0, Math.min(1, prev.x + dx * 1.4))
      const ny = Math.max(0, Math.min(1, prev.y + dy * 1.4))
      sendInput({ type: 'move', x: nx, y: ny })
      return { x: nx, y: ny }
    })
  }

  const handleCanvasPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!controlEnabled || touchMode !== 'trackpad' || !trackpadRef.current) return
    e.preventDefault()
    const wasTap = !trackpadRef.current.moved
    trackpadRef.current = null
    if (wasTap) sendInput({ type: 'click', x: cursor.x, y: cursor.y, button: mouseBtn })
  }

  const handleSendText = () => {
    if (!textToSend) return
    sendInput({ type: 'text', text: textToSend })
    setTextToSend('')
    onToast(`已发送文本到${targetName}`)
  }

  return (
    <div className="animate-fade-up space-y-4">
      {/* Lifecycle Control Card */}
      <div className="rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <span
              className={`h-3.5 w-3.5 rounded-full ${
                twin?.state === 'active'
                  ? 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.55)]'
                  : twin?.state === 'disconnected'
                    ? 'bg-amber-500'
                    : 'bg-slate-300 dark:bg-slate-600'
              }`}
            />
            <div>
              <div className="text-sm font-bold text-slate-900 dark:text-white">
                {twin?.state === 'active'
                  ? `${targetName}可用`
                  : twin?.state === 'disconnected'
                    ? `${targetName}已断连`
                    : `${targetName}不可用`}
              </div>
              <div className="text-xs text-slate-500 dark:text-slate-400">
                {twin?.state === 'active'
                  ? twin.foreground_process
                    ? `当前前台：${twin.foreground_process}`
                    : '下方可预览画面或开启触控操作'
                  : target === 'desktop'
                    ? '请先登录 Windows 主桌面'
                    : twin?.saved_account
                      ? '已配置自动登录'
                      : '未配置自动登录'}
              </div>
            </div>
          </div>

          <button
            onClick={() => onRefreshTwin()}
            className="rounded-xl border border-slate-200 bg-slate-50 p-2 text-slate-500 hover:bg-slate-100 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
            title="刷新状态"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>

        {target === 'twin' && (
          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <button
              disabled={!!busyAction || twin?.state === 'active'}
              onClick={() => runAction('开启分身', () => api.startTwin())}
              className="flex items-center justify-center gap-1.5 rounded-2xl bg-gradient-to-r from-emerald-500 to-teal-500 py-2.5 text-xs font-semibold text-white shadow-sm transition-all hover:brightness-105 disabled:opacity-35"
            >
              <Power className="h-4 w-4" />
              {busyAction === '开启分身' ? '开启中...' : '开启分身'}
            </button>

            <button
              disabled={!!busyAction || twin?.state !== 'disconnected'}
              onClick={() => runAction('重连分身', () => api.reconnectTwin())}
              className="flex items-center justify-center gap-1.5 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 py-2.5 text-xs font-semibold text-white shadow-sm transition-all hover:brightness-105 disabled:opacity-35"
            >
              <RefreshCw className="h-4 w-4" />
              {busyAction === '重连分身' ? '重连中...' : '重连分身'}
            </button>

            <button
              disabled={!!busyAction || twin?.state !== 'active'}
              onClick={() => runAction('断连分身', () => api.disconnectTwin())}
              className="flex items-center justify-center gap-1.5 rounded-2xl border border-amber-200 bg-amber-50 py-2.5 text-xs font-semibold text-amber-700 hover:bg-amber-100 disabled:opacity-35 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200"
            >
              <Unplug className="h-4 w-4" />
              {busyAction === '断连分身' ? '断连中...' : '断连分身'}
            </button>

            <button
              disabled={!!busyAction || twin?.state === 'closed'}
              onClick={() => {
                if (!window.confirm('彻底结束分身会注销子会话并关闭其中所有游戏，确定继续吗？')) return
                runAction('结束分身', () => api.stopTwin())
              }}
              className="flex items-center justify-center gap-1.5 rounded-2xl border border-rose-200 bg-rose-50 py-2.5 text-xs font-semibold text-rose-600 hover:bg-rose-100 disabled:opacity-35 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-200"
            >
              <PowerOff className="h-4 w-4" />
              {busyAction === '结束分身' ? '结束中...' : '结束分身'}
            </button>
          </div>
        )}

        {twin?.running_games && twin.running_games.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
            {twin.running_games.map((g) => (
              <span
                key={g.pid}
                className="rounded-xl border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-950/40 dark:text-indigo-200"
              >
                🎮 {g.name}
              </span>
            ))}
            <button
              onClick={() => runAction('激活游戏焦点', () => api.focusTwinGame(target))}
              className="ml-auto flex items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <Crosshair className="h-3.5 w-3.5" />
              切游戏到前台
            </button>
          </div>
        )}
      </div>

      {/* Live Preview Cinema Card */}
      <div
        className={
          fullscreen
            ? 'fixed inset-0 z-[100] flex h-[100dvh] w-[100vw] flex-col bg-slate-950'
            : 'overflow-hidden rounded-3xl border border-slate-200/80 bg-white shadow-card dark:border-slate-800 dark:bg-slate-900'
        }
      >
        <div
          className={`flex shrink-0 flex-wrap items-center gap-2 border-b px-3.5 py-2.5 ${
            fullscreen
              ? 'border-slate-800 bg-slate-900/95 text-slate-100'
              : 'border-slate-200/80 bg-slate-50/80 dark:border-slate-800 dark:bg-slate-950/80'
          }`}
        >
          <button
            onClick={() => setControlEnabled((v) => !v)}
            disabled={!isActive}
            className={`flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-all disabled:opacity-40 ${
              controlEnabled
                ? 'bg-emerald-600 text-white shadow-sm'
                : fullscreen
                  ? 'border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700'
                  : 'border border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
            }`}
          >
            {controlEnabled ? <Hand className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            {controlEnabled ? '操控已开启' : '只看防误触'}
          </button>

          {controlEnabled && (
            <>
              <button
                onClick={() => setTouchMode((m) => (m === 'direct' ? 'trackpad' : 'direct'))}
                className={`flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-medium ${
                  fullscreen
                    ? 'border-slate-700 bg-slate-800 text-slate-200'
                    : 'border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                }`}
              >
                <MousePointerClick className="h-3.5 w-3.5" />
                {touchMode === 'direct' ? '直点' : '触控板'}
              </button>
              <button
                onClick={() => setMouseBtn((b) => (b === 'left' ? 'right' : 'left'))}
                className={`rounded-xl border px-2.5 py-1.5 text-xs font-semibold ${
                  mouseBtn === 'right'
                    ? 'border-amber-400 bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-200'
                    : fullscreen
                      ? 'border-slate-700 bg-slate-800 text-slate-200'
                      : 'border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                }`}
              >
                {mouseBtn === 'left' ? '左键' : '右键'}
              </button>
            </>
          )}

          <select
            aria-label="预览画面"
            value={target}
            onChange={(event) => {
              inputWsRef.current?.close()
              inputWsRef.current = null
              trackpadRef.current = null
              setControlEnabled(false)
              setShowKeyboard(false)
              setStreamConnected(false)
              setTarget(event.target.value as SessionTarget)
            }}
            className="rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="twin">分身画面</option>
            <option value="desktop">主桌面画面</option>
          </select>

          <select
            value={quality}
            onChange={(e) => setQuality(e.target.value as any)}
            className={`rounded-xl border px-2.5 py-1.5 text-xs font-medium ${
              fullscreen
                ? 'border-slate-700 bg-slate-800 text-slate-200'
                : 'border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
            }`}
          >
            <option value="eco">省流 (540p)</option>
            <option value="balanced">均衡 (720p)</option>
            <option value="hd">清晰 (1080p)</option>
          </select>

          <button
            onClick={() => setShowKeyboard((v) => !v)}
            disabled={!isActive}
            className={`rounded-xl border p-1.5 disabled:opacity-40 ${
              showKeyboard
                ? 'border-indigo-400 bg-indigo-500/20 text-indigo-400'
                : fullscreen
                  ? 'border-slate-700 bg-slate-800 text-slate-200'
                  : 'border-slate-200 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
            }`}
            title="快捷键与文字输入"
          >
            <Keyboard className="h-4 w-4" />
          </button>

          <a
            href={`/api/v1/twin/screenshot?width=1920&quality=90&target=${target}`}
            target="_blank"
            rel="noreferrer"
            className={`rounded-xl border p-1.5 ${
              fullscreen
                ? 'border-slate-700 bg-slate-800 text-slate-200 hover:text-indigo-300'
                : 'border-slate-200 bg-white text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
            }`}
            title="下载高清原图"
          >
            <Camera className="h-4 w-4" />
          </a>

          <button
            onClick={() => setPreviewOn((v) => !v)}
            className={`ml-auto rounded-xl border px-2.5 py-1.5 text-xs font-medium ${
              fullscreen
                ? 'border-slate-700 bg-slate-800 text-slate-200'
                : 'border-slate-200 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
            }`}
          >
            {previewOn ? '暂停画面' : '恢复画面'}
          </button>

          <button
            onClick={() => setFullscreen((v) => !v)}
            className={`flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-semibold ${
              fullscreen
                ? 'border-indigo-500/60 bg-indigo-600 text-white hover:bg-indigo-500'
                : 'border-slate-200 bg-white text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
            }`}
            title={fullscreen ? '退出全屏' : '全屏放大'}
          >
            {fullscreen ? (
              <>
                <Minimize2 className="h-3.5 w-3.5" />
                <span>退出全屏</span>
              </>
            ) : (
              <Maximize2 className="h-4 w-4" />
            )}
          </button>
        </div>

        <div
          className={`relative flex items-center justify-center bg-slate-950 ${
            fullscreen ? 'min-h-0 min-w-0 flex-1 overflow-hidden p-1' : 'aspect-video w-full overflow-hidden'
          }`}
        >
          {isActive && previewOn ? (
            <>
              <canvas
                key={target}
                ref={canvasRef}
                onPointerDown={handleCanvasPointerDown}
                onPointerMove={handleCanvasPointerMove}
                onPointerUp={handleCanvasPointerUp}
                onContextMenu={(e) => {
                  e.preventDefault()
                  if (!controlEnabled) return
                  const pos = normCoords(e.clientX, e.clientY)
                  if (pos) sendInput({ type: 'right_click', x: pos.x, y: pos.y })
                }}
                className={`h-auto w-auto max-h-full max-w-full ${
                  controlEnabled ? 'touch-none cursor-crosshair' : 'cursor-default'
                }`}
              />
              {controlEnabled && touchMode === 'trackpad' && (
                <div
                  style={{ left: `${cursor.x * 100}%`, top: `${cursor.y * 100}%` }}
                  className="pointer-events-none absolute h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-emerald-400 bg-emerald-400/30 shadow"
                />
              )}
              {!streamConnected && (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-950/50 text-xs text-slate-200">
                  正在连接画面...
                </div>
              )}
            </>
          ) : (
            <div className="p-6 text-center text-sm text-slate-400">
              {isActive
                ? '画面已暂停'
                : target === 'twin'
                  ? '开启或重连分身后即可预览'
                  : '登录 Windows 主桌面后即可预览'}
            </div>
          )}
        </div>

        {showKeyboard && isActive && (
          <div
            className={`shrink-0 space-y-2.5 border-t p-3 pb-safe ${
              fullscreen
                ? 'border-slate-800 bg-slate-900'
                : 'border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950'
            }`}
          >
            <div className="flex flex-wrap gap-1.5">
              {HOTKEYS.map((hk) => (
                <button
                  key={hk.label}
                  onClick={() => sendInput(hk.payload)}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-semibold shadow-sm active:bg-indigo-600 active:text-white ${
                    fullscreen
                      ? 'border-slate-700 bg-slate-800 text-slate-200'
                      : 'border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                  }`}
                >
                  {hk.label}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                value={textToSend}
                onChange={(e) => setTextToSend(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSendText()}
                placeholder="输入要发送到分身窗口的文字（支持中文）..."
                className={`flex-1 rounded-xl border px-3 py-2 text-xs focus:border-indigo-500 focus:outline-none ${
                  fullscreen
                    ? 'border-slate-700 bg-slate-950 text-white placeholder:text-slate-400'
                    : 'border-slate-200 bg-white text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-white'
                }`}
              />
              <button
                onClick={handleSendText}
                className="flex items-center gap-1 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm"
              >
                <Send className="h-3.5 w-3.5" />
                发送
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
