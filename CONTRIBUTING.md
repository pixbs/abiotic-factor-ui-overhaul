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

## Mod

The mod is a Mod Editor project (binary assets, outside this repo). Its text sources are in `mod_src/`; details in `.claude/skills/mod-editor`.

| Source | Becomes | How |
|---|---|---|
| `mod_src/build.py` | Blueprints without graphs, widget layouts, data rows | run inside the Mod Editor with the mod open: `py "<repo>/mod_src/build.py"` |
| `mod_src/graphs/<Blueprint>.json` | that Blueprint's event graph | `build_graph` of the editor MCP (`spec_file`, `paste`, `compile`, `save`) |

| Check | How |
|---|---|
| Script without the mod | dry run: `UIO_DRY_ROOT=/Game/__uio_dry`, editor with `-run=pythonscript` |
| Behaviour | Play in the editor on `/Game/Maps/Facility` |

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
