import type { Preview, Said, Step } from './genie'
import { OrderCard } from './OrderCard'
import { RichText } from './RichText'
import { Steps } from './Steps'

export function Messages({ messages, busy, onSay }: {
  messages: Said[]
  busy: boolean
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
          <Answer key={n} said={said} order={orderToCheck(messages, n)}
            onSay={n === messages.length - 1 && !busy ? onSay : null} />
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

const Answer = ({ said, order, onSay }: {
  said: Said
  order: { preview: Preview; again: boolean } | null
  onSay: ((text: string) => void) | null
}) => (
  <div className="flex flex-col gap-5">
    {said.steps.length > 0 && <Steps steps={said.steps} />}
    {said.text && <RichText text={said.text} />}
    {order && <OrderCard {...order} onSay={onSay} />}
  </div>
)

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
