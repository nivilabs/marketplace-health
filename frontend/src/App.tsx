import { BrowserRouter, Route, Routes } from "react-router-dom"
import Header from "./components/Header"
import AboutScreen from "./screens/AboutScreen"
import FamilyScreen from "./screens/FamilyScreen"
import PreferencesScreen from "./screens/PreferencesScreen"
import StartScreen from "./screens/StartScreen"
import TaxCreditScreen from "./screens/TaxCreditScreen"

export default function App() {
  return (
    <BrowserRouter>
      <Header />
      <Routes>
        <Route path="/" element={<StartScreen />} />
        <Route path="/tax-credit" element={<TaxCreditScreen />} />
        <Route path="/family" element={<FamilyScreen />} />
        <Route path="/preferences" element={<PreferencesScreen />} />
        <Route path="/about" element={<AboutScreen />} />
      </Routes>
    </BrowserRouter>
  )
}
