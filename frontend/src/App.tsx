import { BrowserRouter, Route, Routes } from "react-router-dom"
import Header from "./components/Header"
import AboutScreen from "./screens/AboutScreen"
import StartScreen from "./screens/StartScreen"

export default function App() {
  return (
    <BrowserRouter>
      <Header />
      <Routes>
        <Route path="/" element={<StartScreen />} />
        <Route path="/about" element={<AboutScreen />} />
      </Routes>
    </BrowserRouter>
  )
}
