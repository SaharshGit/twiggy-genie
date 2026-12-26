import { useState } from 'react'
import { messageOf } from '../api'
import { rupees, STATUS } from '../labels'
import { Problem } from '../ui'
import type { Order } from './ordering'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

const clock = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' })

export function OrderTracking({ order, onCancel }: { order: Order; onCancel: () => Promise<void> }) {
  const [saving, setSaving] = useState(false)
  const [problem, setProblem] = useState('')
  const isCancelled = order.status === 'CANCELLED'
  const reached = new Map(order.history.map(({ status, at }) => [status, at]))
  // A cancelled order shows only what happened, not the steps that never will.
  const steps = isCancelled ? order.history.map(({ status }) => status) : STEPS

  async function cancel() {
    setSaving(true)
    setProblem('')
    try {
      await onCancel()
    } catch (error) {
      setProblem(messageOf(error))
    }
    setSaving(false)
  }

  return (
    <section>
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-2xl">Your order</h2>
        <span className="text-lg font-bold">{rupees(order.total)}</span>
      </div>
      <p className="mt-1 text-soft">
        {order.items.map((line) => `${line.quantity} × ${line.name}`).join(', ')}, {order.restaurant_name}
      </p>
      <ol aria-live="polite" className="mt-5">
        {steps.map((status, n) => {
          const at = reached.get(status)
          const color = status === 'CANCELLED' ? 'bg-warn' : at ? 'bg-ok' : 'bg-line'
          return (
            <li key={status} aria-current={status === order.status ? 'step' : undefined}
              className={`relative flex items-center gap-4 pb-5 last:pb-0 ${at ? '' : 'text-soft'} ${status === order.status ? 'font-bold' : ''}`}>
              {n < steps.length - 1 && (
                <span className={`absolute top-3 left-[0.5rem] h-full w-0.5 ${reached.has(steps[n + 1]) ? 'bg-ok' : 'bg-line'}`} />
              )}
              <span className={`relative size-4.5 shrink-0 rounded-full transition-colors ${color}`} />
              <span className="flex-1">{STATUS[status]}</span>
              {at && <time className="text-sm font-normal text-soft">{clock.format(new Date(at))}</time>}
            </li>
          )
        })}
      </ol>
      {order.can_cancel && (
        <div className="mt-5">
          <button type="button" disabled={saving} onClick={cancel}
            className="h-11 w-full rounded-full border border-warn/40 bg-card px-6 font-bold text-warn hover:bg-warn-light disabled:opacity-60 lg:w-fit">
            Cancel order
          </button>
          <p className="mt-2.5 text-sm text-soft">You can cancel until cooking starts.</p>
        </div>
      )}
      {problem && (
        <div className="mt-4">
          <Problem>{problem}</Problem>
        </div>
      )}
    </section>
  )
}
