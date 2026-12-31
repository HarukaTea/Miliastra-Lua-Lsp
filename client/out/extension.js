"use strict";
var __awaiter = (this && this.__awaiter) || function (thisArg, _arguments, P, generator) {
    function adopt(value) { return value instanceof P ? value : new P(function (resolve) { resolve(value); }); }
    return new (P || (P = Promise))(function (resolve, reject) {
        function fulfilled(value) { try { step(generator.next(value)); } catch (e) { reject(e); } }
        function rejected(value) { try { step(generator["throw"](value)); } catch (e) { reject(e); } }
        function step(result) { result.done ? resolve(result.value) : adopt(result.value).then(fulfilled, rejected); }
        step((generator = generator.apply(thisArg, _arguments || [])).next());
    });
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.deactivate = exports.activate = void 0;
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");
const node_1 = require("vscode-languageclient/node");
const locale_1 = require("./locale");
let client;
let clientLifecycle = Promise.resolve();
const serverSettingSections = ['completion', 'diagnostics', 'hint', 'runtime', 'signatureHelp', 'workspace'];
function configuredLocale() {
    const setting = vscode.workspace.getConfiguration('miliastraLsp').get('locale');
    return (0, locale_1.resolveLocale)(setting, vscode.env.language);
}
function serverArgs(context, locale) {
    return [
        'lsp',
        '--stdio',
        '--base-luaurc=' + context.asAbsolutePath('server/default.luaurc'),
        '--definitions=@miliastra=' + context.asAbsolutePath('server/definitions/miliastra.d.luau'),
        '--documentation=' + context.asAbsolutePath((0, locale_1.documentationFile)(locale)),
    ];
}
function serverSettings(uri) {
    const config = vscode.workspace.getConfiguration('miliastraLsp', uri !== null && uri !== void 0 ? uri : null);
    const hints = config.get('hint.enable');
    return {
        platform: { type: 'standard' },
        types: { roblox: false },
        sourcemap: { enabled: false },
        require: { modulePaths: config.get('runtime.path') },
        ignoreGlobs: config.get('workspace.ignoreDir'),
        index: { maxFiles: config.get('workspace.maxPreload') },
        diagnostics: { enabled: config.get('diagnostics.enable') },
        completion: {
            enabled: config.get('completion.enable'),
            addParentheses: config.get('completion.callParenthesess'),
            showParams: config.get('completion.showParams'),
            autocompleteEnd: config.get('completion.endAutocompletion'),
            alwaysShowMethods: config.get('completion.alwaysShowMethods'),
            showDeprecatedItems: config.get('completion.deprecatedMembers'),
        },
        signatureHelp: { enabled: config.get('signatureHelp.enable') },
        inlayHints: {
            parameterNames: hints && config.get('hint.paramName') ? 'all' : 'none',
            parameterTypes: hints && config.get('hint.paramType'),
            variableTypes: hints && config.get('hint.variableType'),
            functionReturnTypes: hints && config.get('hint.returnType'),
        },
    };
}
function useSemanticColor(document) {
    return vscode.workspace.getConfiguration('miliastraLsp', document.uri).get('color.mode') === 'Semantic';
}
function activate(context) {
    return __awaiter(this, void 0, void 0, function* () {
        let currentLocale = configuredLocale();
        const executable = process.platform === 'win32' ? 'luau-lsp.exe' : 'luau-lsp';
        const target = process.platform + '-' + process.arch;
        const command = context.asAbsolutePath(path.join('server', 'native', target, executable));
        if (!fs.existsSync(command)) {
            throw new Error((0, locale_1.clientMessages)(currentLocale).missingServer(target));
        }
        const options = {
            documentSelector: [
                { language: 'lua', scheme: 'file' },
                { language: 'lua', scheme: 'untitled' },
            ],
            middleware: {
                workspace: {
                    // The server registers for every VS Code setting. The scoped listener below owns notifications.
                    didChangeConfiguration: () => __awaiter(this, void 0, void 0, function* () { }),
                    configuration: (params) => params.items.map(item => {
                        const scope = item.scopeUri ? vscode.Uri.parse(item.scopeUri) : undefined;
                        return item.section === 'luau-lsp'
                            ? serverSettings(scope)
                            : vscode.workspace.getConfiguration(undefined, scope).get(item.section || '');
                    }),
                },
                provideDocumentSemanticTokens: (doc, token, next) => useSemanticColor(doc) ? next(doc, token) : null,
                provideDocumentSemanticTokensEdits: (doc, id, token, next) => useSemanticColor(doc) ? next(doc, id, token) : null,
                provideDocumentRangeSemanticTokens: (doc, range, token, next) => useSemanticColor(doc) ? next(doc, range, token) : null,
            },
        };
        const serverOptions = { command, args: serverArgs(context, currentLocale) };
        const service = new node_1.LanguageClient('miliastraLsp', (0, locale_1.clientMessages)(currentLocale).clientName, serverOptions, options);
        client = service;
        context.subscriptions.push(service.onNotification('$/command', (params) => {
            if (params.command === 'cursorMove') {
                return vscode.commands.executeCommand('cursorMove', params.data);
            }
        }), vscode.commands.registerCommand('miliastraLsp.rename', (uri, position) => __awaiter(this, void 0, void 0, function* () {
            const editor = vscode.window.activeTextEditor;
            if (editor && editor.document.uri.toString() === vscode.Uri.parse(uri).toString()) {
                const pos = new vscode.Position(position.line, position.character);
                editor.selection = new vscode.Selection(pos, pos);
                yield vscode.commands.executeCommand('editor.action.rename');
            }
        })));
        const status = vscode.window.createStatusBarItem();
        function updateStatus() {
            var _a, _b;
            const msg = (0, locale_1.clientMessages)(currentLocale);
            status.text = service.isRunning() ? msg.statusRunning : msg.statusStopped;
            status.tooltip = msg.statusTooltip;
            if (vscode.workspace.getConfiguration('miliastraLsp', (_b = (_a = vscode.window.activeTextEditor) === null || _a === void 0 ? void 0 : _a.document.uri) !== null && _b !== void 0 ? _b : null).get('window.statusBar')) {
                status.show();
            }
            else {
                status.hide();
            }
        }
        context.subscriptions.push(status, service.onDidChangeState(updateStatus), vscode.window.onDidChangeActiveTextEditor(updateStatus), vscode.workspace.onDidChangeWorkspaceFolders(() => {
            // The native server advertises changeNotifications=false; restart to resync folders and open buffers.
            clientLifecycle = clientLifecycle.then(() => __awaiter(this, void 0, void 0, function* () {
                yield service.stop();
                yield service.start();
            })).catch(error => service.error((0, locale_1.clientMessages)(currentLocale).workspaceUpdateError, error, 'force'));
        }), vscode.workspace.onDidChangeConfiguration(event => {
            if (event.affectsConfiguration('miliastraLsp.locale')) {
                const nextLocale = configuredLocale();
                if (nextLocale !== currentLocale) {
                    currentLocale = nextLocale;
                    updateStatus();
                    clientLifecycle = clientLifecycle.then(() => __awaiter(this, void 0, void 0, function* () {
                        serverOptions.args = serverArgs(context, currentLocale);
                        yield service.stop();
                        yield service.start();
                        updateStatus();
                    })).catch(error => service.error((0, locale_1.clientMessages)(currentLocale).localeSwitchError, error, 'force'));
                    return;
                }
            }
            if (event.affectsConfiguration('miliastraLsp.window.statusBar')) {
                updateStatus();
            }
            if (service.state !== node_1.State.Running)
                return;
            if (event.affectsConfiguration('miliastraLsp.color.mode')) {
                const feature = service.getFeature(node_1.SemanticTokensRegistrationType.method);
                const providers = new Set(vscode.workspace.textDocuments.map(document => feature.getProvider(document)));
                for (const provider of providers) {
                    provider === null || provider === void 0 ? void 0 : provider.onDidChangeSemanticTokensEmitter.fire();
                }
            }
            if (serverSettingSections.some(section => event.affectsConfiguration('miliastraLsp.' + section))) {
                void service.sendNotification('workspace/didChangeConfiguration', { settings: null })
                    .catch(error => service.error((0, locale_1.clientMessages)(currentLocale).settingsUpdateError, error));
            }
        }));
        clientLifecycle = service.start();
        yield clientLifecycle;
        updateStatus();
    });
}
exports.activate = activate;
function deactivate() {
    return clientLifecycle.then(() => client === null || client === void 0 ? void 0 : client.stop());
}
exports.deactivate = deactivate;
//# sourceMappingURL=extension.js.map