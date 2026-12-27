# Founder Skills for Codex

This adaptation of [The Founder skill](https://github.com/Jakeschincariol/founder-skill) by Jake Schincariol includes 12 skills for exploring an idea, testing demand, and running a business.

## Install

Use a Codex environment that supports skills. Python 3.10+ is only needed for the installer, tests, and four offline scripts for buyer panels, pricing, financial modeling, and plan compilation. These scripts use the standard library.

Run the commands from the repository root, where `scripts/install.py` lives. Review the dry run before applying it.

**Windows (PowerShell)**

```powershell
python scripts/install.py --user
python scripts/install.py --user --apply
```

**macOS and Linux**

```bash
python3 scripts/install.py --user
python3 scripts/install.py --user --apply
```

Use whichever command runs Python 3.10 or later on your system. On Windows, `py -3` also works.

- `--user` targets `~/.agents/skills`. For one project, replace `--user` in both commands with `--project "path/to/existing-project"` to target that project's `.agents/skills`.
- The dry run lists destinations. Only `--apply` copies files. If any of the 12 skill folders already exists, the installer stops before copying.
- For manual setup, copy the 12 folders inside `skills/` into the chosen destination. Keep sibling skills together so the plan compiler can find the finance calculator.

## Start here

Open your private workspace in Codex. Use its root as the working directory. The root contains `founder/`, so `founder/idea.md` lives one level below it. Keep business files outside public repositories. If you use a Git project, check that it ignores `founder/` before writing.

Invoke a skill by name. If you are unsure where to begin, try this prompt.

> Use $ask-josh. I have a prototype and two weeks to find out whether anyone will pay for it. What should I do first?

Ask-Josh recommends one skill and a short roadmap. You choose when to run the next skill.

## Skills

| Skill | Function |
| --- | --- |
| `$ask-josh` | Choose one next skill and a short roadmap with decision criteria. |
| `$founder-board` | Challenge assumptions, risks, and the business idea. |
| `$founder-competitors` | Research competitors, substitutes, and market gaps. |
| `$founder-consumer` | Simulate buyer objections and identify hypotheses to test. |
| `$founder-pricing` | Estimate price sensitivity from selected panel or survey data. |
| `$founder-offer` | Refine the value proposition and design a testable offer. |
| `$founder-cfo` | Model contribution, profit, break-even, cash, and sensitivity. |
| `$founder-marketing` | Define positioning, channels, and marketing experiments. |
| `$founder-brand` | Develop an original brand identity and voice. |
| `$founder-ops` | Plan operations, resources, procedures, and risks. |
| `$founder-launch` | Design a real demand test and launch plan. |
| `$founder-plan` | Compile business findings and preliminary financial checks. |

## Pricing input

For survey CSV files and `--price`, use `--decimal dot` (default) for `12.50` and `1,250.50`. Use `--decimal comma` for `12,50` and `1.250,50`. Choose the format from the source, regardless of currency. Quote CSV fields containing commas. See [pricing instructions](skills/founder-pricing/SKILL.md) for examples.

## Evidence and privacy

Synthetic panels suggest questions to test with real buyers. Each run stays in `founder/panel/<run-id>/`. Financial projections depend on assumptions. Keep customer identifiers and secrets out of prompts and files. Codex research and approved model calls may use external services and consume usage.

## Tests

From the repository root, run `python -m unittest discover -s tests -v` or use `python3` in place of `python`.

## Attribution

Based on upstream source tree `fd9385b0cfe1b96bebce3898fbd506d73eff5a9d`. Original copyright and [MIT license](LICENSE) retained. Not affiliated with the original author or OpenAI.
