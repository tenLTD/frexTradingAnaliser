import { Navigate, Route, Routes } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import Overview from './pages/Overview/Overview'
import Markets from './pages/Markets/Markets'
import AIAnalysis from './pages/AIAnalysis/AIAnalysis'
import Trading from './pages/Trading/Trading'
import Performance from './pages/Performance/Performance'
import Settings from './pages/Settings/Settings'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Overview />} />
        <Route path="/markets" element={<Markets />} />
        <Route path="/analysis" element={<AIAnalysis />} />
        <Route path="/trading" element={<Trading />} />
        <Route path="/performance" element={<Performance />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
