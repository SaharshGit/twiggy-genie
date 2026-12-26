// The chat itself comes in web part 2. For now: who you are, and that your profile was saved.
import type { Profile } from '../api'
import { ALLERGENS, DIETS, rupees } from '../labels'
import { Link } from '../navigation'
import { Logo } from '../ui'

export function ChatPage({ profile }: { profile: Profile }) {
  const diet = profile.diet ? DIETS[profile.diet] : ''
  const avoided = (profile.allergens ?? []).map((name) => `No ${(ALLERGENS[name] ?? name).toLowerCase()}`)
  return (
    <>
      <header className="border-b border-line px-5 py-3 lg:px-8">
        <div className="flex min-h-11 items-center gap-3">
          <Logo />
          <ul className="ml-auto hidden flex-wrap justify-end gap-2 text-sm lg:flex">
            <li className="rounded-full bg-ok-light px-4 py-1.5 font-bold text-ok">{diet}</li>
            {avoided.map((text) => (
              <li key={text} className="rounded-full bg-warn-light px-4 py-1.5 font-bold text-warn">
                {text}
              </li>
            ))}
            <li className="rounded-full bg-sand px-4 py-1.5">{profile.city}</li>
            {profile.budget !== null && <li className="rounded-full bg-sand px-4 py-1.5">{rupees(profile.budget)}</li>}
          </ul>
          <Link
            to="/profile"
            label="Your food profile"
            className="ml-auto grid size-10 shrink-0 place-items-center rounded-full bg-main font-bold text-white hover:bg-main-dark lg:ml-3"
          >
            {(profile.email ?? 'guest')[0].toUpperCase()}
          </Link>
        </div>
        <p className="text-sm font-bold text-ok lg:hidden">
          {[diet, ...avoided.map((text) => text.toLowerCase()), profile.city].join(', ')}
        </p>
      </header>
      <main className="mx-auto max-w-180 px-5 pt-32">
        <h1 className="text-4xl lg:text-5xl">What are you hungry for?</h1>
        <p className="mt-4 text-soft lg:text-lg">Your profile is saved. The chat with Genie comes here next.</p>
      </main>
    </>
  )
}
