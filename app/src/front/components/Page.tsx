import type { CSSProperties, ReactNode } from 'react'
import { api, estCollaborateur, session } from '../lib/api'
import { espaceDuSchema } from '../lib/espaces'
import { dateHeure, nomCommercial, surCouleur } from '../lib/format'
import { logoDe } from '../lib/logo'
import Menu from './Menu'

/** Cadre d'une page : menu + contenu, dans le thème de la section (`accent` remplace sa couleur principale).
 *  Menu : dernière ingestion ETL du client et, pour un collaborateur, son nom (fiche Sage de son co_no).
 *  Logo du client (lib/espaces.ts) à côté d'ITBORD pour tous ; collaborateur : en plus la couleur principale de son
 *  client, sauf si la page impose son accent (rapports). */
export default async function Page({ theme = 'ardoise', accent, children }: { theme?: string; accent?: string; children: ReactNode }) {
  const s = await session()
  const collab = estCollaborateur(s)
  const [maj, moi] = await Promise.all([   // facultatifs : la page s'affiche même si l'un échoue
    api(`/api/bi/dashboard/last-update?client_schema=${encodeURIComponent(s.client ?? '')}`).catch(() => null),
    collab && s.coNo ? api('/api/referentiel/collaborateurs', { client_schema: s.client, co_no: [s.coNo] }).catch(() => null) : null,
  ])
  const espace = espaceDuSchema(s.client)   // logo du client dans le menu, pour tous les profils
  const couleur = accent ?? (collab ? espace?.vitrine?.principale : undefined)
  const style = couleur ? ({ '--accent': couleur, '--sur-accent': surCouleur(couleur) } as CSSProperties) : undefined
  return (
    <div className={`appli theme-${theme}`} style={style}>
      <Menu client={s.client} collaborateur={collab} nom={moi?.data?.[0] ? nomCommercial(moi.data[0]) : null} miseAJour={dateHeure(maj?.last_update)}
        marque={espace ? { nom: espace.nom, logo: logoDe(espace.sd) } : null} />
      <main className="contenu">{children}</main>
    </div>
  )
}
