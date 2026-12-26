// The API's words, as people read them.
import type { Diet } from './api'

export const DIETS: Record<Diet, string> = { veg: 'Veg', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Non-veg' }

export const ALLERGENS: Record<string, string> = {
  peanut: 'Peanut',
  tree_nut: 'Tree nut',
  dairy: 'Dairy',
  egg: 'Egg',
  gluten: 'Gluten',
  soy: 'Soy',
  shellfish: 'Shellfish',
}

export const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']

export const rupees = (amount: number) => `₹${amount.toLocaleString('en-IN')}`
