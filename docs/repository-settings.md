# Repository settings

For the maintainer. These settings keep `main` and published releases under Paul Gottschalk’s control while anyone can still propose changes. The rules live in [.github/rulesets](../.github/rulesets) so they can be reviewed like code. **Files in that folder have no effect until they are imported.**

## Import the rules

Do this once, after the workflow with the `All checks` job is on `main`.

1. Open [Settings → Rules → Rulesets](https://github.com/Paul030508/google-search-seo/settings/rules).
2. Choose **New ruleset → Import a ruleset** and select a file. Repeat for all three.
3. Check that each shows **Active**, then save.

| File | Effect | Who can bypass it |
| --- | --- | --- |
| [main.json](../.github/rulesets/main.json) | `main` changes only through a pull request with green, up-to-date checks. No force push, no deletion. | Nobody |
| [owner-review.json](../.github/rulesets/owner-review.json) | A code owner must approve, and new commits cancel the approval. | The repository admin, for pull requests only |
| [release-tags.json](../.github/rulesets/release-tags.json) | Published `v*` tags cannot be moved or deleted. | Nobody |

GitHub does not let authors approve their own pull requests. The bypass on the second rule is what allows the only maintainer to merge their own work, still with a pull request and green checks. The admin can edit or disable a ruleset at any time, so nobody is locked out if a check breaks.

Once the rulesets are active, the older rule under **Settings → Branches** is redundant and can be deleted.

## Other settings

| Where | Set to | Why |
| --- | --- | --- |
| Collaborators | None | Contributors work from forks and never need write access |
| Actions → General → Fork pull request workflows | Require approval for all external contributors | Unknown code does not run before someone looked at it |
| Actions → General → Workflow permissions | Read, and do not let Actions create or approve pull requests | Workflows cannot change the repository |
| Actions → General → Actions permissions | Actions created by GitHub only, pinned to a full commit hash | No third-party action can be added unnoticed |
| General → Releases | Enable release immutability | Published files cannot be swapped |
| Advanced Security | Private vulnerability reporting, Dependabot alerts, secret scanning with push protection | Private reports and early warnings |
| About → Description | “Find what holds a website back on Google, fix it with Claude, and stop the next release from breaking it. Claude skill, GitHub Action, plain Python.” | First line people see in search and in shared links |
| About → Website | `https://paul030508.github.io/google-search-seo/` | Leads to the demo |
| About → Topics | Add `github-actions`, `technical-seo` and `seo-testing` | People find it by topic |
| General → Social preview | Upload [docs/preview.png](preview.png) | A useful image when the link is shared |
| Your account → Password and authentication | Two-factor authentication or a passkey | Whoever controls the account controls the project |

## Check the result

A direct push to `main` should be rejected, also for the owner. This command lists the rules that apply to `main`.

```sh
gh api repos/Paul030508/google-search-seo/rules/branches/main --jq '.[].type'
```

Expected are `deletion`, `non_fast_forward`, `pull_request` (twice) and `required_status_checks`.

## Publish a release

1. Update the version in `SKILL.md` and `plugin.json` and add the changelog entry in a pull request.
2. After the merge, run `python3 tools/package.py` on a clean checkout of `main`.
3. Create the tag and release soon after the merge, because the README shows the action with this version and the line works only once the tag exists. Attach `google-search-seo.zip`, its `.sha256` file and `docs/index.html` as `seo-demo.html`.

The ZIP build is reproducible with the same Python version, so anyone can compare the checksum with their own build.
