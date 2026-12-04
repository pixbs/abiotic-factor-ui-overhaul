---
name: ue4ss-client-mod
description: What was learned writing a client-side UE4SS Lua mod for Abiotic Factor - engine calls that crash, threading, hooking widgets, keeping widget references. Use when writing or debugging Lua that touches the game's UI.
---
# UE4SS client mod

Learned in the ResearchDeposit mod: `C:\Users\hey\Claude Code\Abiotic Factor UI mod\ResearchDeposit\Scripts\main.lua`.

## Engine calls

| Finding | Consequence |
|---|---|
| UE4SS cannot build a row handle (`FGlobalItemRowHandle`, ...) | passing one to a game function crashes |
| Functions with big struct outputs (`FAbioticInventoryItem`) | calling them crashes |
| Indexing a game array past its length | UE4SS grows the array |
| Any call can throw on a destroyed object | wrap in `pcall`; check `IsValid()` |
| A lookup returns a new Lua object each time | compare widgets by address, not by Lua identity |

## Threading

| Finding | What worked |
|---|---|
| `ExecuteInGameThread` runs on whichever thread next enters the engine; a UI call from it (keyboard focus) deadlocked the game | run UI work from a hooked main-thread Blueprint event (`Abiotic_PlayerCharacter_C:ReceiveTick`), throttled |
| Key binds fire on a UE4SS thread | only set a flag; act on it in the tick |

## Hooks and widgets

| Finding | What worked |
|---|---|
| `RegisterHook` fails until the class is loaded | `LoadAsset`, then hook, retry; the player character exists only in a world |
| No way to subscribe to a button's click delegate | poll: pressed, then released while hovered |
| The game destroys widgets at any time | look them up fresh each use; keep no long-lived references |
| Level change destroys the whole UI | drop all state in `RegisterLoadMapPreHook`; resume in the post hook |
| The key-icon widget redraws from its key binding every frame | a fixed key picture needs a plain `Image` |
| Visibility values | 0 Visible, 1 Collapsed, 2 Hidden, 3 HitTestInvisible, 4 SelfHitTestInvisible |

## Safety

Game state changes only through the game's own requests (e.g. `Request_TryQuickMoveItem`), so the game or server validates them. The mod writes no save data and edits no item or world state.
