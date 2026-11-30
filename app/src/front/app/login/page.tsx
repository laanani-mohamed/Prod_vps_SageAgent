import { existsSync } from 'node:fs'
import { join } from 'node:path'
import type { Metadata } from 'next'
import { headers } from 'next/headers'
import Connexion from '../../components/Connexion'
import { ESPACES, sousDomaine } from '../../lib/espaces'

// Page de connexion propre au client du sous-domaine (logo, nom) ; page ITBORD générique sur itbord.ma.
// Un sous-domaine inconnu n'arrive pas ici : proxy.ts répond 404.
async function espace() {
  const sd = sousDomaine((await headers()).get('host'))
  if (!sd || !ESPACES[sd]) return null
  const logo = ['svg', 'png', 'webp'].map((ext) => `/logos/${sd}.${ext}`).find((f) => existsSync(join(process.cwd(), 'public', f)))
  return { sd, nom: ESPACES[sd].nom, logo: logo ?? null, vitrine: ESPACES[sd].vitrine }
}

export async function generateMetadata(): Promise<Metadata> {
  const e = await espace()
  return { title: e ? `${e.nom} · ITBORD` : 'ITBORD' }
}

export default async function PageConnexion() {
  return <Connexion espace={await espace()} />
}
