import { useState, type FormEvent } from 'react'
import { Icon } from './Icon'
import { InternalEffects } from './InternalEffects'
import { roleNames, type Role } from './workspaceAccess'
import './NetworkAccess.css'

const roles = {
  volunteer: {icon: 'volunteers', work: 'Manage availability and assigned deliveries.', join: 'Ask your coordinator for a pilot invitation and initial donor access. Then sign in, open Volunteers and submit your application. Keep the application ID for follow-up. An administrator reviews it and a directory operator grants approved volunteer access.'},
  donor: {icon: 'heart', work: 'Register blankets and follow verification.', join: 'Ask your network coordinator for an invitation and donor access. Once approved, sign in to register donations and view your own history.'},
  shelter: {icon: 'shelters', work: 'Request blankets and confirm receipt.', join: 'Ask your coordinator for an invitation and a shelter ID. Sign in to submit a pending registration if your shelter is new. The coordinator handles verification before requests can be submitted.'},
  centre: {icon: 'centres', work: 'Verify donations and confirm pickups.', join: 'Your administrator registers the centre. Ask your coordinator for an invitation and access to that centre’s account.'},
  admin: {icon: 'dashboard', work: 'Oversee allocation and network operations.', join: 'Administrator access requires an operator invitation and independent approval. Contact your Blanket Run coordinator.'},
} as const

export function NetworkAccess({joining, hosted, mock, connectedDemo, publicDemo = false, enterDemo, local, busy, error, signIn, connect, leave, active, retry, ready, reduced}: {
  reduced: boolean; joining: boolean; hosted: boolean; mock: boolean; connectedDemo: boolean; publicDemo?: boolean; local: boolean; busy: boolean; error: string
  enterDemo: (role: Role) => void; signIn: () => void; connect: (value: string) => Promise<void>; leave: () => void; active: boolean; ready: boolean; retry?: () => void
}) {
  const demo = mock || connectedDemo
  const [role, select] = useState<Role>(mock && !joining ? 'admin' : 'volunteer')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const value = String(new FormData(form).get('token') ?? '').trim()
    form.reset()
    void connect(value)
  }

  return <div className="network-access" data-motion={reduced ? 'reduced' : 'full'}>
    <InternalEffects reduced={reduced}/>
    <header className="network-header">
      <a href="#home" className="winter-brand"><img src="/mark.svg" width="38" height="38" alt=""/>Blanket Run</a>
      <nav aria-label="Network access">
        <a href="#signin" aria-current={joining ? undefined : 'page'}>Sign In</a>
        <a href="#join" aria-current={joining ? 'page' : undefined}>Join the Network</a>
      </nav>
    </header>
    <main className="network-main" aria-labelledby="network-title">
      <div className="network-intro">
        <p className="network-mode">{publicDemo ? 'Public Demo' : mock ? 'Dataset demo' : connectedDemo ? 'Connected hackathon demo' : hosted ? 'Authenticated workspace · Cognito' : local ? 'Local FastAPI · development only' : 'Connected preview'}</p>
        <h1 id="network-title">{joining ? 'Join the network.' : demo ? 'Choose a demo workspace.' : 'Sign in to Blanket Run.'}</h1>
        <p>{joining ? 'Find out how to get started with your relief team.' : demo ? 'Choose a role to explore the hackathon experience.' : 'Choose an activity to learn about its workspace. Your account determines your access.'}</p>
      </div>
      <fieldset className="network-roles">
        <legend>Choose your role</legend>
        {Object.entries(roles).map(([key, entry]) => {
          const choice = key as Role
          return <label key={key} className="network-card">
            <input type="radio" name="network-role" checked={role === choice} onChange={() => select(choice)}/>
            <span className="network-card-copy"><Icon name={entry.icon}/>
              <strong>{roleNames[choice]}</strong><span>{entry.work}</span>
            </span>
          </label>
        })}
      </fieldset>
      <section className="network-next" aria-labelledby="network-next-title">
        <div>
          <h2 id="network-next-title">{joining ? 'Joining as ' + roleNames[role] : roleNames[role] + ' workspace'}</h2>
          <p>{joining && !connectedDemo ? roles[role].join : demo ? publicDemo
            ? 'Use the browser-local synthetic ledger for this role. No account is needed.'
            : mock
            ? 'Explore synthetic records and preview the tools for this role. No account is needed.'
            : 'This mode uses the configured API. The backend team must enable a demo identity before operational workspaces open.'
            : hosted ? 'Use the email address in your invitation and complete any password or authenticator setup in Cognito.'
            : local ? 'Enter a development JWT issued for the local synthetic API. It is kept in memory until sign-out or reload.'
            : 'Sign-in needs an approved Cognito configuration.'}</p>
        </div>
        {error && <p role="alert" className="network-error">{error}</p>}
        {busy ? <p role="status" className="network-progress">Checking access…</p> :
          <div className="network-actions">
            {active ? <>{ready && <a className="network-primary" href="#workspace">Open my workspace</a>}{retry && <button onClick={retry}>Retry workspace access</button>}<button onClick={leave}>Sign out</button></> :
              hosted ? <button className="network-primary" onClick={signIn}>Continue to Cognito <Icon name="arrow"/></button> :
              local ? <form onSubmit={submit} className="network-token">
                <label>Development JWT<input name="token" type="password" required autoComplete="off" spellCheck={false}/></label>
                <button className="network-primary">Connect to local API</button>
              </form> : null}
            {demo && <button type="button" className="network-primary" onClick={() => enterDemo(role)}>
              Continue to Demo Workspace <Icon name="arrow"/>
            </button>}
            {!joining && !demo && <a href="#join">How to join</a>}
          </div>}
      </section>
    </main>
  </div>
}
