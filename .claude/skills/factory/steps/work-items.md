# Work items

`plan/work.md` cuts the plan into pull requests. When the user approves the plan,
a script turns each item into a GitHub issue and gives it to its owner, so the
script has to be able to read it. An item that isn't in this shape is refused.

```markdown
# Work items

### 1. Set up the project and its checks
OWNER: architect
RISK: medium
SURFACES: none
TOUCHES: .
AFTER: none

What to build, in a few sentences or bullets: the behaviour, not the code.

Done when:
- something anyone with the repo can check
- another one

### 2. Sign in with email
OWNER: engineer
RISK: high
SURFACES: ui, security
TOUCHES: src/auth, src/app/login, tests/auth
AFTER: 1

...

## Later
What the idea asks for that this plan leaves out, and why. Nobody builds it.
```

- **The five header lines** come right under the title, then a blank line.
  `OWNER` is `architect`, `engineer`, `designer` or `product`. `RISK` is `low`,
  `medium` or `high`. `SURFACES` is `ui`, `security`, both or `none`.
- **`TOUCHES`**: files or directories the item changes or creates, relative to the
  repo root, comma-separated, no wildcards. `.` is the whole repo. Items with a
  path in common never run at the same time, so follow the plan's folder
  structure and give items separate folders where the design allows it.
- **`AFTER`**: the numbers of the items above it that must be merged first: it
  builds on what they add, or on a contract they set. Everything else may run in
  parallel. Prefer a wide plan to a long chain.
- **Headings**: the script stops reading at `## Later`, so keep that heading in
  English whatever language the plan is in, like the header lines.
- **Size**: one pull request a person could review in one sitting. Not "the
  backend", and not "add a button" either.
- **Slices**: after the foundation, prefer items that each give the user something
  that works from end to end, over one item per layer.
- **Order**: the riskiest assumption first, so the plan can still change cheaply.
- **The body stands alone.** Its owner gets it as an issue, next to the plan. Name
  the parts of the plan it carries out.

Who owns what: `architect` the foundation, structure, tooling and checks;
`designer` design tokens, shared components and items whose point is the
interface; `engineer` features, data and logic, including their screens; `product`
documentation and copy. One item, one owner: when a feature needs a new shared
component, that component is a designer's item and the feature comes after it.

## A new project

While `factory/checks.sh` on the base branch still has the line
`factory:placeholder`, there is no code to build on and nothing to check it with.
Then **item 1 is the foundation**, `OWNER: architect`, `TOUCHES: .`, and every
other item comes after it, directly or through another one. The script insists.
It contains:

- the smallest app that starts, in the plan's stack and folder structure, with
  one real test;
- `factory/checks.sh` with the real install, lint, typecheck, test and build
  commands in place of the placeholder;
- `AGENTS.md`: how to set up a fresh checkout, how to start the dev server on a
  given port, the validation commands, the conventions, and whether anyone uses
  the app live yet. Every later agent works from it. The factory's own marked
  block in it stays as it is;
- `docs/product.md` and `docs/architecture.md`: what the plan decided, in short,
  so features that come months later still fit it;
- `.gitignore` for the stack, and `.env.example` if it needs settings.

A person merges that first pull request, since it sets the checks every later one
is judged by.
