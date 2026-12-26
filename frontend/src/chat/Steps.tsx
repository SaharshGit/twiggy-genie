// What Genie did, in words people use.
import { rupees } from '../labels'
import type { OrderLine, Step } from './genie'

type Words = { doing: string; done: string; failed: string; detail?: (step: Step) => string }

const STATUS: Record<string, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Preparing',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

const count = (number: number, one: string, many: string) => `${number} ${number === 1 ? one : many}`

const lineOf = ({ arguments: { dish_id }, data }: Step) =>
  (data.items as OrderLine[]).find((line) => line.dish_id === dish_id)

const WORDS: Record<string, Words> = {
  search_restaurants: {
    doing: 'Searching restaurants',
    done: 'Searched restaurants',
    failed: "Couldn't search",
    detail: ({ data }) => {
      const found = count(data.matching_restaurants, 'restaurant', 'restaurants')
      return data.hidden_dishes
        ? `${found}, ${count(data.hidden_dishes, 'dish', 'dishes')} left out for your profile`
        : found
    },
  },
  get_menu: {
    doing: 'Reading the menu',
    done: 'Read the menu',
    failed: "Couldn't read the menu",
    detail: ({ data }) => data.restaurant.name,
  },
  view_cart: { doing: 'Looking in your cart', done: 'Looked in your cart', failed: "Couldn't open your cart" },
  add_to_cart: {
    doing: 'Adding to your cart',
    done: 'Added to your cart',
    failed: "Couldn't add a dish",
    detail: (step) => lineOf(step)?.name ?? '',
  },
  update_cart_item: {
    doing: 'Changing your cart',
    done: 'Changed your cart',
    failed: "Couldn't change your cart",
    detail: (step) => {
      const line = lineOf(step)
      return line ? `${line.quantity} × ${line.name}` : 'Removed a dish'
    },
  },
  preview_order: {
    doing: 'Checking the order',
    done: 'Checked the order',
    failed: "Couldn't check the order",
    detail: () => 'Price, address and delivery time',
  },
  place_order: {
    doing: 'Placing the order',
    done: 'Placed the order',
    failed: 'Not ordered yet',
    detail: ({ data }) => (data.order ? `${rupees(data.order.total)}, ${data.order.restaurant_name}` : ''),
  },
  track_order: {
    doing: 'Checking your order',
    done: 'Checked your order',
    failed: "Couldn't find an order",
    detail: ({ data }) => STATUS[data.status] ?? '',
  },
  cancel_order: { doing: 'Cancelling the order', done: 'Cancelled the order', failed: "Couldn't cancel the order" },
}

const UNKNOWN: Words = { doing: 'Working on it', done: 'Done', failed: "That didn't work" }

function describe(step: Step): { title: string; detail: string; dot: string } {
  const words = WORDS[step.name] ?? UNKNOWN
  if (step.ok === null) return { title: words.doing, detail: '', dot: 'bg-highlight animate-pulse' }
  if (!step.ok) return { title: words.failed, detail: '', dot: 'bg-warn' }
  if (step.data?.status === 'confirm_again') // above ₹2,000: nothing is ordered until a second yes
    return { title: 'Not ordered yet', detail: 'Large orders need a second yes', dot: 'bg-highlight' }
  return { title: words.done, detail: (step.data && words.detail?.(step)) || '', dot: 'bg-ok' }
}

export const Steps = ({ steps }: { steps: Step[] }) => (
  <ul className="flex flex-col gap-2 text-[0.9375rem]">
    {steps.map((step, n) => {
      const { title, detail, dot } = describe(step)
      return (
        <li key={n} className="flex items-baseline gap-3">
          <span className={`size-2.5 shrink-0 rounded-full ${dot}`} />
          <span className="lg:flex">
            <span className="block shrink-0 font-bold lg:w-46">{title}</span>
            <span className="block text-soft">{detail}</span>
          </span>
        </li>
      )
    })}
  </ul>
)
