import React, { useEffect, useState } from 'react'
import { Play, Plus, RotateCcw, Save, Sliders, Wrench, X } from 'lucide-react'
import { api } from '../api'
import type { FlowStep, NodeTemplate } from '../types'
import { ApRestockRules } from './ApRestockRules'
import { DynamicSchemaForm } from './DynamicSchemaForm'

interface Props {
  step: FlowStep | null
  phase: 'steps' | 'finally'
  template: NodeTemplate | null
  mode: 'drawer' | 'inline'
  isStandalone?: boolean
  disableRun?: boolean
  onClose?: () => void
  onUpdate: (next: FlowStep) => void
  onRunSingle: (step: FlowStep) => void
  onAddToFlow?: (step: FlowStep) => void
  onToast: (msg: string, isErr?: boolean) => void
}

export const NodeConfigPanel: React.FC<Props> = ({
  step,
  phase,
  template,
  mode,
  isStandalone = false,
  disableRun = false,
  onClose,
  onUpdate,
  onRunSingle,
  onAddToFlow,
  onToast,
}) => {
  const [tab, setTab] = useState<'config' | 'policy'>('config')
  const [toolDefaults, setToolDefaults] = useState<Record<string, any>>({})
  const [syncingTool, setSyncingTool] = useState(false)

  useEffect(() => {
    if (!step) return
    setTab('config')
    if (template?.config_file) {
      api
        .getTaskConfig(step.tool, step.task)
        .then((res) => setToolDefaults(res.effective_config || {}))
        .catch(() => setToolDefaults(template?.saved_config || template?.default_config || {}))
    } else {
      setToolDefaults(template?.default_config || {})
    }
  }, [step?.id, step?.tool, step?.task])

  useEffect(() => {
    if (mode !== 'drawer' || !step) return
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose?.()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [mode, step, onClose])

  if (!step) {
    if (mode === 'inline') {
      return (
        <div className="flex h-full min-h-[260px] flex-col items-center justify-center p-8 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-500 dark:bg-indigo-500/15 dark:text-indigo-300">
            <Sliders className="h-6 w-6" />
          </div>
          <div className="mt-3 text-sm font-semibold text-slate-700 dark:text-slate-200">点击任意步骤或任务</div>
          <p className="mt-1 text-xs leading-relaxed text-slate-400">
            可在此调整参数，并直接单任务试跑
          </p>
        </div>
      )
    }
    return null
  }

  const effectiveValues = {
    ...(template?.default_config || {}),
    ...toolDefaults,
    ...(step.config_overrides || {}),
  }

  const handleFieldChange = (key: string, val: any) => {
    onUpdate({
      ...step,
      config_overrides: {
        ...(step.config_overrides || {}),
        [key]: val,
      },
    })
  }

  const handleResetOverrides = () => {
    onUpdate({ ...step, config_overrides: {} })
    onToast('已恢复默认配置')
  }

  const handleSaveToToolDefault = async () => {
    if (!template?.config_file) return
    setSyncingTool(true)
    try {
      await api.saveTaskConfig(step.tool, step.task, effectiveValues)
      setToolDefaults(effectiveValues)
      onToast('已保存为默认配置')
    } catch (err: any) {
      onToast(err.message || '保存失败', true)
    } finally {
      setSyncingTool(false)
    }
  }

  const overrideCount = Object.keys(step.config_overrides || {}).length
  const badgeCls =
    step.tool === 'ok-nte'
      ? 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30'
      : step.tool === 'ok-ap'
        ? 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/20 dark:text-sky-200 dark:border-sky-500/30'
        : step.tool === 'ok-spa'
          ? 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/30'
          : step.tool === 'maa-petit'
            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/30'
            : 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'

  const content = (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      {/* Header */}
      <div className="flex shrink-0 items-start justify-between gap-2 border-b border-slate-200/80 px-4 py-3.5 dark:border-slate-800">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${badgeCls}`}>
              {step.tool === 'ok-nte'
                ? '异环'
                : step.tool === 'ok-ap'
                  ? '蓝原'
                  : step.tool === 'ok-spa'
                    ? '白银'
                    : step.tool === 'maa-petit'
                      ? '星布'
                      : '通用'}
            </span>
            {isStandalone && (
              <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">
                单任务试跑
              </span>
            )}
            <h3 className="truncate text-sm font-bold text-slate-900 dark:text-white">
              {template?.title || step.title || step.task}
            </h3>
          </div>
          {template?.description && template.description !== template.title && (
            <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-500 dark:text-slate-400">
              {template.description}
            </p>
          )}
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Tabs */}
      <div className="grid shrink-0 grid-cols-2 gap-1.5 border-b border-slate-200/80 bg-slate-50/70 px-4 py-2 dark:border-slate-800 dark:bg-slate-900/50">
        <button
          type="button"
          onClick={() => setTab('config')}
          className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all ${
            tab === 'config'
              ? 'bg-white text-indigo-600 shadow-sm dark:bg-slate-800 dark:text-indigo-300'
              : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
          }`}
        >
          <Sliders className="h-3.5 w-3.5" />
          参数配置 {overrideCount > 0 ? `(${overrideCount})` : ''}
        </button>
        <button
          type="button"
          onClick={() => setTab('policy')}
          className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all ${
            tab === 'policy'
              ? 'bg-white text-indigo-600 shadow-sm dark:bg-slate-800 dark:text-indigo-300'
              : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
          }`}
        >
          <Wrench className="h-3.5 w-3.5" />
          运行设置
        </button>
      </div>

      {/* Body */}
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-4">
        {tab === 'config' ? (
          <>
            {template ? (
              <DynamicSchemaForm
                fields={template?.fields || []}
                values={effectiveValues}
                overrides={step.config_overrides || {}}
                onChange={handleFieldChange}
              />
            ) : (
              <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                任务目录里找不到此节点。可在工具页刷新任务列表。
              </p>
            )}
            {step.tool === 'ok-ap' && step.task === 'HomeInventoryTask' && (
              <ApRestockRules onToast={onToast} />
            )}
          </>
        ) : (
          <div className="space-y-3">
            {!isStandalone && (
              <div className="flex items-center justify-between rounded-2xl border border-slate-200/80 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
                <div>
                  <div className="text-sm font-semibold text-slate-800 dark:text-white">启用此步骤</div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">关闭后运行时自动跳过</div>
                </div>
                <button
                  type="button"
                  onClick={() => onUpdate({ ...step, enabled: !step.enabled })}
                  className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                    step.enabled ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
                  }`}
                >
                  <span
                    className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                      step.enabled ? 'translate-x-6' : 'translate-x-1'
                    }`}
                  />
                </button>
              </div>
            )}

            {!isStandalone && phase !== 'finally' && (
              <div className="space-y-2 rounded-2xl border border-slate-200/80 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
                <label className="text-sm font-semibold text-slate-800 dark:text-white">失败时处理</label>
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { v: 'continue', label: '继续下一步' },
                    { v: 'stop', label: '中止流程' },
                  ].map((opt) => (
                    <button
                      key={opt.v}
                      type="button"
                      onClick={() => onUpdate({ ...step, on_error: opt.v as 'continue' | 'stop' })}
                      className={`rounded-xl border py-2 text-xs font-semibold transition-all ${
                        step.on_error === opt.v
                          ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-200'
                          : 'border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!isStandalone && (
              <div className="space-y-2 rounded-2xl border border-slate-200/80 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
                <label className="text-sm font-semibold text-slate-800 dark:text-white">失败重试次数</label>
                <div className="grid grid-cols-4 gap-1.5">
                  {[0, 1, 2, 3].map((n) => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => onUpdate({ ...step, retry: n })}
                      className={`rounded-xl border py-2 text-xs font-semibold transition-all ${
                        step.retry === n
                          ? 'border-indigo-500 bg-indigo-600 text-white shadow-sm'
                          : 'border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {n === 0 ? '不重试' : `${n} 次`}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2 rounded-2xl border border-slate-200/80 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between">
                <label className="text-sm font-semibold text-slate-800 dark:text-white">超时上限（秒）</label>
                <button
                  type="button"
                  onClick={() => onUpdate({ ...step, timeout_sec: step.timeout_sec === null ? 900 : null })}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                    step.timeout_sec === null
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                      : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
                  }`}
                >
                  {step.timeout_sec === null ? '无上限' : '设为无上限'}
                </button>
              </div>
              {step.timeout_sec !== null && (
                <input
                  type="number"
                  min={30}
                  value={step.timeout_sec}
                  onChange={(e) => onUpdate({ ...step, timeout_sec: Math.max(30, parseInt(e.target.value || '900', 10)) })}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
              )}
            </div>
          </div>
        )}
      </div>

      {/* Persistent Action Footer: Run Single always 1-tap away */}
      <div className="shrink-0 space-y-2 border-t border-slate-200/80 bg-slate-50/80 px-4 py-3 pb-safe dark:border-slate-800 dark:bg-slate-900/70">
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={disableRun}
            onClick={() => onRunSingle(step)}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 py-2.5 text-xs font-semibold text-white shadow-sm transition-all hover:brightness-105 active:scale-[0.98] disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {isStandalone ? '立即试跑' : '试跑这一步'}
          </button>
          {isStandalone && onAddToFlow && (
            <button
              type="button"
              onClick={() => onAddToFlow(step)}
              className="flex items-center gap-1 rounded-xl bg-indigo-600 px-3.5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500 active:scale-[0.98]"
            >
              <Plus className="h-3.5 w-3.5" />
              加入流程
            </button>
          )}
        </div>

        {(overrideCount > 0 || template?.config_file || (mode === 'drawer' && onClose)) && (
          <div className="flex flex-wrap items-center gap-2">
            {overrideCount > 0 && (
              <button
                type="button"
                onClick={handleResetOverrides}
                className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                恢复默认
              </button>
            )}
            {template?.config_file && (
              <button
                type="button"
                disabled={syncingTool}
                onClick={handleSaveToToolDefault}
                title="将当前参数保存为该任务的全局默认配置"
                className="flex items-center gap-1 rounded-xl border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-700 hover:bg-sky-100 disabled:opacity-50 dark:border-sky-500/40 dark:bg-sky-500/15 dark:text-sky-200"
              >
                <Save className="h-3.5 w-3.5" />
                {syncingTool ? '保存中...' : '设为默认'}
              </button>
            )}
            {mode === 'drawer' && onClose && (
              <button
                type="button"
                onClick={onClose}
                className="ml-auto rounded-xl bg-slate-200/80 px-4 py-1.5 text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                完成
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )

  if (mode === 'inline') {
    return content
  }

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.()
      }}
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/45 backdrop-blur-sm md:items-center md:p-4"
    >
      <div className="animate-fade-up flex max-h-[86dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl border border-slate-200/80 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-950 md:max-h-[84vh] md:rounded-3xl">
        {content}
      </div>
    </div>
  )
}
