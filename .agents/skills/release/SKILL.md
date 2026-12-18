---
name: release
description: Plan and cut ASF releases of the control plane or the harness — a Jira release (Fix Version) planned up front, plus a git tag and GitHub release with notes. Use when the user asks to plan a release, "create a release", "cut a release", "release v0.x", or invokes `/release`.
version: 1.3.0
---

# Release (ASF)

ASF ships two things, each with its shared packages bundled inside:

| Component | Tag | Jira version name |
|---|---|---|
| Control plane (one per system) | `control-plane/vX.Y.Z` | `control-plane vX.Y.Z` |
| Harness (one per project, several versions side by side) | `harness/vX.Y.Z` | `harness vX.Y.Z` |

Shared packages (`model_client`, `contracts`, …) and the web UI (`apps/web`, served by the control plane) are never released on their own; web UI changes belong to the control plane release. A release is three things that must match: a **Jira release**, a **git tag**, a **GitHub release**.

Constants:
- Jira site / cloudId: `rohithkankipati4743.atlassian.net` / `d40e62aa-b501-43e2-82c0-caf4ee4c31f3`, project `ASF`
- GitHub repo: `AgenticFoundations/agentic-software-factory`
- Jira release URL: `https://rohithkankipati4743.atlassian.net/projects/ASF/versions/<versionId>`

## Planning

A release is planned as an unreleased Jira version before any of its work starts, so its scope and progress are visible while it is built.

- Create the next version of each component the work changes (step 4's create call). While 0.x: **minor** bump (`0.2.0`) for features or any breaking change (API contract or project format), **patch** (`0.1.1`) for fixes only.
- Every ticket gets its Fix Version when it is created. A ticket that changes both components gets both versions.
- Progress: Jira's Releases page, or JQL `project = ASF AND fixVersion = "<component> vX.Y.Z"`.

## Rules

- Release only from `main`, at a commit whose CI is green.
- Never move, delete or reuse a tag. A bad release is fixed by a new patch release.
- Release the control plane before a harness that needs a field the control plane newly publishes.
- Ask the user before each outward step: pushing the tag (A), publishing the GitHub release (B), releasing the Jira version (C). Approval for one doesn't cover the next unless the user approves them together.
- If a step fails midway, stop and report exactly what was and wasn't created.

## Steps

### 1. Readiness
```bash
git fetch -q origin && echo "main local=$(git rev-parse --short main) remote=$(git rev-parse --short origin/main)"
gh run list --workflow ci --branch main --limit 1 --json headSha,status,conclusion --jq '.[] | "\(.headSha[0:7]) \(.status) \(.conclusion)"'
git tag -l '<component>/v*' --sort=-v:refname | head -1      # previous release; empty = first release
```
Local and remote `main` must match, and CI must be `completed success`. Uncommitted work on another branch doesn't matter: the tag is created on `main` explicitly.

### 2. Contents
- Commits since the previous tag: `git log <prev-tag>..main --oneline` (whole history for a first release).
- Merged PRs: `gh pr list --state merged --base main --json number,title,mergedAt --jq '.[] | "#\(.number) \(.title) (\(.mergedAt[0:10]))"'` — keep those merged after the previous release.
- Tickets (`searchJiraIssuesUsingJql`): `project = ASF AND fixVersion = "<component> vX.Y.Z" ORDER BY key ASC` (the planned version).
- Unfinished tickets in it don't hold the release back: releasing the version moves them to the next one (step C).
- Done tickets that were never planned: `project = ASF AND status = Done AND fixVersion is EMPTY AND type != Epic ORDER BY key ASC`. Keep only those that belong to this component.

### 3. Propose and confirm
Show: component, version, tickets done, tickets moving to the next version, PRs, draft notes. The version is the planned one; change it only if the contents no longer fit the bump rule in Planning. Wait for confirmation.

### 4. Jira version (unreleased) and Fix Versions
- Use the planned unreleased version and keep its `id` (`executeRead` → `getJiraProjectVersions`, inputs `{"projectIdOrKey": "ASF", "status": ["unreleased"]}`). Only when none was planned, create it: `executeDestructive` (this operation is in the destructive tier even for create) with name `manageJiraProjectVersion`, inputs `{"action": "create", "projectIdOrKey": "ASF", "name": "<component> vX.Y.Z", "description": "<one line>", "released": false}`. Keep the returned `id`.
- For each unplanned Done ticket kept in step 2: `editJiraIssue` with `fields: {"fixVersions": [{"id": "<versionId>"}]}` (the full list — include any fix versions the ticket already has).
- The edit response doesn't echo fix versions, so verify: JQL `project = ASF AND fixVersion = "<component> vX.Y.Z"`.

### 5. Release notes
Write to the session scratchpad as `release-notes-<component>-vX.Y.Z.md`:

```
## <component> vX.Y.Z

<one or two sentences: what this release does>

### Added / Changed / Fixed
- ...

### Compatibility
- API: /api/v1
- Project format: N                      (harness only)
- Supported harness versions: ...        (control plane only)

### Tickets
- [ASF-N](https://rohithkankipati4743.atlassian.net/browse/ASF-N) <summary>

### Pull requests
- #N <title>

**Jira release:** https://rohithkankipati4743.atlassian.net/projects/ASF/versions/<versionId>
```
For harness releases, add the benchmark scorecard once it exists.

### A. Tag (ask first)
```bash
git tag -a <component>/vX.Y.Z main -m "<component> vX.Y.Z"
git push origin <component>/vX.Y.Z
```

For a harness release, pushing the tag makes CI publish `ghcr.io/agenticfoundations/asf-runtime:X.Y.Z`. Before step B:
1. Its `release-runtime` job must succeed (the whole run passing is not enough: the job is skipped for other tags):
   ```bash
   until run=$(gh run list --workflow ci --branch harness/vX.Y.Z --limit 1 --json databaseId --jq '.[0].databaseId // empty') && [[ -n $run ]]; do sleep 5; done
   gh run watch "$run" --exit-status
   gh run view "$run" --json jobs --jq '.jobs[] | select(.name == "release-runtime") | .conclusion'   # must print: success
   ```
   If it fails, stop and report. Rerunning it is safe: a version already published from this commit is not pushed again.
2. First release only: the package starts private. Ask the user to set it to Public (GitHub → organisation → Packages → `asf-runtime` → Package settings → Change visibility); clusters pull it without a credential.
3. The exact image must be pullable anonymously:
   ```bash
   token=$(curl -sf "https://ghcr.io/token?scope=repository:agenticfoundations/asf-runtime:pull" | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])') \
     && curl -sf -o /dev/null -I -H "Authorization: Bearer $token" \
       -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json" \
       https://ghcr.io/v2/agenticfoundations/asf-runtime/manifests/X.Y.Z \
     && echo "pullable" || echo "not pullable"
   ```
   If it prints `not pullable`, stop: projects on this version could not start their runtime.

### B. GitHub release (ask first)
```bash
gh release create <component>/vX.Y.Z --title "<component> vX.Y.Z" --notes-file <notes file> --verify-tag
gh release view <component>/vX.Y.Z --json name,tagName,isDraft,isPrerelease,publishedAt,url
```
(`isLatest` is not a supported `--json` field.)

### C. Release the Jira version (ask first)
- `executeDestructive` → `manageJiraProjectVersion`, inputs `{"action": "release", "versionId": "<versionId>", "releaseDate": "<YYYY-MM-DD, local date>", "moveUnfixedIssuesTo": "<next versionId>"}`. When the version has unfinished tickets, create the next version first (step 4's create call); without any, leave `moveUnfixedIssuesTo` out. GitHub shows UTC times, so its date can be a day later; that's fine.
- Link the GitHub release on the Jira version: `executeWrite` → `manageJiraProjectVersionRelatedWork`, inputs `{"action": "create", "versionId": "<versionId>", "category": "Release notes", "title": "GitHub release <component>/vX.Y.Z", "url": "<GitHub release URL>"}`.

### 6. Report
Links to the GitHub release and the Jira release, the tag's commit, and the tickets included.

## Later
- When the compatibility test exists (ASF-11), a control-plane release requires it to pass first.
