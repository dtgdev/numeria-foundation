import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { installStudioFetch } from "./api/studioFetch";
import "./styles/tokens.css";
import "./index.css";

// A3: every request to the Studio backend sends X-Numeria-Request and the session cookie.
installStudioFetch();

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element was not found.");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
