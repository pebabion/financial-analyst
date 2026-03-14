interface TellerConnectSuccessPayload {
  accessToken: string
  enrollment: {
    id: string
    institution: {
      name: string
      id: string
    }
  }
}

interface TellerConnectOptions {
  applicationId: string
  onSuccess: (payload: TellerConnectSuccessPayload) => void
  onExit?: () => void
}

interface TellerConnectInstance {
  open: () => void
}

interface TellerConnectStatic {
  setup: (options: TellerConnectOptions) => TellerConnectInstance
}

declare const TellerConnect: TellerConnectStatic
