import { StrictMode } from "react";
import ReactDOM from "react-dom/client";

import "@/core/i18n";
import "./island.css";
import { Island } from "./Island";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Island />
  </StrictMode>,
);
