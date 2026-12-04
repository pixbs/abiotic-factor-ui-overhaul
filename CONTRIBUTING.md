# Contributing

Every change follows the rules in [CLAUDE.md](CLAUDE.md).

## Setup

| Needs | Why |
|---|---|
| Windows, Abiotic Factor installed | game files are extracted from your own copy |
| Python 3.13 with `numpy` | `tools/` |
| git; GitHub account [linked to Epic Games](https://www.unrealengine.com/en-US/ue-on-github) | engine source |

```
python -I tools/setup.py
```

| Command | Effect |
|---|---|
| `install` (default) | fetches tools, engine source and game files; checks them against `deps.lock` |
| `verify` | checks only |
| `lock` | rewrites `deps.lock` after a game or tool update |

Game not in Steam's default folder: set `AF_PAKS` to its `AbioticFactor\Content\Paks`.

## Branches

`<type>/<slug>`, lowercase kebab-case, e.g. `feat/hud-restyle`. GitHub rejects other prefixes.

| Type | For |
|---|---|
| `feat` | new or changed UI |
| `fix` | wrong result |
| `docs` | Markdown, skills |
| `refactor` | same result, different code |
| `chore` | tools, data, lock, repo settings |

## Commits

[Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <summary>`, same types as branches.

## Pull requests

| Rule | Detail |
|---|---|
| Target | `master`; no direct pushes, force pushes or deletion |
| Merge | squash; the PR title becomes the commit message |
| Size | one topic |
| Before merge | conversations resolved; `tools/setup.py verify` passes when `deps.lock` changed |
