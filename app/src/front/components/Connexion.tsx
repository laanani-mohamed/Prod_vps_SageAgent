'use client'

import { useActionState, useState, type CSSProperties } from 'react'
import { connexion } from '../app/actions'
import type { Vitrine } from '../lib/espaces'

const ICONES = {
  utilisateur: 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21a8 8 0 0 1 16 0',
  cadenas: 'M4 10h16v11H4zM8 10V7a4 4 0 0 1 8 0v3',
  oeil: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  masquer: 'M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.1A9.8 9.8 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6C3.9 8.4 2 12 2 12s4 7 10 7a9.6 9.6 0 0 0 5.4-1.6',
}
function Icone({ d, taille = 18 }: { d: string; taille?: number }) {
  return (
    <svg aria-hidden="true" width={taille} height={taille} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d={d} />
    </svg>
  )
}

export type EspaceConnexion = { sd: string; nom: string; logo: string | null; vitrine?: Vitrine }

/** `espace` : client du sous-domaine (cross.itbord.ma) ; null sur itbord.ma. Avec une vitrine : panneau photo aux
 *  couleurs du client + formulaire (maquettes/connexion/) ; sinon page ITBORD habituelle. */
export default function Connexion({ espace }: { espace: EspaceConnexion | null }) {
  const [erreur, action, enCours] = useActionState(connexion, null)
  const [voir, setVoir] = useState(false)

  const formulaire = (
    <>
      {erreur && (
        <div role="alert" className="alerte">
          <strong>{erreur.titre}</strong>
          {erreur.message}
        </div>
      )}
      <form action={action}>
        <label htmlFor="username">Nom d&apos;utilisateur</label>
        <div className="champ">
          <Icone d={ICONES.utilisateur} />
          <input id="username" name="username" autoComplete="username" placeholder="ex : prenom.nom"
            defaultValue={erreur?.username} aria-invalid={!!erreur} required />
        </div>
        <label htmlFor="password">Mot de passe</label>
        <div className="champ">
          <Icone d={ICONES.cadenas} />
          <input id="password" name="password" type={voir ? 'text' : 'password'} autoComplete="current-password"
            placeholder="••••••••" aria-invalid={!!erreur} required />
          <button type="button" className="oeil" onClick={() => setVoir(!voir)} aria-pressed={voir}
            aria-label={voir ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}>
            <Icone d={voir ? ICONES.masquer : ICONES.oeil} />
          </button>
        </div>
        <button type="submit" className="principal" disabled={enCours}>
          {enCours && <span className="cercle" aria-hidden="true" />}
          {enCours ? 'Connexion…' : 'Se connecter'}
        </button>
      </form>
    </>
  )

  if (espace?.vitrine) {
    const v = espace.vitrine
    const couleurs = {
      '--accent': v.accent, '--sur-accent': v.surAccent, '--panneau': v.panneau, '--doux-panneau': v.doux,
      '--principale': v.principale, '--secondaire': v.secondaire, '--fond-formulaire': v.fond,
    } as CSSProperties
    return (
      <div className="espace-client" style={couleurs}>
        <section className={v.accrocheEnBas ? 'panneau en-bas' : 'panneau'} aria-label={`Espace ${espace.nom}`}
          style={{ backgroundImage: `${v.voile}, url(${v.photo})`, backgroundPosition: `center, ${v.cadrage}` }}>
          <div className="entete-client">
            {espace.logo
              ? <div className="tuile-logo"><img src={espace.logo} alt={espace.nom} style={{ height: v.logoHauteur }} /></div>
              : <div className="marque-client">{espace.nom}</div>}
            <span className="pastille-espace">Espace client</span>
          </div>
          <div className="accroche">
            <span className="trait" aria-hidden="true" />
            <h2>Votre activité, lisible en un coup d&apos;œil.</h2>
            <p>{v.texte}</p>
            <ul className="metier">
              {['Ventes & marge', 'Stock par dépôt', 'Ruptures', 'Règlements'].map((m) => <li key={m}>{m}</li>)}
            </ul>
          </div>
          <div className="bas-panneau">
            <span><Icone d={ICONES.cadenas} taille={16} />{espace.sd}.itbord.ma</span>
            <span className="itbord"><b>IT</b>Propulsé par ITBORD</span>
          </div>
        </section>
        <main className="cote-formulaire">
          <div className="bloc">
            <h1>Connexion</h1>
            <p className="aide">Espace {espace.nom}. Saisissez les identifiants fournis par votre administrateur.</p>
            {formulaire}
            <p className="garantie"><Icone d={ICONES.cadenas} taille={16} />Connexion chiffrée.</p>
          </div>
        </main>
      </div>
    )
  }

  return (
    <div className="connexion">
      <main className="formulaire">
        <div className="marque">
          {espace?.logo ? <img className="logo-client" src={espace.logo} alt={espace.nom} /> : <><span className="logo">IT</span>BORD</>}
        </div>
        <div className="carte">
          <h1>{espace ? `Espace ${espace.nom}` : 'Se connecter à votre compte'}</h1>
          <p className="aide">Saisissez les identifiants fournis par votre administrateur.</p>
          {formulaire}
        </div>
        <p className="pied">
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d={ICONES.cadenas} /></svg>
          Connexion sécurisée — Plateforme Business Intelligence Sage
        </p>
      </main>
    </div>
  )
}
