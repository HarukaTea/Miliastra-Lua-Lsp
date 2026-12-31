<img src="docs/miliastra-lua.png" alt="Miliastra Wonderland Lua LSP Icon" width="64" height="64">

# Miliastra Wonderland Lua LSP (千星奇域 Lua LSP)

**English** | [简体中文](README.zh-CN.md)

A VS Code Lua Language Server (LSP) extension for **Genshin Impact Miliastra Wonderland (原神·千星奇域)** scripting:

- **Auto-Completion**: Type `game.` to list all available runtime APIs, along with UI control methods, fields, and enum values.
- **English & Chinese Hover Docs**: Hover over any API function, field, or enum to see its description and parameter types.
- **Go to Definition**: Press **F12** to jump into definitions inside `require`d modules.
- **Diagnostics**: Instant syntax error highlighting, plus optional strict type checking.

![script completion and hover documentation](docs/script-completion.png)

## Installation

Requires VS Code 1.74 or later. The installer bundles the native language server—no extra tools are needed.

- **From VS Code Marketplace**: Search for **Miliastra Wonderland Lua LSP** (or **千星奇域**) in the Extensions view and click **Install**.
- **From GitHub Releases (VSIX)**:
  1. Open the [Releases page](https://github.com/HarukaTea/Miliastra-Lua-Lsp/releases) and find the latest release.
  2. Expand **Assets** and download the `.vsix` package for your platform (only one is needed).
  3. Open the **Extensions** view in VS Code, click **⋯** in the top-right corner, choose **Install from VSIX…**, and select the downloaded file.

| Platform | Download |
| --- | --- |
| Windows (64-bit) | `miliastra-win32-x64.vsix` |
| macOS (Apple Silicon, macOS 15 or newer) | `miliastra-darwin-arm64.vsix` |
| Linux (64-bit, Ubuntu 22.04 or newer) | `miliastra-linux-x64.vsix` |

> Linux requires glibc 2.34+ and a system `libstdc++` providing `GLIBCXX_3.4.30` (Ubuntu 22.04 and newer satisfy this).

## Quick Start

Open your scripts folder in VS Code, create a `main.lua`, and write the two lines below. When typing `panel:`, the completion menu will pop up so you can pick `SetVisible`.

```lua
local panel = game.FindClientUIRoot("HUD")
panel:SetVisible(true)
```

Hover over `SetVisible` to see:

- Its parameter expects a boolean (`true` or `false`);
- Its description: *"Sets visibility only without stopping script logic."*

You can test this directly in the editor. Before running it in-game, replace `"HUD"` with the actual name of a UI root control in your stage.

## Importing Modules (`require`)

Suppose your project contains `ui/panel.lua`:

- Typing `require("ui.` suggests `panel`. Forward slashes (`ui/panel`) work as well.
- Once imported, press **F12** on any referenced field to jump to its definition.
- The extension **does not** auto-insert `require(...)` statements; write them yourself and completion/navigation will work automatically.

**Modules inside a subfolder?** For example, if modules live in `scripts/ui/panel.lua`, open VS Code Settings, find `miliastraLsp.runtime.path`, and add `scripts/?.lua`.

To hide specific modules from completion suggestions, add patterns to `miliastraLsp.workspace.ignoreDir` (e.g. `scripts/generated/**`). Manually written `require` calls will still load their types.

## Documentation Language (English / 中文)

Hover documentation and extension messages support both English and Simplified Chinese. By default, `miliastraLsp.locale` is set to `auto`:

- Uses Chinese when VS Code's display language is Chinese;
- Uses Chinese when VS Code is in English on a Chinese system locale;
- Uses English for all other locales.

To override this at any time, set `miliastraLsp.locale` to `en` or `zh-cn` in VS Code Settings. The language server restarts automatically to apply the change immediately.

## Type Checking (Off by Default)

Many UI fields and engine interfaces in Miliastra Wonderland are resolved dynamically at runtime, so strict checking everywhere can cause false positives. By default, only syntax errors are reported while completion and hover docs remain active.

To enable strict type checking, use either option:

- Add `--!strict` to the **first line** of a script (applies to that file only);
- Add `"languageMode": "strict"` to a `.luaurc` file in your project root (applies to the whole project).

Try changing `true` in the example above to `"true"`—with strict mode enabled, the **Problems** panel will flag the argument type mismatch.

## Warnings Hidden by Default

To reduce noise, the following style-oriented lints are hidden by default:

| Rule | What it checks |
| --- | --- |
| `LocalShadow` | A local variable shadows an outer variable |
| `LocalUnused` | A local variable is declared but never used |
| `FunctionUnused` | A function is declared but never called |
| `UninitializedLocal` | A local variable is used before being assigned |
| `SameLineStatement` | Multiple statements on a single line |
| `MultiLineStatement` | A single statement spanning multiple lines |
| `ImplicitReturn` | Some branches return a value while others do not |
| `ComparisonPrecedence` | Potentially confusing comparison precedence (e.g. `not a == b`) |

Unused `require` imports are still reported.

To re-enable any rule, set it to `true` under `lint` in your project's `.luaurc`:

```json
{
  "lint": {
    "LocalUnused": true
  }
}
```

## Additional Syntax Support

- Bitwise operators (`&`, `|`, `<<`, `>>`, etc.). For chained shifts, prefer `a << b >> (c)`—adjacent `a<<b>>(c)` is parsed as a Luau generic call.
- Lua 5.3 hexadecimal floating-point literals, such as `0x1.8p1`.
- `goto` statements, with checks for missing labels and local variable scope rules.

To customize completion, diagnostics, or inlay hints, search for `miliastraLsp` in VS Code Settings.

## FAQ

**I already have Luau Language Server installed. Do I need to uninstall it?**

No. Both extensions can coexist. If you see duplicate completions or diagnostics in a Miliastra project, find **Luau Language Server** (by JohnnyMorganz) in the Extensions panel, click the gear icon → **Disable (Workspace)**. This disables it only for the current project.

**Why do diagnostics look different after upgrading?**

Newer versions use an updated type-checking and linting engine. If your scripts rely on EmmyLua annotations (`---@param`, etc.) or legacy Lua diagnostic settings, review your diagnostics after upgrading.

**How do I report a missing API or incorrect documentation?**

[Open an Issue](https://github.com/HarukaTea/Miliastra-Lua-Lsp/issues) with a minimal Lua snippet and the expected signature or hover text. To contribute directly, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is licensed under the [MIT License](LICENSE). Third-party notices and licenses for bundled upstream components (including `luau-lsp` and `Luau`) are listed in [server/THIRD-PARTY-NOTICES.txt](server/THIRD-PARTY-NOTICES.txt).
