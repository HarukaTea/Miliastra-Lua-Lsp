## 变更说明

<!-- 简述这次改动解决了什么问题，或新增了什么功能 -->

## 验证方式

<!-- 附上一小段 Lua 示例代码或操作步骤，说明你如何验证改动生效 -->

```lua
-- 可选：用于验证补全 / 悬停 / 诊断的示例代码
```

## 提交前自查

- [ ] PR 标题符合 `<type>: <简短说明>` 格式（如 `feat:`、`fix:`、`docs:`、`chore:`）
- [ ] 已运行 `npm test` 且通过
- [ ] 若修改了客户端 TypeScript 代码，已运行 `npm run compile` 且无报错
- [ ] 若新增或修改了千星奇域 API，已同步更新 `server/definitions/miliastra.d.luau` 和 `server/definitions/zh-cn.json`
- [ ] 未包含 `.vscode/`、`.vsix` 等本地或构建产物文件
