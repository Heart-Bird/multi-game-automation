import React, { useMemo } from 'react'
import type { ConfigFieldSchema } from '../types'

interface Props {
  fields: ConfigFieldSchema[]
  values: Record<string, any>
  overrides: Record<string, any>
  onChange: (key: string, val: any) => void
}

export const DynamicSchemaForm: React.FC<Props> = ({ fields, values, overrides, onChange }) => {
  const hiddenKeys = useMemo(() => {
    const controlled = new Set<string>()
    const visible = new Set<string>()
    for (const f of fields) {
      if (!f.sub_configs) continue
      const currentVal = String(values[f.key] ?? f.default ?? '')
      for (const [opt, childKeys] of Object.entries(f.sub_configs)) {
        for (const ck of childKeys) {
          controlled.add(ck)
          if (opt === currentVal) visible.add(ck)
        }
      }
    }
    const hidden = new Set<string>()
    for (const ck of controlled) {
      if (!visible.has(ck)) hidden.add(ck)
    }
    return hidden
  }, [fields, values])

  if (!fields.length) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/80 p-5 text-center text-xs text-slate-500 dark:border-slate-700 dark:bg-slate-800/40 dark:text-slate-400">
        此节点没有额外可调配置项，可直接运行。
      </div>
    )
  }

  return (
    <div className="space-y-2.5">
      {fields.map((field) => {
        if (hiddenKeys.has(field.key)) return null
        const val = values[field.key] !== undefined ? values[field.key] : field.default
        const isOverridden = Object.prototype.hasOwnProperty.call(overrides, field.key)

        return (
          <div
            key={field.key}
            className={`rounded-2xl border p-3.5 transition-all ${
              isOverridden
                ? 'border-indigo-300 bg-indigo-50/70 shadow-sm dark:border-indigo-500/50 dark:bg-indigo-950/30'
                : 'border-slate-200/80 bg-white dark:border-slate-800 dark:bg-slate-900/70'
            }`}
          >
            {field.field_type === 'boolean' ? (
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-800 dark:text-slate-100">{field.label}</span>
                    {isOverridden && (
                      <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700 dark:bg-indigo-500/25 dark:text-indigo-200">
                        已覆写
                      </span>
                    )}
                  </div>
                  {field.description && (
                    <p className="mt-0.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{field.description}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => onChange(field.key, !val)}
                  className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
                    val ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
                  }`}
                >
                  <span
                    className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                      val ? 'translate-x-6' : 'translate-x-1'
                    }`}
                  />
                </button>
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <label className="text-sm font-medium text-slate-800 dark:text-slate-100">{field.label}</label>
                  {isOverridden && (
                    <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700 dark:bg-indigo-500/25 dark:text-indigo-200">
                      已覆写
                    </span>
                  )}
                </div>
                {field.description && (
                  <p className="text-xs leading-relaxed text-slate-500 dark:text-slate-400">{field.description}</p>
                )}

                {field.field_type === 'select' && field.options ? (
                  <select
                    value={String(val ?? '')}
                    onChange={(e) => onChange(field.key, e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 transition-colors focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  >
                    {field.options.map((opt) => (
                      <option key={String(opt)} value={String(opt)}>
                        {field.option_labels?.[String(opt)] ?? String(opt)}
                      </option>
                    ))}
                  </select>
                ) : field.field_type === 'multi_select' && field.options ? (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
                    {field.options.map((opt) => {
                      const arr: any[] = Array.isArray(val) ? val : []
                      const selected = arr.includes(opt)
                      return (
                        <button
                          key={String(opt)}
                          type="button"
                          onClick={() => {
                            const next = selected ? arr.filter((x) => x !== opt) : [...arr, opt]
                            onChange(field.key, next)
                          }}
                          className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition-all active:scale-95 ${
                            selected
                              ? 'border-indigo-500 bg-indigo-600 text-white shadow-sm'
                              : 'border-slate-200 bg-slate-50 text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
                          }`}
                        >
                          {String(opt)}
                        </button>
                      )
                    })}
                  </div>
                ) : field.field_type === 'integer' || field.field_type === 'number' ? (
                  <input
                    type="number"
                    step={field.field_type === 'integer' ? 1 : 'any'}
                    min={field.min}
                    max={field.max}
                    value={val ?? ''}
                    onChange={(e) => {
                      const raw = e.target.value
                      if (raw === '') return
                      onChange(field.key, field.field_type === 'integer' ? parseInt(raw, 10) : parseFloat(raw))
                    }}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                ) : field.field_type === 'text' ? (
                  <textarea
                    rows={3}
                    value={String(val ?? '')}
                    onChange={(e) => onChange(field.key, e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                ) : field.field_type === 'list' || field.field_type === 'json' ? (
                  <textarea
                    rows={3}
                    value={typeof val === 'string' ? val : JSON.stringify(val, null, 2)}
                    onChange={(e) => {
                      try {
                        onChange(field.key, JSON.parse(e.target.value))
                      } catch {}
                    }}
                    placeholder="JSON 数组或对象"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                ) : (
                  <input
                    type="text"
                    value={String(val ?? '')}
                    onChange={(e) => onChange(field.key, e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                )}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
