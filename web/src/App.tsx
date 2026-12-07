import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import About from './pages/About'
import Home from './pages/Home'
import { Datenschutz, Impressum } from './pages/Legal'
import NotFound from './pages/NotFound'
import Playground from './pages/Playground'
import Project from './pages/Project'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="projects/:slug" element={<Project />} />
        <Route path="playground" element={<Playground />} />
        <Route path="about" element={<About />} />
        <Route path="impressum" element={<Impressum />} />
        <Route path="datenschutz" element={<Datenschutz />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
