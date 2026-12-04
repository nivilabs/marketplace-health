import { BrowserRouter, Route, Routes } from "react-router-dom"
import Header from "./components/Header"
import StepNav from "./components/StepNav"
import AboutScreen from "./screens/AboutScreen"
import CompareScreen from "./screens/CompareScreen"
import FamilyScreen from "./screens/FamilyScreen"
import PreferencesScreen from "./screens/PreferencesScreen"
import ResultsScreen from "./screens/ResultsScreen"
import StartScreen from "./screens/StartScreen"
import TaxCreditScreen from "./screens/TaxCreditScreen"

export default function App() {
  return (
    <BrowserRouter>
      <Header />
      <div className="flex">
        <StepNav />
        <div className="min-w-0 flex-1">
          <Routes>
            <Route path="/" element={<StartScreen />} />
            <Route path="/tax-credit" element={<TaxCreditScreen />} />
            <Route path="/family" element={<FamilyScreen />} />
            <Route path="/preferences" element={<PreferencesScreen />} />
            <Route path="/results" element={<ResultsScreen />} />
            <Route path="/compare" element={<CompareScreen />} />
            <Route path="/about" element={<AboutScreen />} />
          </Routes>
        </div>
      </div>
    </BrowserRouter>
  )
}
