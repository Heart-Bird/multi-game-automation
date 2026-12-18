import React, { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Download,
  ExternalLink,
  GitBranch,
  KeyRound,
  RefreshCw,
  Save,
  Settings2,
  Sparkles,
} from 'lucide-react'
import { api } from '../api'
import type { PlatformSettings, ToolJob, ToolUpdateInfo, TwinStatus } from '../types'

interface Props {
  tools: ToolUpdateInfo[]
  toolProgress: Record<string, ToolJob>
  twin: TwinStatus | null
  onRefreshAll: () => Promise<void>
  onToast: (msg: string, isErr?: boolean) => void
}

export const ToolsPage: React.FC<Props> = ({ tools, toolProgress, twin, onRefreshAll, onToast }) => {
  const [checkingId, setCheckingId] = useState<string | null>(null)
  const [refreshingCatId, setRefreshingCatId] = useState<string | null>(null)
  const [settings, setSettings] = useState<PlatformSettings | null>(null)
  const [savingSettings, setSavingSettings] = useState(false)

  const [credAccount, setCredAccount] = useState('')
  const [credPassword, setCredPassword] = useState('')
  const [savingCred, setSavingCred] = useState(false)

  useEffect(() => {
    api.getSettings().then(setSettings).catch(() => {})
  }, [])

  useEffect(() => {
    if (twin?.saved_account && !credAccount) {
      setCredAccount(twin.saved_account)
    }
  }, [twin?.saved_account])

  const handleCheckUpdate = async (toolId: string) => {
    setCheckingId(toolId)
    try {
      const info = await api.checkToolUpdate(toolId)
      await onRefreshAll()
      onToast(
        info.update_available
          ? `发现新版本 ${info.latest_version}！`
          : `${info.name} 已是最新 (${info.current_version})`
      )
    } catch (err: any) {
      onToast(err.message || '检查更新失败', true)
    } finally {
      setCheckingId(null)
    }
  }

  const handleUpgrade = async (tool: ToolUpdateInfo) => {
    try {
      await api.upgradeTool(tool.id, tool.latest_version || undefined)
      onToast(`正在更新 ${tool.name}...`)
    } catch (err: any) {
      onToast(err.message || '启动更新失败', true)
    }
  }

  const handleRefreshCatalog = async (toolId: string) => {
    setRefreshingCatId(toolId)
    try {
      await api.refreshCatalog(toolId)
      await onRefreshAll()
      onToast('已刷新任务列表')
    } catch (err: any) {
      onToast(err.message || '刷新失败', true)
    } finally {
      setRefreshingCatId(null)
    }
  }

  const handleSaveSettings = async () => {
    if (!settings) return
    setSavingSettings(true)
    try {
      const next = await api.updateSettings(settings)
      setSettings(next)
      onToast('设置已保存')
    } catch (err: any) {
      onToast(err.message || '保存失败', true)
    } finally {
      setSavingSettings(false)
    }
  }

  const handleSaveCred = async () => {
    if (!credPassword) {
      onToast('请输入 Windows 登录密码', true)
      return
    }
    setSavingCred(true)
    try {
      await api.saveTwinCredentials(credAccount, credPassword)
      setCredPassword('')
      await onRefreshAll()
      onToast('已保存分身自动登录信息')
    } catch (err: any) {
      onToast(err.message || '保存失败', true)
    } finally {
      setSavingCred(false)
    }
  }

  return (
    <div className="animate-fade-up space-y-6">
      {/* Tool Management Cards */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-indigo-500" />
          <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">自动化工具</h2>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {tools.map((tool) => {
            const job = toolProgress[tool.id] || tool.active_job
            const running = job?.status === 'running'
            return (
              <div
                key={tool.id}
                className="space-y-3.5 rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-slate-900 dark:text-white">{tool.name}</h3>
                      {tool.update_available ? (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-700 dark:bg-amber-500/20 dark:text-amber-300">
                          可更新 {tool.latest_version}
                        </span>
                      ) : tool.installed ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300">
                          <CheckCircle2 className="h-3 w-3" /> 已是最新
                        </span>
                      ) : (
                        <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-600 dark:bg-rose-500/20 dark:text-rose-300">
                          未安装
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 font-mono text-xs text-slate-500 dark:text-slate-400">
                      当前版本：{tool.current_version}
                    </div>
                  </div>
                  <a
                    href={tool.release_url}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-xl border border-slate-200 bg-slate-50 p-2 text-slate-400 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800"
                    title="打开发布页"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                </div>

                {job && (
                  <div className="space-y-1.5 rounded-2xl border border-slate-200/80 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700 dark:text-slate-200">{job.message}</span>
                      <span className="font-mono font-semibold text-indigo-600 dark:text-indigo-300">
                        {Math.round(job.progress)}%
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                      <div
                        style={{ width: `${Math.min(100, Math.max(0, job.progress))}%` }}
                        className={`h-full rounded-full transition-all duration-300 ${
                          job.status === 'failed'
                            ? 'bg-rose-500'
                            : job.status === 'completed'
                              ? 'bg-emerald-500'
                              : 'shimmer-bar bg-gradient-to-r from-indigo-500 via-sky-500 to-indigo-500'
                        }`}
                      />
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={checkingId === tool.id || running}
                    onClick={() => handleCheckUpdate(tool.id)}
                    className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${checkingId === tool.id ? 'animate-spin' : ''}`} />
                    检查更新
                  </button>

                  <button
                    disabled={running}
                    onClick={() => handleUpgrade(tool)}
                    className={`flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white shadow-sm disabled:opacity-40 ${
                      tool.update_available || !tool.installed
                        ? 'bg-gradient-to-r from-indigo-600 to-violet-600 hover:brightness-105'
                        : 'bg-slate-700 hover:bg-slate-600'
                    }`}
                  >
                    <Download className="h-3.5 w-3.5" />
                    {running
                      ? '更新中...'
                      : !tool.installed
                        ? '立即安装'
                        : tool.update_available
                          ? `更新到 ${tool.latest_version}`
                          : '重新同步'}
                  </button>

                  <button
                    disabled={refreshingCatId === tool.id}
                    onClick={() => handleRefreshCatalog(tool.id)}
                    className="flex items-center justify-center rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-2 text-slate-500 hover:bg-slate-100 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                    title="刷新任务列表"
                    aria-label="刷新任务列表"
                  >
                    <Sparkles className={`h-3.5 w-3.5 ${refreshingCatId === tool.id ? 'animate-spin' : ''}`} />
                  </button>
                </div>

                {tool.release_notes && (
                  <details className="rounded-2xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5 dark:border-slate-800 dark:bg-slate-950/60">
                    <summary className="cursor-pointer text-xs font-medium text-slate-500">更新日志</summary>
                    <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                      {tool.release_notes}
                    </pre>
                  </details>
                )}
              </div>
            )
          })}
        </div>
      </section>

      {/* Platform Settings */}
      {settings && (
        <section className="space-y-4 rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2">
            <Settings2 className="h-4 w-4 text-indigo-500" />
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">常规设置</h2>
          </div>

          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">网络代理</label>
              <select
                value={settings.proxy_mode}
                onChange={(e) => setSettings({ ...settings, proxy_mode: e.target.value as any })}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              >
                <option value="system">跟随系统代理</option>
                <option value="custom">自定义代理</option>
                <option value="direct">直连</option>
              </select>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">代理地址</label>
              <input
                value={settings.proxy_url}
                onChange={(e) => setSettings({ ...settings, proxy_url: e.target.value })}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>

            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">蓝色星原游戏路径</label>
              <input
                value={settings.ap_exe_path}
                onChange={(e) => setSettings({ ...settings, ap_exe_path: e.target.value })}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>

            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">
                白银之城游戏路径（留空自动查找）
              </label>
              <input
                value={settings.sp_game_path || ''}
                onChange={(e) => setSettings({ ...settings, sp_game_path: e.target.value })}
                placeholder="游戏安装目录或主程序路径"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>

            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">
                星布谷地游戏路径（留空自动查找）
              </label>
              <input
                value={settings.petit_game_path || ''}
                onChange={(e) => setSettings({ ...settings, petit_game_path: e.target.value })}
                placeholder="PetitPlanet.exe 或游戏安装目录"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>

            <div className="space-y-1 sm:col-span-2">
              <label className="text-xs font-medium text-slate-500 dark:text-slate-400">
                钉钉通知 Webhook（流程完成后推送）
              </label>
              <input
                value={settings.dingtalk_webhook}
                onChange={(e) => setSettings({ ...settings, dingtalk_webhook: e.target.value })}
                placeholder="https://oapi.dingtalk.com/robot/send?access_token=..."
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>
          </div>

          <div className="flex items-center justify-between rounded-2xl border border-slate-200/80 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950">
            <div>
              <div className="text-xs font-semibold text-slate-800 dark:text-white">运行流程时自动启动分身</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">分身未连接时自动在后台开启</div>
            </div>
            <button
              type="button"
              onClick={() => setSettings({ ...settings, auto_start_twin_on_run: !settings.auto_start_twin_on_run })}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                settings.auto_start_twin_on_run ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
              }`}
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                  settings.auto_start_twin_on_run ? 'translate-x-6' : 'translate-x-1'
                }`}
              />
            </button>
          </div>

          <button
            disabled={savingSettings}
            onClick={handleSaveSettings}
            className="flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-500"
          >
            <Save className="h-3.5 w-3.5" />
            {savingSettings ? '保存中...' : '保存设置'}
          </button>
        </section>
      )}

      {/* Windows Auto-Login Credential */}
      <section className="space-y-3 rounded-3xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-emerald-500" />
          <h2 className="text-sm font-bold text-slate-900 dark:text-white">分身自动登录</h2>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          状态：<span className="font-semibold text-slate-700 dark:text-slate-200">{twin?.saved_account ? '已保存' : '未保存'}</span>
        </p>
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <input
            value={credAccount}
            onChange={(e) => setCredAccount(e.target.value)}
            placeholder="Windows 账号（留空自动识别）"
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
          />
          <input
            type="password"
            value={credPassword}
            onChange={(e) => setCredPassword(e.target.value)}
            placeholder="输入 Windows 登录密码"
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
          />
        </div>
        <div className="flex gap-2">
          <button
            disabled={savingCred}
            onClick={handleSaveCred}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500"
          >
            {savingCred ? '保存中...' : '保存登录信息'}
          </button>
          {twin?.saved_account && (
            <button
              onClick={async () => {
                if (!window.confirm('确定清除已保存的自动登录信息吗？')) return
                await api.clearTwinCredentials()
                await onRefreshAll()
                onToast('已清除自动登录信息')
              }}
              className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-600 dark:border-rose-500/40 dark:bg-rose-950/30 dark:text-rose-300"
            >
              清除
            </button>
          )}
        </div>
      </section>
    </div>
  )
}
