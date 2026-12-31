# Contributing

Bug reports, ideas and pull requests are welcome, from a typo to a new check. Please write in English so everyone can follow along.

```mermaid
flowchart LR
    fork["Fork and branch"] --> test["Add a failing case<br/>and a healthy one"]
    test --> pr["Open a pull request"]
    pr --> checks{"All checks<br/>green?"}
    checks -->|"no"| test
    checks -->|"yes"| review{"Review by<br/>Paul Gottschalk"}
    review -->|"changes requested"| test
    review -->|"approved"| merge["Merged by Paul,<br/>credited to you"]
```

## Report a problem

Use the [issue forms](https://github.com/Paul030508/google-search-seo/issues/new/choose). Say what the page is for, what you ran and what you expected. For an export, include the column names and two invented rows.

Never post customer data, property URLs, real queries or credentials. Report vulnerabilities [privately](SECURITY.md).

## Change something

1. Fork the repository and branch from `main`. For a larger change, open an issue first so nobody does the work twice.
2. Make the smallest change that solves the problem.
3. Run the checks from the repository root. You need Git and Python 3.9 or later. In PowerShell, use `python` instead of `python3`.

   ```sh
   python3 tools/check_examples.py
   python3 tools/package.py
   python3 tools/check_docs.py
   ```

4. Open a pull request against `main` and fill in the template. The first run of a new contributor waits until Paul allows it.

| If you change | Also do this |
| --- | --- |
| A check in `scripts/` | Add a case to [validate_skill.py](skills/google-search-seo/scripts/validate_skill.py) that fails without your change, and a similar one that must stay clean. A finding code without a test fails the build. |
| `seo_guard.py` | Add both cases to [guard_cases.py](skills/google-search-seo/scripts/guard_cases.py). If the output changes, save it again as `examples/guard/output.txt` and run `python3 tools/render_terminal.py` and `python3 tools/render_demo.py`. |
| `claim_check.py` | Add both cases to [claim_cases.py](skills/google-search-seo/scripts/claim_cases.py). Never tune a rule to the sentences in `tools/claims-unseen.json`. If the proof page changes, save it again as `examples/claims/proof.html` and run `python3 tools/render_demo.py`. |
| How a tool reads files | Run `python3 tools/fuzz.py`. It damages the inputs of every offline tool. |
| SEO guidance | Link the official Google page and say when you read it. |
| Files under `skills/` | Stage new files before running `package.py`. The ZIP contains tracked files only. |
| `inspect_preview.cjs` | Run `node skills/google-search-seo/scripts/inspect_preview.cjs --self-test` with Playwright and Chromium installed. |
| The demo in `docs/index.html` | Open it locally and try all four examples in both languages. The guard texts come from `tools/render_demo.py`, so never edit them by hand. |
| A number in the documentation | `check_docs.py` compares it with the real test output. |

Please leave generated files in `dist/` out of the commit. The Google archive is cited by line number, so discuss replacements in an issue first.

## Review

[Paul Gottschalk](https://github.com/Paul030508) is the only maintainer. Paul reviews every pull request, decides what is merged and publishes releases. Every change to `main` goes through a pull request. One can be declined even when its checks pass, for example when it widens the scope. You will get a reason.

Help from AI tools is fine. Say so, and only submit what you have run and understood.

## Your work stays yours

You keep the copyright in your contribution, and your name stays in the commit history. By opening a pull request you

- confirm that you wrote the change or have the right to submit it,
- license your contribution under the [MIT License](https://opensource.org/license/mit), so that it can be used, changed and redistributed as part of this project under [the project’s license](LICENSE).

Name third-party material and its license in the pull request. Contributing does not transfer ownership of the project, its name or its releases.

Please follow the [community guidelines](CODE_OF_CONDUCT.md).
