# Security policy

## Report a vulnerability

Use [private vulnerability reporting](https://github.com/Paul030508/google-search-seo/security/advisories/new). Only you and the maintainer can see the report. Include the version, what you observed and a minimal example with invented data. Leave out credentials, customer exports, session cookies and private files.

Fixes go into the latest release. Older versions are not patched.

## What counts

- A crafted website, ZIP or export that makes a script read or write outside its input, run code or hang.
- Instructions hidden in a page or export that make Claude leave the task despite the skill’s rules.
- A way to change the published ZIP, the plugin or the workflow without review.

A false positive without security impact belongs in a [normal issue](https://github.com/Paul030508/google-search-seo/issues/new/choose).

## Safe use

The Python tools read files and do not run code from them. The optional browser inspector does execute page JavaScript, so use it only with local previews you trust. Never run a build or install dependencies from a website someone sent you.
