# Security policy

## Report a vulnerability

Use [private vulnerability reporting](https://github.com/Paul030508/google-search-seo/security/advisories/new). Only you and the maintainer can see the report. Include the version, what you observed and a minimal example with invented data. Leave out credentials, customer exports, session cookies and private files.

Fixes go into the latest release. Older versions are not patched.

## What counts

- A crafted website, ZIP or export that makes a script read or write outside its input, run code or hang.
- Instructions hidden in a page or export that make Claude leave the task despite the skill’s rules.
- A way to get at the stored Google sign-in, to send it anywhere but Google, or to make a change in Search Console without the person's yes.
- A way to change the published ZIP, the plugin or the workflow without review.

A false positive without security impact belongs in a [normal issue](https://github.com/Paul030508/google-search-seo/issues/new/choose).

## Safe use

**Search Console connection.** It is optional. The sign-in stays in your own settings folder, on Linux and macOS readable by your user only, and is not encrypted. Anyone who can read your files can use it. That includes Claude Code itself if you let it run any command. The question before a change prevents mistakes through this tool. It is no barrier against a program that goes around it, so the read-only right is the real limit. Keep the default read-only right unless you need changes. Never put the client file or a service account key into a repository, an issue or a chat. If one got out, delete it in Google Cloud and [remove the app from your Google account](https://myaccount.google.com/permissions). `disconnect` withdraws the sign-in and deletes the local copy. [Details](skills/google-search-seo/references/connect.md#privacy)

**GitHub Action.** It needs no token and no secret, sends nothing and only reads the folder you name. Pin it to a full commit hash if your rules ask for that. Pull requests from strangers build their own site, so run it in a job with read-only permissions, as you would any build.

**Server logs.** They contain personal data. `log_review.py` works on your computer and prints no visitor address, but it does print requested addresses. Remove tokens and private paths before you share a report.

The other Python tools read files and do not run code from them. The optional browser inspector does execute page JavaScript, so use it only with local previews you trust. Never run a build or install dependencies from a website someone sent you.
