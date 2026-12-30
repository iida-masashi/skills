---
name: bulk_edit_safety
description: Vaultの一括編集・分類移動・削除・長い判断リストの実行安全。範囲証明、バックアップ、完全性プリフライト、順次実行、進捗報告、残件の由来と内訳明示を行うときに使う。
---
# Vault batches, bulk edits and long decision lists

## Prevent hallucination before anything else

- Read and apply `../anti_hallucination/SKILL.md` before any research, specialist note, report or polish. A check can find zero fabrication and still carry high severity defects in attribution, counting, subject and source labelling.

- Bind every claim to a saved evidence MD passage one to one, state the evidence level in the source table, carry reservations over from canonical notes, never composite quotations, and run the severity-classified self-check before reporting, stating the limits of what was actually collated.

## Acknowledge delegated work in detail before you start

- Never answer a delegated, long or multi step instruction with a bare one line restatement of the instruction.

- State what you will do, target and scope with counts, step order and purpose, what you will not do such as pushing, installing or spending, how you will verify, and what the completion report will contain.

- Restate a chosen option or sequence in full, naming each step and its purpose, instead of referring back to it.

- Name each parallel task separately in the acknowledgement and in later updates, with its own scope and status, so a result for one task never reads as the result for another.

- State the concrete mechanism in the same acknowledgement when the user sets a standing rule or asks for recurrence prevention, naming what will change, where it is recorded, which check or scan enforces it and how its result is verified. Never answer such an instruction with a bare echo such as will do, will use it or will devise a way, which only makes the user ask how.

## Specialist notes, case lists and transcription detail

- Open `research-detail.md` before creating a specialist note, closing a case or adopter list, or transcribing and translating a source, and follow its usable note, exhaustion and order rules.

## Run heavy work sequentially and report progress with resources

- Run memory heavy work such as OCR, document conversion, image processing and large index builds one stream at a time by default. Start a second heavy stream only after checking free memory and CPU headroom, and stop or queue parallel streams at once when memory is nearly exhausted instead of letting every stream crawl.

- Sequence the queue explicitly in the acknowledgement, naming the order, the unit count for each item such as frames or pages, and which item starts only after the previous one finishes.

- Arrange a timed status check when you delegate work that may run past about 30 minutes, and report progress on long work without being asked, at each milestone and at a stated interval while it runs, giving done over total in the work unit, elapsed time, time since last activity, memory and CPU use, whether the process is actually advancing, and the cause when it is slow or stalled. A running label alone is not a progress report.

- Answer a progress, remaining work or is it still running question from a live check of the process and its output files, not from the delegate claim alone, and name every running, queued, stopped and finished item separately so the user never has to ask again to learn which is which.

## Prove the scope before a bulk edit

- Run the script in dry-run or preview mode first and read the list of files it will touch.

- Compare that list against the intended scope file by file and stop when any file falls outside it.

- Run the edit on one file first and read the diff before you let it touch the rest.

- Keep the scope definition in a file and pass it to the script rather than typing a range from memory, and record the command, the scope and the file count before you run it so a later check can repeat it.

## Back up before you change anything

- Copy each target file to a backup folder before the edit, list and count the copies, and confirm the folder is readable and its file count matches the target count. Never rely on a backup you have not listed and counted.

- Keep backups until the change is verified and published, then delete them in one pass.

## Re-read the live record before each decision

- Open the live note or record before you present an item from a compiled list.

- Treat the compiled list as a pointer only and trust the live file over the list when they disagree.

- Skip and note an item whose live record already shows the decision as done.

- Check a decision list against the recorded standing decisions before you present it and leave out every item the user has already settled, placed outside management or said not to re-raise, even when the underlying question is still technically open.

- Present a judgment list as a short overview numbered in impact order naming every item without truncation, then one decision card at a time with every option for that item together, starting with the first card and letting the user pick any number in any order.

- Execute the choice on each card at once, record it with its code label, and re-verify the live state of the next card before showing it and again when the user reverses a choice, because parallel work may already have resolved, changed or duplicated that item.

- Enumerate the pending set back with its count and item names before executing a terse instruction to do all of them, and keep a re-check guard on each item for one that already exists as the canonical note, is already corrected, or belongs outside the set.

## Sweep residuals before you close an item

- Search related notes, indexes and link targets for the old value after each correction.

- Fix filenames, link text and rank or status lines that still carry the old value.

- Record any leftover that needs a separate decision as its own item instead of leaving it unnamed.

- Run the mechanical checks again after the sweep and confirm zero residual before you move on.

## Judge each batch on its own evidence

- Re-search each batch item by item instead of judging a whole batch from one cross-search.

- Mark an item unjudged when its own sources were not opened.

- State which sources you opened for each item so a later reader can repeat the check.

- Check the rate limit and the credit or cost unit of an external API before a batch run, pace the calls below the limit from the first call, and estimate the total cost including per page charges for documents before you start.

## Run the completeness preflight before you call a batch done

- Check index and README registration for every new, moved and renamed note and re-measure every count you report after parallel work has finished.

- Check the public sync whitelist and the site builder ignore patterns together whenever a top level folder is new, renamed or changes public scope.

- Check aggregate tables against the items already recorded in other notes.

- Consolidate similar tables under one canonical table that the others reference, and keep one row per target.

- Check for duplicate notes, duplicate sections, duplicate evidence files, broken table rows, reused note numbering and the same indicator carrying different values in different notes, and resolve each against its primary source.

- Write re-investigation results as current conclusions in the note body and put the process, search scope and dated record only in the vault root `CHANGELOG_FactCheck.md`, never as a new dated section in the body.

- Grep every touched note body for dated and process headings before you call a batch done, covering patterns such as `追加確認結果`, `再確認`, `再調査`, `再探索結果`, `追跡調査記録`, `再検証記録`, `更新履歴`, `改訂履歴` and `改訂記録`, including frontmatter history fields.

- Scan note body prose as well as headings for process and meta expressions that narrate the editing work itself, such as wording about an earlier draft, an added investigation, a judgment round, a decision to keep or exclude an item, text left unchanged, or a definitive and exhaustive edition, and rewrite each hit as a current conclusion or move it to the changelog. Keep the history of the subject itself, such as an organisation chronology or an event sequence, in the body.

- Treat a user named example that still carries process prose after a zero residual claim as a pattern family the scan missed. Extract every expression of that family from the named note, re-scan the whole scope for that family, and report the pattern counts found, rewritten and deliberately kept before claiming zero again.

- Move the process text behind each history heading to `CHANGELOG_FactCheck.md`, retitle a section that is really a current fact table instead of deleting it, and verify that every wikilink, source URL, number and proper noun from the removed text still appears in the body or the changelog.

- Report the history heading and process prose pattern counts found, moved, rewritten, retitled and remaining with a named reason for each remainder.

- Check that new findings are reflected into the existing notes they change and that the reflection does not contradict what those notes already say.

- Check unresolved links, orphan notes and unlinked evidence, judging unlinked evidence by its content rather than its filename. Resolve aliases, frontmatter redirects, index entries and heading anchors before classifying a link as unresolved or creating a hub note, re-measure after that resolution, and label every link, alias and index count with the counter, counting method, scope and measurement time, reconciling the delta against the previous count.

- Link unlinked evidence only where the content clearly supports the claim it would back, and record a specific reason for each item you leave unlinked or delete.

- Verify that links resolve on the public site, not only inside the vault. A basename wikilink whose target exists in a subfolder can still resolve to a root URL and return 404 in public, so check the rendered href of changed and hub pages, especially links to moved notes and titles carrying emoji or other special characters, and count public 404 links separately from unresolved vault links.

- When the user reports broken public links in one page, scan the whole scope for the same link family and report how many pages and links share it, what was fixed, what remains and the concrete recurrence check now in place, instead of fixing only the named page.

- Scan public facing note bodies for internal production terms and system processing, such as the note taking tool, the site builder, vault, sync, index database and MCP wording, and remove or rewrite each hit as reader facing text. Keep such a term only where the tool or system is itself the subject of the note.

- Treat a naming suffix or label the user flags as unnecessary, such as an overview, summary, detail or each topic suffix on a note or folder name, as a family. Sweep the whole scope for every variant of that suffix family in the same batch, merge a hub or index note and a specialist note that cover the same subject instead of keeping a meaningless split, and report the counts found, renamed, merged and deliberately kept.

- Regenerate every generated artifact the batch invalidates, such as unconfirmed item dashboards, stub files and link health reports, in the same batch whenever notes are created, moved, renamed, deleted, split or consolidated, and verify that no reference to a deleted or old name remains in them.

- List in the completion report itself every part of the instruction you did not carry out as literally asked, deferred, or left in a prior placement, with the options for the remaining decision.

## Carry an instructed cleanup through to application

- Apply a terse cleanup instruction in the same turn instead of preparing a proposal and deferring it.

- Treat a draft, proposal or backup as unfinished work and never report it as the cleanup done.

- Apply the prepared replacement yourself and verify the live file when a delegate reports it cannot write the original.

- Diff a condensed replacement against the original for standing decisions, do not re-raise items and preferences before you apply it.

- Say plainly that the cleanup is not yet applied and name what would unblock it when application is genuinely blocked, and never rationalise leaving instructed work undone as fine to leave or safe to postpone.

## Show the decision material and explain it plainly

- Show the comparison table itself in the message that asks the user to choose, with what each option does, its good points, its bad points and uncertainty, its effort and cost, and your recommendation with the reason.

- Put the decision card in the same message that first reports items waiting on the user judgment, such as deletion candidates, merge or keep candidates and next step options after a release, instead of reporting them as judgment waiting and waiting for the user to ask for the card. One card at a time, with the overview table above it.

- Treat choice buttons as a supplement to that table, never a replacement, with identical labels. Before creating any card, check that every code label on it is defined with its contents and counts in the same visible message above it, copying the full table from a delegate handoff into the message first when that is the only place it exists.

- Relay a delegate ranked list or judgment list whole, with every rank and every judgment item the delegate returned, grouping only where the delegate itself grouped. Never truncate a ranked list to its top rows or a judgment list to its first item in the relay, and when length truly forces a cut, name the omitted range and count in the same message.

- Explain in plain words first what is happening, why it matters and what happens if nothing is done, then give the numbers and the technical mechanism. Relay a delegate analysis without compressing away the options, naming any option left out as rejected with its reason.

- Restate corrected options in full when an earlier set of options turns out to rest on a wrong premise, and mark the superseded labels as no longer valid, so the user cannot pick a label from the uncorrected set.

- Never refer to a table, analysis or explanation the user cannot see, since a delegate handoff, private note and internal report were never displayed in the chat. Check the messages actually shown before answering where something was displayed, and when it was not shown, or the user says an explanation is unclear, show the full material itself in that same reply instead of pointing to a time or place or repeating the failed summary.

- Define every internal term, folder name, file type and function name at its first use in a report or decision table in plain words, saying what it holds or does, whether it is still needed, and what happens if it is kept, deleted or changed, so the user never has to ask what a term in the report means before deciding.

- Explain every named package, library or tool in decision material in plain words in the same table, what it does, whether this project actually uses it in its current build or runtime, and what breaks if it is updated or removed, verified from imports, configuration and build paths rather than from its presence in a dependency list.

- Before removing a dependency, search the whole project for imports, configuration references and generated code that names it, remove or update every reference in the same change, and run the build or the closest local check before pushing.

## Report the result in detail the first time

- Give the detail in the first completion report instead of a conclusion only table, covering target and scope, counts with breakdown, what changed or was corrected, preflight checks with their numbers, verification and its result, every unresolved or residual item with its reason, and whether the batch is pushed and published or still local only. Preserve all of those fields when relaying a delegate report, including unconfirmed items, verification limits and residuals created while the batch ran, even when the headline result is success.

- Check every count label in the report against the state it names before you send it, so a pushed count is never headed unpushed and a merged count is never presented as published.

- Re-enumerate the remaining set after a long batch finishes and name anything edited while the batch was running as residual work, instead of reporting the set as it stood when the batch started.

- Name a residual set item by item in the first report when it is small enough to list, about ten items or fewer, and group a larger set by reason with a count for each reason and where the full list lives. Give every residual label its origin, the criterion that put items in the set, the breakdown by category, the reason each item was left and what would resolve it. Never report a bare residual count or label.

- Turn every promised later recheck into a scheduled check or watch in the same turn you promise it, naming when it will run and what it will verify. Never leave a recheck as an undated intention the user has to chase, and verify the current state of each residual again before listing it as work the user still has to do.

- Close every phase or batch report with the remaining work, the items waiting on the user judgment, and the items deliberately held or not to be done, each with its count and state even when the count is zero.

- Report the content of corrections, not only their counts by range or severity, naming each high severity correction with the note it touched and what the wording changed from and to, and grouping medium and low corrections by kind with examples.

- Name the evidence files saved in the report instead of giving only their count, and name every cited source that was not saved as evidence with the reason and what would obtain it.

- State the coverage tiers of a whole collection audit in the report, how many items the mechanical scan covered, how many were deep read, and what was not checked, and never let a whole collection headline imply every item was deep read when only a sample was.


## Alternatives for better results

- Work in small batches so a scope error touches few files before you catch it.

- Use the vault note verification method at `../vault-note-verification/` for fact checking vault notes, alongside this skill for execution safety.

- Use [Company deep research](../company-deep-research/SKILL.md) for the company research template, and this skill for batch discipline.

- Use [Push vault changes back safely](../vault_push_safety/SKILL.md) when the batch is pushed, for snapshot, publication and public URL checks.


## Detail files

- `numbers-and-deadlines.md` holds the figure, comparison, trial calculation and deadline checks. Open it before presenting any of those.

- `consolidation.md` holds the rules for merging duplicate skills, tools and documents without blurring generic and domain scope. Open it before any such merge.

- `research-detail.md` holds the usable specialist note rules, the case list exhaustion checks and the transcription, translation and summary order rules. Open it before creating a specialist note, closing a case list or transcribing a source.
