import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@/index.css"
import App from "@/App"
import { initSentry } from "@/lib/sentry"

// Before render, so an error thrown during the first paint is still reported.
initSentry()

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
