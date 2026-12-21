// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: deep-green; icon-glyph: share-square; share-sheet-inputs: url, plain-text;

const homepage = 'https://seanyim.github.io/';
const workflow = 'https://api.github.com/repos/Seanyim/seanyim.github.io/actions/workflows/share-x-post.yml';
const tokenKey = 'seanyim.homepage.iphone-share.github-token';

class ShareError extends Error {}

function publicPost(values) {
    for (const value of values) {
        if (typeof value !== 'string') continue;
        const links = value.match(/https:\/\/[^\s<>"']+/gi) || [];
        for (const link of links) {
            const candidate = link.replace(/[)\],.!;]+$/, '');
            const match = /^https:\/\/(?:(?:www|mobile)\.)?(?:x|twitter)\.com\/([a-z0-9_]{1,15}|i\/web)\/status\/([0-9]{1,22})(?:\/(?:photo|video)\/[1-9][0-9]*)?\/?(?:[?#]\S*)?$/i.exec(candidate);
            if (!match) continue;
            const account = match[1].toLowerCase() === 'i' ? 'i/web' : match[1];
            return 'https://x.com/' + account + '/status/' + match[2];
        }
    }
    return null;
}

async function github(token, share) {
    const request = new Request(share ? workflow + '/dispatches' : workflow);
    request.timeoutInterval = 15;
    request.onRedirect = () => null;
    const headers = {
        'Accept': 'application/vnd.github+json',
        'Authorization': 'Bearer ' + token,
        'X-GitHub-Api-Version': '2026-03-10',
        'User-Agent': 'Sean-Homepage-iPhone-Share',
    };
    if (share) {
        request.method = 'POST';
        headers['Content-Type'] = 'application/json';
        request.body = JSON.stringify({
            ref: 'main',
            inputs: { post_url: share.url, repost: share.repost },
            return_run_details: true,
        });
    }
    request.headers = headers;
    const raw = await request.loadString();
    const status = request.response.statusCode;
    if (status < 200 || status >= 300) {
        if (status === 401) throw new ShareError('The GitHub token is invalid or expired. Run this script in Scriptable to replace it.');
        if (status === 403 || status === 404) {
            throw new ShareError('Give the token access to seanyim.github.io with Actions set to Read and write.');
        }
        throw new ShareError('GitHub returned HTTP ' + status + '. The post was not queued.');
    }
    return raw ? JSON.parse(raw) : null;
}

function dialog(title, message) {
    const alert = new Alert();
    alert.title = title;
    alert.message = message;
    return alert;
}

async function setup() {
    const prompt = dialog('Connect your homepage', 'Paste the fine-grained GitHub token for seanyim.github.io.');
    prompt.addSecureTextField('github_pat_…', '');
    prompt.addAction('Save token');
    prompt.addCancelAction('Cancel');
    if (await prompt.presentAlert() < 0) return;

    const token = prompt.textFieldValue(0).trim();
    if (!/^github_pat_[a-z0-9_]+$/i.test(token)) {
        throw new ShareError('Use a fine-grained GitHub token that starts with github_pat_.');
    }

    const result = await github(token);
    if (!result || result.state !== 'active' || result.path !== '.github/workflows/share-x-post.yml') {
        throw new ShareError('The Share an X post workflow is unavailable.');
    }

    Keychain.set(tokenKey, token);
    const ready = dialog('Ready to share', 'In X, tap Share Post via, then Run Script and Share to Homepage.');
    ready.addAction('Done');
    await ready.presentAlert();
}

async function main() {
    const shortcutInput = Array.isArray(args.shortcutParameter) ? args.shortcutParameter : [args.shortcutParameter];
    const shared = [...args.urls, ...args.plainTexts, ...shortcutInput].filter(value => typeof value === 'string');
    if (!shared.length && config.runsInApp && !config.runsInActionExtension) {
        await setup();
        return;
    }

    const url = publicPost(shared);
    if (!url) throw new ShareError('Open the original public X post, then share it from the post detail.');
    if (!Keychain.contains(tokenKey)) throw new ShareError('Open Share to Homepage in Scriptable once to connect your GitHub token.');

    const confirm = dialog('Share to Homepage', 'Publish this public X embed on your homepage?');
    confirm.addAction('Share post');
    confirm.addAction('Share as repost');
    confirm.addCancelAction('Cancel');
    const choice = await confirm.presentAlert();
    if (choice < 0) return;

    await github(Keychain.get(tokenKey), { url, repost: choice === 1 });
    const done = dialog('Share queued', 'The full embed will appear after GitHub finishes publishing it.');
    done.addAction('Done');
    done.addAction('View homepage');
    if (await done.presentAlert() === 1) Safari.open(homepage);
}

try {
    await main();
} catch (error) {
    const message = error instanceof ShareError
        ? error.message : 'The connection failed. Check your internet connection and try again.';
    const failure = dialog('Couldn’t share', message);
    failure.addAction('OK');
    await failure.presentAlert();
} finally {
    Script.complete();
}
