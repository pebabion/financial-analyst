import { Outlet } from "react-router-dom"
import { Page, PageHeader, PageScroll } from "@/components/Page"
import { SettingsNav } from "@/components/settings/SettingsNav"
import { RailSection } from "@/components/shell/rail-slot"

/**
 * Settings is a hub inside the shell, not a layout of its own: same rail, same
 * page header, same scroll owner as the two modules. Section navigation lives
 * in the rail (see SettingsNav); the account menu and sign-out live in the
 * shell footer where they live everywhere else.
 */
export function SettingsLayout() {
  return (
    <Page>
      <RailSection>
        <SettingsNav />
      </RailSection>
      <PageHeader
        title="Settings"
        description="Manage your data sources, preferences, and billing."
        width="form"
      />
      <PageScroll width="form">
        <Outlet />
      </PageScroll>
    </Page>
  )
}
