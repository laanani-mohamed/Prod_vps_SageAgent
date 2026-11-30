import { NextResponse, type NextRequest } from 'next/server'
import { ESPACES, sousDomaine } from './lib/espaces'
import { API_URL, cookiesSession, estHttps, lireJeton, valide } from './lib/session'

// Avant chaque page : sous-domaine inconnu → 404 ; sans session → /login ; jeton d'accès expiré (30 min) → renouvelé
// avec le jeton de rafraîchissement (7 j) ; jeton d'un autre client que celui du sous-domaine → /login.
export async function proxy(req: NextRequest) {
  const sd = sousDomaine(req.headers.get('host'))
  if (sd && !ESPACES[sd]) return new NextResponse('Espace inconnu', { status: 404 })
  const surLogin = req.nextUrl.pathname === '/login'
  const refresh = req.cookies.get('refresh')?.value
  let access = req.cookies.get('access')?.value
  let renouveles: ReturnType<typeof cookiesSession> | null = null

  if (!valide(access) && valide(refresh)) {
    const r = await fetch(`${API_URL}/api/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    }).catch(() => null)
    if (r?.ok) {
      const j = await r.json()
      access = j.access_token as string
      renouveles = cookiesSession(j.access_token, j.refresh_token, estHttps(req.headers))
      req.cookies.set('access', access) // la page rendue juste après lit déjà le nouveau jeton
    }
  }

  // Les cookies sont propres à chaque sous-domaine ; un jeton d'un autre client (cookie recopié) est refusé quand même
  if (!valide(access) || (sd && lireJeton(access).client !== ESPACES[sd].schema)) {
    if (surLogin) return NextResponse.next()
    const res = NextResponse.redirect(new URL('/login', req.url))
    res.cookies.delete('access')
    res.cookies.delete('refresh')
    return res
  }

  const res = surLogin ? NextResponse.redirect(new URL('/', req.url)) : NextResponse.next({ request: { headers: req.headers } })
  renouveles?.forEach(([nom, valeur, options]) => res.cookies.set(nom, valeur, options))
  return res
}

// Exclus : images et logos des pages de connexion (publics) ; envois de fichiers du dépôt (corps en flux, voir app/depot/api)
export const config = { matcher: ['/((?!_next/|favicon.ico|connexion-fond.webp|logos/|espaces/|depot/api/fichiers/).*)'] }
