/** Owner-editable facts. Anything left null is hidden rather than invented. */
export const site = {
  name: 'Jashdeep Singh',
  github: 'https://github.com/JASHD12/datapilot',
  liveWorkbench: '/workbench/',
  /** e.g. '2027-04-01'. Shows an availability badge when set. */
  availableFrom: null as string | null,
  linkedin: null as string | null,
  email: null as string | null,
  cvUrl: null as string | null,
  /** Base URL of the deployed serving API (set VITE_API_URL at build time). */
  apiUrl: (import.meta.env.VITE_API_URL as string | undefined) ?? '',
}
