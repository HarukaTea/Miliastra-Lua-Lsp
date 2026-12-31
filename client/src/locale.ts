export type DocumentationLocale = 'zh-cn' | 'en';
export type ConfiguredLocale = 'auto' | DocumentationLocale;

export interface ClientMessages {
    missingServer: (target: string) => string;
    clientName: string;
    statusRunning: string;
    statusStopped: string;
    statusTooltip: string;
    workspaceUpdateError: string;
    settingsUpdateError: string;
    localeSwitchError: string;
}

function isChineseLocale(tag: string | undefined): boolean {
    return Boolean(tag && /^zh(?:[-_]|$)/i.test(tag.trim()));
}

function isEnglishLocale(tag: string | undefined): boolean {
    return Boolean(tag && /^en(?:[-_]|$)/i.test(tag.trim()));
}

export function detectSystemLocale(): string {
    try {
        return Intl.DateTimeFormat().resolvedOptions().locale || '';
    } catch {
        return '';
    }
}

export function resolveLocale(
    configured: string | undefined,
    vscodeLanguage: string,
    systemLocale: string = detectSystemLocale(),
): DocumentationLocale {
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

export function documentationFile(locale: DocumentationLocale): string {
    return locale === 'zh-cn' ? 'server/definitions/zh-cn.json' : 'server/definitions/en.json';
}

export function clientMessages(locale: DocumentationLocale): ClientMessages {
    if (locale === 'zh-cn') {
        return {
            missingServer: (target: string) =>
                '缺少千星奇域语言服务（' + target + '）。请安装对应平台的 VSIX，从源码运行请先执行 npm run build:server。',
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
        missingServer: (target: string) =>
            'Missing Miliastra Wonderland language server (' + target + '). Install the VSIX for your platform, or run npm run build:server when running from source.',
        clientName: 'Miliastra Wonderland Luau LSP',
        statusRunning: 'Miliastra LSP',
        statusStopped: 'Miliastra LSP (Stopped)',
        statusTooltip: 'Miliastra Wonderland Luau Language Server',
        workspaceUpdateError: 'Failed to update Miliastra Wonderland language server workspace',
        settingsUpdateError: 'Failed to update Miliastra Wonderland language server settings',
        localeSwitchError: 'Failed to switch Miliastra Wonderland language server documentation language',
    };
}
