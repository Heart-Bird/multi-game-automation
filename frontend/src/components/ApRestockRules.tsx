import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { ApRestockRule, ApRestockSettings } from '../types'

interface Draft {
  itemId: string
  trigger: ApRestockRule['trigger']
  quantityMode: ApRestockRule['quantity_mode']
  threshold: string
  quantity: string
  enabled: boolean
  kiln: boolean
  existing: boolean
}

const inputClass = 'w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100'
const buttonClass = 'rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800'

export function ApRestockRules({ onToast }: { onToast: (message: string, isErr?: boolean) => void }) {
  const [data, setData] = useState<ApRestockSettings | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setData(await api.getApRestockRules())
      setDraft(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : '读取补货规则失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const edit = (rule?: ApRestockRule) => {
    setSearch('')
    setDraft(rule
      ? {
          itemId: String(rule.item_id),
          trigger: rule.trigger,
          quantityMode: rule.quantity_mode,
          threshold: rule.threshold === null ? '' : String(rule.threshold),
          quantity: rule.quantity === null ? '' : String(rule.quantity),
          enabled: rule.enabled,
          kiln: rule.kiln,
          existing: true,
        }
      : {
          itemId: '',
          trigger: 'below',
          quantityMode: 'fixed',
          threshold: '',
          quantity: '',
          enabled: true,
          kiln: false,
          existing: false,
        })
  }

  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!data || !draft?.itemId || saving) return
    setSaving(true)
    setError('')
    try {
      const result = await api.saveApRestockRule(Number(draft.itemId), {
        revision: data.revision,
        trigger: draft.trigger,
        quantity_mode: draft.quantityMode,
        threshold: draft.trigger === 'below' ? Number(draft.threshold) : null,
        quantity: draft.quantityMode === 'fixed' ? Number(draft.quantity) : null,
        enabled: draft.enabled,
        kiln: draft.kiln,
      })
      setData({ ...data, ...result })
      setDraft(null)
      onToast('已保存补货规则')
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存补货规则失败')
    } finally {
      setSaving(false)
    }
  }

  const remove = async (rule: ApRestockRule) => {
    const confirmation = rule.has_native_fallback
      ? `让「${rule.name}」恢复使用 OK-AP 家园终端的规则？`
      : `删除「${rule.name}」的补货规则？`
    if (!data || saving || !window.confirm(confirmation)) return
    setSaving(true)
    setError('')
    try {
      const result = await api.deleteApRestockRule(rule.item_id, data.revision)
      setData({ ...data, ...result })
      setDraft(null)
      onToast(rule.has_native_fallback ? '已恢复原生补货规则' : '已删除补货规则')
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除补货规则失败')
    } finally {
      setSaving(false)
    }
  }

  const busy = loading || saving
  const ruleIds = new Set(data?.rules.map((rule) => rule.item_id))
  const options = data?.items.filter((item) => (
    String(item.id) === draft?.itemId || (!ruleIds.has(item.id) && item.name.includes(search.trim()))
  ))

  return (
    <section className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-900/80">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">家园补货规则</h4>
        <div className="flex gap-1.5">
          <button type="button" className={buttonClass} disabled={busy} onClick={() => void load()}>重新读取</button>
          <button type="button" className={buttonClass} disabled={busy || !data} onClick={() => edit()}>新增规则</button>
        </div>
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">库存更新时检查规则。平台设置会优先于同一物品的 OK-AP 家园终端规则。</p>
      {loading && <p role="status" className="text-xs text-slate-500">正在读取补货规则…</p>}
      {error && <p role="alert" className="text-xs text-rose-600 dark:text-rose-300">{error}</p>}
      {draft && data && (
        <form onSubmit={save} className="space-y-3 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900">
          <fieldset disabled={busy} className="min-w-0 space-y-3">
            {draft.existing ? (
              <p className="text-sm font-semibold">{data.rules.find((rule) => String(rule.item_id) === draft.itemId)?.name}</p>
            ) : (
              <>
                <input aria-label="搜索制作物品" placeholder="搜索商品或食物" className={inputClass}
                  value={search} onChange={(event) => setSearch(event.target.value)} />
                <label className="block space-y-1 text-xs">
                  <span>制作物品</span>
                  <select required className={inputClass} value={draft.itemId}
                    onChange={(event) => setDraft({ ...draft, itemId: event.target.value })}>
                    <option value="">选择物品</option>
                    {options?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                  </select>
                </label>
              </>
            )}
            <div className="grid grid-cols-2 gap-2">
              <div className="min-w-0 space-y-2">
                <label className="block space-y-1 text-xs">
                  <span>触发条件</span>
                  <select className={inputClass} value={draft.trigger}
                    onChange={(event) => setDraft({ ...draft, trigger: event.target.value as Draft['trigger'] })}>
                    <option value="below">低于库存阈值</option>
                    <option value="always">每次更新库存时</option>
                  </select>
                </label>
                {draft.trigger === 'below' && (
                  <label className="block space-y-1 text-xs">
                    <span>库存低于</span>
                    <input type="number" min={1} max={data.max_quantity} step={1} required className={inputClass}
                      value={draft.threshold} onChange={(event) => setDraft({ ...draft, threshold: event.target.value })} />
                  </label>
                )}
              </div>
              <div className="min-w-0 space-y-2">
                <label className="block space-y-1 text-xs">
                  <span>下单方式</span>
                  <select className={inputClass} value={draft.quantityMode}
                    onChange={(event) => setDraft({ ...draft, quantityMode: event.target.value as Draft['quantityMode'] })}>
                    <option value="fixed">固定数量</option>
                    <option value="materials">按可用原料制作</option>
                  </select>
                </label>
                {draft.quantityMode === 'fixed' && (
                  <label className="block space-y-1 text-xs">
                    <span>下单数量</span>
                    <input type="number" min={1} max={data.max_quantity} step={1} required className={inputClass}
                      value={draft.quantity} onChange={(event) => setDraft({ ...draft, quantity: event.target.value })} />
                  </label>
                )}
              </div>
            </div>
            {draft.quantityMode === 'materials' && (
              <p className="text-xs text-slate-500 dark:text-slate-400">每轮按可用原料计算最大制作量。没有可用原料时跳过。</p>
            )}
            <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs">
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={draft.enabled}
                  onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />
                启用规则
              </label>
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={draft.kiln}
                  onChange={(event) => setDraft({ ...draft, kiln: event.target.checked })} />
                使用元素石炉转换
              </label>
            </div>
            <div className="flex gap-2">
              <button type="submit" disabled={!draft.itemId}
                className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-40">
                {saving ? '保存中…' : '保存规则'}
              </button>
              <button type="button" className={buttonClass} onClick={() => setDraft(null)}>取消</button>
            </div>
          </fieldset>
        </form>
      )}
      {data && data.rules.length === 0 && !loading && <p className="text-xs text-slate-500">暂无补货规则。</p>}
      {data?.rules.map((rule) => (
        <div key={rule.item_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-2.5 dark:border-slate-700 dark:bg-slate-900">
          <div>
            <div className="text-sm font-semibold">{rule.name}</div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              {rule.trigger === 'always' ? '每次更新库存时' : `库存低于 ${rule.threshold} 时`}
              {' · '}
              {rule.quantity_mode === 'materials' ? '按可用原料制作' : `下单 ${rule.quantity}`}
              {rule.stock !== null ? ` · 上次库存 ${rule.stock}` : ''}
              {!rule.enabled && ' · 已停用'}
            </div>
          </div>
          <div className="flex gap-1.5">
            <button type="button" className={buttonClass} disabled={busy} onClick={() => edit(rule)}>编辑</button>
            <button type="button" className={buttonClass} disabled={busy} onClick={() => void remove(rule)}>
              {rule.has_native_fallback ? '恢复原生规则' : '删除'}
            </button>
          </div>
        </div>
      ))}
    </section>
  )
}
