import Link from 'next/link'
import { redirect } from 'next/navigation'
import Page from '../../components/Page'
import { Carte, Entete, Onglets, Pagination, Periode, Puce, Tableau } from '../../components/ui'
import { api, estCollaborateur, session, vue } from '../../lib/api'
import { court, date, entier, pct } from '../../lib/format'
import { anneeEnCours, lien, lire, type Params } from '../../lib/params'

// « Mes clients » (collaborateur) : portefeuille de la période, sans calcul nouveau.
//  - CA HT et pièces (factures et avoirs) : rapport chiffre_affaire par client ;
//  - statut : analyse_ventes (fidèle = actif sur la période et la même période N-1 ; nouveau, réactivé ; à relancer = perdu) ;
//  - impayé +90 j : rapport balance_agee (90-120 j + plus de 120 j), clients au-dessus de 1 MAD comme l'alerte du tableau de bord.
const ONGLETS = { tous: 'Tous', fideles: 'Fidèles', gagnes: 'Nouveaux et réactivés', perdus: 'À relancer', impayes: 'Non réglées +90 j' } as const
const SEUIL_IMPAYE = 1   // MAD, même seuil que SEUIL_IMPAYE de api/bi/vues_analyse.py
const TAILLE = 20
type Client = { code: string; nom: string; statut: string; ca?: number; pieces?: number; caN1?: number; derniere?: string; impaye: number }

export default async function MesClients({ searchParams }: { searchParams: Promise<Params> }) {
  const p = await searchParams
  const s = await session()
  if (!estCollaborateur(s)) redirect('/')   // le directeur a Ventes › Analyse
  const defaut = anneeEnCours()
  const du = lire(p, 'du') || defaut.debut, au = lire(p, 'au') || defaut.fin
  const annee = Number(au.slice(0, 4))
  const rapport = (nom: string, filtres: object) => api(`/api/bi/rapports/${nom}`, { client_schema: s.client, filtres, co_no: [] })
  const [ca, ba, a] = await Promise.all([
    rapport('chiffre_affaire', { group_by: 'client', date_from: du, date_to: au }), rapport('balance_agee', {}),
    vue('analyse_ventes', { date_from: du, date_to: au }),
  ])
  const entete = <Entete sur="Mes clients" titre="Mon portefeuille"
    sousTitre={`Mes clients du ${date(du)} au ${date(au)} : préparez vos visites et vos relances.`} actions={<Periode p={p} du={du} au={au} />} />
  if (!ca || !ba || !a) return <Page theme="indigo">{entete}<p className="vide">Portefeuille indisponible.</p></Page>

  const v = (sec: any, l: any[], col: string) => l[sec.colonnes.indexOf(col)]
  const [sc, sb] = [ca.sections[0], ba.sections[0]]
  const gagnes = new Map<string, string>(a.clients_gagnes.map((c: any) => [c.code, c.statut]))
  const clients = new Map<string, Client>()
  for (const l of sc.lignes) {
    const code = v(sc, l, 'Code Client'), g = gagnes.get(code)
    clients.set(code, { code, nom: v(sc, l, 'Nom Client'), statut: g === 'nouveau' ? 'Nouveau' : g ? 'Réactivé' : 'Fidèle',
      ca: v(sc, l, 'CA HT'), pieces: v(sc, l, 'Nb Factures'), impaye: 0 })
  }
  for (const c of a.clients_perdus) clients.set(c.code, { code: c.code, nom: c.nom, statut: 'À relancer', caN1: c.ca_ht, derniere: c.date, impaye: 0 })
  for (const l of sb.lignes) {
    const code = v(sb, l, 'Ref Client'), m = (v(sb, l, '90-120j') ?? 0) + (v(sb, l, '+120j') ?? 0)
    if (m <= SEUIL_IMPAYE) continue
    const c = clients.get(code) ?? { code, nom: v(sb, l, 'Nom Client'), statut: 'Sans achat récent', impaye: 0 }
    clients.set(code, { ...c, impaye: m })
  }

  const tous = [...clients.values()]
  const filtres: Record<keyof typeof ONGLETS, (c: Client) => boolean> = {
    tous: () => true, fideles: (c) => c.statut === 'Fidèle', gagnes: (c) => c.statut === 'Nouveau' || c.statut === 'Réactivé',
    perdus: (c) => c.statut === 'À relancer', impayes: (c) => c.impaye > 0,
  }
  const onglet = (lire(p, 'statut') in ONGLETS ? lire(p, 'statut') : 'tous') as keyof typeof ONGLETS
  const lignes = tous.filter(filtres[onglet])
    .sort((x, y) => (onglet === 'impayes' ? y.impaye - x.impaye : (y.ca ?? y.caN1 ?? 0) - (x.ca ?? x.caN1 ?? 0)))
  const page = Number(lire(p, 'page')) || 1
  const total = sc.lignes.reduce((t: number, l: any[]) => t + (v(sc, l, 'CA HT') ?? 0), 0)
  const ton: Record<string, 'bon' | 'mauvais' | undefined> = { Nouveau: 'bon', Réactivé: 'bon', 'À relancer': 'mauvais' }

  return (
    <Page theme="indigo">
      {entete}
      <Onglets items={Object.entries(ONGLETS).map(([cle, nom]) => ({
        nom, nombre: tous.filter(filtres[cle as keyof typeof ONGLETS]).length, href: lien('/clients', p, { statut: cle === 'tous' ? undefined : cle, page: undefined }), actif: cle === onglet,
      }))} />
      <Carte titre={ONGLETS[onglet]} note={`${entier(lignes.length)} clients · CA HT net, avoirs déduits`}>
        <Tableau
          colonnes={[{ nom: 'Client' }, { nom: 'Statut', largeur: '150px' }, { nom: `CA HT ${annee}`, droite: true, largeur: '130px' },
            { nom: 'Factures et avoirs', droite: true, largeur: '120px' }, { nom: 'Repère' }, { nom: 'Non réglé +90 j (TTC)', droite: true, largeur: '140px' },
            { nom: '', droite: true, largeur: '120px' }]}
          lignes={lignes.slice((page - 1) * TAILLE, page * TAILLE).map((c) => ({
            cle: c.code,
            cellules: [
              <span key="n">{c.nom}<span className="doux petit" style={{ display: 'block' }}>{c.code}</span></span>,
              <Puce key="s" ton={ton[c.statut]}>{c.statut}</Puce>,
              c.ca == null ? '—' : court(c.ca), c.pieces == null ? '—' : entier(c.pieces),
              c.caN1 != null ? `${court(c.caN1)} en ${annee - 1} · dernière facture le ${date(c.derniere)}` : c.ca != null && total ? `${pct((c.ca / total) * 100)} de mon CA` : '',
              c.impaye ? <span key="i" className="mauvais">{court(c.impaye)}</span> : '—',
              <Link key="a" prefetch={false} href={`/rapports/5?client=${encodeURIComponent(c.code)}`} className="petit fort">Avant visite ›</Link>,
            ],
          }))}
          vide="Aucun client pour ce filtre."
        />
        <Pagination total={lignes.length} page={page} taille={TAILLE} href={(x) => lien('/clients', p, { page: x })} />
      </Carte>
    </Page>
  )
}
