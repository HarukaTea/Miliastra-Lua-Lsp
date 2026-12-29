const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { before, test } = require('node:test');
const ts = require('typescript');
const onig = require('vscode-oniguruma');
const textmate = require('vscode-textmate');

test('enum members and Chinese hover documentation agree', () => {
    const definitions = fs.readFileSync(path.join(__dirname, '../server/definitions/miliastra.d.luau'), 'utf8');
    const docs = require('../server/definitions/zh-cn.json');
    const members = new Set();
    for (const [, type, body] of definitions.matchAll(/^declare extern type (Enum\w+Items) with\r?\n([\s\S]*?)^end\b/gm)) {
        for (const [, name] of body.matchAll(/^\s*read (\w+):/gm)) {
            const key = '@miliastra/globaltype/' + type + '.' + name;
            assert.ok(docs[key]?.documentation?.trim(), 'Missing documentation for ' + key);
            members.add(key);
        }
    }
    assert.ok(members.size > 0);
    for (const key of Object.keys(docs)) {
        if (/^@miliastra\/globaltype\/Enum\w+Items\.\w+$/.test(key) && !key.endsWith('.GetEnumItems')) {
            assert.ok(members.has(key), 'Undeclared enum member ' + key);
        }
    }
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
