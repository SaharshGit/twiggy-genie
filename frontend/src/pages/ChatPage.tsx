import { type ReactNode, useLayoutEffect, useRef } from 'react'
import type { Profile } from '../api'
import { Header } from '../chat/Header'
import { MessageBox } from '../chat/MessageBox'
import { isWaitingForYes, Messages } from '../chat/Messages'
import { useChat } from '../chat/useChat'
import { CartPanel } from '../ordering/CartPanel'
import { isActive } from '../ordering/ordering'
import { OrderTracking } from '../ordering/OrderTracking'
import { PhoneSheet } from '../ordering/PhoneSheet'
import { useOrdering } from '../ordering/useOrdering'
import { Problem } from '../ui'

const EXAMPLES = [
  'Something spicy under ₹300',
  'Kuch teekha, 300 ke andar',
  'Lunch that gets here in 30 minutes',
  'Paneer for two, under ₹600',
]

export function ChatPage({ profile, onExpired }: { profile: Profile; onExpired: () => void }) {
  const { cart, order, refresh, setQuantity, cancel } = useOrdering(onExpired)
  const { messages, busy, problem, outOfDate, send, startAgain, reload } = useChat({ onExpired, onToolUsed: refresh })
  const scroller = useRef<HTMLDivElement>(null)
  const following = useRef(true) // false once the user scrolls up to read something

  useLayoutEffect(() => {
    if (following.current) scroller.current?.scrollTo(0, scroller.current.scrollHeight)
  }, [messages, busy, problem])

  function say(text: string) {
    following.current = true
    return send(text)
  }

  const isEmpty = messages?.length === 0
  const canCheckOut = !busy && !isWaitingForYes(messages ?? [], cart)

  /** The same two sections beside the chat on a laptop and in the sheet on a phone. What's happening now is first. */
  function cartAndOrder(done: () => void = () => {}): ReactNode {
    const cartPanel = (
      <CartPanel
        key="cart"
        cart={cart}
        budget={profile.budget}
        busy={busy}
        onQuantity={setQuantity}
        onCheckOut={
          canCheckOut
            ? () => {
                done()
                say('Check out my cart')
              }
            : null
        }
      />
    )
    const orderPanel = order ? (
      <OrderTracking key="order" order={order} onCancel={cancel} />
    ) : (
      <section key="order">
        <h2 className="text-2xl">Your order</h2>
        <p className="mt-1.5 text-soft">Nothing on the way. Once you place an order, you can follow it here.</p>
      </section>
    )
    return order && isActive(order) && !cart?.items.length ? [orderPanel, cartPanel] : [cartPanel, orderPanel]
  }

  return (
    <div className="flex h-dvh flex-col">
      <Header profile={profile} onNewChat={messages?.length && !busy ? startAgain : null} />
      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 flex-col">
          <div
            ref={scroller}
            onScroll={({ currentTarget: box }) => {
              following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 60
            }}
            className="min-h-0 flex-1 overflow-y-auto"
          >
            <main className="mx-auto max-w-180 px-5 py-6 lg:py-9">
              {isEmpty && !busy ? (
                <Welcome onSay={say} />
              ) : (
                <Messages
                  messages={messages ?? []}
                  busy={busy}
                  cart={cart}
                  order={order}
                  onCancel={cancel}
                  onSay={say}
                />
              )}
              {problem && (
                <div className="mt-5">
                  <Problem>{problem}</Problem>
                  {outOfDate && (
                    <button type="button" onClick={reload} className="mt-3 font-bold text-main hover:underline">
                      Try again
                    </button>
                  )}
                </div>
              )}
            </main>
          </div>
          <PhoneSheet cart={cart} order={order}>
            {cartAndOrder}
          </PhoneSheet>
          <div className="mx-auto w-full max-w-180 shrink-0 px-5 pt-2 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
            <MessageBox busy={busy || outOfDate} onSend={say} />
          </div>
        </div>
        <aside className="hidden w-88 shrink-0 flex-col gap-10 overflow-y-auto border-l border-line px-8 py-9 lg:flex xl:w-110 xl:px-10">
          {cartAndOrder()}
        </aside>
      </div>
    </div>
  )
}

const Welcome = ({ onSay }: { onSay: (text: string) => void }) => (
  <div className="pt-[8dvh] lg:pt-[12dvh]">
    <h1 className="text-[2.375rem] leading-[1.1] lg:text-5xl">What are you hungry for?</h1>
    <p className="mt-4 text-soft lg:text-lg">Every dish Genie suggests fits your food profile.</p>
    <ul className="mt-8 border-t border-line lg:grid lg:grid-cols-2 lg:gap-3 lg:border-0">
      {EXAMPLES.map((text) => (
        <li key={text}>
          <button
            type="button"
            onClick={() => onSay(text)}
            className="w-full border-b border-line py-4 text-left hover:text-main lg:rounded-[20px] lg:border lg:bg-card lg:px-5 lg:hover:border-main"
          >
            {text}
          </button>
        </li>
      ))}
    </ul>
  </div>
)
