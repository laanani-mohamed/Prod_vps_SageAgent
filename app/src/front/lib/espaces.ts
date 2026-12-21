// Espaces clients : https://<sous-domaine>.itbord.ma → schéma Sage du client (nginx envoie tous les *.itbord.ma
// au front avec l'en-tête Host). Sur un sous-domaine, la connexion n'accepte que les comptes de ce client : l'API
// délivre alors un jeton limité à ce schéma (paramètre `scope`, api/auth/router.py). itbord.ma (et www) reste
// la connexion générique, ouverte à tout compte. Nouveau client : une ligne ici (sans « _ », interdit dans une
// adresse), et son logo dans public/logos/<sous-domaine>.svg|png|webp (pris en compte au prochain build).
// `vitrine` (facultatif) : page de connexion à panneau photo aux couleurs du client (maquettes/connexion/) ;
// sans vitrine, page ITBORD habituelle titrée « Espace <NOM> ».
export type Vitrine = {
  photo: string        // public/espaces/<sous-domaine>.webp
  cadrage: string      // background-position de la photo dans le panneau
  voile: string        // dégradé posé sur la photo, pour la lisibilité du texte
  panneau: string      // couleur de fond sous la photo
  fond: string         // fond du côté formulaire
  doux: string         // couleur des textes secondaires du panneau
  principale: string   // couleur principale du logo : cadenas, focus des champs
  secondaire: string   // couleur secondaire du logo : trait au-dessus de l'accroche, puces des repères
  accent: string       // bouton « Se connecter » et carré IT
  surAccent: string    // texte posé sur l'accent
  logoHauteur: number  // hauteur du logo (public/logos/<sous-domaine>.png) dans sa tuile blanche, en px
  texte: string        // phrase sous l'accroche
  accrocheEnBas?: true // accroche posée en bas (photo chargée au milieu)
}
// Couleurs mesurées sur les logos des clients (maquettes « Espaces clients — logo et couleurs », 30/11/2026).
export const ESPACES: Record<string, { schema: string; nom: string; vitrine?: Vitrine }> = {
  cross: {
    schema: 'cross', nom: 'CROSS', vitrine: {
      photo: '/espaces/cross.webp', cadrage: '42% center', panneau: '#13234a', fond: '#f4f7fc', doux: '#b9c6e4',
      principale: '#2d4a98', secondaire: '#53b3e6', accent: '#2d4a98', surAccent: '#fff', logoHauteur: 64,
      voile: 'linear-gradient(180deg, rgb(14 27 60 / 72%) 0%, rgb(14 27 60 / 45%) 26%, rgb(14 27 60 / 84%) 50%, rgb(14 27 60 / 93%) 100%)',
      texte: 'Ventes, achats, stock par dépôt et règlements : les données de votre Sage, réunies dans un seul tableau de bord.',
    },
  },
  health: {   // Health Technology — dispositifs médicaux ; logo vert #187e45 et bleu #184884
    schema: 'health', nom: 'HEALTH TECHNOLOGY', vitrine: {
      photo: '/espaces/health.webp', cadrage: '45% center', panneau: '#0b2a1a', fond: '#f3f9f5', doux: '#c3e2cf',
      principale: '#187e45', secondaire: '#3fb36f', accent: '#187e45', surAccent: '#fff', logoHauteur: 52,
      // bloc opératoire clair : voile léger en haut et au milieu, sombre seulement derrière l'accroche en bas
      voile: 'linear-gradient(180deg, rgb(9 40 24 / 30%) 0%, rgb(9 40 24 / 5%) 20%, rgb(9 40 24 / 5%) 42%, rgb(9 40 24 / 82%) 64%, rgb(9 40 24 / 94%) 100%)',
      texte: 'Dispositifs médicaux : ventes, achats, stock et règlements de votre Sage, réunis dans un seul tableau de bord.',
      accrocheEnBas: true,
    },
  },
  mms: {   // Maroc Medical Services
    schema: 'mms', nom: 'MMS', vitrine: {
      photo: '/espaces/mms.webp', cadrage: '40% center', panneau: '#0a2e3a', fond: '#f3f9fb', doux: '#c9e3ea',
      principale: '#0e7c96', secondaire: '#1dbad6', accent: '#b32536', surAccent: '#fff', logoHauteur: 52,
      // photo sur fond blanc : voile léger en haut et au milieu (instruments nets), sombre seulement derrière l'accroche en bas
      voile: 'linear-gradient(180deg, rgb(8 38 50 / 30%) 0%, rgb(8 38 50 / 5%) 20%, rgb(8 38 50 / 5%) 42%, rgb(8 38 50 / 82%) 64%, rgb(8 38 50 / 94%) 100%)',
      texte: 'Ventes, achats, stock et règlements : les données de votre Sage, réunies dans un seul tableau de bord.',
      accrocheEnBas: true,
    },
  },
  muliparts: {
    schema: 'muliparts', nom: 'MULIPARTS', vitrine: {
      photo: '/espaces/muliparts.webp', cadrage: '40% center', panneau: '#171a40', fond: '#f5f5fc', doux: '#c5c8ef',
      principale: '#5058b0', secondaire: '#45d5f9', accent: '#45d5f9', surAccent: '#141850', logoHauteur: 40,
      voile: 'linear-gradient(180deg, rgb(23 26 64 / 72%) 0%, rgb(23 26 64 / 40%) 26%, rgb(23 26 64 / 84%) 50%, rgb(23 26 64 / 93%) 100%)',
      texte: 'Filtres, pièces et consommables : ventes, achats, stock et règlements de votre Sage, réunis dans un seul tableau de bord.',
    },
  },
  muliteq: {   // MULITEQ Fournitures Industrielles — roulements, transmission, pneumatique
    schema: 'muliteq', nom: 'MULITEQ', vitrine: {
      photo: '/espaces/muliteq.webp', cadrage: '28% center', panneau: '#1b2246', fond: '#f5f6fb', doux: '#c3cae6',
      principale: '#4f5d9c', secondaire: '#f0a24d', accent: '#f0a24d', surAccent: '#1f2547', logoHauteur: 44,
      voile: 'linear-gradient(180deg, rgb(27 34 70 / 72%) 0%, rgb(27 34 70 / 42%) 26%, rgb(27 34 70 / 84%) 50%, rgb(27 34 70 / 93%) 100%)',
      texte: 'Roulements, transmission, pneumatique : ventes, achats, stock et règlements de votre Sage, réunis dans un seul tableau de bord.',
    },
  },
  rousseau: {
    schema: 'rousseau', nom: 'ROUSSEAU', vitrine: {
      photo: '/espaces/rousseau.webp', cadrage: '78% center', panneau: '#0f1c38', fond: '#f4f6fa', doux: '#bcc8de',
      principale: '#1f3665', secondaire: '#e82e37', accent: '#d92a33', surAccent: '#fff', logoHauteur: 30,
      voile: 'linear-gradient(180deg, rgb(12 22 46 / 62%) 0%, rgb(12 22 46 / 12%) 20%, rgb(12 22 46 / 10%) 42%, rgb(12 22 46 / 86%) 64%, rgb(12 22 46 / 95%) 100%)',
      texte: 'Ventes, achats, rotation des références et règlements : les données de votre Sage, réunies dans un seul tableau de bord.',
      accrocheEnBas: true,
    },
  },
  client01: { schema: 'client_01', nom: 'CLIENT 01' },
}

/** Espace (sous-domaine et réglages) d'un schéma client : habillage des pages d'un collaborateur. */
export function espaceDuSchema(schema: string | null) {
  const e = Object.entries(ESPACES).find(([, v]) => v.schema === schema)
  return e && { sd: e[0], ...e[1] }
}

/** Sous-domaine de l'adresse demandée (« cross »), ou null pour l'adresse générique (itbord.ma, www, accès local). */
export function sousDomaine(host: string | null): string | null {
  const nom = (host ?? '').split(':')[0].toLowerCase()
  const sd = nom.endsWith('.itbord.ma') ? nom.slice(0, -'.itbord.ma'.length) : null
  return sd === 'www' ? null : sd
}
