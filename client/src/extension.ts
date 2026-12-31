import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { Executable, LanguageClient, LanguageClientOptions, SemanticTokensRegistrationType, State } from 'vscode-languageclient/node';
import { clientMessages, documentationFile, DocumentationLocale, resolveLocale } from './locale';

let client: LanguageClient | undefined;
let clientLifecycle: Promise<void> = Promise.resolve();
const serverSettingSections = ['completion', 'diagnostics', 'hint', 'runtime', 'signatureHelp', 'workspace'];

function configuredLocale(): DocumentationLocale {
    const setting = vscode.workspace.getConfiguration('miliastraLsp').get<string>('locale');
    return resolveLocale(setting, vscode.env.language);
}

function serverArgs(context: vscode.ExtensionContext, locale: DocumentationLocale): string[] {
    return [
        'lsp',
        '--stdio',
        '--base-luaurc=' + context.asAbsolutePath('server/default.luaurc'),
        '--definitions=@miliastra=' + context.asAbsolutePath('server/definitions/miliastra.d.luau'),
        '--documentation=' + context.asAbsolutePath(documentationFile(locale)),
    ];
}

function serverSettings(uri?: vscode.Uri) {
    const config = vscode.workspace.getConfiguration('miliastraLsp', uri ?? null);
    const hints = config.get<boolean>('hint.enable');
    return {
        platform: { type: 'standard' },
        types: { roblox: false },
        sourcemap: { enabled: false },
        require: { modulePaths: config.get<string[]>('runtime.path') },
        ignoreGlobs: config.get<string[]>('workspace.ignoreDir'),
        index: { maxFiles: config.get<number>('workspace.maxPreload') },
        diagnostics: { enabled: config.get<boolean>('diagnostics.enable') },
        completion: {
            enabled: config.get<boolean>('completion.enable'),
            addParentheses: config.get<boolean>('completion.callParenthesess'),
            showParams: config.get<boolean>('completion.showParams'),
            autocompleteEnd: config.get<boolean>('completion.endAutocompletion'),
            alwaysShowMethods: config.get<boolean>('completion.alwaysShowMethods'),
            showDeprecatedItems: config.get<boolean>('completion.deprecatedMembers'),
        },
        signatureHelp: { enabled: config.get<boolean>('signatureHelp.enable') },
        inlayHints: {
            parameterNames: hints && config.get<boolean>('hint.paramName') ? 'all' : 'none',
            parameterTypes: hints && config.get<boolean>('hint.paramType'),
            variableTypes: hints && config.get<boolean>('hint.variableType'),
            functionReturnTypes: hints && config.get<boolean>('hint.returnType'),
        },
    };
}

function useSemanticColor(document: vscode.TextDocument) {
    return vscode.workspace.getConfiguration('miliastraLsp', document.uri).get('color.mode') === 'Semantic';
}

export async function activate(context: vscode.ExtensionContext) {
    let currentLocale = configuredLocale();
    const executable = process.platform === 'win32' ? 'luau-lsp.exe' : 'luau-lsp';
    const target = process.platform + '-' + process.arch;
    const command = context.asAbsolutePath(path.join('server', 'native', target, executable));
    if (!fs.existsSync(command)) {
        throw new Error(clientMessages(currentLocale).missingServer(target));
    }
    const options: LanguageClientOptions = {
        documentSelector: [
            { language: 'lua', scheme: 'file' },
            { language: 'lua', scheme: 'untitled' },
        ],
        middleware: {
            workspace: {
                // The server registers for every VS Code setting. The scoped listener below owns notifications.
                didChangeConfiguration: async () => {},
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
    const serverOptions: Executable = { command, args: serverArgs(context, currentLocale) };
    const service = new LanguageClient('miliastraLsp', clientMessages(currentLocale).clientName, serverOptions, options);
    client = service;
    context.subscriptions.push(
        service.onNotification('$/command', (params) => {
            if (params.command === 'cursorMove') {
                return vscode.commands.executeCommand('cursorMove', params.data);
            }
        }),
        vscode.commands.registerCommand('miliastraLsp.rename', async (uri: string, position: { line: number; character: number }) => {
            const editor = vscode.window.activeTextEditor;
            if (editor && editor.document.uri.toString() === vscode.Uri.parse(uri).toString()) {
                const pos = new vscode.Position(position.line, position.character);
                editor.selection = new vscode.Selection(pos, pos);
                await vscode.commands.executeCommand('editor.action.rename');
            }
        }),
    );
    const status = vscode.window.createStatusBarItem();
    function updateStatus() {
        const msg = clientMessages(currentLocale);
        status.text = service.isRunning() ? msg.statusRunning : msg.statusStopped;
        status.tooltip = msg.statusTooltip;
        if (vscode.workspace.getConfiguration('miliastraLsp', vscode.window.activeTextEditor?.document.uri ?? null).get('window.statusBar')) {
            status.show();
        } else {
            status.hide();
        }
    }
    context.subscriptions.push(status, service.onDidChangeState(updateStatus),
        vscode.window.onDidChangeActiveTextEditor(updateStatus),
        vscode.workspace.onDidChangeWorkspaceFolders(() => {
            // The native server advertises changeNotifications=false; restart to resync folders and open buffers.
            clientLifecycle = clientLifecycle.then(async () => {
                await service.stop();
                await service.start();
            }).catch(error => service.error(clientMessages(currentLocale).workspaceUpdateError, error, 'force'));
        }),
        vscode.workspace.onDidChangeConfiguration(event => {
            if (event.affectsConfiguration('miliastraLsp.locale')) {
                const nextLocale = configuredLocale();
                if (nextLocale !== currentLocale) {
                    currentLocale = nextLocale;
                    updateStatus();
                    clientLifecycle = clientLifecycle.then(async () => {
                        serverOptions.args = serverArgs(context, currentLocale);
                        await service.stop();
                        await service.start();
                        updateStatus();
                    }).catch(error => service.error(clientMessages(currentLocale).localeSwitchError, error, 'force'));
                    return;
                }
            }
            if (event.affectsConfiguration('miliastraLsp.window.statusBar')) {
                updateStatus();
            }
            if (service.state !== State.Running) return;
            if (event.affectsConfiguration('miliastraLsp.color.mode')) {
                const feature = service.getFeature(SemanticTokensRegistrationType.method);
                const providers = new Set(vscode.workspace.textDocuments.map(document => feature.getProvider(document)));
                for (const provider of providers) {
                    provider?.onDidChangeSemanticTokensEmitter.fire();
                }
            }
            if (serverSettingSections.some(section => event.affectsConfiguration('miliastraLsp.' + section))) {
                void service.sendNotification('workspace/didChangeConfiguration', { settings: null })
                    .catch(error => service.error(clientMessages(currentLocale).settingsUpdateError, error));
            }
        }));
    clientLifecycle = service.start();
    await clientLifecycle;
    updateStatus();
}

export function deactivate() {
    return clientLifecycle.then(() => client?.stop());
}
