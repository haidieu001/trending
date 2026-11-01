import { Routes, Route } from "react-router-dom";
import Layout from "./components/Layout";
import Feed from "./pages/Feed";
import Niches from "./pages/Niches";
import Formats from "./pages/Formats";
import Media from "./pages/Media";
import Commerce from "./pages/Commerce";
import Money from "./pages/Money";
import AI from "./pages/AI";
import Ideas from "./pages/Ideas";
import Watchlist from "./pages/Watchlist";
import Settings from "./pages/Settings";
import YTResearch from "./pages/YTResearch";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Feed />} />
        <Route path="/niches" element={<Niches />} />
        <Route path="/formats" element={<Formats />} />
        <Route path="/media" element={<Media />} />
        <Route path="/commerce" element={<Commerce />} />
        <Route path="/money" element={<Money />} />
        <Route path="/ai" element={<AI />} />
        <Route path="/ideas" element={<Ideas />} />
        <Route path="/watchlist" element={<Watchlist />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/ytresearch" element={<YTResearch />} />
      </Routes>
    </Layout>
  );
}
