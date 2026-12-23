import Link from 'next/link'
import { Suspense } from 'react'
import Page from '../components/Page'
import { Aide, Barres, Carte, Colonnes, Entete, Kpis, Onglets, Periode, Pile, Puce, SousBloc, Tableau } from '../components/ui'
import { api, estCollaborateur, session, vue } from '../lib/api'
import { annees, court, date, decaler, entier, mad, montant, pct } from '../lib/format'
import { anneeEnCours, lien, lire, type Params } from '../lib/params'

/** Jauge demi-cercle : part de l'objectif atteinte (plafonnée à 100 % pour le dessin). */
function Jauge({ valeur }: { valeur: number | null }) {
  const p = Math.min(100, Math.max(0, valeur ?? 0))
  return (
    <svg viewBox="0 0 200 110" className="jauge" role="img" aria-label={`${pct(valeur)} de l'objectif`}>
      <path d="M15 100 A85 85 0 0 1 185 100" pathLength={100} className="fond-jauge" />
      {p > 0 && <path d="M15 100 A85 85 0 0 1 185 100" pathLength={100} className="valeur-jauge" strokeDasharray={`${p} 100`} />}
      <text x="100" y="92" textAnchor="middle">{pct(valeur)}</text>
    </svg>
  )
}

/** Anneau : un taux en % (0 à 100). */
function Anneau({ nom, taux, valeur, detail, aide }: { nom: string; taux: number | null; valeur: string; detail: string; aide: React.ReactNode }) {
  return (
    <div className="anneau">
      <svg viewBox="0 0 120 120" role="img" aria-label={`${nom} : ${valeur}`}>
        <circle cx="60" cy="60" r="50" pathLength={100} className="fond-jauge" />
        <circle cx="60" cy="60" r="50" pathLength={100} className="valeur-jauge" strokeDasharray={`${Math.min(100, Math.max(0, taux ?? 0))} 100`} transform="rotate(-90 60 60)" />
        <text x="60" y="66" textAnchor="middle">{valeur}</text>
      </svg>
      <div><strong>{nom}</strong><span className="doux petit">{detail}</span></div>
      {aide}
    </div>
  )
}

const CLASSEMENTS = { clients: 'Top Clients', fournisseurs: 'Top Fournisseurs', familles: 'Top Familles', commerciaux: 'Top Commerciaux' } as const
const ATTENTE = <p className="vide">Calcul des indicateurs…</p>

/** Indicateurs analytiques (calcul long côté API, ~10 s) : affichés dès qu'ils arrivent. */
async function Anneaux({ analytique }: { analytique: Promise<any> }) {
  const a = await analytique
  return (
    <Carte titre="Indicateurs analytiques">
      <div className="anneaux">
        <Anneau nom="Marge brute" taux={a?.taux_marge ?? null} valeur={pct(a?.taux_marge)} detail={`${court(a?.marge_brute)} de marge`} aide={AIDE_MARGE} />
        <Anneau nom="Factures non réglées" taux={a?.taux_impayes ?? null} valeur={pct(a?.taux_impayes)}
          detail={`${entier(a?.nb_factures_impayees)} non réglées sur ${entier(a?.nb_factures_total)} factures`}
          aide={<Aide titre="Factures non réglées" quoi="Part de vos factures de vente qui ne sont pas encore entièrement réglées."
            formule="Factures dont le reste à payer (TTC − montant réglé) dépasse 1 MAD ÷ toutes les factures de vente × 100, sur tout l'historique (pas seulement la période)."
            utilite="Suivre le recouvrement : plus le taux monte, plus votre trésorerie reste chez les clients." />} />
        <Anneau nom="Taux de retour" taux={a?.taux_retour ?? null} valeur={pct(a?.taux_retour)}
          detail={`${entier(a?.nb_bon_retour)} bons de retour + ${entier(a?.nb_facture_retour)} factures de retour sur ${entier(a?.nb_fac)} factures`}
          aide={<Aide titre="Taux de retour" quoi="Part des ventes de la période qui reviennent, en bons de retour ou en factures de retour."
            formule="(Bons de retour + factures de retour de la période) ÷ factures de vente de la période × 100. Facture de retour = facture à montant négatif : Sage ne distingue pas ici retour et avoir commercial, les avoirs sont donc comptés."
            utilite="Repérer un problème de qualité, de livraison ou de conseil à la vente." />} />
        <Anneau nom="Conversion devis → facture" taux={a?.taux_conversion ?? null} valeur={pct(a?.taux_conversion)}
          detail={`${entier(a?.nb_fac)} factures · ${entier(a?.nb_devis)} devis`}
          aide={<Aide titre="Conversion devis → facture" quoi="Part de l'activité commerciale de la période qui aboutit à une facture."
            formule="Factures de la période ÷ (factures + devis de la période restés à l'état de devis) × 100. Un devis transformé en commande ou en facture ne compte plus comme devis."
            utilite="Mesurer l'efficacité commerciale : un taux bas signale des devis qui ne se concrétisent pas." />} />
      </div>
    </Carte>
  )
}

// Textes d'aide (bouton « ? ») communs aux tableaux de bord directeur et collaborateur
const AIDE_MARGE = <Aide titre="Marge brute" quoi="Ce qui reste du chiffre d'affaires une fois déduit le coût d'achat des articles vendus."
  formule="Marge = CA HT des lignes de factures − Σ (quantité livrée × coût de revient) ; taux = marge ÷ CA HT × 100. Coût de revient : prix de revient de la ligne, à défaut CMUP, à défaut prix d'achat de la fiche article."
  utilite="Mesurer la rentabilité des ventes. Les lignes sans aucun coût connu font paraître la marge plus haute qu'elle n'est." />
const aidePanier = (vos: string) => <Aide titre="Panier moyen" quoi={`Montant HT moyen d'une facture de ${vos}.`}
  formule="CA HT de la période (avoirs déduits) ÷ nombre de factures de vente positives ; comparé à la même période un an plus tôt."
  utilite="Savoir si les clients achètent plus ou moins à chaque commande." />
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
const brefMAD = (v: number) => (v >= 1e6 ? court(v).replace(' MMAD', ' M') : `${entier(Math.round(v / 1e3))} K`)

/** Progression du CA HT : CA de chaque mois de la période (montant au-dessus, exact au survol). */
async function ProgressionCA({ ventes, objectif, p, du, au, client }: {
  ventes: Promise<any>; objectif: number | null; p: Params; du: string; au: string; client: string | null
}) {
  // Onglets : année de la période et les deux années précédentes, sur les mêmes mois (période décalée d'un ou deux ans,
  // comme les lignes « Chiffre d'Affaires » de la carte CA)
  const an = Number(au.slice(0, 4))
  const choisi = Number(lire(p, 'ca')) || an
  const annees = [an, an - 1, an - 2]
  const courant = choisi === an || !annees.includes(choisi)
  const onglets = (
    <Onglets items={annees.map((a) => ({ nom: String(a), href: lien('/', p, { ca: a === an ? undefined : a }), actif: courant ? a === an : a === choisi }))} />
  )
  const ecart = an - choisi
  const [deb, fin] = courant ? [du, au] : [decaler(du, ecart), decaler(au, ecart)]
  const reponse = courant ? await ventes
    : await api('/api/bi/rapport/ca', { client_schema: client, date_from: deb, date_to: fin, group_by: 'mois' })
  const mois: { mois: string; ca_ht: number }[] = reponse?.data ?? []
  const W = 560, H = 300, G = 8, HAUT = 24, BAS = 34, zone = H - HAUT - BAS
  if (!mois.length) return <Carte titre="Progression du CA HT" note={onglets}><p className="vide">Aucune facture du {date(deb)} au {date(fin)}.</p></Carte>
  const total = mois.reduce((s, m) => s + m.ca_ht, 0)
  const max = Math.max(...mois.map((m) => m.ca_ht), 1)
  const pas = (W - 2 * G) / mois.length, larg = Math.min(pas * 0.62, 46)
  const xc = (i: number) => G + pas * (i + 0.5)
  const resume = courant
    ? `CA HT ${court(total)} sur ${mois.length} mois (du ${date(du)} au ${date(au)})${objectif ? `, soit ${pct(total / objectif * 100)} de l'objectif ${court(objectif)}` : ''}`
    : `CA HT ${court(total)} sur ${mois.length} mois (du ${date(deb)} au ${date(fin)}), mêmes mois qu'en ${an}`
  return (
    <Carte titre="Progression du CA HT" note={onglets}>
      <svg className="progression" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={resume}>
        <line x1={G} x2={W - G} y1={HAUT + zone} y2={HAUT + zone} stroke="var(--bord)" />
        {mois.map((m, i) => {
          const h = Math.max(1, (m.ca_ht / max) * zone * 0.9)
          const n = Number(m.mois.slice(5, 7)) - 1
          return (
            <g key={m.mois}>
              <rect x={xc(i) - larg / 2} y={HAUT + zone - h} width={larg} height={h} rx="4" fill="var(--accent)" opacity="0.85"><title>{`${MOIS[n]} ${m.mois.slice(0, 4)} : ${mad(m.ca_ht)} MAD HT`}</title></rect>
              <text x={xc(i)} y={HAUT + zone - h - 5} textAnchor="middle" className="etiquette">{brefMAD(m.ca_ht)}</text>
              <text x={xc(i)} y={H - 12} textAnchor="middle" className="etiquette">{MOIS[n]}</text>
            </g>
          )
        })}
      </svg>
      <p className="doux petit">{resume}.</p>
    </Carte>
  )
}

async function Classements({ analytique, plus, p }: { analytique: Promise<any>; plus: Promise<any>; p: Params }) {
  const a = await analytique
  const onglet = (lire(p, 'classement') || 'clients') as keyof typeof CLASSEMENTS
  const lignes = onglet === 'fournisseurs'
    ? (a?.top_fournisseurs ?? []).slice(0, 10).map((r: any) => ({ nom: r.ct_intitule, v: r.encours, pct: r.pct_encours }))
    : onglet === 'familles'
      ? (a?.top_familles ?? []).slice(0, 10).map((r: any) => ({ nom: r.fa_intitule, v: r.ca_ht, pct: r.pct_ca }))
      : (a?.top_clients ?? []).slice(0, 10).map((r: any) => ({ nom: r.ct_intitule, v: r.ca_ht, pct: r.pct_ca }))
  const maxPct = Math.max(...lignes.map((l: any) => l.pct ?? 0), 1)
  const onglets = (
    <Onglets items={Object.entries(CLASSEMENTS).map(([cle, nom]) => ({
      nom, href: lien('/', p, { classement: cle }), actif: onglet === cle,
    }))} />
  )
  return (
    <Carte titre="Classements" note={onglets}>
      {onglet === 'commerciaux' ? <TopCommerciaux plus={plus} /> : (
        <Tableau
          colonnes={[{ nom: '#', largeur: '40px' }, { nom: onglet === 'clients' ? 'Nom client' : onglet === 'familles' ? 'Famille' : 'Nom fournisseur' },
            { nom: onglet === 'fournisseurs' ? 'Encours' : 'CA HT', droite: true, largeur: '108px' },
            { nom: onglet === 'fournisseurs' ? '% encours' : '% CA', droite: true, largeur: '92px' }]}
          lignes={lignes.map((l: any, i: number) => ({
            cellules: [i + 1, l.nom, mad(l.v), (
              <span className="part" key="p"><span className="piste"><span style={{ width: `${((l.pct ?? 0) / maxPct) * 100}%` }} /></span>{pct(l.pct)}</span>
            )],
          }))}
        />
      )}
    </Carte>
  )
}

/** Top Commerciaux : CA HT et marge des lignes de factures, clients facturés (commercial porté par la facture). */
async function TopCommerciaux({ plus }: { plus: Promise<any> }) {
  const lignes: any[] = (await plus)?.commerciaux ?? []
  const max = Math.max(...lignes.map((l) => l.part_ca ?? 0), 1)
  return (
    <>
      <Tableau
        colonnes={[{ nom: '#', largeur: '40px' }, { nom: 'Commercial' }, { nom: 'CA HT', droite: true, largeur: '120px' },
          { nom: 'Marge', droite: true, largeur: '120px' }, { nom: 'Clients', droite: true, largeur: '70px' }]}
        lignes={lignes.map((l, i) => ({
          cellules: [i + 1, l.nom, (
            <span className="part" key="ca">{mad(l.ca_ht)}<span className="piste"><span style={{ width: `${((l.part_ca ?? 0) / max) * 100}%` }} /></span></span>
          ), (
            <span key="m" className="cellule-double"><span className={l.marge < 0 ? 'mauvais' : undefined}>{mad(l.marge)}</span><span className="doux petit">{pct(l.taux_marge)}</span></span>
          ), entier(l.clients)],
        }))}
        vide="Aucune facture sur la période."
      />
      <p className="doux petit">Commercial porté par la facture ; « Non identifié » = factures sans commercial. Marge : même calcul que la marge brute.</p>
    </>
  )
}

const ICONES_ALERTE = {
  impayes: 'M12 8v4l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  ruptures: 'M21 8l-9-5-9 5 9 5zM3 8v8l9 5 9-5V8M12 13v8',
  inactifs: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM17 8l5 5M22 8l-5 5',
}

/** Bandeau d'alertes : chaque carte renvoie vers la page où l'on traite le problème. */
async function Alertes({ plus, ruptures }: { plus: Promise<any>; ruptures: Promise<any> | null }) {
  const [t, r] = await Promise.all([plus, ruptures])
  const items = [
    t && { cle: 'impayes', ton: 'rouge', nb: t.alertes.impayes_90.clients, titre: 'clients à +90 jours',
      detail: `${court(t.alertes.impayes_90.montant_ttc)} TTC non réglés depuis plus de 90 jours`, cible: 'Balance âgée', href: '/rapports/9' },
    r && { cle: 'ruptures', ton: 'orange', nb: r.ruptures, titre: 'ruptures en classe A',
      detail: `sur ${entier(r.articles_classe_a)} articles qui font 80 % du CA · ${court(r.ca_ht_12_mois)} de CA sur 12 mois`, cible: 'Stock', href: '/stock/alertes?type=rupture' },
    t && { cle: 'inactifs', ton: 'indigo', nb: t.alertes.clients_inactifs.clients, titre: "clients qui n'achètent plus",
      detail: `aucune facture depuis 90 jours · ${court(t.alertes.clients_inactifs.ca_ht_12_mois)} de CA avant`, cible: 'Avant visite', href: '/rapports/5' },
  ].filter(Boolean) as any[]
  if (!items.length) return null
  return (
    <nav className="alertes-tdb" aria-label="Alertes" style={{ '--n': items.length } as React.CSSProperties}>
      {items.map((a) => (
        <Link prefetch={false} key={a.cle} href={a.href} className={`alerte-tdb ${a.ton}`}>
          <span className="icone-alerte" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={ICONES_ALERTE[a.cle as keyof typeof ICONES_ALERTE]} /></svg>
          </span>
          <span className="texte-alerte">
            <span className="titre-alerte"><strong>{entier(a.nb)}</strong> {a.titre}</span>
            <span className="doux petit coupe" title={a.detail}>{a.detail}</span>
          </span>
          <span className="cible-alerte">{a.cible} ›</span>
        </Link>
      ))}
    </nav>
  )
}

/** Rythme : CA HT par jour écoulé ; requis : reste de l'objectif annuel ÷ jours restants (vert si le rythme suffit). */
function Rythme({ rythme, du, au }: { rythme: any; du: string; au: string }) {
  if (!rythme || rythme.actuel == null) return null
  const ok = rythme.requis == null || rythme.actuel >= rythme.requis
  const jour = (v: number | null) => (v == null ? 'N/A' : `${entier(Math.round(v))} MAD/j`)
  return (
    <div className="rythmes">
      <div className={`rythme ${ok ? 'bon' : 'mauvais'}`}>
        <span>Rythme actuel</span><strong>{jour(rythme.actuel)}</strong>
        <Aide titre="Rythme actuel" quoi="Chiffre d'affaires HT réalisé en moyenne par jour sur la période choisie."
          formule={`CA HT de la période ÷ ${entier(rythme.jours_ecoules)} jours (du ${date(du)} au ${date(au)}, week-ends et jours fériés compris).`}
          utilite={rythme.requis != null
            ? "À comparer au « Requis par jour » : la case est verte si vous vendez assez vite pour atteindre l'objectif de l'année, rouge sinon."
            : "Comparer la vitesse de vente d'une période à l'autre."} />
      </div>
      {rythme.requis != null && (
        <div className="rythme">
          <span>Requis par jour</span><strong>{jour(rythme.requis)}</strong>
          <Aide titre="Requis par jour" quoi="Chiffre d'affaires HT à réaliser chaque jour, d'ici le 31 décembre, pour atteindre l'objectif annuel."
            formule={`(Objectif annuel ${court(rythme.objectif)} − CA HT déjà réalisé) ÷ ${entier(rythme.jours_restants)} jours restants jusqu'au 31/12.`}
            utilite="Savoir l'effort à fournir : si le rythme actuel est plus bas, l'objectif ne sera pas atteint sans accélérer. Calculé seulement quand la période est dans une seule année." />
        </div>
      )}
    </div>
  )
}

/** Accueil d'un collaborateur : ses ventes, son portefeuille et ses encaissements. Vues tdb_plus, analyse_ventes et recouvrement,
 *  périmètre co_no imposé par l'API ; chiffres recoupés en SQL direct le 30/11/2026. Sans l'objectif de l'entreprise (config/objectifs_config.py). */
async function MonActivite({ p, du, au }: { p: Params; du: string; au: string }) {
  const s = await session()
  const f = { date_from: du, date_to: au }
  const plus = vue('tdb_plus', f)
  const [t, a, rec, moi] = await Promise.all([
    plus, vue('analyse_ventes', f), vue('recouvrement', { ...f, domaine: 0 }),
    api('/api/referentiel/collaborateurs', { client_schema: s.client, co_no: [s.coNo] }).catch(() => null),
  ])
  const brut: string | undefined = moi?.data?.[0]?.co_prenom   // Sage l'enregistre souvent en majuscules
  const prenom = brut && brut.charAt(0) + brut.slice(1).toLowerCase()
  const entete = <Entete sur="Mon activité" titre={prenom ? `Bonjour ${prenom}` : 'Mon activité'}
    sousTitre={`Vos ventes, vos clients et vos encaissements, du ${date(du)} au ${date(au)}.`} actions={<Periode p={p} du={du} au={au} />} />
  if (!t || !a || !rec) return <Page theme="indigo">{entete}<p className="vide">Indicateurs indisponibles.</p></Page>

  const pan = t.panier, h = t.historique[0], acq = a.acquisition, mg = a.marges.total
  const annee = Number(au.slice(0, 4))
  const mois = (y: number) => a.saisonnalite.find((x: any) => x.annee === y)?.mois ?? []
  const [n, n1] = [mois(annee), mois(annee - 1)]
  const sansCout = a.marges.commerciaux.reduce((x: number, c: any) => x + (c.ca_sans_cout ?? 0), 0)
  const liste = (titre: string, items: any[], detail: (c: any) => string) => (
    <SousBloc titre={titre}>
      <Tableau colonnes={[{ nom: 'Client' }, { nom: 'Repère', droite: true }]} vide="Aucun client."
        lignes={items.slice(0, 3).map((c) => ({ cle: c.code, cellules: [c.nom, detail(c)] }))} />
    </SousBloc>
  )
  return (
    <Page theme="indigo">
      {entete}
      <Suspense fallback={null}><Alertes plus={plus} ruptures={null} /></Suspense>
      <div className="grille-activite">
        <Carte titre={<>Mon chiffre d&apos;affaires HT<Aide titre="Mon chiffre d'affaires HT" quoi="Chiffre d'affaires HT de vos factures de vente (le commercial est celui porté par la facture), avoirs déduits."
          formule="Σ HT net de vos factures et factures comptabilisées de la période − vos avoirs ; comparé à la même période un an plus tôt, mois par mois."
          utilite="Suivre votre activité et la comparer à l'an dernier." /></>} note={h.evolution_pct != null &&
          <Puce ton={h.evolution_pct < 0 ? 'mauvais' : 'bon'}>{pct(h.evolution_pct, true)} vs {annee - 1}</Puce>}>
          <div className="grand-chiffre" title={`${mad(pan.ca_ht)} MAD HT, avoirs déduits`}>{montant(pan.ca_ht)[0]}<span className="unite">{montant(pan.ca_ht)[1]}</span></div>
          <p className="doux petit">{court(h.ca_ht)} sur la même période en {annee - 1} (du {date(h.du)} au {date(h.au)})</p>
          <Colonnes groupes={MOIS.slice(0, Number(au.slice(5, 7))).map((m, i) => ({ nom: m, a: n1[i] ?? 0, b: n[i] ?? 0 }))}
            legende={{ a: String(annee - 1), b: String(annee) }} />
        </Carte>
        <Carte titre="Mes meilleurs clients" note="part de mon CA HT net">
          <Barres items={a.concentration.premiers.map((c: any) => ({ nom: c.nom, v: c.ca_ht, libelle: `${court(c.ca_ht)} · ${pct(c.part)}` }))} />
          <Link prefetch={false} href="/clients" className="petit fort">Voir mes {entier(acq.actifs_n)} clients actifs ›</Link>
        </Carte>
      </div>
      <Kpis items={[
        { nom: 'Factures', v: entier(pan.factures), sous: `${entier(pan.factures_n1)} en ${annee - 1} · hors avoirs`,
          aide: <Aide titre="Factures" quoi="Nombre de vos factures de vente de la période, avoirs exclus."
            formule="Nombre de factures et factures comptabilisées de la période dont le montant HT est positif ; comparé à la même période un an plus tôt."
            utilite="Mesurer votre volume de ventes, indépendamment de leur montant." /> },
        { nom: 'Panier moyen', v: `${mad(pan.panier_moyen)} MAD`, ton: pan.evolution_pct < 0 ? 'mauvais' : 'bon', sous: `${pct(pan.evolution_pct, true)} vs ${annee - 1}`,
          aide: aidePanier('vos clients') },
        { nom: 'Clients actifs', v: entier(acq.actifs_n), sous: `${entier(acq.actifs_n1)} en ${annee - 1} · ${entier(acq.nouveaux)} nouveaux`,
          aide: <Aide titre="Clients actifs" quoi="Vos clients qui ont acheté sur la période."
            formule="Clients distincts ayant au moins une facture de vente positive de la période ; nouveaux = première facture de leur historique dans la période."
            utilite="Suivre la taille de votre portefeuille ; les clients perdus sont listés plus bas, à relancer." /> },
        { nom: 'Marge brute', v: pct(mg.taux_marge), sous: `${court(mg.marge)}${sansCout > 0 ? ` · surestimée : ${court(sansCout)} de ventes sans coût connu` : ''}`,
          aide: AIDE_MARGE },
        { nom: 'Reste à encaisser', v: court(rec.reste), ton: 'mauvais', sous: `sur ${court(rec.ttc)} facturés TTC`,
          aide: <Aide titre="Reste à encaisser" quoi="Montant TTC de vos factures de la période que les clients n'ont pas encore réglé."
            formule="Σ (TTC − montant réglé) des factures de vente de la période, avoirs déduits."
            utilite="Savoir quels encaissements relancer : le détail est sur la page Règlements." /> },
      ]} />
      <Carte titre="Mon portefeuille" note={`clients actifs ${annee} comparés à la même période ${annee - 1}`}>
        <Pile segments={[
          { nom: 'Fidèles', v: acq.fideles, couleur: 'var(--accent)', libelle: entier(acq.fideles) },
          { nom: 'Nouveaux', v: acq.nouveaux, couleur: '#53b3e6', libelle: entier(acq.nouveaux) },
          { nom: 'Réactivés', v: acq.reactives, couleur: '#8fb7ea', libelle: entier(acq.reactives) },
          { nom: 'Perdus', v: acq.perdus, couleur: '#f3b39a', libelle: entier(acq.perdus) },
        ]} />
        <div className="grille">
          {liste('À relancer', a.clients_perdus, (c) => `${court(c.ca_ht)} en ${annee - 1} · dernière facture ${date(c.date)}`)}
          {liste('Nouveaux et réactivés', a.clients_gagnes, (c) => `${court(c.ca_ht)} · ${c.statut}`)}
        </div>
      </Carte>
    </Page>
  )
}

export default async function TableauDeBord({ searchParams }: { searchParams: Promise<Params> }) {
  const p = await searchParams
  const s = await session()
  const collab = estCollaborateur(s)
  const defaut = anneeEnCours()
  const du = lire(p, 'du') || defaut.debut
  const au = lire(p, 'au') || defaut.fin
  if (collab) return <MonActivite p={p} du={du} au={au} />
  // Une seule requête analytique, attendue par les deux blocs qui en dépendent
  const analytique = api(`/api/bi/dashboard/analytique?${new URLSearchParams({ client_schema: s.client ?? '', date_from: du, date_to: au })}`)
  const ventes = api('/api/bi/rapport/ca', { client_schema: s.client, date_from: du, date_to: au, group_by: 'mois' })
  // Compléments (panier moyen, rythme, alertes, top commerciaux) ; ruptures de classe A : directeur seulement (stock)
  const plus = vue('tdb_plus', { date_from: du, date_to: au }).catch(() => null)
  const ruptures = vue('ruptures_a', { date_from: du, date_to: au }).catch(() => null)
  const [d, t] = await Promise.all([api('/api/bi/dashboard', { client_schema: s.client, date_from: du, date_to: au }), plus])
  const k = d?.kpis ?? {}
  const pm = t?.panier

  return (
    <Page theme="indigo">
      <Entete titre="Tableau de Bord" sousTitre={`Période : du ${date(du)} au ${date(au)}`}
        actions={<Periode p={p} du={du} au={au} />} />

      <Suspense fallback={null}>
        <Alertes plus={plus} ruptures={ruptures} />
      </Suspense>

      <div className="grille">
        <Carte titre={<>Chiffre d&apos;Affaires (objectif {court(k.objectif_ca)})<Aide titre="Chiffre d'affaires et objectif"
          quoi="Chiffre d'affaires hors taxes de la période : factures de vente (factures et factures comptabilisées), avoirs déduits."
          formule={`CA HT = Σ HT net des factures de vente − avoirs, du ${date(du)} au ${date(au)}. Jauge : CA HT ÷ objectif annuel (${court(k.objectif_ca)}) × 100. Dessous : même période un an et deux ans plus tôt.`}
          utilite="Suivre l'activité commerciale et voir où vous en êtes par rapport à l'objectif de l'année." /></>} note={<Puce>{du.slice(0, 4) === au.slice(0, 4) ? `YTD ${au.slice(0, 4)}` : 'Période'}</Puce>}>
          <div className="ca-ligne">
            <div className="ca-gauche">
              <div className="grand-chiffre" title={`${mad(k.chiffre_affaires)} MAD HT`}>
                {montant(k.chiffre_affaires)[0]}<span className="unite">{montant(k.chiffre_affaires)[1]}</span>
              </div>
              <Jauge valeur={k.pct_objectif_ca ?? null} />
            </div>
            <Rythme rythme={t?.rythme} du={du} au={au} />
          </div>
          <div className="pied-carte">
            <span>Chiffre d&apos;Affaires {annees(t?.historique?.[0]?.du ?? `${Number(du.slice(0, 4)) - 1}`, t?.historique?.[0]?.au ?? `${Number(au.slice(0, 4)) - 1}`)}</span>
            <strong>{court(k.ca_n_minus_1)}
              {k.ca_evolution_pct != null && <span className={k.ca_evolution_pct < 0 ? 'mauvais' : 'bon'}> · {pct(k.ca_evolution_pct, true)}</span>}
            </strong>
          </div>
          {t?.historique?.[1] && (
            <div className="pied-carte">
              <span>Chiffre d&apos;Affaires {annees(t.historique[1].du, t.historique[1].au)}</span>
              <strong>{t.historique[1].ca_ht ? court(t.historique[1].ca_ht) : 'N/A'}
                {t.historique[1].evolution_pct != null && <span className={t.historique[1].evolution_pct < 0 ? 'mauvais' : 'bon'}> · {pct(t.historique[1].evolution_pct, true)}</span>}
              </strong>
            </div>
          )}
        </Carte>
        <Suspense fallback={<Carte titre="Indicateurs analytiques">{ATTENTE}</Carte>}>
          <Anneaux analytique={analytique} />
        </Suspense>
      </div>

      <Kpis items={[
        { nom: 'Encours clients', v: court(k.encours_clients), progres: k.pct_limite_encours, sous: `${pct(k.pct_limite_encours)} de la limite 30 MMAD`,
          aide: <Aide titre="Encours clients" quoi="Montant TTC que vos clients vous doivent encore, toutes dates confondues."
            formule="Σ (TTC − montant réglé) des factures de vente non soldées, sur tout l'historique. Barre : encours ÷ limite de 30 MMAD."
            utilite="Surveiller le risque client et la trésorerie ; la barre passe au rouge au-delà de la limite." /> },
        { nom: 'Clients actifs', v: k.nb_clients_total ? `${entier(k.nb_clients_actifs)} / ${entier(k.nb_clients_total)}` : entier(k.nb_clients_actifs),
          progres: k.pct_clients_actifs, sous: k.pct_clients_actifs == null ? 'au moins une facture de vente' : `${pct(k.pct_clients_actifs)} des comptes clients`,
          aide: <Aide titre="Clients actifs" quoi="Clients qui ont acheté sur la période, rapportés à tous vos comptes clients Sage."
            formule="Clients distincts ayant au moins une facture de vente de la période ÷ comptes clients de Sage (mis en sommeil compris) × 100."
            utilite="Voir quelle part de votre fichier clients achète réellement ; les clients qui n'achètent plus sont signalés en haut de page." /> },
        { nom: 'Panier moyen', aide: aidePanier('vente'), v: pm?.panier_moyen == null ? 'N/A' : `${entier(Math.round(pm.panier_moyen))} MAD`,
          sous: pm?.evolution_pct == null ? 'CA HT ÷ factures' : (
            <span className={pm.evolution_pct < 0 ? 'mauvais fort' : 'bon fort'} title={`${annees(t.historique[0].du, t.historique[0].au)} : ${entier(Math.round(pm.panier_moyen_n1))} MAD sur ${entier(pm.factures_n1)} factures`}>
              {pm.evolution_pct < 0 ? '▼' : '▲'} {pct(pm.evolution_pct, true)} vs {annees(t.historique[0].du, t.historique[0].au)}
            </span>
          ) },
        { nom: 'Total achats', v: court(k.total_achats),
          aide: <Aide titre="Total achats" quoi="Montant HT des factures de vos fournisseurs sur la période."
            formule="Σ HT net des factures d'achat (factures et factures comptabilisées) de la période, avoirs fournisseurs déduits."
            utilite="Suivre les dépenses d'approvisionnement et les comparer au chiffre d'affaires." /> },
        { nom: 'Valeur du stock', v: court(k.valeur_stock),
          aide: <Aide titre="Valeur du stock" quoi="Valeur de la marchandise en stock aujourd'hui, tous dépôts confondus (la période choisie n'y change rien)."
            formule="Σ du montant de stock Sage (AS_MontSto) de chaque article dans chaque dépôt, à la dernière mise à jour des données."
            utilite="Connaître l'argent immobilisé en stock ; à croiser avec le rapport Produits dormants." /> },
        { nom: 'Dettes fournisseurs', v: court(k.dettes_fournisseurs),
          progres: k.pct_limite_dettes, sous: k.pct_limite_dettes == null ? undefined : `${pct(k.pct_limite_dettes)} de la limite 20 MMAD`,
          aide: <Aide titre="Dettes fournisseurs" quoi="Montant TTC que vous devez encore à vos fournisseurs, toutes dates confondues."
            formule="Σ (TTC − montant réglé) des factures d'achat non soldées, sur tout l'historique. Barre : dettes ÷ limite de 20 MMAD."
            utilite="Anticiper les paiements à venir et la trésorerie nécessaire." /> },
      ]} />

      <div className="grille">
        <Suspense fallback={<Carte titre="Progression du CA HT">{ATTENTE}</Carte>}>
          <ProgressionCA ventes={ventes} objectif={du.slice(0, 4) === au.slice(0, 4) ? k.objectif_ca ?? null : null} p={p} du={du} au={au} client={s.client} />
        </Suspense>
        <Suspense fallback={<Carte titre="Classements">{ATTENTE}</Carte>}>
          <Classements analytique={analytique} plus={plus} p={p} />
        </Suspense>
      </div>
    </Page>
  )
}
