export const srcDir: string
export const ALLOWED: string[]

export interface ImportViolation {
  file: string
  specifier: string
}

/** `ts` is the `typescript` module. `dir` defaults to this package's `src`. */
export function importViolations(ts: unknown, dir?: string): ImportViolation[]
