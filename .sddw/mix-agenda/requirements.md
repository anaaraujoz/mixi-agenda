# Requirements: mix-agenda

## 1. Project

- Path: `.`

## 2. Purpose

The first release serves people in Brazil. Brazilian Portuguese (`pt-BR`) is the only v1 interface language on every device, with no language selector. This applies to Stories 1–5 and 11–13 across FR-01–FR-30. The English prose describes behavior. Quoted pt-BR examples exercise that behavior and do not require translation of user content.

Mixi helps people who plan on paper get digital reminders without copying every entry twice. They can confirm changes from a photo and get a reminder to write down anything they captured on their phone.

## 3. User Stories

- **Story 1 — Scan, correct, and confirm:** As a paper planner, I want to photograph a page, review only what changed, easily adjust or discard any details Mixi misread for tasks, events, or notes, and confirm ready changes in one tap when they look right, so that my Google Calendar and Google Tasks stay accurate without duplicate entries.
- **Story 2 — Review exceptions safely:** As someone who edits plans on paper and on my phone, I want to review missing appointments, uncertain matches, and conflicting edits individually (and adjust them if needed), so that I can protect existing plans while confirming everything else.
- **Story 3 — Set and adjust appointment alerts:** As someone who relies on alerts, I want to configure a default appointment reminder once and see or adjust it per appointment during scan review, so that I get timely alerts without setting every reminder by hand.
- **Story 4 — Capture quick notes and sync back to paper:** As someone away from my planner, I want to capture a task or appointment by text or voice, fix any misparsed details, and get reminders until I confirm it is written down on paper, so that I can keep planning in my notebook.
- **Story 5 — Check plans on the go:** As someone checking my plans on the go, I want daily and weekly calendar views and a to-do list with synced completion between Mixi and Google Tasks, so that I can see what is next and what is done.
- **Story 11 — Make Mixi’s mascot my own:** As someone who decorates my paper planner, I want to see Mixi’s mascot in my daily view and dress it with accessories I’ve unlocked, so that my digital planner feels like mine each time I open it.
- **Story 12 — Earn or buy credits:** As someone who wants a new accessory, I want to see my balance and choose between earning credits through normal planning, watching an optional rewarded ad, or buying credits, so that I can choose how much time or money to spend.
- **Story 13 — Unlock and reuse accessories:** As a collector, I want to preview an accessory, see its credit cost, and unlock it once, so that I can change outfits without paying again for something I own.

## 4. Functional Requirements

### Core planning (Stories 1–5)

### Story 1 — Scan, correct and confirm

- FR-01: After photographing a planner page, users SHALL see only detected changes in the review list, including additions, edits, task completions and clear “Já anotei no papel” matches for pending quick notes. Unchanged entries SHALL be omitted.
- FR-02: Before syncing, users SHALL be able to correct or discard any scanned suggestion, including its title, dates, times, notes and classification as a task or appointment.
- FR-03: Users SHALL be able to confirm all ready changes in one tap after any corrections or discards. Mixi SHALL sync appointments to Google Calendar, sync tasks and due dates to Mixi and Google Tasks, and clear paper reminders for confirmed “Já anotei no papel” matches.

### Story 2 — Review exceptions safely

- FR-04: On every rescan of the same page, Mixi SHALL flag each previously synced appointment missing from the scan for an individual choice to keep or remove it. Batch confirmation SHALL leave it untouched.
- FR-05: Users SHALL be able to accept, adjust or reject each uncertain match separately, including possible matches to pending quick notes. An unresolved match SHALL remain outside batch confirmation.
- FR-06: When paper and Google Calendar edits conflict, users SHALL be able to compare both versions side by side and individually choose either version or enter a correction without blocking other ready changes.

### Story 3 — Appointment alerts

- FR-07: Users SHALL be able to set a default appointment reminder in Mixi, see the proposed reminder during scan review and adjust it per appointment before syncing it to Google Calendar. An individual adjustment SHALL leave the default unchanged.

### Story 4 — Quick capture and paper reminders

- FR-08: Users SHALL be able to capture a task or appointment by natural-language text or voice and correct the interpreted details before saving. On confirmation, Mixi SHALL sync the entry to Google Tasks or Google Calendar respectively and mark it as pending transcription to paper.
- FR-09: Mixi SHALL send one daily reminder at the user’s chosen time only when notes are pending. Users SHALL be able to override the time for individual notes and mark each note “Já anotei no papel”. Unconfirmed notes SHALL carry over to the next applicable reminder.

### Story 5 — Planning views

- FR-10: Users SHALL be able to view appointments and tasks in daily and weekly calendars and tasks in a to-do list. Task completion and reopening SHALL sync in both directions between Mixi and Google Tasks.

### Stories 1–5 — Sync safeguards

- FR-11: Mixi SHALL NOT sync unconfirmed scan changes, prevent corrections, duplicate unchanged entries on rescan, delete missing appointments during batch confirmation or overwrite unresolved digital edits.
- FR-12: Mixi SHALL NOT read or write scheduled task times through Google Tasks. Mixi SHALL preserve those times locally while syncing supported task details, dates and completion status. A task time alone SHALL NOT cause an appointment to be created.

### Mascot, credits, and accessories (Stories 11–13)

### Story 11 — Mascot

- FR-13: Users SHALL see Mixi’s branded mascot in the daily view, including before they unlock any accessories.
- FR-14: Users SHALL be able to equip and remove owned accessories.
- FR-15: Mixi SHALL restore the last equipped outfit when the user reopens the app.
- FR-16: Users SHALL be able to complete every planning flow in FR-01–FR-12 without engaging with the mascot, watching an ad or spending credits.

### Story 12 — Credits

- FR-17: Users SHALL be able to see their available credit balance before spending.
- FR-18: Users SHALL be able to see which planning activities earn credits, the amount per activity and any earning limits before participating.
- FR-19: Mixi SHALL award the published amount once per eligible planning activity, even if the same sync is retried.
- FR-20: Users SHALL be able to opt into a rewarded ad after seeing the offered credit amount.
- FR-21: Mixi SHALL credit the displayed reward once per confirmed ad completion.
- FR-22: Users SHALL be able to review the credit quantity and monetary price before authorizing a purchase.
- FR-23: Mixi SHALL grant the purchased quantity once per confirmed purchase, including after an interrupted purchase resumes.
- FR-24: Mixi SHALL NOT grant credits for canceled or unconfirmed purchases or incomplete ads.
- FR-25: Mixi SHALL NOT share planner photos, note contents, appointments or tasks with advertising providers.

### Story 13 — Accessory collection

- FR-26: Users SHALL be able to preview an accessory on the mascot with its credit price or ownership status visible.
- FR-27: When the user confirms an affordable unlock, Mixi SHALL grant ownership and deduct the displayed cost as one transaction.
- FR-28: Mixi SHALL NOT charge again for an owned accessory, including after repeated taps or retries.
- FR-29: If the balance is insufficient, Mixi SHALL show the shortfall and leave the balance and ownership unchanged.
- FR-30: Users SHALL be able to browse their unlocked accessories after reopening Mixi.

## 5. Acceptance Criteria

### FR-01: Diff-only scan review

**Happy path — Rescan with mixed changes**
- **GIVEN** Monday’s weekly spread is synced with “Reunião da equipe ter. 10:00,” “Dentista qui. 14:00,” and task “Fazer compras,” plus a pending quick note “Ligar para a mãe na sexta.”
- **WHEN** the user rescans the page on Wednesday with “Reunião da equipe” unchanged, “Dentista” moved to 15:00, “Fazer compras” checked off, “Jantar sex. 19:00” added, and “Ligar para a mãe na sexta” written on the page.
- **THEN** the review list SHALL show only those 4 changes (updated “Dentista”, completed “Fazer compras”, new “Jantar”, and a clear “Já anotei no papel” match for “Ligar para a mãe”).
- **AND** unchanged “Reunião da equipe ter. 10:00” SHALL NOT appear in the confirmation list.

**Failure path — Unreadable photo**
- **GIVEN** the user photographs a blurry, dark, or blank page with no legible planner entries.
- **WHEN** Mixi processes the scan.
- **THEN** Mixi SHALL inform the user that no entries could be read and offer to retake the photo.
- **AND** Mixi SHALL NOT propose fabricated entries or modify any existing synced data.

**Edge case — Rescan with zero changes**
- **GIVEN** the user rescans a planner page whose entries match what is already synced.
- **WHEN** Mixi compares the scan against synced entries.
- **THEN** Mixi SHALL show a “Nenhuma alteração encontrada” message.
- **AND** Mixi SHALL NOT list unchanged entries as new changes.

### FR-02: Adjust or discard scanned suggestions before syncing

**Happy path — Edit misread details and change item type**
- **GIVEN** a scan review proposes appointment “Dentista sex. 18:00” (misread from 15:00) and classifies “Comprar leite” as an appointment instead of a task.
- **WHEN** the user edits “Dentista” to 15:00 with note “Levar radiografias” and switches “Comprar leite” from appointment to task due Friday.
- **THEN** the review list SHALL display the updated values immediately.
- **AND** upon confirmation, Mixi SHALL sync the user’s edited details (“Dentista sex. 15:00” with note to Google Calendar; “Comprar leite” due Friday to Google Tasks) instead of the original misread suggestions.

**Happy path — Discard an unwanted or false suggestion**
- **GIVEN** a scan review lists a false detection “Desenho de café” alongside valid changes.
- **WHEN** the user discards “Desenho de café” during review.
- **THEN** “Desenho de café” SHALL be removed from the pending changes list.
- **AND** confirming the scan SHALL NOT write “Desenho de café” to Google Calendar or Google Tasks.

**Failure path — Invalid edit**
- **GIVEN** the user is editing a proposed appointment during scan review.
- **WHEN** the user clears the title or sets an end time earlier than the start time and attempts to save.
- **THEN** Mixi SHALL show an inline validation message and block saving the invalid edit.
- **AND** Mixi SHALL NOT sync that item until corrected or discarded.

**Edge case — All suggestions discarded**
- **GIVEN** a scan review has 2 proposed changes and the user discards both.
- **WHEN** no ready changes remain.
- **THEN** Mixi SHALL prevent batch confirmation and show that there are no changes to sync.
- **AND** Mixi SHALL NOT make any write requests to Google Calendar or Google Tasks.

### FR-03: One-tap confirmation of ready changes

**Happy path — One-tap batch sync**
- **GIVEN** a scan review has 3 ready changes: new appointment “Jantar sex. 19:00,” completed task “Fazer compras,” and a clear “Já anotei no papel” match for pending quick note “Dentista sex. 15:00.”
- **WHEN** the user taps “Confirmar” once.
- **THEN** Mixi SHALL create “Jantar sex. 19:00” in Google Calendar, mark “Fazer compras” complete in Google Tasks and Mixi, and mark “Dentista sex. 15:00” as written down (clearing its paper-sync reminder).
- **AND** Mixi SHALL show a confirmation summary of the synced changes.

**Failure path — Google sync or auth failure**
- **GIVEN** the user taps “Confirmar” on 2 ready changes while Google Calendar or Google Tasks is unreachable or authorization has expired.
- **WHEN** syncing fails for one or both items.
- **THEN** Mixi SHALL inform the user which items did not sync and keep them queued for retry (or prompt re-authentication).
- **AND** retrying SHALL NOT duplicate any item that already synced.

**Edge case — Accidental double-tap on “Confirmar”**
- **GIVEN** a batch confirmation is already in progress.
- **WHEN** the user taps “Confirmar” a second time before sync finishes.
- **THEN** Mixi SHALL ignore the duplicate tap.
- **AND** Mixi SHALL NOT create duplicate appointments or tasks.

### FR-04: Individual review of missing appointments

**Happy path — Kept safe during batch confirm, then resolved individually**
- **GIVEN** Monday’s scan synced “Dentista qui. 14:00,” and Wednesday’s rescan adds “Jantar sex. 19:00” while “Dentista qui. 14:00” is absent from the photo.
- **WHEN** the user taps “Confirmar” for the ready changes without resolving “Dentista qui. 14:00.”
- **THEN** “Jantar sex. 19:00” SHALL sync to Google Calendar and “Dentista qui. 14:00” SHALL remain intact in Google Calendar.
- **AND** when the user individually chooses “Remover” for “Dentista qui. 14:00,” Mixi SHALL remove it from Google Calendar (or leave it intact if they choose “Manter”).

**Failure path — Cropped photo hides a real appointment**
- **GIVEN** “Dentista qui. 14:00” sits near the page edge and Wednesday’s photo accidentally crops it out.
- **WHEN** Mixi flags “Dentista qui. 14:00” as missing and the user chooses “Manter” (or dismisses the review).
- **THEN** Mixi SHALL NOT delete or modify “Dentista qui. 14:00” in Google Calendar.

**Edge case — Still absent on a later rescan**
- **GIVEN** “Dentista qui. 14:00” remains synced in Google Calendar and is still absent on Thursday’s rescan of the same spread.
- **WHEN** Mixi processes Thursday’s rescan.
- **THEN** Mixi SHALL flag “Dentista qui. 14:00” for individual review again on that rescan.
- **AND** confirming other ready changes SHALL continue to leave it untouched unless explicitly removed.

### FR-05: Individual review of uncertain matches

**Happy path — Separated from batch confirm and resolved individually**
- **GIVEN** a scan detects a clear addition “Ioga sáb. 09:00” and an ambiguous line “Dr. 15h?” that may match an existing appointment “Dentista sex. 15:00.”
- **WHEN** the scan review opens and the user taps “Confirmar” on ready changes.
- **THEN** “Ioga sáb. 09:00” SHALL sync while “Dr. 15h?” SHALL remain in a separate individual-review section untouched.
- **AND** the user SHALL be able to individually confirm it as a match, adjust it into a new entry, or discard it.

**Failure path — Uncertain “Já anotei no papel” match keeps paper reminder active**
- **GIVEN** a pending quick note “Dentista sex. 15:00” exists and a scan shows an unclear line “Dent? 3” flagged as an uncertain match.
- **WHEN** the user confirms only the clear changes without approving that uncertain match.
- **THEN** Mixi SHALL NOT clear the “Já anotei no papel” status or stop paper-sync reminders for “Dentista sex. 15:00.”

**Edge case — Rejecting a false match to keep both entries**
- **GIVEN** Mixi flags scanned “Ligar para Sara” as an uncertain match for existing “Ligar para Sam.”
- **WHEN** the user rejects the match and chooses to add “Ligar para Sara” as a separate entry.
- **THEN** Mixi SHALL create “Ligar para Sara” without altering or merging “Ligar para Sam.”

### FR-06: Side-by-side conflict resolution

**Happy path — Side-by-side choice without blocking other changes**
- **GIVEN** Monday’s scan synced “Dentista qua. 14:00,” Google Calendar was updated to 16:00, and Wednesday’s rescan shows “Dentista qua. 15:00” alongside a clear new appointment “Jantar sex. 19:00.”
- **WHEN** the scan review opens and the user taps “Confirmar” on ready changes.
- **THEN** “Jantar sex. 19:00” SHALL sync while “Dentista” SHALL appear side by side (Papel: 15:00 vs. Google Agenda: 16:00) untouched in Google Calendar.
- **AND** when the user individually selects the paper time, keeps the calendar time, or enters a custom time, Mixi SHALL apply only that chosen version.

**Failure path — User leaves conflict unresolved**
- **GIVEN** a conflict is displayed between paper (15:00) and Google Calendar (16:00).
- **WHEN** the user closes the review without choosing a version.
- **THEN** Mixi SHALL NOT overwrite the Google Calendar event (16:00).

**Edge case — Edited on paper after being deleted in Google Calendar**
- **GIVEN** “Dentista qua. 14:00” was deleted in Google Calendar, and a rescan shows it moved to 15:00 on paper.
- **WHEN** Mixi compares the scan against Google Calendar.
- **THEN** Mixi SHALL flag a side-by-side conflict (Papel: qua. 15:00 vs. Google Agenda: Excluído).
- **AND** let the user individually choose whether to recreate it at 15:00 or keep it deleted.

### FR-07: Default and per-appointment alerts

**Happy path — Apply and override the default reminder**
- **GIVEN** the user has configured a default reminder of 30 minutes before appointments.
- **WHEN** a scan detects “Dentista sex. 15:00” and “Jantar sex. 19:00.”
- **THEN** Mixi SHALL display a 30-minute reminder for both appointments during review.
- **AND** if the user changes the “Dentista” reminder to 60 minutes, confirmation SHALL sync that reminder to Google Calendar while retaining the 30-minute reminder for “Jantar” and the user’s default setting.

**Failure path — Invalid reminder**
- **GIVEN** the user is editing an appointment reminder.
- **WHEN** they enter a negative reminder interval.
- **THEN** Mixi SHALL display a validation message and prevent saving the invalid interval.
- **AND** the previous valid reminder SHALL remain unchanged.

**Edge case — Explicit handwritten reminder**
- **GIVEN** the default reminder is 30 minutes and the planner reads “Dentista sex. 15h — lembrar 2h antes.”
- **WHEN** Mixi interprets the entry.
- **THEN** Mixi SHALL propose a two-hour reminder instead of the default.
- **AND** the user SHALL be able to adjust it before confirmation.

**Edge case — Existing custom reminder**
- **GIVEN** an appointment already has a custom 60-minute reminder.
- **WHEN** a rescan changes only its appointment time.
- **THEN** Mixi SHALL preserve the custom reminder unless the user explicitly changes it.

### FR-08: Text and voice quick capture with editability

**Happy path — Natural-language text capture**
- **GIVEN** the user is away from their physical planner.
- **WHEN** they type “Dentista na próxima sexta-feira às 15h.”
- **THEN** Mixi SHALL propose an appointment with the interpreted title, date, time and default reminder.
- **AND** upon confirmation, Mixi SHALL sync it to Google Calendar and mark it as pending physical transcription.

**Happy path — Voice capture**
- **GIVEN** the user activates voice capture.
- **WHEN** they say “Fazer compras até sábado.”
- **THEN** Mixi SHALL propose a task titled “Fazer compras” due Saturday.
- **AND** upon confirmation, Mixi SHALL save it to Mixi and Google Tasks and mark it as pending physical transcription.

**Happy path — Correcting a misinterpretation**
- **GIVEN** Mixi interprets “Ligar para Maria” as “Ligar para Marina” and incorrectly classifies it as an appointment.
- **WHEN** the user corrects the name and switches the entry to a task.
- **THEN** Mixi SHALL display the corrected information before saving.
- **AND** only the corrected task SHALL be synced.

**Failure path — Unintelligible voice input**
- **GIVEN** background noise prevents reliable transcription.
- **WHEN** Mixi cannot identify a meaningful entry.
- **THEN** Mixi SHALL offer to retry recording or enter the note manually.
- **AND** Mixi SHALL NOT create an entry without confirmation.

**Edge case — Missing scheduling information**
- **GIVEN** the user enters “Comprar presente de aniversário para a mãe” without specifying a date.
- **WHEN** Mixi interprets the input.
- **THEN** Mixi SHALL allow the user to save it as an undated task or manually assign a date.
- **AND** Mixi SHALL NOT invent a deadline.

### FR-09: Paper-sync reminders and per-note overrides

**Happy path — Daily reminder**
- **GIVEN** the user has configured their daily paper-sync reminder for 20:00 and has three pending notes.
- **WHEN** the clock reaches 20:00.
- **THEN** Mixi SHALL send a single notification indicating that three notes are waiting to be written down.
- **AND** tapping the notification SHALL open the pending notes list.

**Happy path — Individual reminder override**
- **GIVEN** the daily reminder is set for 20:00.
- **WHEN** the user sets a specific reminder for “Dentista” at 18:00.
- **THEN** Mixi SHALL remind the user about that note at 18:00.
- **AND** the remaining notes SHALL retain their usual reminder time.

**Happy path — Manual confirmation**
- **GIVEN** three notes are pending physical transcription.
- **WHEN** the user marks two as “Já anotei no papel”.
- **THEN** Mixi SHALL remove those two from the pending list and stop their paper-sync reminders.
- **AND** their corresponding digital tasks and appointments SHALL remain unchanged.

**Happy path — Confirmation through scanning**
- **GIVEN** a pending note has been written into the physical planner.
- **WHEN** the user confirms its “Já anotei no papel” match during scan review.
- **THEN** Mixi SHALL remove it from the pending list and stop its paper-sync reminders without creating a duplicate entry.

**Failure path — Notification permissions denied**
- **GIVEN** the user has disabled notification permissions.
- **WHEN** they configure a paper-sync reminder.
- **THEN** Mixi SHALL explain that notifications are unavailable and offer a way to enable them.
- **AND** pending notes SHALL remain accessible within the app.

**Edge case — Ignored reminder**
- **GIVEN** the user dismisses a reminder without confirming any notes.
- **WHEN** the next scheduled daily reminder occurs.
- **THEN** Mixi SHALL include all remaining pending notes.
- **AND** dismissing a notification SHALL NOT mark any note as written down.

**Edge case — No pending notes**
- **GIVEN** all notes have been confirmed as written down.
- **WHEN** the scheduled reminder time arrives.
- **THEN** Mixi SHALL NOT send a paper-sync notification.

### FR-10: Planning views and two-way task completion

**Happy path — Daily view**
- **GIVEN** the user has two appointments and three tasks scheduled for today.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display today’s appointments in chronological order and today’s tasks with their completion status.

**Happy path — Weekly view**
- **GIVEN** the user has appointments and tasks distributed throughout the week.
- **WHEN** they open the weekly view.
- **THEN** Mixi SHALL display each entry under its corresponding day.
- **AND** the user SHALL be able to navigate between weeks and select a day to inspect it.

**Happy path — To-do list**
- **GIVEN** the user has overdue, upcoming, completed and undated tasks.
- **WHEN** they open the to-do list.
- **THEN** Mixi SHALL make all four categories accessible and visually distinguish completed tasks from outstanding ones.

**Happy path — Completion from Mixi**
- **GIVEN** “Fazer compras” is incomplete in both Mixi and Google Tasks.
- **WHEN** the user checks it off in Mixi.
- **THEN** Mixi SHALL reflect its completion across all relevant views and sync the completion to Google Tasks.

**Happy path — Completion from Google Tasks**
- **GIVEN** the user completes “Fazer compras” directly in Google Tasks.
- **WHEN** Mixi successfully synchronizes.
- **THEN** Mixi SHALL reflect its completion across all relevant views without creating a duplicate.

**Failure path — Synchronization unavailable**
- **GIVEN** Google Tasks is temporarily unreachable.
- **WHEN** the user completes a task in Mixi.
- **THEN** Mixi SHALL preserve the local change and indicate that synchronization is pending.
- **AND** Mixi SHALL retry synchronization when connectivity is restored.

**Edge case — Reopening a completed task**
- **GIVEN** a task is marked complete in both applications.
- **WHEN** the user marks it incomplete in either application.
- **THEN** the task SHALL return to incomplete status in both applications after successful synchronization.

**Edge case — Undated tasks**
- **GIVEN** a task has no assigned date.
- **WHEN** the user opens their planning views.
- **THEN** the task SHALL appear in the to-do list without being arbitrarily assigned to a calendar day.

### FR-11: Safe synchronization and user control

**Happy path — Explicit confirmation**
- **GIVEN** a scan produces five proposed changes.
- **WHEN** the user reviews and edits suggestions without confirming them.
- **THEN** Mixi SHALL NOT write any changes to Google Calendar or Google Tasks.
- **AND** all proposed changes SHALL remain editable until confirmation.

**Failure path — Abandoned scan review**
- **GIVEN** the user has reviewed and edited several suggestions.
- **WHEN** they exit the review without confirming.
- **THEN** Mixi SHALL NOT modify any existing digital entries or create new ones.
- **AND** pending paper-sync reminders SHALL remain unchanged.

**Failure path — Discarding an incorrectly detected update**
- **GIVEN** Mixi incorrectly interprets a handwritten entry as an update to an existing appointment.
- **WHEN** the user discards that suggestion and confirms the remaining changes.
- **THEN** Mixi SHALL preserve the original appointment without modification.

**Edge case — Repeated scans**
- **GIVEN** a planner page has already been successfully synchronized.
- **WHEN** the user scans the same unchanged page multiple times.
- **THEN** Mixi SHALL NOT create duplicate tasks or appointments.

**Edge case — Unresolved exceptions during batch confirmation**
- **GIVEN** a scan contains ready changes, a missing appointment, an uncertain match and a conflicting appointment.
- **WHEN** the user confirms all ready changes.
- **THEN** Mixi SHALL synchronize only the ready changes.
- **AND** Mixi SHALL NOT delete, overwrite, merge or otherwise modify unresolved entries.

**Edge case — Digital changes during scan review**
- **GIVEN** the user is reviewing a proposed appointment update.
- **WHEN** someone modifies that appointment in Google Calendar before the user confirms the scan.
- **THEN** Mixi SHALL detect the intervening change and flag it for individual conflict resolution.
- **AND** Mixi SHALL NOT silently overwrite the newer digital information.

### FR-12: Google Tasks time-sync limitations

**Happy path — Task with a due date**
- **GIVEN** the user confirms a task “Fazer compras até sexta-feira.”
- **WHEN** Mixi synchronizes it with Google Tasks.
- **THEN** both applications SHALL display the same task title and due date.

**Happy path — Task with a specified time**
- **GIVEN** the user confirms “Entregar o trabalho sexta-feira às 17h.”
- **WHEN** Mixi synchronizes the task with Google Tasks.
- **THEN** Mixi SHALL preserve the specified time locally and synchronize the supported date information with Google Tasks.
- **AND** Mixi SHALL NOT suggest that Google Tasks has received the specified time.

**Failure path — External synchronization loses time information**
- **GIVEN** Mixi stores a task scheduled for Friday at 17:00.
- **WHEN** Google Tasks returns that task with only its date information.
- **THEN** Mixi SHALL NOT erase or overwrite the locally stored time.

**Edge case — No artificial appointments**
- **GIVEN** a task contains a specific time.
- **WHEN** Mixi synchronizes it.
- **THEN** Mixi SHALL NOT automatically create a Google Calendar appointment to compensate for Google Tasks’ limitations.

**Edge case — Undated tasks**
- **GIVEN** the user confirms a task without a date or time.
- **WHEN** Mixi synchronizes it.
- **THEN** the task SHALL remain undated in both applications.

### FR-13: Branded mascot visibility

**Happy path — First encounter**
- **GIVEN** a new user has never unlocked any accessories.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display its branded mascot in its default appearance.
- **AND** the mascot SHALL be visible without requiring any purchase or interaction.

**Happy path — Returning user**
- **GIVEN** the user has previously equipped accessories.
- **WHEN** they open the daily view.
- **THEN** Mixi SHALL display the mascot wearing their selected accessories.

**Failure path — Mascot artwork unavailable**
- **GIVEN** the mascot’s customized artwork fails to load.
- **WHEN** the user opens the daily view.
- **THEN** Mixi SHALL display a fallback appearance when available.
- **AND** the failure SHALL NOT prevent access to planning functionality.

**Edge case — Busy daily schedule**
- **GIVEN** the user has numerous appointments and tasks scheduled for today.
- **WHEN** they browse their daily schedule.
- **THEN** the mascot SHALL NOT obscure scheduling information, interactive controls or important notifications.

**Edge case — Empty daily schedule**
- **GIVEN** the user has no appointments or tasks scheduled.
- **WHEN** they open the daily view.
- **THEN** the mascot SHALL remain visible.

### FR-14: Equip and remove owned accessories

**Happy path — Equip an accessory**
- **GIVEN** the user owns a hat.
- **WHEN** they equip it.
- **THEN** the mascot SHALL wear it in the daily view without spending additional credits.

**Happy path — Remove an accessory**
- **GIVEN** the mascot wears a hat and scarf.
- **WHEN** the user removes the hat.
- **THEN** the scarf SHALL remain equipped.
- **AND** the hat SHALL remain available for reuse.

**Edge case — Remove all accessories**
- **GIVEN** the mascot wears one accessory.
- **WHEN** the user removes it.
- **THEN** the mascot SHALL return to its default appearance.

**Failure path — Unowned accessory**
- **GIVEN** the user previews a locked accessory.
- **WHEN** they leave without unlocking it.
- **THEN** their equipped outfit and credit balance SHALL remain unchanged.

**Edge case — Replacing accessories of the same type**
- **GIVEN** the mascot already wears a hat.
- **WHEN** the user equips another owned hat.
- **THEN** the new hat SHALL replace the previous one.
- **AND** both hats SHALL remain owned.

### FR-15: Restore the last equipped outfit

**Happy path — Persistent customization**
- **GIVEN** the user equips a hat and scarf.
- **WHEN** they close and reopen Mixi.
- **THEN** the mascot SHALL appear wearing both accessories without further action.

**Happy path — Most recent outfit**
- **GIVEN** the user replaces a red hat with a blue one and removes the scarf.
- **WHEN** they reopen Mixi.
- **THEN** the mascot SHALL wear only the blue hat.

**Edge case — Intentionally empty outfit**
- **GIVEN** the user removes all accessories.
- **WHEN** they reopen Mixi.
- **THEN** the mascot SHALL retain its default appearance.
- **AND** previously owned accessories SHALL remain in the collection.

**Failure path — Temporarily unavailable artwork**
- **GIVEN** an equipped accessory fails to load when Mixi opens.
- **WHEN** the user reopens Mixi after the artwork becomes available.
- **THEN** the accessory SHALL reappear without requiring the user to equip it again.

### FR-16: Unrestricted access to core planning features

**Happy path — Zero credits**
- **GIVEN** a new user has zero credits and has never interacted with the mascot.
- **WHEN** they use any planning functionality covered by FR-01–FR-12.
- **THEN** all planning features SHALL remain available without requiring mascot interaction, advertisements or credit spending.

**Happy path — Uninterrupted scan confirmation**
- **GIVEN** a scan contains ready changes.
- **WHEN** the user taps “Confirmar”.
- **THEN** Mixi SHALL begin synchronization without an intervening reward prompt, advertisement or purchase screen.

**Edge case — Abandoned advertisement or purchase**
- **GIVEN** the user closes a rewarded advertisement prematurely or cancels a purchase.
- **WHEN** they return to planning.
- **THEN** they SHALL be able to save quick notes and configure reminders without completing either action.

**Failure path — Monetization services unavailable**
- **GIVEN** advertising or accessory store services are unavailable, but Google synchronization is operational.
- **WHEN** the user completes a task.
- **THEN** Mixi SHALL synchronize its completion without waiting for monetization services to recover.

### FR-17: Available credit balance

Credit amounts in the FR-17 scenarios are illustrative test examples only.

**Happy path — Balance visibility**
- **GIVEN** the user has 120 available credits.
- **WHEN** they preview an accessory costing 80 credits.
- **THEN** Mixi SHALL display their 120-credit balance alongside the 80-credit price before confirmation.

**Edge case — Zero balance**
- **GIVEN** the user has zero available credits.
- **WHEN** they preview a locked accessory.
- **THEN** Mixi SHALL explicitly display “0 créditos” as the balance.

**Edge case — Pending rewards**
- **GIVEN** the user has 120 available credits and a pending 20-credit reward.
- **WHEN** they preview an accessory.
- **THEN** Mixi SHALL display 120 available credits until the reward is confirmed.
- **AND** subsequent previews SHALL display 140 credits after confirmation, assuming no other transactions.

**Failure path — Balance unavailable**
- **GIVEN** Mixi cannot verify the current credit balance.
- **WHEN** the user previews a locked accessory.
- **THEN** Mixi SHALL indicate that the balance is unavailable and prevent spending until verification succeeds.

### FR-18: Activity rewards and earning limits

Approved v1 rules. Each activity earns 5 credits once per local calendar day, up to 10 total from planning. Both reset at local midnight. Ad rewards and purchases are separate.

- Confirm a scan that adds or updates at least one appointment or task, including a task completion. Unchanged rescans do not qualify.
- Confirm a pending quick note as “Já anotei no papel” manually or through scan review. A single scan satisfying both rules can earn both rewards.

**Happy path — Reward transparency**
- **GIVEN** the user has earned no credits today.
- **WHEN** they open the earning rules before participating.
- **THEN** Mixi SHALL display eligible activities, reward amounts, daily limits and reset times.

**Happy path — Partial progress**
- **GIVEN** the user has earned today’s scan reward.
- **WHEN** they check their progress.
- **THEN** Mixi SHALL show the scan reward as earned and the paper reminder reward as still available if unclaimed.

**Edge case — Daily limit reached**
- **GIVEN** the user has earned both daily rewards.
- **WHEN** they check their progress.
- **THEN** Mixi SHALL display 10 of 10 planning credits earned and the next reset time.
- **AND** normal planning functionality SHALL remain available.

**Failure path — Reward status unavailable**
- **GIVEN** Mixi cannot verify reward progress.
- **WHEN** the user checks the earning rules.
- **THEN** Mixi SHALL indicate that progress is unavailable without promising unverified rewards.

### FR-19: Award credits exactly once per eligible activity

**Happy path — Both rewards in one scan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user confirms a scan that updates a task and marks a pending quick note as written down.
- **THEN** Mixi SHALL add exactly 10 credits.

**Happy path — Multiple entries**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user manually marks two pending notes as written down and later confirms a scan adding three appointments.
- **THEN** Mixi SHALL award 5 credits for the first note and 5 for the scan, totaling 10.

**Edge case — Unchanged rescan**
- **GIVEN** neither daily reward has been earned today.
- **WHEN** the user rescans an unchanged page with no new paper matches.
- **THEN** Mixi SHALL award zero credits and leave both rewards available.

**Failure path — Synchronization retry**
- **GIVEN** a rewarded scan is retried after a synchronization interruption.
- **WHEN** the retry succeeds.
- **THEN** Mixi SHALL NOT award duplicate credits, even if the retry occurs after local midnight.

**Edge case — Daily reset**
- **GIVEN** both rewards were earned yesterday.
- **WHEN** the user confirms a new qualifying scan after local midnight with no paper matches.
- **THEN** Mixi SHALL award 5 credits and leave the new day’s paper reward available.

### FR-20: Optional rewarded advertisements

The 3-credit offer is an illustrative test example. The actual reward amount and any daily advertisement limit remain open.

**Happy path — Transparent reward offer**
- **GIVEN** an available advertisement offer worth 3 credits.
- **WHEN** the user views the earning options.
- **THEN** Mixi SHALL show that completing one ad earns 3 credits before playback.
- **AND** the advertisement SHALL begin only after the user chooses “Assistir ao anúncio”.

**Edge case — Declining an advertisement**
- **GIVEN** the user is presented with a rewarded advertisement offer.
- **WHEN** they dismiss it and return to the previous screen.
- **THEN** Mixi SHALL NOT start an ad or change their balance.

**Edge case — Changed reward amount**
- **GIVEN** the offer changes from 3 to 2 credits before playback.
- **WHEN** the original terms can no longer be honored.
- **THEN** Mixi SHALL display the revised amount and require a fresh opt-in before playback.

**Failure path — Advertisement unavailable**
- **GIVEN** the user chooses to watch an advertisement.
- **WHEN** it fails to load.
- **THEN** Mixi SHALL communicate its unavailability and allow the user to return to planning.
- **AND** Mixi SHALL NOT start playback later without a new opt-in.

### FR-21: Award advertisement credits exactly once

The following examples use a starting balance of 10 credits, an accepted offer of 3 credits and no other transactions. These amounts are illustrative.

**Happy path — Successful advertisement completion**
- **GIVEN** the user has already earned both daily planning rewards.
- **WHEN** they complete an advertisement offering 3 credits and completion is confirmed.
- **THEN** Mixi SHALL increase their available balance from 10 to 13 credits independently of the planning cap.

**Edge case — Reward changes during playback**
- **GIVEN** the user starts the advertisement at the accepted 3-credit rate.
- **WHEN** the rate for new offers decreases to 2 credits during playback and completion is confirmed.
- **THEN** Mixi SHALL award the original 3 credits.

**Failure path — Duplicate completion confirmation**
- **GIVEN** the same advertisement completion has already been confirmed.
- **WHEN** Mixi receives a second confirmation for that completion.
- **THEN** the available balance SHALL remain at 13 credits.

**Failure path — Interrupted reward delivery**
- **GIVEN** the user finishes watching an advertisement and closes Mixi before confirmation.
- **WHEN** they reopen Mixi.
- **THEN** the available balance SHALL remain at 10 while confirmation is pending and rise to 13 once confirmed without another viewing.

### FR-22: Review credit purchases before authorization

Quantities and prices are illustrative. No package sizes or prices have been approved.

**Happy path — Transparent pricing**
- **GIVEN** a package of 100 credits for R$ 4,99.
- **WHEN** the user selects it.
- **THEN** Mixi SHALL show 100 credits and the total price of R$ 4,99 together before authorization.
- **AND** selecting the package alone SHALL NOT authorize payment.

**Happy path — Changing packages**
- **GIVEN** the user initially selects 100 credits.
- **WHEN** they switch to 250 credits for R$ 9,99.
- **THEN** both the displayed quantity and total price SHALL reflect the new selection.

**Edge case — Price changes before payment**
- **GIVEN** the original price is no longer available.
- **WHEN** the user attempts to proceed.
- **THEN** Mixi SHALL show the revised terms and require explicit approval before proceeding.

**Failure path — Pricing unavailable**
- **GIVEN** Mixi cannot verify the current price or currency.
- **WHEN** the user selects the credit package.
- **THEN** Mixi SHALL explain that pricing is unavailable and prevent authorization until the terms can be displayed.

### FR-23: Grant purchased credits exactly once

Each scenario assumes an initial balance of 20 credits and an illustrative package of 100 credits. No other balance changes occur.

**Happy path — Successful purchase**
- **GIVEN** the user purchases 100 credits.
- **WHEN** payment is confirmed.
- **THEN** Mixi SHALL increase the available balance to 120 credits.

**Failure path — Duplicate payment confirmation**
- **GIVEN** the purchase has already been credited.
- **WHEN** Mixi receives another confirmation for the same transaction.
- **THEN** the available balance SHALL remain at 120 credits.

**Failure path — Interrupted purchase**
- **GIVEN** Mixi closes after payment authorization but before credit delivery.
- **WHEN** the user reopens Mixi and the purchase is confirmed.
- **THEN** Mixi SHALL restore the transaction and bring the available balance to 120 credits without requiring another purchase.

**Edge case — Multiple legitimate purchases**
- **GIVEN** the user intentionally purchases the same package twice.
- **WHEN** both distinct purchases are confirmed.
- **THEN** Mixi SHALL grant 100 credits for each transaction, bringing the available balance to 220 credits.

### FR-24: No credits for invalid purchases or incomplete ads

Each scenario starts with an illustrative balance of 20 credits. No other balance changes occur.

**Happy path — Purchase canceled before authorization**
- **GIVEN** the user starts a credit purchase.
- **WHEN** they cancel or leave before authorizing payment.
- **THEN** Mixi SHALL NOT grant credits and the available balance SHALL remain at 20 credits.

**Failure path — Payment declined or confirmation failed**
- **GIVEN** the user authorizes a credit purchase.
- **WHEN** payment is declined or confirmation fails.
- **THEN** Mixi SHALL NOT grant credits for that purchase and the available balance SHALL remain at 20 credits.

**Edge case — Interrupted purchase still pending confirmation**
- **GIVEN** a purchase is interrupted after payment authorization.
- **WHEN** the user reopens Mixi while confirmation is still pending.
- **THEN** Mixi SHALL NOT grant credits and the available balance SHALL remain at 20 credits.

**Happy path — Rewarded ad skipped or closed early**
- **GIVEN** a rewarded ad is playing.
- **WHEN** the user skips or closes it before completion.
- **THEN** Mixi SHALL NOT grant any credits and the available balance SHALL remain at 20 credits.

**Failure path — Rewarded ad fails or is interrupted**
- **GIVEN** a rewarded ad fails or is interrupted before completion.
- **WHEN** the user returns to Mixi without completing the ad.
- **THEN** Mixi SHALL NOT grant any credits and the available balance SHALL remain at 20 credits.

### FR-25: Ad privacy boundary

**Happy path — Ad offer loading and request isolation**
- **GIVEN** the user has planner photos, notes, appointments and tasks in Mixi.
- **WHEN** Mixi loads a rewarded ad offer or sends an ad request after the user chooses “Assistir ao anúncio”.
- **THEN** any communication with an advertising provider SHALL NOT include planner photos, note contents, appointments, tasks, or any titles, dates, counts, reminders or targeting signals derived from them.

**Happy path — Completion and verification isolation**
- **GIVEN** the user completes a rewarded ad.
- **WHEN** Mixi exchanges completion or reward-verification information with an advertising provider.
- **THEN** that exchange SHALL NOT include planner photos, note contents, appointments, tasks or data derived from them.

**Failure path — Error and diagnostic isolation**
- **GIVEN** a rewarded ad fails to load, play or confirm.
- **WHEN** any error or diagnostic information is sent to an advertising provider.
- **THEN** that information SHALL NOT include planner photos, note contents, appointments, tasks or data derived from them.

**Edge case — Unconfirmed scans and cross-session isolation**
- **GIVEN** the user photographs a planner page (including an unreadable, discarded or unconfirmed scan) or drafts and saves a quick note.
- **WHEN** they view an ad offer or opt into a rewarded ad in the same or a later session.
- **THEN** Mixi SHALL NOT share those photos, note contents, appointments, tasks or data derived from them with advertising providers.

**Edge case — Planning without ad opt-in or after ad dismissal**
- **GIVEN** the user never opts into a rewarded ad or returns to planning after an offer is dismissed or an ad fails.
- **WHEN** they photograph a planner page, edit appointments or tasks, or save a quick note.
- **THEN** Mixi SHALL NOT send planner photos, note contents, appointments, tasks or data derived from them to any advertising provider.

### FR-26: Accessory preview

Credit prices in the FR-26 scenarios are illustrative; no accessory prices have been approved.

**Happy path — Preview a locked accessory**
- **GIVEN** a locked hat costing 80 credits.
- **WHEN** the user previews it in the collection.
- **THEN** Mixi SHALL show the mascot wearing the hat with the 80-credit price visible alongside the preview.

**Happy path — Preview an owned accessory**
- **GIVEN** the user owns a scarf.
- **WHEN** they preview it in the collection.
- **THEN** Mixi SHALL show the mascot wearing the scarf and indicate alongside the preview that it is owned without showing an unlock price.

**Edge case — Switch between accessories during preview**
- **GIVEN** the user is previewing a locked hat costing 80 credits.
- **WHEN** they select an owned scarf to preview instead.
- **THEN** both the mascot preview and the status alongside it SHALL update to show the scarf as owned.

**Edge case — Exit preview without equipping**
- **GIVEN** the mascot wears a red hat.
- **WHEN** the user previews an owned blue hat and leaves without equipping it.
- **THEN** the red hat SHALL remain equipped and the available balance SHALL remain unchanged.

**Failure path — Price unavailable during preview**
- **GIVEN** Mixi cannot verify the current price of a locked accessory.
- **WHEN** the user previews it.
- **THEN** Mixi SHALL show the accessory on the mascot, indicate that its price is unavailable and prevent unlocking until verification succeeds.

**Failure path — Preview artwork fails to load**
- **GIVEN** an accessory’s artwork fails to load.
- **WHEN** the user selects it for preview.
- **THEN** Mixi SHALL indicate that the preview is unavailable, show its credit price or ownership status when available and SHALL NOT show another accessory in its place.

### FR-27: Atomic accessory unlock

Credit balances and accessory prices are illustrative; no accessory prices have been approved. No other balance changes occur.

**Happy path — Unlock an affordable accessory**
- **GIVEN** the user has 20 credits and previews a locked hat priced at 8 credits.
- **WHEN** they confirm the unlock.
- **THEN** Mixi SHALL add the hat to their collection as an owned accessory and reduce the available balance to 12 credits in one transaction.

**Edge case — Unlock with exact balance**
- **GIVEN** the user has 8 credits and previews a locked scarf priced at 8 credits.
- **WHEN** they confirm the unlock.
- **THEN** Mixi SHALL grant ownership of the scarf and reduce the available balance to 0 credits in one transaction.

**Failure path — Transaction fails or cannot be verified**
- **GIVEN** the user has 20 credits and confirms the unlock of a locked hat priced at 8 credits.
- **WHEN** the transaction fails or cannot be verified.
- **THEN** Mixi SHALL report that the unlock failed, the hat SHALL remain locked and the available balance SHALL remain at 20 credits.

**Failure path — App closes mid-transaction**
- **GIVEN** the user has 20 credits and confirms the unlock of a locked hat priced at 8 credits.
- **WHEN** Mixi closes during the transaction and the user reopens it.
- **THEN** Mixi SHALL recover with either an owned hat and 12 credits or a locked hat and 20 credits.

**Edge case — Price changes before confirmation**
- **GIVEN** the user has 20 credits and previews a locked hat priced at 8 credits.
- **WHEN** the price changes to 10 credits before confirmation and the user attempts to confirm while the 8-credit price is no longer available.
- **THEN** Mixi SHALL NOT grant ownership or deduct credits, SHALL show the revised 10-credit price and SHALL require explicit confirmation before completing the unlock.

### FR-28: Owned accessory protection

Credit amounts and accessory prices are illustrative; no accessory prices have been approved. No other balance changes occur.

**Happy path — Rapid double-tap on unlock**
- **GIVEN** the user has 100 credits and previews a locked hat costing 30 credits.
- **WHEN** they tap to confirm the unlock twice in quick succession.
- **THEN** Mixi SHALL grant ownership of the hat and deduct 30 credits only once, leaving an available balance of 70 credits.

**Failure path — Retry after dropped confirmation**
- **GIVEN** an unlock of a 30-credit hat succeeded and reduced the available balance from 100 to 70 credits, but the connection dropped before the user saw confirmation.
- **WHEN** they retry the unlock immediately or after reopening Mixi.
- **THEN** Mixi SHALL show the hat as owned and SHALL NOT deduct credits again, leaving the available balance at 70 credits.

**Edge case — Re-submitted unlock from stale screen or after price change**
- **GIVEN** the user already owns a 30-credit hat (whether equipped or unequipped) and has 70 credits.
- **WHEN** an unlock for that hat is submitted again from a stale screen or after its price changes.
- **THEN** Mixi SHALL NOT deduct any credits, SHALL leave the available balance at 70 credits and SHALL keep the hat owned.

**Edge case — Retry owned accessory with balance below its price**
- **GIVEN** the user already owns a 30-credit hat and now has 10 available credits.
- **WHEN** they retry or submit an unlock for that hat again.
- **THEN** Mixi SHALL recognize the hat as owned, SHALL NOT report an insufficient-balance shortfall and SHALL leave the available balance at 10 credits.

### FR-29: Insufficient balance handling

Credit amounts and accessory prices are illustrative; no accessory prices have been approved. No other balance changes occur.

**Happy path — Show shortfall and block unlock**
- **GIVEN** 50 available credits.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 30 more credits are needed, prevent the unlock, leave the available balance at 50 credits and keep the accessory locked.

**Edge case — Zero available credits**
- **GIVEN** zero available credits.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 80 more credits are needed, prevent the unlock, leave the available balance at 0 credits and keep the accessory locked.

**Edge case — Pending unconfirmed rewards excluded**
- **GIVEN** 50 available credits and a pending 40-credit reward.
- **WHEN** the user previews or attempts to unlock a locked accessory costing 80 credits.
- **THEN** Mixi SHALL show that 30 more credits are needed, prevent the unlock, leave the available balance at 50 credits and keep the accessory locked.

**Edge case — Balance drops below price before confirmation**
- **GIVEN** the user previews a locked accessory costing 80 credits with 100 available credits.
- **WHEN** the available balance falls to 79 credits before confirmation and the user confirms.
- **THEN** Mixi SHALL show that 1 more credit is needed, leave the available balance at 79 credits and keep the accessory locked.

**Edge case — Price increases above balance before confirmation**
- **GIVEN** the user previews a locked accessory costing 80 credits with 100 available credits.
- **WHEN** the accessory price increases to 110 credits before confirmation and the user attempts to confirm.
- **THEN** Mixi SHALL NOT complete the unlock, SHALL show the revised 110-credit price and that 10 more credits are needed, leave the available balance at 100 credits and keep the accessory locked.

**Failure path — Balance unavailable at confirmation**
- **GIVEN** the available balance covered the accessory price at preview.
- **WHEN** Mixi cannot verify the current balance at confirmation.
- **THEN** Mixi SHALL indicate that the balance is unavailable and SHALL NOT show an unverified shortfall, deduct credits or grant ownership.

### FR-30: Persistent accessory collection

**Happy path — Browse equipped and unequipped owned accessories after reopening**
- **GIVEN** the user unlocks a hat and scarf and equips only the hat.
- **WHEN** they close and reopen Mixi and browse their collection.
- **THEN** both the hat and scarf SHALL appear as owned without requiring another unlock.

**Edge case — Previewed locked item excluded from owned collection**
- **GIVEN** the user owns a hat and previews a locked scarf without unlocking it.
- **WHEN** they close and reopen Mixi and browse their collection.
- **THEN** Mixi SHALL show the hat as owned and SHALL NOT list the scarf as owned.

**Edge case — Empty collection state**
- **GIVEN** the user has not unlocked any accessories.
- **WHEN** they reopen Mixi and browse their collection.
- **THEN** Mixi SHALL show an empty collection state and SHALL NOT list locked accessories as owned.

**Failure path — Artwork fails to load for one owned item**
- **GIVEN** the user owns a hat and scarf and the hat’s artwork temporarily fails to load.
- **WHEN** they reopen Mixi and browse their collection.
- **THEN** the hat SHALL remain identifiable as owned and the scarf SHALL remain available to browse.

**Failure path — Accessory store temporarily unavailable**
- **GIVEN** the user owns a hat and scarf and the accessory store is temporarily unavailable when they reopen Mixi.
- **WHEN** they browse their collection.
- **THEN** Mixi SHALL NOT show the hat or scarf as unowned while the store is unavailable, and both accessories SHALL appear as owned once the store becomes available without requiring another unlock.

## 6. Constraints

### In Scope

- **Brazilian Portuguese launch (FR-01–FR-30).** Use pt-BR for Mixi-owned content, including accessibility text, consent, validation, recovery, local notifications, catalog and purchase review. Interpret Brazilian Portuguese handwriting, text and transcribed speech. Use day/month/year, 24-hour times and Brazilian number formatting. Preserve names, accents and free text, including entries in other languages. Keep account timezone, date-only task semantics and verified store currency independent of language. See the [working register](../../functional-requirements.md#first-release-in-brazil) for the status of supplemental checks.

- Planner scanning and diff-only editable review (FR-01–FR-03): photograph daily/weekly planner pages, display only detected changes, allow correcting, reclassifying, or discarding any suggestion before syncing, and confirm ready changes in one tap.
- Exception and conflict safety (FR-04–FR-06, FR-11): individual review for missing appointments, uncertain matches (including pending quick-note matches), and side-by-side conflicts with Google Calendar, plus detection of intervening calendar edits before writing.
- Google integration and planning views (FR-03, FR-07, FR-10, FR-12): Google Calendar for appointments with configurable default and per-appointment reminders, Google Tasks for tasks with bidirectional completion, daily and weekly calendars plus a to-do list, retry preservation for failed syncs, and local preservation of task times unsupported by Google Tasks.
- Quick capture and paper-sync reminders (FR-08–FR-09): natural-language text and voice capture with editable review, one daily paper-sync reminder at a user-chosen time when notes are pending, per-note reminder overrides, and manual or scan-confirmed “Já anotei no papel” clearing.
- Branded mascot and customizable accessories (FR-13–FR-16, FR-26–FR-30): default mascot in the daily view, previewing locked and owned accessories with credit price or ownership status visible, atomic credit unlocks without duplicate charges, shortfall display, equipping and removing owned accessories, and persistent outfit and collection across restarts.
- Credit economy (FR-17–FR-25): visible available balance, transparent daily planning rewards (5 credits per qualifying scan and 5 credits per confirmed paper transcription, capped at 10 credits per local calendar day resetting at local midnight), opt-in rewarded ads, upfront purchase review, idempotent credit delivery, and strict ad-privacy isolation.

### Out of Scope

- 3D digital journal and Journal Tour video export — deferred creative and marketing release so the daily planning routine is validated first.
- Scrapbooking and reusable scan cuttings — deferred creative release.
- Custom theme editor and saved themes (Stories 14–15, FR-31–FR-40) — deferred as lowest priority beyond v1; only clean visual separation is considered during initial design.
- Additional calendar or task providers beyond Google — focus v1 on reliable rescan and conflict handling with one provider.
- Multi-calendar / multi-task-list selection and full offline capture (Story 10) — deferred beyond v1.
- One-step undo after batch synchronization (Story 6) — deferred beyond v1.
- Automatic private journal-content filtering on mixed pages (Story 7) — deferred beyond v1.
- Paper reminders for phone reschedules and reminder snoozing (Story 8) — deferred beyond v1.
- Time-specific task notifications in Mixi (Story 9) — deferred beyond v1; v1 preserves local task times without scheduling task-time alerts.
- AI model selection, training, and API vs. on-device quantization — implementation choice excluded from requirements and deferred to the design stage.
- Exact rewarded ad credit amount, daily ad cap, credit pack sizes and prices, accessory credit prices, and cross-device ownership recovery policy — open product and launch decisions outside this requirements spec.

### Prohibitions

- SHALL NOT sync unconfirmed scan changes, prevent users from editing or discarding parsed suggestions, or create duplicates on unchanged rescans — protects user control and calendar trust.
- SHALL NOT delete missing appointments, overwrite unresolved conflicts, or silently overwrite intervening Google Calendar edits during batch confirmation — prevents accidental data loss from cropped scans or concurrent digital edits.
- SHALL NOT invent missing dates or deadlines, mark notes as written down without confirmation, or claim synchronization succeeded when an operation failed — preserves accuracy and user confidence.
- SHALL NOT read or write scheduled task times through Google Tasks or automatically create Google Calendar appointments to compensate for Google Tasks’ date-only API — respects external API boundaries without polluting calendars.
- SHALL NOT gate or interrupt any core planning flow (FR-01–FR-12) behind mascot interaction, advertisements, credit spending, or unavailable monetization services — ensures core utility remains frictionless and dependable.
- SHALL NOT grant credits for canceled, declined, or unconfirmed purchases or incomplete or skipped ads, nor double-award activity, ad, or purchase credits on retries — preserves credit ledger integrity.
- SHALL NOT double-charge for an owned accessory, leave an unlock half-applied (credits deducted without ownership or ownership granted without deduction), or allow unlocking or purchasing when balance or price cannot be verified — protects user balances and ownership consistency.
- SHALL NOT start an advertisement without explicit opt-in or authorize payment without displaying current quantity, total price, and currency first — prevents dark patterns and accidental charges.
- SHALL NOT share planner photos, note contents, appointments, tasks, or any metadata or targeting signals derived from them with advertising providers (FR-25) — protects personal journal privacy.
- SHALL NOT retain original planner photos beyond scan processing and review without explicit user consent, nor send journal images to external processing services without clearly informing the user and obtaining consent — minimizes sensitive data exposure while allowing cloud or on-device designs.
- SHALL NOT use user journal content for AI model training without explicit opt-in — protects personal and private journal entries.
- SHALL NOT expose journal content, user credentials, payment details, or authentication tokens in application logs or diagnostic payloads — prevents sensitive information leaks.

### Testing Approach

- Full TDD — write failing tests first across all v1 requirements (FR-01–FR-30) and integrations, then implement to pass.
