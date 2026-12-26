import type { Profile } from '../api'
import { ALLERGENS, DIETS, rupees } from '../labels'
import { Link } from '../navigation'
import { Logo } from '../ui'

export function Header({ profile, onNewChat }: { profile: Profile; onNewChat: (() => void) | null }) {
  const diet = profile.diet ? DIETS[profile.diet] : ''
  const avoided = (profile.allergens ?? []).map((name) => `No ${(ALLERGENS[name] ?? name).toLowerCase()}`)
  return (
    <header className="shrink-0 border-b border-line px-5 py-3 lg:px-8">
      <div className="flex min-h-11 items-center gap-4">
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
        <div className="ml-auto flex items-center gap-4 lg:ml-0">
          <ConnectButton className="hidden lg:block" />
          {onNewChat && (
            <button type="button" onClick={onNewChat} className="py-2 font-bold text-main hover:underline">
              New chat
            </button>
          )}
          <Link
            to="/profile"
            label="Your food profile"
            className="grid size-10 shrink-0 place-items-center rounded-full bg-main font-bold text-white hover:bg-main-dark"
          >
            {(profile.email ?? 'guest')[0].toUpperCase()}
          </Link>
        </div>
      </div>
      <div className="flex items-center gap-4 lg:hidden">
        <p className="text-sm font-bold text-ok">
          {[diet, ...avoided.map((text) => text.toLowerCase()), profile.city].join(', ')}
        </p>
        <ConnectButton className="ml-auto" />
      </div>
    </header>
  )
}

const ConnectButton = ({ className }: { className: string }) => (
  <Link
    to="/connect"
    className={`shrink-0 rounded-full border border-field bg-card px-4 py-1.5 text-sm font-bold text-main hover:border-main ${className}`}
  >
    Connect an AI app
  </Link>
)
