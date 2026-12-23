import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/tokens.css";

const rootElem = document.getElementById("root");
if (!rootElem) {
  throw new Error("Missing #root mount element");
}

createRoot(rootElem).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
