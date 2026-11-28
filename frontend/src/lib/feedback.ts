// What the shopkeeper hears after any command: one mapping for soundbox and dashboard actions.
import type { CommandStatus } from './api'
import { errorTone, softBeep, successChime, unlockAudio } from './sounds'
import { speak, stopSpeaking } from './speech'

export const FOLLOW_UP_STATUSES: CommandStatus[] = [
  'needs_clarification',
  'pending_amount',
  'needs_confirmation',
  'needs_new_customer',
]
const SUCCESS: CommandStatus[] = ['saved', 'undone', 'edited', 'deleted', 'cancelled', 'created', 'updated']
const FAILURE: CommandStatus[] = ['unclear', 'error', 'nothing_to_undo', 'not_editable']

export function isFailure(status: CommandStatus) {
  return FAILURE.includes(status)
}

export function isFollowUp(status: CommandStatus) {
  return FOLLOW_UP_STATUSES.includes(status)
}

/** Play the cue for a result and, unless in quiet mode, speak the reply.
 *  Resolves when the reply has finished playing (so the mic can reopen after it). */
export async function announce(status: CommandStatus, reply: string, quiet: boolean): Promise<void> {
  unlockAudio()
  stopSpeaking()
  if (FAILURE.includes(status)) errorTone()
  else if (quiet) softBeep()
  else if (SUCCESS.includes(status)) successChime()
  else softBeep()
  // Quiet mode: no spoken announcement, so nearby shoppers cannot hear balances.
  if (quiet) {
    await new Promise((resolve) => window.setTimeout(resolve, 400))
    return
  }
  await new Promise((resolve) => window.setTimeout(resolve, 250)) // let the cue finish first
  await speak(reply)
}
