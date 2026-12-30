---
name: vault_push_safety
description: Vault変更のPush・PR・マージ・同期・デプロイ・公開URL確認を別状態として扱い、未Push・リモートのみ・バイナリ保持をリポジトリごとに実測して安全に反映するときに使う。
---
# Push vault changes back safely

## Applying this skill in Claude Code and other environments

- Do not push, open a pull request, merge or deploy unless the user's current instruction asks for it. An earlier push instruction covers that batch only.

- The connector push-files operation, approval cards, the classic PAT REST route and snapshot provenance files belong to the environment this skill was written in. Where they do not exist, use the repository and pull request tools of the current environment and skip those steps. Never obtain or ask for a token to get around a missing or refused approval.

## Enumerate every repository and destination first

- When the user says to push everything or names more than one destination, list every repository and destination in scope before you start and report each one separately at the end.

- Report per repository the unpushed text files, any binaries held back under the standing local only rule, remote only files that make the local copy stale, open pull requests and the latest workflow result, distinguishing a recovered failure from a current error.

- Complete the destinations you can reach and state plainly which named destination was not pushed when no configuration, remote or authentication exists for it, asking once what the target is, such as a repository host or a deployment, with its organisation, project and repository.

- Never describe a batch as pushed or published while any named destination remains unpushed or the work is still local only.

- When a batch adds or removes notes or changes a catalog or index count, enumerate every public surface that displays a derived count, breakdown or measured date before you ask for or start the push, including a top page or portal that lives in the public site repository outside the vault sync scope, and compare each displayed value with the live tree count.

- Include a stale derived display in the unpushed inventory as its own named destination or residual with the old and new values, so a push everything instruction can cover it in the same decision round instead of leaving it for a separate follow-up after the vault push completes.

## Freeze the push scope before you start

- Freeze the file set, counts and index values at a named cut off when the push starts, and treat batches that land after the cut off as named residuals for the next push instead of re-measuring them into the running push.

- Stop expanding a running push when parallel work keeps moving its counts or index, tell the user the elapsed time, the last activity and the moving target as the cause, and apply the freeze rather than waiting for every parallel batch to finish.

- Cancel or ignore superseded deployment runs only within the approval the user gave, and verify the latest main deployment instead of waiting on runs an earlier merge already replaced.

- When a parallel pull request merges during the send and moves main, rebase the frozen batch onto the new base and re-verify counts instead of forcing the old base; keep the remote newer version of any file the other side already updated and name the held-back local older versions as residuals (2026-12-31: religion PR #98 merged mid-send, awa local older versions of PR #65 files were kept remote).
- A merged branch that is already auto-deleted returns 422 "Reference does not exist" on deletion; verify the branch list shows main only instead of treating the 422 as a failure. Unmerged dependabot branches are out of scope and are not deleted.

## Time every stage and report it unasked

- Start the clock when the push work begins and record the time each stage completes, covering the inventory and audit, the named scope freeze, push, pull request creation, checks, merge, sync, deployment and public URL verification.

- Report the stage times and the total elapsed time in the first completion report for every repository, separating the deployment duration itself from the whole push, without waiting for the user to ask how long it took.

- Keep the stage times in the completion report, named by repository and pull request, so a later question about the previous deployment is answered from those recorded times and never reconstructed from memory.

## Match new blob count against API quota before a large push

- Before sending a large push, count the new blobs the push will create and compare that count with the remaining API quota, instead of discovering the shortfall midway through the send. On 2026-12-30 the push target was 9,637 text files needing 9,636 new blobs against 4,996 remaining API calls, so the work had to be split into waves.

- When the quota is short, split the push into waves by repository and send each wave only after the quota resets or is confirmed sufficient for that wave (2026-12-30: awa plus skills first, then religion plus cpg after the reset). Keep each wave inside the scope the user approved, and report the wave split, the blob count and the quota figures in the completion report.

- When tree creation fails with a 422 timeout during a large push, do not restart the whole push or resend blobs already created. Resume from the failed stage, reusing the blobs and commits already created, and verify the resulting tree and pull request against the frozen scope before merging (2026-12-30 religion wave hit one 422 tree timeout and resumed).

- Record the blob count, the quota at send time and any wave split or resume in the stage times, so a later large push can be sized from measured figures instead of estimates.

## Check the snapshot against remote main first

- Read the snapshot provenance file beside the local vault copy and note the commit it was taken from.

- Read the remote repo metadata and compare the last push time and commit with the snapshot before you push anything back.

- Download a fresh snapshot when the remote has moved since the snapshot was taken and reapply your edits to the fresh copy.

- Treat a file that exists only on the remote as live work and never assume it is gone because your local copy lacks it.

- Check apparent deletions and local defects against the remote before you push and stop when the two disagree.

## Push targeted files only

- Push only the files inside the named scope and name each one in the push call.

- Keep each push small and under the size limit in the GitHub Git connector doc.

- Send a deletion only for a file you intentionally deleted and confirm the remote current version first.

- Never push a full local tree diff when the snapshot may be stale.

- Treat a push instruction that names one batch as a scope boundary for that batch only, even when parallel batches in the same repository are also unpushed, and name the excluded batches and their files as residuals in the acknowledgement and the completion report.

- Build the pushed version of a shared file such as a changelog, index or README from the remote current version plus only the named batch entries or registration lines, never by uploading the local shared file whole when it also carries entries from excluded batches.

- Verify the shared file mechanically before pushing, confirming each named entry or line is present, each excluded entry or line is absent, and the entry count and byte difference match the named batch alone.

- Preserve the excluded entries in the local shared file after the push instead of overwriting it with the pushed version, and confirm the remaining local to remote difference on that file is exactly the excluded entries, named as residual work for their own batch.

## Check recorded constraints before a bulk Git operation

- Read the workspace operating notes and the Limits section of the GitHub Git connector doc before you propose a bulk move or a branch operation.

- Follow the constraint as currently recorded in the operating notes where they and an older connector doc disagree, since token permissions change and a stale limit sends the work down a blocked or needlessly indirect route.

- Let the GitHub connector push-files operation create the topic branch itself when that is the route in use, and do not spend effort deleting merged branches unless the user asks for that cleanup.

- Stop and replan when a recorded constraint rules out the method you chose instead of trying the blocked call.

- Record the constraint you checked and the method you chose so a later reader can repeat the check.

## Recover an expired approval card

- Use the classic PAT REST route for pull request creation and merging when the user has already approved that push, since that route does not depend on an approval card that expires.

- Never use that route to bypass a push approval the user has not yet given, because the approval boundary is the push itself and not the card.

- Tell the user the branch name and commit when pull request creation stalls on an expired approval card and no approved alternative route is available.

- Ask the user to say 'PRを作成して' in conversation only when the classic REST route is unavailable, instead of retrying the automatic notification flow.

- Wait for the user to say the phrase and then create the pull request in that conversation.

- Describe a routine as automatic only for the steps its route actually completes without a card, and verify the merge landed before reporting it done.

- Verify the pull request check after merging and report its result with the pull request number.

## Prove publication, not just merge

- Check the public sync whitelist and the site builder ignore patterns together whenever a folder enters or leaves the public scope, because a folder the sync copies but the builder ignores is never turned into pages and its public URL returns 404 while every workflow looks green.

- Open the actual public URL of a changed or newly public page after deployment and confirm it serves the new content, instead of treating a merged pull request or a successful sync workflow as proof of publication.

- Count the builder input files before and after a change that widens the public scope, and when the count grows by a large multiple check the builder heap, concurrency and build time and trial build or present the capacity options before merging, since a first full build that runs out of memory leaves the public site on the previous deployment.

- Check the repository visibility and the actual runner memory and CPU from the provider specification before you propose heap, concurrency or swap settings, and never size a heap above the physical memory the runner has, since a heap limit larger than the machine changes nothing and a private repository runner can carry half the memory of a public one.

- Report pushed, merged, deployed and public URL verified as separate states with the count and result for each, and name the deployment a failed build leaves the site on, so merged but undeployed work is never read as published.

- Re-enumerate unpushed files after the merge and deployment wait and report anything edited while the push was running as a named residual with its count, instead of closing on the set enumerated at the start.

- Keep the public URL unverified caveat in the first completion report whenever the live page could not be opened, stating the reason it could not be checked and what would confirm it, and never report the site as recovered or published on deployment success alone.

- Update a derived display only within the scope the user approved, and when it sits outside that scope name it in the first completion report with the exact old value, new value and repository that holds it.

- Verify a corrected derived display on the live page by confirming the new value is present and the old value and old measured date are absent, and when a fetch returns a pre-deployment cache use a route that can prove freshness or report the page unverified instead of treating the cached copy as the live page.


## Alternatives for better results

- Use [Vault batches, bulk edits and long decision lists](../bulk_edit_safety/SKILL.md) alongside this skill when the push carries scripted edits or a long decision list.

- Refresh the snapshot at the start of each work session so the gap between local and remote stays small.

- Push each batch when the user names it rather than waiting to push every parallel batch together, so shared files only ever carry one batch of entries at a time.
