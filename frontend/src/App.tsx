import { BrowserRouter, Route, Routes } from "react-router-dom"
import AboutScreen from "./screens/AboutScreen"
import StartScreen from "./screens/StartScreen"

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<StartScreen />} />
        <Route path="/about" element={<AboutScreen />} />
      </Routes>
    </BrowserRouter>
  )
}
