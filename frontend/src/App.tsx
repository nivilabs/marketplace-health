import { BrowserRouter, Route, Routes } from "react-router-dom"
import HamburgerMenu from "./components/HamburgerMenu"
import AboutScreen from "./screens/AboutScreen"
import StartScreen from "./screens/StartScreen"

export default function App() {
  return (
    <BrowserRouter>
      <HamburgerMenu />
      <Routes>
        <Route path="/" element={<StartScreen />} />
        <Route path="/about" element={<AboutScreen />} />
      </Routes>
    </BrowserRouter>
  )
}
