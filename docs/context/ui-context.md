# UI Context

## Theme

The screen is two devices side by side. The left 40% is a physical
countertop payment soundbox: a dark charcoal, matte body with one huge glowing
button, a status pill and big bold reply text. The right 60% shows an
Android phone (bezel, punch-hole camera, status bar, gesture bar) running
the shopkeeper's companion app. The app is Material 3 in style: an app bar,
bottom navigation, rounded cards, list rows and bottom sheets. On screens
narrower than `lg` the phone frame disappears and the app fills the
screen.
Color carries meaning everywhere. Red means udhaar (credit), green means
jama (cash or payment), blue means total pending, and amber means waiting for
the shopkeeper.

## Colors

All components use these tokens, defined as CSS custom properties and mapped
into the Tailwind theme. Do not hardcode hex values.

| Role                      | CSS Variable          | Value     |
| ------------------------- | --------------------- | --------- |
| Soundbox body             | `--sb-bg`             | `#1F2125` |
| Soundbox surface / bezel  | `--sb-surface`        | `#2B2E33` |
| Soundbox text             | `--sb-text`           | `#F5F5F4` |
| Soundbox muted text       | `--sb-text-muted`     | `#A1A1AA` |
| Dashboard background      | `--bg-base`           | `#F8FAFC` |
| Dashboard surface (cards) | `--bg-surface`        | `#FFFFFF` |
| Primary text              | `--text-primary`      | `#0F172A` |
| Muted text                | `--text-muted`        | `#64748B` |
| Border                    | `--border-default`    | `#E2E8F0` |
| Idle / success / jama     | `--state-success`     | `#16A34A` |
| Listening / udhaar / error | `--state-error`      | `#DC2626` |
| Processing / clarify      | `--state-warning`     | `#F59E0B` |
| Total pending             | `--accent-primary`    | `#2563EB` |
| WhatsApp button           | `--whatsapp`          | `#25D366` |
| WhatsApp bubble           | `--whatsapp-bubble`   | `#DCF8C6` |
| WhatsApp chat background  | `--whatsapp-bg`       | `#ECE5DD` |
| Phone bezel               | `--device-frame`      | `#0B0B0F` |
| Phone side buttons / edge | `--device-edge`       | `#1C1C22` |
| Desk behind the phone     | `--device-backdrop`   | `#DFE4EC` |

## Typography

| Role                         | Font                                | Variable      |
| ---------------------------- | ----------------------------------- | ------------- |
| UI text                      | Inter, falling back to system-ui    | `--font-sans` |
| Amounts and the soundbox display | JetBrains Mono, falling back to ui-monospace | `--font-mono` |

- Soundbox reply text is bold and large (`text-2xl` to `text-3xl`).
- Summary card amounts use `text-4xl font-bold` with `--font-mono`.
- Rupee amounts are always formatted as `₹1,234` (Indian grouping through
  `Intl.NumberFormat('en-IN')`).

## Border Radius

| Context            | Value / class |
| ------------------ | ------------- |
| Pills, chips, inputs | `rounded-full` (pills and chips), `rounded-lg` (inputs) |
| Cards / panels     | `rounded-2xl` |
| Soundbox body      | `rounded-3xl` |
| Push-to-talk button | `rounded-full` |
| Modals / overlays (edit dialog) | `rounded-2xl` |

## Component Library

Plain React components styled with Tailwind utility classes. There is no
component kit. Soundbox components live in `frontend/src/components/soundbox/`
and dashboard components in `frontend/src/components/dashboard/`. Add new
shared primitives (button, chip, toggle) to `frontend/src/components/ui/`.

## Layout Patterns

- **App shell**: full-viewport split. On desktop (`lg:` and up) the soundbox
  takes 40% and the dashboard 60%. Below `lg` they stack, soundbox first.
- **Soundbox**: vertical stack, centered. The status pill is at the top, then
  the reply text, the push-to-talk button (about 220px across), the waveform,
  suggestion chips and the quiet-mode toggle. The demo drawer is collapsible
  at the bottom.
- **Push-to-talk states**: green when idle, red with a pulsing ring while
  listening, amber with a spinner while processing, and an amber steady glow
  when clarification is needed.
- **On a real phone (< `lg`)**: no countertop panel and no fake phone chrome.
  The app fills `100dvh`, with safe-area padding for the notch and home bar.
  - The bottom nav has 5 slots: Khata, Entries, a raised round **mic**
    button (green ready, red listening, amber processing or question),
    WhatsApp and Naya (new customer).
  - The mic opens the soundbox as a dark bottom sheet (`Soundbox
    variant="sheet"`) and starts listening in the same tap. The sheet
    slides away 2.5 seconds after a finished entry, and stays open for
    questions.
  - Inputs are 16 px so iOS doesn't zoom, and there is no tap highlight.
  - A web manifest and icon allow Add to Home screen.
- **Phone (`PhoneFrame`)**: 400px wide and up to 860px tall, with a
  rounded 3rem bezel. The screen uses `translateZ(0)`, so `fixed` overlays
  (profile, bottom sheets) stay inside the phone.
- **App bar**: a logo tile, the screen title and subtitle, and a "Live"
  pill.
- **Bottom navigation (`BottomNav`)**: Khata (home), Entries (live feed)
  and WhatsApp (confirmations). The active item has a tinted pill
  indicator.
- **Home**: a blue hero card for total pending, two tiles for today's
  udhaar (red) and jama (green), a pill-shaped search box, and the
  customer list (`CustomerList`). Each row shows initials, name, last
  activity and the balance (red when owing, green when clear), and has a
  round green WhatsApp button.
- **Customer profile**: a full-screen push inside the phone, with a back
  arrow, the name and a WhatsApp button in the app bar. The header card has
  the balance, the Udhaar likho / Jama karo buttons and the totals, then
  the date-wise history.
- **Bottom sheets**: the keypad and edit windows slide up from the bottom
  with a grab handle and `rounded-t-3xl`.
- **Row flash**: the updated row's background fades from red-100 (credit) or
  green-100 (payment) to transparent over about 1.5 seconds.
- **WhatsApp receipts**: a chat-style column with right-aligned green bubbles,
  a timestamp and double ticks, grouped per entry.


## Icons

Lucide React, stroke icons only. Use `h-4 w-4` inline and `h-5 w-5` in
buttons. Use the Mic icon on the push-to-talk button at `h-16 w-16`.
