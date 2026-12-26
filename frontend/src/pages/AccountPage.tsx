// Log in and create an account: one page, because only the words and the request differ.
import { type SyntheticEvent, useState } from 'react'
import { api, messageOf } from '../api'
import { Link } from '../navigation'
import { Button, Field, fieldStyle, Logo, Problem } from '../ui'

export function AccountPage({ isNew, onDone }: { isNew: boolean; onDone: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const title = isNew ? 'Create account' : 'Log in'

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      onDone((await (isNew ? api.signUp : api.logIn)(email, password)).token)
    } catch (error) {
      setProblem(messageOf(error))
      setBusy(false)
    }
  }

  // Everything fits without scrolling, even on a small phone or a zoomed-in laptop, so nobody misses the guest button.
  return (
    <main className="mx-auto grid min-h-dvh max-w-300 content-start gap-5 px-5 py-5 lg:grid-cols-[1fr_28rem] lg:content-center lg:items-center lg:gap-24">
      <div>
        <Logo />
        <h1 className="mt-4 max-w-lg text-balance text-[1.75rem] leading-[1.1] lg:mt-10 lg:text-[3.25rem]">
          Say what you feel like eating. Genie orders it.
        </h1>
        <p className="mt-3 max-w-lg text-soft max-lg:[@media(max-height:740px)]:hidden lg:mt-5 lg:text-lg">
          Tell Genie your diet and allergies once. It checks every dish against them, and never orders until you say
          yes.
        </p>
        <div aria-hidden className="mt-8 hidden lg:block">
          <p className="w-fit rounded-full bg-sand px-6 py-3">Kuch teekha, 300 ke andar</p>
          <p className="mt-4 flex items-center gap-3 text-soft">
            <span className="size-2.5 rounded-full bg-ok" />
            Found Mysore Masala Dosa for ₹272, 17 minutes away
          </p>
        </div>
      </div>

      <form
        onSubmit={submit}
        className="flex flex-col gap-3.5 lg:rounded-3xl lg:border lg:border-line lg:bg-card lg:px-10 lg:py-7"
      >
        <h2 className="text-2xl">{title}</h2>
        <Field label="Email">
          <input
            type="email"
            required
            maxLength={254}
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={fieldStyle}
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            required
            minLength={isNew ? 8 : undefined}
            maxLength={128}
            autoComplete={isNew ? 'new-password' : 'current-password'}
            placeholder={isNew ? 'At least 8 characters' : undefined}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className={fieldStyle}
          />
        </Field>
        {problem && <Problem>{problem}</Problem>}
        <Button disabled={busy} className="mt-1">
          {busy ? 'One moment' : title}
        </Button>
        <Link
          to="/guest"
          className="grid h-13 place-items-center rounded-full border border-field bg-card font-bold hover:border-main"
        >
          Try it as a guest, no email needed
        </Link>
        <Link to={isNew ? '/login' : '/signup'} className="py-1 text-center font-bold text-main hover:underline">
          {isNew ? 'Have an account? Log in' : 'New here? Create an account'}
        </Link>
      </form>
    </main>
  )
}
