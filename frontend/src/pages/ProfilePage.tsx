import { type ReactNode, type SyntheticEvent, useState } from 'react'
import { type Answers, type Diet, messageOf, type Profile } from '../api'
import { ALLERGENS, CITIES, DIETS } from '../labels'
import { Link } from '../navigation'
import { Button, Field, fieldStyle, Logo, Problem } from '../ui'

type Props = { onSave: (answers: Answers) => Promise<void> } & (
  | { isGuest: true; profile?: undefined; isNew?: undefined; onLogOut?: undefined }
  | { isGuest?: false; profile: Profile; isNew: boolean; onLogOut: () => void }
)

export function ProfilePage({ isGuest, profile, isNew, onSave, onLogOut }: Props) {
  const [diet, setDiet] = useState(profile?.diet ?? null)
  const [allergens, setAllergens] = useState(profile?.allergens ?? null) // null: not answered, []: no allergies
  const [city, setCity] = useState(profile?.city ?? '')
  const [budget, setBudget] = useState(profile?.budget?.toString() ?? '')
  const [address, setAddress] = useState(profile?.address ?? '')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  function toggle(name: string) {
    const chosen = allergens ?? []
    const next = chosen.includes(name) ? chosen.filter((other) => other !== name) : [...chosen, name]
    // Taking away the last allergy isn't the same as saying "I have none", so ask again.
    setAllergens(next.length ? next : null)
  }

  async function save(event: SyntheticEvent) {
    event.preventDefault()
    if (!diet) return setProblem('Please choose your diet.')
    if (!allergens) return setProblem('Please choose your allergies, or "No allergies".')
    setBusy(true)
    setProblem('')
    try {
      await onSave({ diet, allergens, city, address, budget: budget ? Number(budget) : null })
    } catch (error) {
      setProblem(messageOf(error))
      setBusy(false)
    }
  }

  return (
    <>
      <header className="mx-auto flex h-17 items-center gap-6 px-5 lg:border-b lg:border-line lg:px-8">
        <span className={isNew || isGuest ? '' : 'hidden lg:block'}>
          <Logo />
        </span>
        {!isNew && !isGuest && (
          <Link to="/" className="py-2 font-bold text-main hover:underline lg:ml-auto">
            Back to chat
          </Link>
        )}
        {isGuest ? (
          <Link to="/login" className="ml-auto py-2 font-bold text-main hover:underline">
            Log in instead
          </Link>
        ) : (
          <button
            type="button"
            onClick={onLogOut}
            className={`py-2 text-soft hover:underline ${isNew ? 'ml-auto' : 'ml-auto lg:ml-0'}`}
          >
            Log out
          </button>
        )}
      </header>

      <main className="mx-auto max-w-180 px-5 pt-3 pb-10 lg:pt-10">
        <h1 className="text-3xl lg:text-[2.5rem]">Your food profile</h1>
        <p className="mt-2 text-soft">Genie checks every dish against this before it reaches your cart.</p>

        <form onSubmit={save} className="mt-7 flex flex-col gap-6 lg:mt-9 lg:gap-7">
          <Choices title="Diet">
            {Object.entries(DIETS).map(([value, label]) => (
              <Chip key={value} type="radio" checked={diet === value} onChange={() => setDiet(value as Diet)}>
                {label}
              </Chip>
            ))}
          </Choices>

          <Choices title="Allergies">
            <Chip
              type="checkbox"
              checked={allergens?.length === 0}
              onChange={() => setAllergens(allergens?.length === 0 ? null : [])}
            >
              No allergies
            </Chip>
            {Object.entries(ALLERGENS).map(([value, label]) => (
              <Chip
                key={value}
                type="checkbox"
                checked={allergens?.includes(value) ?? false}
                onChange={() => toggle(value)}
              >
                {label}
              </Chip>
            ))}
          </Choices>

          <div className="grid grid-cols-2 gap-3 lg:gap-5">
            <Field label="City">
              <select required value={city} onChange={(event) => setCity(event.target.value)} className={fieldStyle}>
                <option value="" disabled>
                  Choose
                </option>
                {CITIES.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </Field>
            <Field label="Usual budget">
              <span className="relative block">
                <span className="absolute top-1/2 left-4 -translate-y-1/2">₹</span>
                <input
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={100000}
                  placeholder="Optional"
                  value={budget}
                  onChange={(event) => setBudget(event.target.value)}
                  className={`${fieldStyle} pl-8`}
                />
              </span>
            </Field>
          </div>

          {isGuest ? (
            <p className="text-sm text-soft">
              Nothing real is delivered. Guest orders go to a sample address, which you can change later.
            </p>
          ) : (
            <div>
              <Field label="Delivery address">
                <input
                  required
                  minLength={5}
                  maxLength={300}
                  autoComplete="street-address"
                  value={address}
                  onChange={(event) => setAddress(event.target.value)}
                  className={fieldStyle}
                />
              </Field>
              <p className="mt-2.5 text-sm text-soft">Orders only ever go to this address. Genie can't change it.</p>
            </div>
          )}

          {problem && <Problem>{problem}</Problem>}
          <Button disabled={busy} className="w-full lg:w-fit">
            {busy ? 'One moment' : isGuest ? 'Start chatting' : 'Save profile'}
          </Button>
        </form>
      </main>
    </>
  )
}

const Choices = ({ title, children }: { title: string; children: ReactNode }) => (
  <fieldset>
    <legend className="mb-2.5 font-bold">{title}</legend>
    <div className="flex flex-wrap gap-2 lg:gap-2.5">{children}</div>
  </fieldset>
)

// A real radio button or checkbox, hidden behind its label, so keyboards and screen readers work as usual.
const Chip = ({
  type,
  checked,
  onChange,
  children,
}: {
  type: 'radio' | 'checkbox'
  checked: boolean
  onChange: () => void
  children: ReactNode
}) => (
  <label className="relative flex h-11 cursor-pointer items-center rounded-full border border-field bg-card px-3.5 text-[0.9375rem] transition-colors select-none hover:border-main has-checked:border-main has-checked:bg-main has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-main lg:px-5 lg:text-base">
    <input
      type={type}
      name={type === 'radio' ? 'diet' : undefined}
      checked={checked}
      onChange={onChange}
      className="absolute inset-0 cursor-pointer opacity-0"
    />
    {children}
  </label>
)
