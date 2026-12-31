import {
  BedDouble,
  BriefcaseBusiness,
  Coffee,
  Dumbbell,
  Fuel,
  Hammer,
  HeartPulse,
  Landmark,
  type LucideIcon,
  Pill,
  Scissors,
  ShoppingBasket,
  Store,
  UtensilsCrossed,
  Wrench,
} from 'lucide-react'

/** Shortcuts. Each label is also a search the API understands. */
export const QUICK_CATEGORIES: { label: string; icon: LucideIcon }[] = [
  { label: 'Restaurants', icon: UtensilsCrossed },
  { label: 'Cafes', icon: Coffee },
  { label: 'Pharmacies', icon: Pill },
  { label: 'Healthcare', icon: HeartPulse },
  { label: 'Groceries', icon: ShoppingBasket },
  { label: 'Hardware', icon: Hammer },
  { label: 'Hotels', icon: BedDouble },
  { label: 'Local services', icon: Wrench },
]

const ICONS: Record<string, LucideIcon> = {
  restaurants: UtensilsCrossed,
  pizza: UtensilsCrossed,
  fast_food: UtensilsCrossed,
  cafes: Coffee,
  bakeries: Coffee,
  pharmacies: Pill,
  hospitals: HeartPulse,
  clinics: HeartPulse,
  dentists: HeartPulse,
  groceries: ShoppingBasket,
  hardware: Hammer,
  building_materials: Hammer,
  builders: Hammer,
  carpenters: Hammer,
  electricians: Wrench,
  plumbers: Wrench,
  car_repair: Wrench,
  hotels: BedDouble,
  banks: Landmark,
  atms: Landmark,
  fuel: Fuel,
  salons: Scissors,
  tailors: Scissors,
  gyms: Dumbbell,
  architects: BriefcaseBusiness,
  lawyers: BriefcaseBusiness,
  estate_agents: BriefcaseBusiness,
}

export function CategoryIcon({ category }: { category: string }) {
  const Icon = ICONS[category] ?? Store
  return <Icon className="size-5" aria-hidden />
}
