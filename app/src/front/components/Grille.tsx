'use client'

// Grille de données au principe de st.dataframe (Streamlit) : recherche, tri au clic sur un en-tête (croissant,
// décroissant, ordre d'origine), largeur des colonnes à la souris (bord droit de l'en-tête) ou au clavier (flèches),
// export CSV des lignes affichées, défilement avec en-tête fixe. Agit sur les lignes reçues : une liste paginée
// par l'API ne trie et n'exporte que sa page. Les lignes Total restent en place, hors recherche et hors tri.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { CorpsCliquable } from './Interactions'

export type Rangee = { cellules: ReactNode[]; textes: (string | null)[]; total?: boolean; actif?: boolean; cle?: string }
type Colonne = { nom: string; droite?: boolean; largeur?: string }

const ESPACES = /[\s\u00a0\u202f]/g
const MULTIPLE: Record<string, number> = { KMAD: 1e3, MMAD: 1e6 }
const VIDE = new Set(['', '—', '-', 'N/A'])
const PAS = 100   // lignes ajoutées au DOM à la fois (7 600 lignes d'un coup : plusieurs secondes par tri)
const ordre = new Intl.Collator('fr', { numeric: true, sensitivity: 'base' })
const plat = (t: string) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** Clé de tri : montant (1,26 MMAD = 1 260 000), pourcentage, date JJ/MM/AAAA (en AAAAMMJJ), sinon le texte. */
function cleTri(t: string): number | string {
  const n = t.replace(ESPACES, '').replace('−', '-').match(/^([+-]?\d+(?:,\d+)?)(%|MAD|KMAD|MMAD)?$/)
  if (n) return Number(n[1].replace(',', '.')) * (MULTIPLE[n[2]] ?? 1)
  const d = t.match(/^(\d{2})\/(\d{2})\/(\d{4})$/)
  return d ? Number(d[3] + d[2] + d[1]) : t
}

/** Cellule CSV (séparateur « ; », lu tel quel par Excel en français) : nombre fr-FR sans séparateur de milliers. */
function champCsv(t: string) {
  const v = /^-?\d{1,3}(?:[\u202f\u00a0]\d{3})*(?:,\d+)?$/.test(t) ? t.replace(/[\u202f\u00a0]/g, '') : t.replace(/[\u202f\u00a0]/g, ' ')
  return /[";\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v
}

export function Grille({ colonnes, rangees, cliquable }: { colonnes: Colonne[]; rangees: Rangee[]; cliquable: boolean }) {
  const [recherche, setRecherche] = useState('')
  const [tri, setTri] = useState<{ col: number; sens: 1 | -1 } | null>(null)
  // Largeurs en px CSS de toutes les colonnes, figées au 1er redimensionnement : la table s'élargit (défilement)
  // au lieu de comprimer les autres colonnes, et le bord suit la souris
  const [px, setPx] = useState<number[] | null>(null)
  const racine = useRef<HTMLDivElement>(null)
  const glisse = useRef<{ col: number; x: number; depart: number[]; zoom: number } | null>(null)

  const textes = useMemo(() => rangees.map((r) => r.cellules.map((c, j) => r.textes[j] ?? (c == null ? '' : String(c)))), [rangees])
  const index = useMemo(() => textes.map((t) => plat(t.join(' '))), [textes])
  const premier = rangees.findIndex((r) => !r.total)
  const tete = rangees.map((_, i) => i).filter((i) => rangees[i].total && (premier < 0 || i < premier))
  const pied = rangees.map((_, i) => i).filter((i) => rangees[i].total && premier >= 0 && i > premier)

  const corps = useMemo(() => {
    const mots = plat(recherche).split(/\s+/).filter(Boolean)
    const lignes = rangees.map((_, i) => i).filter((i) => !rangees[i].total && mots.every((m) => index[i].includes(m)))
    if (!tri) return lignes
    const cles = new Map(lignes.map((i) => [i, VIDE.has(textes[i][tri.col]) ? null : cleTri(textes[i][tri.col])]))
    return lignes.sort((a, b) => {
      const x = cles.get(a)!, y = cles.get(b)!
      if (x === null || y === null) return x === y ? a - b : x === null ? 1 : -1   // cellules vides toujours en bas
      const c = typeof x === 'number' && typeof y === 'number' ? x - y : ordre.compare(String(x), String(y))
      return c * tri.sens || a - b
    })
  }, [rangees, textes, index, recherche, tri])

  const nbLignes = rangees.length - tete.length - pied.length
  const affichees = [...tete, ...corps, ...pied]   // le CSV prend tout ; l'écran, les `limite` premières lignes

  // Comme st.dataframe, seules les lignes proches de la zone visible sont dans la page : les suivantes s'ajoutent
  // quand le bas de la grille approche (ou au clic sur le bouton). Recherche, tri et CSV portent sur toutes.
  const [limite, setLimite] = useState(PAS)
  const suite = useRef<HTMLButtonElement>(null)
  const reste = corps.length - limite
  useEffect(() => {
    const el = suite.current
    if (!el) return
    const o = new IntersectionObserver((e) => e[0].isIntersecting && setLimite((l) => l + PAS), { root: el.closest('.defile'), rootMargin: '400px' })
    o.observe(el)
    return () => o.disconnect()
  }, [limite, reste > 0])

  function trier(col: number) {
    setTri((t) => (t?.col !== col ? { col, sens: 1 } : t.sens === 1 ? { col, sens: -1 } : null))
  }

  /** Largeurs actuelles (px CSS, offsetWidth : la souris est en px écran et .appli est zoomée à 90 %). */
  const mesure = (th: HTMLElement) => px ?? [...th.parentElement!.children].map((c) => (c as HTMLElement).offsetWidth)
  const avec = (l: number[], col: number, w: number) => l.map((v, j) => (j === col ? Math.max(48, Math.round(w)) : v))
  function debut(e: PointerEvent<HTMLSpanElement>, col: number) {
    e.currentTarget.setPointerCapture(e.pointerId)
    const th = e.currentTarget.parentElement!
    glisse.current = { col, x: e.clientX, depart: mesure(th), zoom: th.getBoundingClientRect().width / th.offsetWidth || 1 }
  }
  function bouge(e: PointerEvent<HTMLSpanElement>) {
    const g = glisse.current
    if (g) setPx(avec(g.depart, g.col, g.depart[g.col] + (e.clientX - g.x) / g.zoom))
  }
  function clavier(e: KeyboardEvent<HTMLSpanElement>, col: number) {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const l = mesure(e.currentTarget.parentElement!)
    setPx(avec(l, col, l[col] + (e.key === 'ArrowRight' ? 20 : -20)))
  }

  function exporter() {
    const csv = [colonnes.map((c) => champCsv(c.nom)), ...affichees.map((i) => textes[i].map(champCsv))].map((l) => l.join(';')).join('\r\n')
    const titre = racine.current?.closest('section')?.querySelector('h2')?.textContent || document.querySelector('h1')?.textContent || 'tableau'
    const nom = plat(titre).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'tableau'
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
    a.download = `${nom}_${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const lignes = [...tete, ...corps.slice(0, limite), ...pied].map((i) => {
    const r = rangees[i]
    return (
      <tr key={r.cle ?? i} className={r.total ? 'total' : r.actif ? 'actif' : undefined} aria-current={r.actif || undefined}>
        {r.cellules.map((c, j) => <td key={j} className={colonnes[j]?.droite ? 'droite' : undefined}>{c}</td>)}
      </tr>
    )
  })

  return (
    <div className="grille-donnees" ref={racine}>
      <div className="grille-outils">
        <input type="search" value={recherche} onChange={(e) => setRecherche(e.target.value)} placeholder="Rechercher…" aria-label="Rechercher dans le tableau" />
        <span className="doux petit" aria-live="polite">{corps.length === nbLignes ? `${nbLignes} lignes` : `${corps.length} / ${nbLignes} lignes`}</span>
        <button type="button" onClick={exporter} title="Télécharger les lignes affichées en CSV">CSV</button>
      </div>
      <div className="defile">
        <table className={cliquable ? 'tableau cliquable' : 'tableau'} style={px ? { width: px.reduce((a, b) => a + b, 0) } : undefined}>
          <colgroup>{colonnes.map((c, i) => {
            const w = px ? `${px[i]}px` : c.largeur
            return <col key={i} style={w ? { width: w } : undefined} />
          })}</colgroup>
          <thead>
            <tr>{colonnes.map((c, i) => (
              <th key={i} scope="col" className={c.droite ? 'droite' : undefined}
                aria-sort={tri?.col === i ? (tri.sens === 1 ? 'ascending' : 'descending') : undefined}>
                <button type="button" className="tri" onClick={() => trier(i)} title={c.nom ? `Trier par ${c.nom}` : 'Trier'}>
                  {c.nom}{tri?.col === i && <span aria-hidden="true">{tri.sens === 1 ? ' ▲' : ' ▼'}</span>}
                </button>
                <span className="poignee" role="separator" aria-orientation="vertical" tabIndex={0} aria-label={`Largeur de la colonne ${c.nom}`}
                  onPointerDown={(e) => debut(e, i)} onPointerMove={bouge} onPointerUp={() => (glisse.current = null)}
                  onKeyDown={(e) => clavier(e, i)} />
              </th>
            ))}</tr>
          </thead>
          {cliquable ? <CorpsCliquable>{lignes}</CorpsCliquable> : <tbody>{lignes}</tbody>}
        </table>
        {reste > 0 && <button type="button" ref={suite} className="grille-suite" onClick={() => setLimite((l) => l + PAS)}>
          Afficher {Math.min(PAS, reste)} lignes de plus ({reste} restantes)</button>}
        {recherche && !corps.length && <p className="vide">Aucune ligne ne correspond à « {recherche} ».</p>}
      </div>
    </div>
  )
}
