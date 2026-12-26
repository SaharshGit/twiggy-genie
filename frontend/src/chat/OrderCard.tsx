import { useEffect, useState } from 'react'
import { rupees } from '../labels'
import { Button } from '../ui'
import type { Preview } from './genie'

/** The order before it's placed. The buttons only send a message: Genie and the backend still check everything. */
export function OrderCard({ preview, again, cartChanged, onSay }: {
  preview: Preview
  again: boolean // above ₹2,000, and the user has said yes once
  cartChanged: boolean // in the cart panel, after this check
  onSay: ((text: string) => void) | null // null: the conversation has moved on, so there's nothing left to press
}) {
  const expired = useExpired(preview.expires_at)
  const outOfDate = expired || cartChanged
  return (
    <section className="rounded-[20px] border border-line bg-card p-5 lg:max-w-130 lg:p-7">
      <h2 className="text-xl lg:text-2xl">{again ? 'Confirm once more' : 'Check your order'}</h2>
      <p className="mt-1 text-soft">{preview.restaurant_name}</p>
      <ul className="mt-4 border-t border-line pt-4">
        {preview.items.map((line) => (
          <li key={line.dish_id} className="flex justify-between gap-4 pb-2">
            <span>
              {line.quantity} × {line.name}
            </span>
            <span>{rupees(line.line_total)}</span>
          </li>
        ))}
      </ul>
      <p className="flex justify-between gap-4 text-lg font-bold">
        <span>Total</span>
        <span>{rupees(preview.total)}</span>
      </p>
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-5 gap-y-1 text-[0.9375rem]">
        <dt className="text-soft">Deliver to</dt>
        <dd className="wrap-anywhere">{preview.address}</dd>
        <dt className="text-soft">Arrives in</dt>
        <dd>About {preview.eta_minutes} minutes</dd>
      </dl>
      {preview.warnings.map((warning) => (
        <p key={warning} className="mt-4 rounded-[14px] bg-warn-light px-4 py-3 text-warn">
          {warning}
        </p>
      ))}
      {onSay && outOfDate && (
        <div className="mt-5">
          <p className="mb-3 text-soft">{cartChanged ? 'Your cart has changed since this check.' : 'This check is more than 10 minutes old.'}</p>
          <Button className="w-full lg:w-fit" onClick={() => onSay('Check my order again')}>
            Check again
          </Button>
        </div>
      )}
      {onSay && !outOfDate && (
        <div className="mt-5 flex flex-col gap-1 lg:flex-row lg:gap-3">
          <Button onClick={() => onSay('Yes, place it')}>{again ? 'Yes, place it' : 'Place order'}</Button>
          <button
            type="button"
            onClick={() => onSay('I want to change something')}
            className="h-12 rounded-full px-6 font-bold text-main hover:underline lg:h-13 lg:border lg:border-field lg:text-ink"
          >
            Change something
          </button>
        </div>
      )}
    </section>
  )
}

function useExpired(time: string): boolean {
  const left = new Date(time).getTime() - Date.now()
  const [, setPassed] = useState(false)
  useEffect(() => {
    if (left <= 0) return
    const timer = setTimeout(() => setPassed(true), left)
    return () => clearTimeout(timer)
  }, [time])
  return left <= 0
}
