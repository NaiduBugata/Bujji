import { useState } from 'react'
import KioskDashboard from './pages/home.jsx'
import IntroAnimation from './pages/bujji.jsx'
import './App.css'

function App() {
  const [showIntro, setShowIntro] = useState(true)

  // Show intro animation first, then dashboard
  if (showIntro) {
    return <IntroAnimation onComplete={() => setShowIntro(false)} />
  }

  return <KioskDashboard />
}

export default App
