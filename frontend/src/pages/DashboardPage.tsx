import React, { useEffect, useState } from 'react'
import {
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileText,
  Image as ImageIcon,
  Monitor,
  Play,
  Plus,
  SkipForward,
  Sparkles,
  Square,
  Trash2,
  Workflow,
  XCircle,
} from 'lucide-react'
import { api } from '../api'
import { SESSION_LABELS } from '../types'
import type { SessionTarget } from '../types'
import type { FlowDoc, RunRecord, ScheduleItem, TwinStatus } from '../types'

interface Props {
  flows: FlowDoc[]
  runs: RunRecord[]
  activeRunId: string | null
  runTarget: SessionTarget
  liveLogs: string[]
  twin: TwinStatus | null
  onRefresh: () => void
  onGoFlows: (flowId: string) => void
  onGoTwin: () => void
  onToast: (msg: string, isErr?: boolean) => void
}

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日']

const STATUS_BADGE: Record<string, { text: string; cls: string }> = {
  running: {
    text: '运行中',
    cls: 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/40',
  },
  completed: {
    text: '已完成',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40',
  },
  skipped: {
    text: '已跳过',
    cls: 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  },
  unconfirmed: {
    text: '待核实',
    cls: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/40',
  },
  failed: {
    text: '失败',
    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/20 dark:text-rose-300 dark:border-rose-500/40',
  },
  cancelled: {
    text: '已停止',
    cls: 'bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700',
  },
}

export const DashboardPage: React.FC<Props> = ({
  flows,
  runs,
  activeRunId,
  runTarget,
  liveLogs,
  twin,
  onRefresh,
  onGoFlows,
  onGoTwin,
  onToast,
}) => {
  const [expandedRunId, setExpandedRunId] = useState<string | null>(null)
  const [runDetail, setRunDetail] = useState<RunRecord | null>(null)
  const [logModal, setLogModal] = useState<{ title: string; text: string } | null>(null)
  const [imgModal, setImgModal] = useState<string | null>(null)

  const [schedules, setSchedules] = useState<ScheduleItem[]>([])
  const [showNewSched, setShowNewSched] = useState(false)
  const [schedForm, setSchedForm] = useState({
    name: '每日自动清日常',
    flow_id: '',
    time_of_day: '06:30',
    days_of_week: [1, 2, 3, 4, 5, 6, 7],
    auto_start_twin: true,
    after_action: 'disconnect' as 'keep' | 'disconnect' | 'stop',
  })

  const activeRun = runs.find((r) => r.id === activeRunId) || null

  const loadSchedules = async () => {
    try {
      setSchedules(await api.listSchedules())
    } catch {}
  }

  useEffect(() => {
    loadSchedules()
  }, [])

  useEffect(() => {
    if (!schedForm.flow_id && flows.length) {
      setSchedForm((f) => ({ ...f, flow_id: flows[0].id }))
    }
  }, [flows])

  const handleStartFlow = async (flow: FlowDoc) => {
    try {
      await api.startRun({ flow_id: flow.id, target: runTarget })
      onToast(`已启动「${flow.name}」`)
      onRefresh()
    } catch (err: any) {
      onToast(err.message || '启动失败', true)
    }
  }

  const handleStopRun = async () => {
    try {
      const r = await api.stopRun(runTarget)
      onToast(r.message, !r.ok)
    } catch (err: any) {
      onToast(err.message || '停止失败', true)
    }
  }

  const toggleExpandRun = async (rid: string) => {
    if (expandedRunId === rid) {
      setExpandedRunId(null)
      setRunDetail(null)
      return
    }
    setExpandedRunId(rid)
    try {
      setRunDetail(await api.getRun(rid))
    } catch (err: any) {
      onToast(err.message || '读取详情失败', true)
    }
  }

  const openLogFile = async (rid: string, filename: string) => {
    try {
      const txt = await api.getRunLog(rid, filename)
      setLogModal({ title: filename, text: txt || '（日志为空）' })
    } catch (err: any) {
      onToast(err.message || '读取日志失败', true)
    }
  }

  const handleCreateSchedule = async () => {
    if (!schedForm.flow_id || !schedForm.name.trim()) return
    try {
      await api.createSchedule({ ...schedForm, enabled: true })
      setShowNewSched(false)
      loadSchedules()
      onToast('定时计划已创建')
    } catch (err: any) {
      onToast(err.message || '创建失败', true)
    }
  }

  return (
    <div className="animate-fade-up space-y-6">
      {/* Bento Hero Overview */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
        <button
          onClick={onGoTwin}
          className="group relative overflow-hidden rounded-3xl border border-slate-200/80 bg-white p-5 text-left shadow-card transition-all hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300">
              <Monitor className="h-5 w-5" />
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                twin?.state === 'active'
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                  : twin?.state === 'disconnected'
                    ? 'bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                    : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  twin?.state === 'active'
                    ? 'bg-emerald-500 animate-pulse'
                    : twin?.state === 'disconnected'
                      ? 'bg-amber-500'
                      : 'bg-slate-400'
                }`}
              />
              {twin?.state === 'active' ? '在线' : twin?.state === 'disconnected' ? '已断连' : '未开启'}
            </span>
          </div>
          <div className="mt-4 text-base font-bold text-slate-900 dark:text-white">桌面分身</div>
          <div className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
            {twin?.running_games?.length
              ? `运行中：${twin.running_games.map((g) => g.name).join('、')}`
              : '查看实时画面与操控'}
          </div>
        </button>

        <div className="rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-sky-50 text-sky-600 dark:bg-sky-500/20 dark:text-sky-300">
              <Workflow className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {flows.length} 个流程
            </span>
          </div>
          <div className="mt-4 text-base font-bold text-slate-900 dark:text-white">
            {activeRun?.pause_state === 'paused' ? '已暂停'
              : activeRun?.pause_state === 'pausing' ? '正在暂停'
                : activeRun ? '正在运行' : '空闲中'}
          </div>
          <div className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
            {activeRun ? `${SESSION_LABELS[runTarget]} · ${activeRun.flow_name}` : `选择下方流程，在${SESSION_LABELS[runTarget]}启动`}
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-violet-50 text-violet-600 dark:bg-violet-500/20 dark:text-violet-300">
              <CalendarClock className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-violet-50 px-2.5 py-1 text-[11px] font-semibold text-violet-700 dark:bg-violet-500/20 dark:text-violet-300">
              {schedules.filter((s) => s.enabled).length} 个已启用
            </span>
          </div>
          <div className="mt-4 text-base font-bold text-slate-900 dark:text-white">定时任务</div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            按设定时间自动执行日常
          </div>
        </div>
      </div>

      {/* Active Running Banner */}
      {activeRun && (
        <section className="overflow-hidden rounded-3xl border border-indigo-200 bg-gradient-to-br from-indigo-50 via-white to-sky-50 p-5 shadow-card-hover dark:border-indigo-500/40 dark:from-indigo-950/50 dark:via-slate-900 dark:to-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 animate-ping rounded-full bg-indigo-500" />
                <h2 className="text-base font-bold text-slate-900 dark:text-white">{activeRun.flow_name}</h2>
              </div>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">开始时间：{activeRun.started_at}</p>
            </div>
            <button
              onClick={handleStopRun}
              className="flex items-center gap-1.5 rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-rose-600"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              停止运行
            </button>
          </div>

          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-indigo-100 dark:bg-slate-800">
            <div className="shimmer-bar h-full w-full rounded-full bg-gradient-to-r from-indigo-500 via-sky-500 to-indigo-500" />
          </div>

          <div className="mt-4 space-y-2">
            {activeRun.steps.map((s, idx) => {
              const badge = STATUS_BADGE[s.status] || STATUS_BADGE.running
              return (
                <div
                  key={idx}
                  className="flex items-center justify-between gap-2 rounded-2xl border border-slate-200/80 bg-white/90 px-3.5 py-2.5 dark:border-slate-800 dark:bg-slate-950/70"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-semibold text-slate-800 dark:text-slate-100">{s.title || s.task}</span>
                      {s.phase === 'finally' && (
                        <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-500/20 dark:text-amber-300">
                          收尾
                        </span>
                      )}
                    </div>
                    {s.detail && <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{s.detail}</p>}
                  </div>
                  <span className={`shrink-0 rounded-lg border px-2 py-0.5 text-[11px] font-semibold ${badge.cls}`}>
                    {badge.text}
                  </span>
                </div>
              )
            })}
          </div>

          {liveLogs.length > 0 && (
            <div className="mt-3 max-h-36 overflow-y-auto rounded-2xl border border-slate-200 bg-slate-900 p-3 font-mono text-[11px] text-slate-200 dark:border-slate-700">
              {liveLogs.slice(-30).map((line, i) => (
                <div key={i} className="leading-relaxed">
                  {line}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Quick Launch Flows */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-indigo-500" />
          <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">快捷启动</h2>
        </div>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          {flows.map((flow) => {
            const enabledSteps = flow.steps.filter((s) => s.enabled)
            return (
              <div
                key={flow.id}
                className="flex flex-col justify-between rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card transition-all hover:border-indigo-200 hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-base font-bold text-slate-900 dark:text-white">{flow.name}</h3>
                    <span className="shrink-0 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300">
                      {enabledSteps.length} 步
                    </span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {enabledSteps.slice(0, 6).map((s) => (
                      <span
                        key={s.id}
                        className="rounded-lg bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                      >
                        {s.title || s.task}
                      </span>
                    ))}
                    {enabledSteps.length > 6 && (
                      <span className="rounded-lg bg-slate-100 px-2 py-0.5 text-[11px] text-slate-400 dark:bg-slate-800">
                        +{enabledSteps.length - 6}
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-5 flex items-center gap-2">
                  <button
                    disabled={!!activeRunId}
                    onClick={() => handleStartFlow(flow)}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 py-2.5 text-xs font-semibold text-white shadow-sm transition-all hover:brightness-105 active:scale-[0.98] disabled:opacity-40"
                  >
                    <Play className="h-3.5 w-3.5 fill-current" />
                    立即运行
                  </button>
                  <button
                    onClick={() => onGoFlows(flow.id)}
                    className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                  >
                    编辑
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      </section>

      {/* Schedules */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-violet-500" />
            <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">定时计划</h2>
          </div>
          <button
            onClick={() => setShowNewSched((v) => !v)}
            className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm hover:border-indigo-300 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <Plus className="h-3.5 w-3.5" />
            新建定时
          </button>
        </div>

        {showNewSched && (
          <div className="animate-fade-up space-y-3 rounded-3xl border border-indigo-200 bg-white p-4 shadow-card dark:border-indigo-500/40 dark:bg-slate-900">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <input
                value={schedForm.name}
                onChange={(e) => setSchedForm({ ...schedForm, name: e.target.value })}
                placeholder="计划名称"
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
              <select
                value={schedForm.flow_id}
                onChange={(e) => setSchedForm({ ...schedForm, flow_id: e.target.value })}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              >
                {flows.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
              <input
                type="time"
                value={schedForm.time_of_day}
                onChange={(e) => setSchedForm({ ...schedForm, time_of_day: e.target.value })}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
              <select
                value={schedForm.after_action}
                onChange={(e) => setSchedForm({ ...schedForm, after_action: e.target.value as any })}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              >
                <option value="keep">跑完后：保持分身连接</option>
                <option value="disconnect">跑完后：断连分身（推荐）</option>
                <option value="stop">跑完后：彻底结束分身</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {WEEKDAYS.map((label, idx) => {
                const day = idx + 1
                const on = schedForm.days_of_week.includes(day)
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() =>
                      setSchedForm({
                        ...schedForm,
                        days_of_week: on
                          ? schedForm.days_of_week.filter((d) => d !== day)
                          : [...schedForm.days_of_week, day].sort(),
                      })
                    }
                    className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-all ${
                      on
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
                    }`}
                  >
                    周{label}
                  </button>
                )
              })}
            </div>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setShowNewSched(false)}
                className="rounded-xl bg-slate-100 px-3.5 py-2 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
              >
                取消
              </button>
              <button
                onClick={handleCreateSchedule}
                className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm"
              >
                保存计划
              </button>
            </div>
          </div>
        )}

        {schedules.length === 0 ? (
          <div className="rounded-3xl border border-dashed border-slate-200 bg-white/60 p-5 text-center text-xs text-slate-400 dark:border-slate-800 dark:bg-slate-900/40">
            暂无定时任务，可点击右上角配置每日自动开分身清日常
          </div>
        ) : (
          <div className="space-y-2">
            {schedules.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white px-4 py-3.5 shadow-card dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2.5">
                    <span className="rounded-lg bg-indigo-50 px-2 py-0.5 font-mono text-sm font-bold text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300">
                      {s.time_of_day}
                    </span>
                    <span className="truncate text-sm font-semibold text-slate-800 dark:text-white">{s.name}</span>
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    {flows.find((f) => f.id === s.flow_id)?.name || s.flow_id} ·{' '}
                    {s.days_of_week.length === 7
                      ? '每天执行'
                      : `周${s.days_of_week.map((d) => WEEKDAYS[d - 1]).join('/')}`}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={async () => {
                      await api.updateSchedule(s.id, { ...s, enabled: !s.enabled })
                      loadSchedules()
                    }}
                    className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                      s.enabled ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
                    }`}
                  >
                    <span
                      className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                        s.enabled ? 'translate-x-6' : 'translate-x-1'
                      }`}
                    />
                  </button>
                  <button
                    onClick={async () => {
                      await api.deleteSchedule(s.id)
                      loadSchedules()
                    }}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-500 dark:hover:bg-rose-950/30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Run History */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-slate-400" />
          <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">运行记录</h2>
        </div>
        <div className="space-y-2.5">
          {runs.slice(0, 20).map((run) => {
            const badge = STATUS_BADGE[run.status] || STATUS_BADGE.completed
            const expanded = expandedRunId === run.id
            const detail = expanded && runDetail?.id === run.id ? runDetail : run
            return (
              <div
                key={run.id}
                className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card dark:border-slate-800 dark:bg-slate-900"
              >
                <button
                  onClick={() => toggleExpandRun(run.id)}
                  className="flex w-full items-center justify-between gap-2 px-4 py-3.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/50"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-semibold text-slate-800 dark:text-white">{SESSION_LABELS[run.target ?? 'twin']} · {run.flow_name}</span>
                      <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                        {badge.text}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      {run.started_at.replace('T', ' ').slice(0, 19)} · {run.steps?.length || 0} 步
                    </div>
                  </div>
                  {expanded ? (
                    <ChevronUp className="h-4 w-4 shrink-0 text-slate-400" />
                  ) : (
                    <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
                  )}
                </button>

                {expanded && (
                  <div className="space-y-3 border-t border-slate-100 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/60">
                    {detail.error && (
                      <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-500/40 dark:bg-rose-950/30 dark:text-rose-200">
                        {detail.error}
                      </div>
                    )}
                    <div className="space-y-1.5">
                      {(detail.steps || []).map((st, idx) => {
                        const sb = STATUS_BADGE[st.status] || STATUS_BADGE.completed
                        return (
                          <div
                            key={idx}
                            className="flex items-start justify-between gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2 dark:border-slate-800 dark:bg-slate-900"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800 dark:text-slate-100">
                                {st.status === 'completed' ? (
                                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                                ) : st.status === 'skipped' ? (
                                  <SkipForward className="h-3.5 w-3.5 text-slate-400" />
                                ) : (
                                  <XCircle className="h-3.5 w-3.5 text-rose-500" />
                                )}
                                <span>{st.title || st.task}</span>
                              </div>
                              {st.detail && <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">{st.detail}</p>}
                            </div>
                            <span className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-medium ${sb.cls}`}>
                              {sb.text}
                            </span>
                          </div>
                        )
                      })}
                    </div>

                    {detail.log_files && detail.log_files.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
                          <FileText className="h-3.5 w-3.5" /> 步骤日志
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {detail.log_files.map((lf) => (
                            <button
                              key={lf}
                              onClick={() => openLogFile(detail.id, lf)}
                              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:border-indigo-400 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                            >
                              {lf}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {detail.screenshots && detail.screenshots.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
                          <ImageIcon className="h-3.5 w-3.5" /> 截图 ({detail.screenshots.length})
                        </div>
                        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                          {detail.screenshots.slice(0, 12).map((sc) => {
                            const url = `/api/v1/runs/${encodeURIComponent(detail.id)}/screenshots/${sc}`
                            return (
                              <button
                                key={sc}
                                onClick={() => setImgModal(url)}
                                className="overflow-hidden rounded-xl border border-slate-200 bg-black shadow-sm dark:border-slate-700"
                              >
                                <img src={url} alt={sc} className="aspect-video w-full object-cover" loading="lazy" />
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </section>

      {logModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 backdrop-blur-sm">
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-950">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
              <span className="truncate font-mono text-xs font-bold text-slate-800 dark:text-white">{logModal.title}</span>
              <button
                onClick={() => setLogModal(null)}
                className="rounded-xl bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-200"
              >
                关闭
              </button>
            </div>
            <pre className="flex-1 overflow-auto bg-slate-950 p-4 font-mono text-[11px] leading-relaxed text-slate-200 whitespace-pre-wrap">
              {logModal.text}
            </pre>
          </div>
        </div>
      )}

      {imgModal && (
        <div onClick={() => setImgModal(null)} className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-3">
          <img src={imgModal} alt="screenshot" className="max-h-[90vh] max-w-full rounded-2xl shadow-2xl" />
        </div>
      )}
    </div>
  )
}
