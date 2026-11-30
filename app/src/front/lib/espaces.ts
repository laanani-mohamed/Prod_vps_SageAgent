// Espaces clients : https://<sous-domaine>.itbord.ma → schéma Sage du client (nginx envoie tous les *.itbord.ma
// au front avec l'en-tête Host). Sur un sous-domaine, la connexion n'accepte que les comptes de ce client : l'API
// délivre alors un jeton limité à ce schéma (paramètre `scope`, api/auth/router.py). itbord.ma (et www) reste
// la connexion générique, ouverte à tout compte. Nouveau client : une ligne ici (sans « _ », interdit dans une
// adresse), et son logo dans public/logos/<sous-domaine>.svg|png|webp (pris en compte au prochain build).
// `vitrine` (facultatif) : page de connexion à panneau photo aux couleurs du client (maquettes/connexion/) ;
// sans vitrine, page ITBORD habituelle titrée « Espace <NOM> ».
export type Vitrine = {
  photo: string       // public/espaces/<sous-domaine>.webp
  cadrage: string     // background-position de la photo dans le panneau
  voile: string       // dégradé posé sur la photo, pour la lisibilité du texte
  panneau: string     // couleur de fond sous la photo
  doux: string        // couleur des textes secondaires du panneau
  accent: string      // bouton « Se connecter », trait sous le nom, carré IT
  surAccent: string   // texte posé sur l'accent
  texte: string       // phrase sous l'accroche
  accrocheEnBas?: true // accroche posée en bas (photo chargée au milieu)
}
export const ESPACES: Record<string, { schema: string; nom: string; vitrine?: Vitrine }> = {
  cross: {
    schema: 'cross', nom: 'CROSS', vitrine: {
      photo: '/espaces/cross.webp', cadrage: '42% center', panneau: '#17191e', doux: '#a1a1aa', accent: '#c8102e', surAccent: '#fff',
      voile: 'linear-gradient(180deg, rgb(15 17 21 / 62%) 0%, rgb(15 17 21 / 40%) 26%, rgb(15 17 21 / 80%) 48%, rgb(15 17 21 / 90%) 100%)',
      texte: 'Ventes, achats, stock par dépôt et règlements : les données de votre Sage, réunies dans un seul tableau de bord.',
    },
  },
  mms: { schema: 'mms', nom: 'MMS' },
  muliparts: { schema: 'muliparts', nom: 'MULIPARTS' },
  rousseau: {
    schema: 'rousseau', nom: 'ROUSSEAU', vitrine: {
      photo: '/espaces/rousseau.webp', cadrage: '78% center', panneau: '#0f2a3d', doux: '#b8c7d3', accent: '#e8a317', surAccent: '#1a1205',
      voile: 'linear-gradient(180deg, rgb(9 13 18 / 60%) 0%, rgb(9 13 18 / 10%) 20%, rgb(9 13 18 / 8%) 42%, rgb(9 13 18 / 86%) 64%, rgb(9 13 18 / 95%) 100%)',
      texte: 'Ventes, achats, rotation des références et règlements : les données de votre Sage, réunies dans un seul tableau de bord.',
      accrocheEnBas: true,
    },
  },
  client01: { schema: 'client_01', nom: 'CLIENT 01' },
}

/** Sous-domaine de l'adresse demandée (« cross »), ou null pour l'adresse générique (itbord.ma, www, accès local). */
export function sousDomaine(host: string | null): string | null {
  const nom = (host ?? '').split(':')[0].toLowerCase()
  const sd = nom.endsWith('.itbord.ma') ? nom.slice(0, -'.itbord.ma'.length) : null
  return sd === 'www' ? null : sd
}
