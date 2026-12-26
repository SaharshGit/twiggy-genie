import { useState } from 'react'
import { messageOf } from '../api'
import { rupees } from '../labels'
import { Button, Problem } from '../ui'
import type { Cart } from './ordering'

export function CartPanel({ cart, budget, busy, onQuantity, onCheckOut }: {
  cart: Cart | null
  budget: number | null
  busy: boolean // Genie may be changing the cart right now
  onQuantity: (dishId: string, quantity: number) => Promise<void>
  onCheckOut: (() => void) | null
}) {
  const [saving, setSaving] = useState(false)
  const [problem, setProblem] = useState('')

  async function change(dishId: string, quantity: number) {
    setSaving(true)
    setProblem('')
    try {
      await onQuantity(dishId, quantity)
    } catch (error) {
      setProblem(messageOf(error))
    }
    setSaving(false)
  }

  return (
    <section>
      <h2 className="text-2xl">Your cart</h2>
      {!cart?.items.length ? (
        <p className="mt-1.5 text-soft">{cart ? "Empty for now. Ask for a dish and you'll see it here." : 'Loading'}</p>
      ) : (
        <>
          <p className="mt-1 text-soft">{cart.restaurant_name}</p>
          <ul className="mt-4 border-y border-line">
            {cart.items.map((line) => (
              <li key={line.dish_id} className="border-b border-line py-4 last:border-0">
                <p className="flex justify-between gap-4">
                  <span className="font-bold">{line.name}</span>
                  <span>{rupees(line.line_total)}</span>
                </p>
                {line.blocked_because.length > 0 && (
                  <p className="mt-1 text-sm text-warn">Can't be ordered: {line.blocked_because.join(', ')}</p>
                )}
                <fieldset disabled={busy || saving} className="mt-3 flex items-center justify-between disabled:opacity-60">
                  <div className="flex h-11 items-center rounded-full border border-line bg-card">
                    <Change label={`One less ${line.name}`} sign="−" disabled={line.quantity === 1}
                      onClick={() => change(line.dish_id, line.quantity - 1)} />
                    <span className="min-w-6 text-center font-bold">{line.quantity}</span>
                    <Change label={`One more ${line.name}`} sign="+"
                      onClick={() => change(line.dish_id, line.quantity + 1)} />
                  </div>
                  <button type="button" onClick={() => change(line.dish_id, 0)} aria-label={`Remove ${line.name}`}
                    className="py-2 text-soft hover:underline">
                    Remove
                  </button>
                </fieldset>
              </li>
            ))}
          </ul>
          <p className="mt-4 flex justify-between text-lg font-bold">
            <span>Total</span>
            <span>{rupees(cart.total)}</span>
          </p>
          {budget !== null && (
            <p className={`mt-1 text-sm ${cart.total > budget ? 'text-warn' : 'text-ok'}`}>
              {cart.total > budget
                ? `${rupees(cart.total - budget)} over your usual ${rupees(budget)}`
                : `${rupees(budget - cart.total)} left of your usual ${rupees(budget)}`}
            </p>
          )}
          {onCheckOut && (
            <div className="mt-6">
              <Button className="w-full" disabled={busy || saving} onClick={onCheckOut}>
                Check out with Genie
              </Button>
              <p className="mt-3 text-center text-sm text-soft">You'll see the final order before it's placed.</p>
            </div>
          )}
        </>
      )}
      {problem && (
        <div className="mt-4">
          <Problem>{problem}</Problem>
        </div>
      )}
    </section>
  )
}

const Change = ({ label, sign, disabled, onClick }: {
  label: string
  sign: string
  disabled?: boolean
  onClick: () => void
}) => (
  <button type="button" aria-label={label} disabled={disabled} onClick={onClick}
    className="grid size-11 place-items-center rounded-full text-xl hover:bg-sand disabled:cursor-default disabled:opacity-40 disabled:hover:bg-transparent">
    {sign}
  </button>
)
