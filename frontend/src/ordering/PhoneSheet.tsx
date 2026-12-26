// On a phone there's no room beside the chat: a bar above the message box opens the cart and order from the bottom.
import { type ReactNode, useEffect, useRef } from 'react'
import { rupees, STATUS } from '../labels'
import { type Cart, isActive, type Order } from './ordering'

export function PhoneSheet({ cart, order, children }: {
  cart: Cart | null
  order: Order | null
  children: (close: () => void) => ReactNode
}) {
  const sheet = useRef<HTMLDialogElement>(null)
  const close = () => sheet.current?.close()

  useEffect(() => {
    // Turned sideways or made wider, the panel appears and the sheet has to go, or it would block the page.
    const wide = matchMedia('(width >= 64rem)')
    wide.addEventListener('change', close)
    return () => wide.removeEventListener('change', close)
  }, [])

  const dishes = cart?.items.reduce((sum, line) => sum + line.quantity, 0) ?? 0
  const [summary, action] = dishes
    ? [`Cart: ${dishes} ${dishes === 1 ? 'item' : 'items'}, ${rupees(cart!.total)}`, 'View cart']
    : order && isActive(order)
      ? [`Your order: ${STATUS[order.status].toLowerCase()}`, 'View order']
      : []

  return (
    <div className="lg:hidden">
      {summary && (
        <button type="button" onClick={() => sheet.current?.showModal()}
          className="flex w-full justify-between border-t border-line px-5 py-3 font-bold">
          <span>{summary}</span>
          <span className="text-main">{action}</span>
        </button>
      )}
      <dialog ref={sheet} aria-label="Your cart and order"
        // The dialog itself is only hit outside its content, on the dark part.
        onClick={(event) => event.target === event.currentTarget && close()}
        className="mt-auto mb-0 max-h-[85dvh] w-full max-w-none overflow-y-auto rounded-t-[28px] bg-page text-ink backdrop:bg-ink/50">
        <div className="relative flex flex-col gap-9 px-5 pt-7 pb-[max(1.75rem,env(safe-area-inset-bottom))]">
          <button type="button" onClick={close}
            className="absolute top-3 left-1/2 h-1.5 w-12 -translate-x-1/2 rounded-full bg-field" aria-label="Close" />
          {children(close)}
          <button type="button" onClick={close} className="-mt-4 py-2 font-bold text-main">
            Back to chat
          </button>
        </div>
      </dialog>
    </div>
  )
}
