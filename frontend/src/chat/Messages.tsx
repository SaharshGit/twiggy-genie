import type { ReactNode } from 'react'
import type { Cart, Order } from '../ordering/ordering'
import { OrderTracking } from '../ordering/OrderTracking'
import type { Preview, Said, Step } from './genie'
import { OrderCard } from './OrderCard'
import { RichText } from './RichText'
import { Steps } from './Steps'

export function Messages({ messages, busy, cart, order, onCancel, onSay }: {
  messages: Said[]
  busy: boolean
  cart: Cart | null
  order: Order | null // the latest one
  onCancel: () => Promise<void>
  onSay: (text: string) => void
}) {
  const waiting = busy && !isShowingProgress(messages.at(-1))
  return (
    <div role="log" aria-busy={busy} className="flex flex-col gap-5">
      {messages.map((said, n) =>
        said.by === 'user' ? (
          <p key={n} className="ml-auto max-w-[85%] rounded-[22px] bg-sand px-5 py-2.5 whitespace-pre-line wrap-anywhere">
            {said.text}
          </p>
        ) : (
          <Answer key={n} said={said}>
            <Check check={orderToCheck(messages, n)} cart={cart} onSay={n === messages.length - 1 && !busy ? onSay : null} />
            {/* On a laptop, the panel beside the chat shows this. */}
            {order && placedOrder(said) === order.order_id && (
              <div className="rounded-[20px] border border-line bg-card p-5 lg:hidden">
                <OrderTracking order={order} onCancel={onCancel} />
              </div>
            )}
          </Answer>
        ),
      )}
      {waiting && (
        <p className="flex items-center gap-3 text-soft">
          <span className="size-2.5 animate-pulse rounded-full bg-highlight" />
          Genie is thinking
        </p>
      )}
    </div>
  )
}

const Answer = ({ said, children }: { said: Said; children: ReactNode }) => (
  <div className="flex flex-col gap-5">
    {said.steps.length > 0 && <Steps steps={said.steps} />}
    {said.text && <RichText text={said.text} />}
    {children}
  </div>
)

const Check = ({ check, cart, onSay }: {
  check: ReturnType<typeof orderToCheck>
  cart: Cart | null
  onSay: ((text: string) => void) | null
}) => check && <OrderCard {...check} cartChanged={cart !== null && !isSame(check.preview, cart)} onSay={onSay} />

/** Whether the cart still holds what was checked. If not, the backend would refuse the order anyway. */
function isSame(preview: Preview, cart: Cart): boolean {
  const list = (items: Preview['items']) => items.map((line) => `${line.dish_id}×${line.quantity}`).sort().join()
  return list(preview.items) === list(cart.items) && preview.total === cart.total
}

/** True while there's a card with a "Place order" button, so nobody needs a second way to check out. */
export function isWaitingForYes(messages: Said[], cart: Cart | null): boolean {
  const check = messages.length ? orderToCheck(messages, messages.length - 1) : null
  return check !== null && cart !== null && isSame(check.preview, cart)
}

const placedOrder = (said: Said): string | undefined =>
  said.steps.find((step) => step.name === 'place_order' && step.data?.status === 'placed')?.data.order.order_id

// Writing, or in the middle of a step. In between, the page would look stuck.
const isShowingProgress = (said?: Said) => said?.by === 'genie' && (said.text !== '' || said.steps.at(-1)?.ok === null)

const CHANGES_THE_CART = ['add_to_cart', 'update_cart_item']

/** The order that this answer asks the user to agree to, if it does. */
function orderToCheck(messages: Said[], n: number): { preview: Preview; again: boolean } | null {
  // The last step that matters decides: a preview is out of date once the cart has changed.
  const last = messages[n].steps.findLast(
    ({ name, ok }) => ok && ['preview_order', 'place_order', ...CHANGES_THE_CART].includes(name),
  )
  if (last?.name === 'preview_order') return { preview: last.data, again: false }
  if (last?.data?.status !== 'confirm_again') return null
  const earlier = messages.slice(0, n).flatMap((said) => said.steps)
  const preview = earlier.findLast((step: Step) => step.name === 'preview_order' && step.ok)?.data as Preview | undefined
  return preview ? { preview, again: true } : null
}
