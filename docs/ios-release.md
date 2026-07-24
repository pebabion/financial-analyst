# Shipping Financier to TestFlight

The iOS app distributes to testers through **TestFlight**. The web/backend
stack it talks to is already in production at `financier.pebabion.com` (Clerk
**production** instance, `pk_live`), and the Release build is wired to that
origin and key automatically — see `ios/Financier/AppConfig.swift` (`#else`
branch) and `project.yml` (`configs.release`).

This doc is the end-to-end runbook. Steps marked **[you]** need an Apple account
and can't be scripted; everything else is `just` recipes.

## One-time setup

### 1. Apple Developer Program **[you]**
Enroll at <https://developer.apple.com/programs/> ($99/yr). Individual
membership is enough. Approval is usually minutes-to-hours.

After enrolling, grab your **Team ID**: App Store Connect → Membership (or
Xcode → Settings → Accounts → your team → the 10-char ID like `ABCDE12345`).
Every `just ios-release` call takes it as an argument.

### 2. Sign in to Xcode **[you]**
Xcode → Settings → Accounts → **+** → add your Apple ID. This lets automatic
signing mint the distribution certificate and provisioning profile on the first
archive (`-allowProvisioningUpdates` does it headlessly).

### 3. Create the App Store Connect record **[you]**
App Store Connect → **Apps → + → New App**:
- Platform: iOS
- Name: **Financier**
- Bundle ID: `com.pebabion.financier` (register it under
  Certificates, Identifiers & Profiles first if the dropdown is empty)
- SKU: anything, e.g. `financier-ios`

Fill in the **App Privacy** questionnaire to match `PrivacyInfo.xcprivacy`:
email, name, and user ID collected, linked to the user, **not** used for
tracking, purpose = App Functionality.

### 4. (Optional) App Store Connect API key for scripted upload **[you]**
For `just ios-upload` (instead of the Transporter GUI): App Store Connect →
Users and Access → **Integrations → App Store Connect API → +**. Download the
`.p8` **once** and place it at
`~/.appstoreconnect/private_keys/AuthKey_<KEYID>.p8`. Then export:
```bash
export FINANCIER_ASC_KEY_ID=<KEYID>
export FINANCIER_ASC_ISSUER_ID=<ISSUER-UUID>
```

## Cut a build

```bash
just ios-release ABCDE12345      # your Team ID
```
This regenerates the project, archives Release (signed for distribution), and
exports a signed IPA to `ios/Financier/build/export/Financier.ipa`. The Release
guard build phase fails loudly if the Clerk key isn't a `pk_live_` key.

Bump the build number before each upload — App Store Connect rejects a
duplicate. Edit `CURRENT_PROJECT_VERSION` in `project.yml` (and
`MARKETING_VERSION` for a user-facing version bump).

## Upload

Either:
```bash
just ios-upload                  # needs the API key from step 4
```
or drag `build/export/Financier.ipa` into **Transporter** (free on the Mac App
Store) and hit Deliver.

Processing in App Store Connect takes ~5–15 min; you'll get an email when the
build is ready in TestFlight.

## Add internal testers **[you]**
App Store Connect → your app → **TestFlight → Internal Testing**:
1. Add each tester as a user under **Users and Access** (they need an Apple ID;
   up to 100 internal testers, no beta review).
2. Add them to an internal testing group and enable the build.
3. They install the **TestFlight** app on their iPhone and accept the invite.

Internal builds go live immediately — no Beta App Review. (External testing,
if you ever want a public link, adds a short one-time review.)

## What's already handled (no action needed)
- **App icon** — `Sources/Assets.xcassets/AppIcon.appiconset` (1024px, opaque),
  generated from the web icon. For a crisper master, drop a real 1024×1024 PNG
  over `AppIcon-1024.png` (it's currently upscaled from the 512px web asset).
- **Privacy manifest** — `Sources/PrivacyInfo.xcprivacy`.
- **Export compliance** — `ITSAppUsesNonExemptEncryption=false` (standard HTTPS
  only), so uploads skip the compliance prompt.
- **Clerk prod key** — baked into the Release config; matches the deployed
  backend's production instance.
- **Signing** — passed per-invocation via `DEVELOPMENT_TEAM`; nothing secret is
  committed, and simulator builds still use ad-hoc signing with no team.
