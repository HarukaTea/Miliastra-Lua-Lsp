# 贡献指南

遇到下面这些情况，欢迎[提交 Issue](https://github.com/HarukaTea/Miliastra-Lua-Lsp/issues)：

- 某个千星奇域 API 没有补全；
- 中文说明写错了；
- 代码在游戏里能正常运行，编辑器却把它标红。

也欢迎直接提 PR，补充 API 定义或修正文档。

## 怎样报告问题

请带上这些信息，方便我们复现：

- 操作系统和架构（如 Windows x64）、VS Code 版本、本扩展的版本；
- 一段尽量短的 Lua 代码；
- 光标放在哪里、实际看到了什么、你期望看到什么。

不同情况还需要补充：

- **控件方法的签名不对**：附上获取控件的那一行代码，以及游戏编辑器里显示的签名或对应的文档出处。
- **和 `require` 有关**：附上调用脚本和模块文件的相对路径。
- **扩展启动不了**：打开 VS Code 的「输出」面板，切到 **千星奇域 Luau LSP** 频道，附上相关日志。

## 要改的东西在哪

| 想改什么 | 去哪里改 |
| --- | --- |
| API 名称、参数、返回值、控件继承关系或枚举 | [千星奇域类型定义](server/definitions/miliastra.d.luau) |
| 鼠标悬停时显示的中文说明 | [中文 API 文档](server/definitions/zh-cn.json) |
| 扩展设置、语言服务怎么启动、状态栏 | [扩展清单](package.json)和 [VS Code 客户端](client/src/extension.ts) |
| 模块查找、错误提示或位运算解析 | [语言服务补丁](server/patches/luau-lsp.patch)和 [Luau 解析器补丁](server/patches/luau.patch) |

添加新 API 时，签名和中文说明**都要补**。举个例子：`ClientUIBaseControl.SetVisible` 的签名写在类型定义文件的控件声明里；它的中文说明写在 JSON 里，键名是 `@miliastra/globaltype/ClientUIBaseControl.SetVisible`。

## 在本地跑起来

### 1. 准备环境

- Node.js 22
- Git
- CMake 3.19 或更高版本
- 支持 C++17 的编译器（Windows 上可以装 Visual Studio 2022，勾选「使用 C++ 的桌面开发」）

注意：Node.js 和编译器要跟 VS Code 是同一种架构（比如都是 x64）。

### 2. 构建

检出 `main` 分支，在仓库根目录运行：

```sh
npm ci
npm test
npm run build:server
npm run compile
```

`npm test` 用 VS Code 的 TextMate 分词器检查语法着色，也会测试 Lua 缩进规则，并核对枚举成员与中文说明。只修改着色或缩进规则时，运行到这一步即可。

首次运行 `npm run build:server` 需要联网，它会下载指定版本的 [luau-lsp](https://github.com/JohnnyMorganz/luau-lsp) 和 Luau，再打上本仓库里的补丁。

### 3. 试用

构建完成后，在仓库根目录运行下面的命令（把引号里的路径换成你自己的脚本文件夹）：

```sh
code --new-window --extensionDevelopmentPath="$PWD" "/path/to/your/scripts"
```

这会打开一个新的 VS Code 窗口，里面装的是你改过的扩展。打开能复现问题的脚本，看看补全、悬停说明和错误提示是否符合预期。

之后每次修改，按下表刷新：

| 改了什么 | 怎么让改动生效 |
| --- | --- |
| 类型定义或中文说明 | 在新窗口里运行 **Developer: Reload Window** |
| 客户端代码 | 先运行 `npm run compile`，再 Reload Window |
| 原生补丁 | 先运行 `npm run build:server`，再 Reload Window |

## 打包验证和提交 PR

只有改了原生补丁或打包流程时，才需要这一步：在本机打出 VSIX 安装包，并检查里面的语言服务能不能正常工作。需要 Python 3.9 或更高版本。

Windows x64 运行：

```sh
npx --yes @vscode/vsce@3.6.2 package --target win32-x64 --out miliastra-win32-x64.vsix
python scripts/check-vsix.py miliastra-win32-x64.vsix
```

Mac（Apple 芯片）或 Linux x64：把两条命令里的 `win32-x64` 分别换成 `darwin-arm64` 或 `linux-x64`。

验证脚本会在临时工作区里启动打包后的语言服务，检查控件补全、中文悬停、跨文件跳转、引用查找、行内提示和参数签名。重命名测试会把返回的编辑应用到示例源码，核对长括号、普通字符串和同名变量有没有被误改。涉及位置的用例包含中文和表情符号，按 VS Code 使用的 UTF-16 单位检查范围。

向 `main` 提交 PR 时，请写清楚：

- 修好了哪个用户能看到的问题；
- 怎么验证（示例代码或操作步骤）。
