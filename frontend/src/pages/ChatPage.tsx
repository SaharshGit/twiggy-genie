import { useLayoutEffect, useRef } from 'react'
import type { Profile } from '../api'
import { Header } from '../chat/Header'
import { MessageBox } from '../chat/MessageBox'
import { Messages } from '../chat/Messages'
import { useChat } from '../chat/useChat'
import { Problem } from '../ui'

const EXAMPLES = [
  'Something spicy under ₹300',
  'Kuch teekha, 300 ke andar',
  'Lunch that gets here in 30 minutes',
  'Paneer for two, under ₹600',
]

export function ChatPage({ profile, onExpired }: { profile: Profile; onExpired: () => void }) {
  const { messages, busy, problem, outOfDate, send, startAgain, reload } = useChat(onExpired)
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
  return (
    <div className="flex h-dvh flex-col">
      <Header profile={profile} onNewChat={messages?.length && !busy ? startAgain : null} />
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
            <Messages messages={messages ?? []} busy={busy} onSay={say} />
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
      <div className="mx-auto w-full max-w-180 shrink-0 px-5 pt-2 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        <MessageBox busy={busy || outOfDate} onSend={say} />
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
