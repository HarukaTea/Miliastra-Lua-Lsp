const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { before, test } = require('node:test');
const vm = require('node:vm');
const ts = require('typescript');
const onig = require('vscode-oniguruma');
const textmate = require('vscode-textmate');

function loadTsModule(relativePath) {
    const file = path.join(__dirname, relativePath);
    const source = fs.readFileSync(file, 'utf8');
    const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2015 },
    });
    const module = { exports: {} };
    vm.runInNewContext(outputText, { exports: module.exports, module, require, Intl });
    return module.exports;
}

test('enum members and localized hover documentation agree', () => {
    const definitions = fs.readFileSync(path.join(__dirname, '../server/definitions/miliastra.d.luau'), 'utf8');
    const zhDocs = require('../server/definitions/zh-cn.json');
    const enDocs = require('../server/definitions/en.json');
    const zhKeys = Object.keys(zhDocs).sort();
    const enKeys = Object.keys(enDocs).sort();
    assert.deepEqual(enKeys, zhKeys, 'zh-cn.json and en.json must contain identical keys');
    for (const key of enKeys) {
        assert.ok(zhDocs[key]?.documentation?.trim(), 'Empty zh-cn documentation for ' + key);
        assert.ok(enDocs[key]?.documentation?.trim(), 'Empty en documentation for ' + key);
        assert.ok(!/[\u4e00-\u9fff]/.test(enDocs[key].documentation), 'Unexpected CJK in en documentation for ' + key);
    }
    const members = new Set();
    for (const [, type, body] of definitions.matchAll(/^declare extern type (Enum\w+Items) with\r?\n([\s\S]*?)^end\b/gm)) {
        for (const [, name] of body.matchAll(/^\s*read (\w+):/gm)) {
            const key = '@miliastra/globaltype/' + type + '.' + name;
            assert.ok(zhDocs[key]?.documentation?.trim(), 'Missing zh-cn documentation for ' + key);
            assert.ok(enDocs[key]?.documentation?.trim(), 'Missing en documentation for ' + key);
            members.add(key);
        }
    }
    assert.ok(members.size > 0);
    for (const docs of [zhDocs, enDocs]) {
        for (const key of Object.keys(docs)) {
            if (/^@miliastra\/globaltype\/Enum\w+Items\.\w+$/.test(key) && !key.endsWith('.GetEnumItems')) {
                assert.ok(members.has(key), 'Undeclared enum member ' + key);
            }
        }
    }
});

test('package.json placeholders match package.nls.json and package.nls.zh-cn.json', () => {
    const manifestText = fs.readFileSync(path.join(__dirname, '../package.json'), 'utf8');
    const enNls = require('../package.nls.json');
    const zhNls = require('../package.nls.zh-cn.json');
    assert.deepEqual(Object.keys(zhNls).sort(), Object.keys(enNls).sort());
    for (const [, key] of manifestText.matchAll(/"%([a-zA-Z0-9._-]+)%"/g)) {
        assert.ok(enNls[key]?.trim(), 'Missing English NLS key: ' + key);
        assert.ok(zhNls[key]?.trim(), 'Missing Chinese NLS key: ' + key);
    }
});

test('Plan B locale resolution follows explicit overrides, VS Code language, and system locale', () => {
    const { resolveLocale, documentationFile, clientMessages } = loadTsModule('../client/src/locale.ts');
    assert.equal(resolveLocale('zh-cn', 'en', 'en-US'), 'zh-cn');
    assert.equal(resolveLocale('en', 'zh-cn', 'zh-CN'), 'en');
    assert.equal(resolveLocale('auto', 'zh-cn', 'en-US'), 'zh-cn');
    assert.equal(resolveLocale('auto', 'zh-tw', 'en-US'), 'zh-cn');
    assert.equal(resolveLocale('auto', 'en', 'zh-CN'), 'zh-cn');
    assert.equal(resolveLocale('auto', 'en-us', 'zh-Hans-CN'), 'zh-cn');
    assert.equal(resolveLocale('auto', 'en', 'en-US'), 'en');
    assert.equal(resolveLocale('auto', 'ja', 'zh-CN'), 'en');
    assert.equal(resolveLocale(undefined, 'en', 'en-GB'), 'en');
    assert.equal(documentationFile('zh-cn'), 'server/definitions/zh-cn.json');
    assert.equal(documentationFile('en'), 'server/definitions/en.json');
    assert.ok(clientMessages('zh-cn').statusRunning.includes('千星奇域'));
    assert.ok(clientMessages('en').statusRunning.includes('Miliastra'));
});

test('Lua block indentation balances branches and trailing comments', () => {
    const file = path.join(__dirname, '../language-configuration.json');
    const { config } = ts.readConfigFile(file, ts.sys.readFile);
    const increase = new RegExp(config.indentationRules.increaseIndentPattern);
    const decrease = new RegExp(config.indentationRules.decreaseIndentPattern);
    for (const [line, before, after] of [
        ['if ready then -- start', false, true],
        ['    elseif waiting then', true, true],
        ['    else -- fallback', true, true],
        ['    end', true, false],
        ['local data = { -- fields', false, true],
        ['    }', true, false],
        ['repeat', false, true],
        ['until ready', true, false],
        ['-- if ready then', false, false],
        ['elseifValue = 1', false, false],
        ['if ready then run() end', false, false],
    ]) {
        assert.deepEqual([decrease.test(line), increase.test(line)], [before, after], line);
    }
});

let grammar;
before(async () => {
    await onig.loadWASM(fs.readFileSync(require.resolve('vscode-oniguruma/release/onig.wasm')));
    const registry = new textmate.Registry({
        onigLib: Promise.resolve(onig),
        loadGrammar: async scope => scope === 'source.lua' ? require('../syntaxes/lua.tmLanguage.json') : null,
    });
    grammar = await registry.loadGrammar('source.lua');
});

function checkToken(line, word, scope, stack = textmate.INITIAL) {
    const result = grammar.tokenizeLine(line, stack);
    const token = result.tokens.find(t => line.slice(t.startIndex, t.endIndex) === word);
    assert.ok(token?.scopes.includes(scope), JSON.stringify({ line, word, scope, tokens: result.tokens }));
    return result.ruleStack;
}

test('escaped braces do not start interpolation or color the next line', () => {
    const stack = checkToken('local s = `\\{`', '\\{', 'constant.character.escape.lua');
    checkToken('local y = 2', 'local', 'storage.modifier.local.lua', stack);
    checkToken('local s = `\\{ {value} \\}`', 'value', 'variable.other.readwrite.lua');
});

test('function and type declarations do not consume ordinary expressions', () => {
    checkToken('functionName()', 'functionName', 'entity.name.function.lua');
    checkToken('local function run(x: number)', 'run', 'entity.name.function.lua');
    checkToken('if x.type ~= 1 then', 'then', 'keyword.control.lua');
    checkToken('if type (x) == "string" then', 'then', 'keyword.control.lua');
    checkToken('export type Box<T> = { value: T }', 'Box', 'entity.name.type.alias.lua');
});
