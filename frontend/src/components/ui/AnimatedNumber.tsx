/** A figure, rendered as is. Counting animations were removed: numbers should be readable immediately. */
export function AnimatedNumber({ value, format }: { value: number; format: (v: number) => string }) {
  return <>{format(value)}</>
}
