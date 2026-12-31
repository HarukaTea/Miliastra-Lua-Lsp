"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.clientMessages = exports.documentationFile = exports.resolveLocale = exports.detectSystemLocale = void 0;
function isChineseLocale(tag) {
    return Boolean(tag && /^zh(?:[-_]|$)/i.test(tag.trim()));
}
function isEnglishLocale(tag) {
    return Boolean(tag && /^en(?:[-_]|$)/i.test(tag.trim()));
}
function detectSystemLocale() {
    try {
        return Intl.DateTimeFormat().resolvedOptions().locale || '';
    }
    catch (_a) {
        return '';
    }
}
exports.detectSystemLocale = detectSystemLocale;
function resolveLocale(configured, vscodeLanguage, systemLocale = detectSystemLocale()) {
    const normalized = (configured || 'auto').trim().toLowerCase();
    if (isChineseLocale(normalized)) {
        return 'zh-cn';
    }
    if (isEnglishLocale(normalized)) {
        return 'en';
    }
    if (isChineseLocale(vscodeLanguage)) {
        return 'zh-cn';
    }
    if (isEnglishLocale(vscodeLanguage) && isChineseLocale(systemLocale)) {
        return 'zh-cn';
    }
    return 'en';
}
exports.resolveLocale = resolveLocale;
function documentationFile(locale) {
    return locale === 'zh-cn' ? 'server/definitions/zh-cn.json' : 'server/definitions/en.json';
}
exports.documentationFile = documentationFile;
function clientMessages(locale) {
    if (locale === 'zh-cn') {
        return {
            missingServer: (target) => '缺少千星奇域语言服务（' + target + '）。请安装对应平台的 VSIX，从源码运行请先执行 npm run build:server。',
            clientName: '千星奇域 Luau LSP',
            statusRunning: '千星奇域 LSP',
            statusStopped: '千星奇域 LSP（已停止）',
            statusTooltip: '千星奇域 Luau 语言服务',
            workspaceUpdateError: '更新千星奇域语言服务的工作区失败',
            settingsUpdateError: '更新千星奇域语言服务设置失败',
            localeSwitchError: '切换千星奇域语言服务文档语言失败',
        };
    }
    return {
        missingServer: (target) => 'Missing Miliastra Wonderland language server (' + target + '). Install the VSIX for your platform, or run npm run build:server when running from source.',
        clientName: 'Miliastra Wonderland Luau LSP',
        statusRunning: 'Miliastra LSP',
        statusStopped: 'Miliastra LSP (Stopped)',
        statusTooltip: 'Miliastra Wonderland Luau Language Server',
        workspaceUpdateError: 'Failed to update Miliastra Wonderland language server workspace',
        settingsUpdateError: 'Failed to update Miliastra Wonderland language server settings',
        localeSwitchError: 'Failed to switch Miliastra Wonderland language server documentation language',
    };
}
exports.clientMessages = clientMessages;
//# sourceMappingURL=locale.js.map