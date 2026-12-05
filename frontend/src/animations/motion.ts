import type { Transition, Variants } from 'motion/react'

// Durations follow UI/UX Pro Max guidance: 150-300ms micro, exits faster than entrances.
export const ease = [0.22, 1, 0.36, 1] as const
export const spring: Transition = { type: 'spring', stiffness: 420, damping: 36, mass: 0.8 }

export const page: Variants = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.24, ease } },
  exit: { opacity: 0, transition: { duration: 0.12 } },
}

export const stagger: Variants = { animate: { transition: { staggerChildren: 0.04 } } }
export const rise: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.28, ease } },
}

export const drawer: Variants = {
  initial: { x: '100%', opacity: 0.6 },
  animate: { x: 0, opacity: 1, transition: { duration: 0.3, ease } },
  exit: { x: '100%', opacity: 0, transition: { duration: 0.18 } },
}
