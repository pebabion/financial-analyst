import { clerkSetup } from "@clerk/testing/playwright"
import type { FullConfig } from "@playwright/test"

export default async function globalSetup(config: FullConfig) {
  await clerkSetup({ rootDir: ".." })
}
