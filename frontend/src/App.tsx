import { Navigate, Route, Routes } from 'react-router-dom'
import { Intro } from './components/Intro'
import { Layout } from './components/Layout'
import { ChatPage } from './pages/ChatPage'
import { ImprovePage } from './pages/ImprovePage'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { ScorePage } from './pages/ScorePage'
import { SessionImprovePage, SessionScorePage } from './pages/SessionPages'
import { TrackerPage } from './pages/TrackerPage'
import { ApplicationProvider } from './state/ApplicationProvider'
import { useAuth } from './state/useAuth'

export default function App() {
  const { user } = useAuth()

  return (
    <>
      <Intro />
      {/* undefined: the session check is still running, so render nothing rather than flash the login page. */}
      {user === null && <LoginPage />}
      {user && (
        // Keyed by user so one person's CV and results never carry over to the next login.
        <ApplicationProvider key={user.id}>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<OverviewPage />} />
              <Route path="score" element={<ScorePage />} />
              <Route path="improve" element={<ImprovePage />} />
              <Route path="assistant" element={<ChatPage />} />
              <Route path="tracker" element={<TrackerPage />} />
              <Route path="tracker/:sessionId/score" element={<SessionScorePage />} />
              <Route path="tracker/:sessionId/improve" element={<SessionImprovePage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </ApplicationProvider>
      )}
    </>
  )
}
