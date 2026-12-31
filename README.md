<img src="docs/miliastra-lua.png" alt="千星奇域 Lua LSP 图标" width="64" height="64">

# 千星奇域 Lua LSP (Miliastra Wonderland Lua LSP)

**中文** | [English](README.en.md)

面向原神千星奇域脚本开发的 VS Code Lua 语言服务扩展，让你写千星奇域脚本时更顺手：

> Lua Language Server (LSP) VS Code extension for **Genshin Impact Miliastra Wonderland (UGC)** — providing runtime API completion, Chinese & English docs on hover, cross-file `require` go-to-definition, and optional strict type checking.

- **自动补全**：输入 `game.` 就会列出所有可用的 API，控件方法和枚举值也能补全。
- **中英文说明**：鼠标停在函数上，就能看到中文或英文解释与参数类型（自动识别语言，也可在设置里手动切换）。
- **跳转定义**：按 **F12** 跳到 `require` 进来的模块里看定义。
- **找错**：语法写错会立刻标红；需要的话，还能检查参数类型对不对。

![script 方法补全与中文 API 说明](docs/script-completion.png)

## 安装

需要 VS Code 1.74 或更新的版本。安装包已经自带所需的语言服务，不用再另外装别的东西。

1. 打开 [Releases 页面](https://github.com/HarukaTea/Miliastra-Lua-Lsp/releases)，找到最新版本。
2. 点开 **Assets**，按下表下载适合你电脑的 `.vsix` 文件（只需要下载一个）。
3. 在 VS Code 左侧打开「扩展」面板，点右上角的 **⋯**，选 **从 VSIX 安装…**，然后选中刚下载的文件。

| 你的电脑 | 下载这个 |
| --- | --- |
| Windows（64 位） | `miliastra-win32-x64.vsix` |
| Mac（Apple 芯片，macOS 15 或更新） | `miliastra-darwin-arm64.vsix` |
| Linux（64 位，Ubuntu 22.04 或同样新的系统） | `miliastra-linux-x64.vsix` |

> Linux 的具体要求是：glibc 2.34 或更高，并且系统的 libstdc++ 提供 `GLIBCXX_3.4.30`。拿不准的话，Ubuntu 22.04 及更新的版本都满足。

## 马上试试

用 VS Code 打开你放脚本的文件夹，新建一个 `main.lua`，写入下面两行。写第二行时，输入 `panel:` 就会弹出补全列表，选 `SetVisible` 即可。

```lua
local panel = game.FindClientUIRoot("HUD")
panel:SetVisible(true)
```

写完后把鼠标停在 `SetVisible` 上，你会看到：

- 它需要一个布尔值（`true` 或 `false`）；
- 中文说明：「仅设置可见性，不停止脚本逻辑。」

这段代码直接在编辑器里就能试。要放到游戏里运行，记得把 `"HUD"` 换成你场景中实际存在的 UI 根控件名字。

## 引用其他文件（require）

假设项目里有一个 `ui/panel.lua`：

- 输入 `require("ui.` 时，会自动提示 `panel`。用斜杠写成 `ui/panel` 也可以。
- 引入之后，在用到这个模块字段的地方按 **F12**，就能跳到它的定义。
- 扩展**不会**自动帮你插入 `require(...)`，需要你自己写。自己写的 `require` 照样能补全和跳转。

**模块放在子文件夹里怎么办？** 比如模块实际在 `scripts/ui/panel.lua`，就在 VS Code 设置里找到 `miliastraLsp.runtime.path`，加一条 `scripts/?.lua`，补全和跳转就都能找到它了。

要隐藏不想在补全里看到的模块，可以在 `miliastraLsp.workspace.ignoreDir` 中添加匹配规则，例如 `scripts/generated/**`。手写的 `require` 仍然能加载这些模块的类型。

## 类型检查（默认关闭）

千星奇域里很多 UI 字段和引擎接口要到运行时才确定，严格检查容易误报。所以默认只提示语法错误，补全和中文说明照常可用。

想开启类型检查，任选一种：

- 在脚本**第一行**写上 `--!strict`（只对这个文件生效）；
- 在项目的 `.luaurc` 里写上 `"languageMode": "strict"`（放在项目根目录就对整个项目生效）。

试一下：把上面例子里的 `true` 改成字符串 `"true"`，开启检查后，「问题」面板就会提示参数类型不对。

## 默认隐藏的警告

为了减少干扰，下面这些偏「代码风格」的警告默认不显示：

| 规则名 | 它在提醒什么 |
| --- | --- |
| `LocalShadow` | 局部变量和外层的变量重名 |
| `LocalUnused` | 定义了局部变量却没用到 |
| `FunctionUnused` | 定义了函数却没用到 |
| `UninitializedLocal` | 局部变量还没赋值就被使用 |
| `SameLineStatement` | 一行里写了多条语句 |
| `MultiLineStatement` | 一条语句跨了多行，容易看错 |
| `ImplicitReturn` | 函数有的分支返回了值，有的没有 |
| `ComparisonPrecedence` | 比较运算的优先级容易误解，比如 `not a == b` |

`require` 了却没用到的模块仍然会提示。

想重新打开某一条，就在项目 `.luaurc` 的 `lint` 里把它设成 `true`，例如：

```json
{
  "lint": {
    "LocalUnused": true
  }
}
```

## 文档语言（中文 / English）

API 悬停说明与扩展提示支持简体中文和英文，默认由 `miliastraLsp.locale`（`auto`）自动选择：

- VS Code 界面为中文时使用中文；
- VS Code 界面为英文、但系统区域为中文时，仍优先使用中文；
- 其他语言环境默认使用英文。

想手动固定语言，在 VS Code 设置里把 `miliastraLsp.locale` 设为 `zh-cn` 或 `en` 即可，语言服务会自动重启并立即生效。

## 其他语法支持

- 支持位运算（`&`、`|`、`<<`、`>>` 等）。连续移位时建议写成 `a << b >> (c)`。紧挨着写的 `a<<b>>(c)` 会按 Luau 泛型调用解析。
- 认识 Lua 5.3 的十六进制小数写法，比如 `0x1.8p1`。
- 支持 `goto`，会检查跳转的目标标签是否存在、有没有违反局部变量的作用域规则。

想调整补全、错误提示或代码里显示的类型提示，在 VS Code 设置里搜索 `miliastraLsp`。

## 常见问题

**我已经装了 Luau Language Server，要卸掉吗？**

不用。本扩展可以单独使用，两者也能共存。如果在千星奇域项目里看到补全或报错出现了两遍，说明两个扩展撞车了：在扩展面板找到 JohnnyMorganz 发布的 **Luau Language Server**，点齿轮菜单 → **禁用（工作区）**。这样只在当前项目里关掉它，其他项目不受影响。

**升级之后，提示怎么跟以前不一样了？**

新版换了一套类型检查和代码检查规则。如果你的脚本用了 EmmyLua 注解（`---@param` 这类注释），或者项目里配置过旧版的 Lua 诊断规则，升级后提示可能会有变化，请留意检查一下。

**发现 API 缺失或提示有误，怎么反馈？**

[提交 Issue](https://github.com/HarukaTea/Miliastra-Lua-Lsp/issues)，附上一小段能复现问题的 Lua 代码，并写清楚你期望看到的函数签名或提示。想自己动手修改，请看[贡献指南](CONTRIBUTING.md)。

## 许可

本项目采用 [MIT 许可证](LICENSE)。所包含的 luau-lsp、Luau 等第三方组件及上游代码的署名和许可，见[第三方声明](server/THIRD-PARTY-NOTICES.txt)。
