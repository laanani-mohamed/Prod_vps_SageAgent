import { existsSync } from 'node:fs'
import { join } from 'node:path'

/** Logo d'un espace client (public/logos/<sous-domaine>.svg|png|webp), ou null ; un logo ajouté est servi au build suivant. */
export const logoDe = (sd: string) =>
  ['svg', 'png', 'webp'].map((ext) => `/logos/${sd}.${ext}`).find((f) => existsSync(join(process.cwd(), 'public', f))) ?? null
