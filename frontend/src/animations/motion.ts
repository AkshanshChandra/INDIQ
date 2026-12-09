import type { Transition, Variants } from 'motion/react'

// Motion is functional, not decorative: short fades for content changes, slides only for panels that move in.
// Exits are faster than entrances; prefers-reduced-motion is honoured globally (MotionConfig + CSS).
export const ease = [0.2, 0, 0, 1] as const
export const spring: Transition = { type: 'tween', duration: 0.16, ease }

export const page: Variants = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: 0.14, ease } },
  exit: { opacity: 0, transition: { duration: 0.08 } },
}

// Lists and grids appear with their page; no per-item stagger or rise.
export const stagger: Variants = { initial: {}, animate: {} }
export const rise: Variants = { initial: {}, animate: {} }

export const drawer: Variants = {
  initial: { x: '100%' },
  animate: { x: 0, transition: { duration: 0.22, ease } },
  exit: { x: '100%', transition: { duration: 0.16, ease } },
}
