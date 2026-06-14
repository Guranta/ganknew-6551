// === Ganknews Frontend JS ===

// SSE connection for real-time feed
let eventSource = null;
let feedContainer = null;

function initSSE() {
    feedContainer = document.getElementById('feed-container');
    if (!feedContainer) return;

    if (eventSource) eventSource.close();

    eventSource = new EventSource('/api/feed/stream');

    eventSource.onmessage = function(e) {
        try {
            const data = JSON.parse(e.data);
            if (data.type === 'connected') return;
            prependTweet(data);
        } catch (err) {
            console.error('SSE parse error:', err);
        }
    };

    eventSource.onerror = function() {
        console.log('SSE disconnected, reconnecting in 5s...');
        eventSource.close();
        setTimeout(initSSE, 5000);
    };
}

function getEventColor(eventType) {
    const colors = {
        'NEW_TWEET': 'var(--yellow)',
        'NEW_TWEET_REPLY': 'var(--cyan)',
        'NEW_TWEET_QUOTE': 'var(--lavender)',
        'NEW_RETWEET': 'var(--lime)',
        'NEW_FOLLOWER': 'var(--pink)',
        'NEW_UNFOLLOWER': 'var(--orange)',
        'DELETE': 'var(--pink)',
        'CA': 'var(--lime)',
        'CA_CREATE': 'var(--lime)',
        'UPDATE_NAME': 'var(--lavender)',
        'UPDATE_DESCRIPTION': 'var(--lavender)',
        'UPDATE_AVATAR': 'var(--lavender)',
        'UPDATE_BANNER': 'var(--lavender)',
        'TWEET_TOPPING': 'var(--orange)',
    };
    return colors[eventType] || 'var(--cream)';
}

function buildTweetHTML(data) {
    const content = data.content;
    const eventType = data.eventType || '';
    const eventLabel = data.eventLabel || eventType;
    const account = data.twAccount || '';
    const userName = data.twUserName || account;

    let text = '';
    let stats = '';
    let mediaHTML = '';
    let timeStr = data.createdAt || '';

    if (typeof content === 'object' && content !== null) {
        text = escapeHtml(content.text || '');
        stats = `
            <div class="tweet-stats">
                <span class="tweet-stat">❤️ ${content.favoriteCount || 0}</span>
                <span class="tweet-stat">🔁 ${content.retweetCount || 0}</span>
                <span class="tweet-stat">💬 ${content.replyCount || 0}</span>
                <span class="tweet-stat">👁 ${content.viewCount || 0}</span>
                <span class="tweet-time">${timeStr ? new Date(timeStr).toLocaleTimeString() : ''}</span>
            </div>
        `;

        if (content.media && content.media.length > 0) {
            const imgs = content.media.filter(m => m.type === 'photo' || !m.type).map(m =>
                `<img src="${m.url}" alt="" loading="lazy" onerror="this.parentElement.style.display='none'">`
            ).join('');
            mediaHTML = `<div class="tweet-media ${content.media.length === 1 ? 'single' : ''}">${imgs}</div>`;
        }

        if (content.id) {
            text += `\n\n🔗 <a href="https://x.com/${account}/status/${content.id}" target="_blank" style="text-decoration:underline">查看原推</a>`;
        }
    } else if (typeof content === 'string') {
        text = escapeHtml(content);
    } else if (Array.isArray(content)) {
        text = `${eventLabel}: ${content.length} 条记录`;
    }

    const initial = (userName || account || '?')[0].toUpperCase();
    const avatarHTML = content && content.userScreenName
        ? `<div class="tweet-avatar">${initial}</div>`
        : `<div class="tweet-avatar">${initial}</div>`;

    const eventColor = getEventColor(eventType);

    return `
        <div class="tweet-card new">
            <div class="tweet-header">
                ${avatarHTML}
                <div class="tweet-user-info">
                    <div class="tweet-display-name">${escapeHtml(userName)}</div>
                    <div class="tweet-username">@${escapeHtml(account)}</div>
                </div>
                <span class="tag-brutal tweet-event-tag" style="background:${eventColor}">${escapeHtml(eventLabel)}</span>
            </div>
            <div class="tweet-content">${text}</div>
            ${mediaHTML}
            ${stats}
        </div>
    `;
}

function prependTweet(data) {
    if (!feedContainer) return;
    const html = buildTweetHTML(data);
    feedContainer.insertAdjacentHTML('afterbegin', html);

    while (feedContainer.children.length > 100) {
        feedContainer.removeChild(feedContainer.lastChild);
    }

    const emptyState = document.getElementById('feed-empty');
    if (emptyState) emptyState.style.display = 'none';
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// === ACCOUNT MANAGEMENT ===

async function addAccount(form) {
    const formData = new FormData(form);
    const username = formData.get('username');
    if (!username || !username.trim()) {
        alert('请输入用户名');
        return;
    }

    try {
        const resp = await fetch('/api/accounts/add', { method: 'POST', body: formData });
        if (resp.ok) {
            form.reset();
            location.reload();
        } else {
            const err = await resp.json();
            alert('添加失败: ' + (err.detail || '未知错误'));
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function batchImport(form) {
    const formData = new FormData(form);
    const usernames = formData.get('usernames');
    if (!usernames || !usernames.trim()) {
        alert('请输入至少一个用户名');
        return;
    }

    try {
        const resp = await fetch('/api/accounts/batch-import', { method: 'POST', body: formData });
        const data = await resp.json();
        if (resp.ok) {
            let msg = `成功导入 ${data.success.length} 个账户`;
            if (data.failed && data.failed.length > 0) {
                msg += `\n失败 ${data.failed.length} 个: ${data.failed.map(f => '@' + f.username).join(', ')}`;
            }
            alert(msg);
            location.reload();
        } else {
            alert('导入失败: ' + (data.detail || '未知错误'));
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function deleteAccount(username) {
    if (!confirm(`确定删除 @${username} ?`)) return;

    try {
        const resp = await fetch(`/api/accounts/delete/${username}`, { method: 'POST' });
        if (resp.ok) {
            location.reload();
        } else {
            alert('删除失败');
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function updateAccountSettings(username) {
    const card = document.querySelector(`[data-account="${username}"]`);
    if (!card) return;

    const body = {};
    card.querySelectorAll('input[type="checkbox"]').forEach(cb => {
        body[cb.name] = cb.checked;
    });

    try {
        const resp = await fetch(`/api/accounts/update/${username}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        if (resp.ok) {
            showToast('设置已更新');
        } else {
            alert('更新失败');
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

// === HISTORY ===

async function loadHistory(username, limit = 50) {
    const container = document.getElementById('history-results');
    if (!container) return;

    if (!username) {
        container.innerHTML = '<div class="card-brutal-sm" style="padding:20px;text-align:center">请选择账户</div>';
        return;
    }

    container.innerHTML = '<div style="padding:20px;text-align:center">加载中...</div>';

    try {
        const resp = await fetch(`/api/tweets/history?username=${encodeURIComponent(username)}&limit=${limit}`);
        const tweets = await resp.json();

        if (!tweets || tweets.length === 0) {
            container.innerHTML = '<div class="card-brutal-sm" style="padding:20px;text-align:center">暂无历史推文</div>';
            return;
        }

        container.innerHTML = tweets.map(t => buildHistoryTweetHTML(t)).join('');
    } catch (e) {
        container.innerHTML = `<div class="card-brutal-sm" style="padding:20px">加载失败: ${e.message}</div>`;
    }
}

function buildHistoryTweetHTML(t) {
    const initial = (t.display_name || t.username || '?')[0].toUpperCase();
    return `
        <div class="tweet-card">
            <div class="tweet-header">
                <div class="tweet-avatar">${initial}</div>
                <div class="tweet-user-info">
                    <div class="tweet-display-name">${escapeHtml(t.display_name || t.username)}</div>
                    <div class="tweet-username">@${escapeHtml(t.username)}</div>
                </div>
                ${t.event_type ? `<span class="tag-brutal" style="background:${getEventColor(t.event_type)}">${t.event_type}</span>` : ''}
            </div>
            <div class="tweet-content">${escapeHtml(t.content || '')}</div>
            ${t.media_urls && t.media_urls.length > 0 ? `<div class="tweet-media ${t.media_urls.length === 1 ? 'single' : ''}">${t.media_urls.slice(0,4).map(u => `<img src="${u}" loading="lazy" onerror="this.parentElement.style.display='none'">`).join('')}</div>` : ''}
            <div class="tweet-stats">
                <span class="tweet-stat">❤️ ${t.favorite_count || 0}</span>
                <span class="tweet-stat">🔁 ${t.retweet_count || 0}</span>
                <span class="tweet-stat">💬 ${t.reply_count || 0}</span>
                <span class="tweet-time">${t.received_at ? new Date(t.received_at).toLocaleString() : ''}</span>
            </div>
        </div>
    `;
}

// === EXPORT ===

function toggleAccountCheckbox(username, checked) {
    // handled by form
}

async function doExport() {
    const checked = document.querySelectorAll('.export-account:checked');
    const usernames = Array.from(checked).map(cb => cb.value);

    if (usernames.length === 0) {
        alert('请选择至少一个账户');
        return;
    }

    const format = document.querySelector('input[name="format"]:checked').value;
    const limit = document.getElementById('export-limit')?.value || 500;

    try {
        const resp = await fetch('/api/tweets/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ usernames, format, limit: parseInt(limit) }),
        });

        if (resp.ok) {
            const blob = await resp.blob();
            const disposition = resp.headers.get('Content-Disposition');
            let filename = 'export';
            if (disposition) {
                const match = disposition.match(/filename=(.+)/);
                if (match) filename = match[1];
            }
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            a.click();
            URL.revokeObjectURL(url);
        } else {
            alert('导出失败');
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

function selectAllAccounts(checked) {
    document.querySelectorAll('.export-account').forEach(cb => cb.checked = checked);
}

// === SETTINGS ===

async function updateToken(form) {
    const formData = new FormData(form);
    try {
        const resp = await fetch('/api/settings/token', { method: 'POST', body: formData });
        const data = await resp.json();
        if (resp.ok) {
            alert('Token 更新成功！WebSocket 正在重连...');
            location.reload();
        } else {
            alert('更新失败: ' + (data.detail || ''));
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function updateTelegram(form) {
    const formData = new FormData(form);
    try {
        const resp = await fetch('/api/settings/telegram', { method: 'POST', body: formData });
        const data = await resp.json();
        if (resp.ok) {
            showToast('Telegram 设置已保存');
        } else {
            alert('保存失败');
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function testTelegram() {
    try {
        const resp = await fetch('/api/settings/telegram/test', { method: 'POST' });
        const data = await resp.json();
        if (data.success) {
            alert('测试推送成功！请检查 Telegram');
        } else {
            alert('测试失败: ' + data.message);
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

async function updatePassword(form) {
    const formData = new FormData(form);
    try {
        const resp = await fetch('/api/settings/password', { method: 'POST', body: formData });
        const data = await resp.json();
        if (resp.ok) {
            alert('密码已更新');
            form.reset();
        } else {
            alert('更新失败: ' + (data.detail || ''));
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
    }
}

// === UTILITY ===

function showToast(msg) {
    let toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        toast.style.cssText = 'position:fixed;bottom:20px;right:20px;background:var(--ink);color:var(--cream);padding:12px 20px;border:2px solid var(--ink);font-weight:600;z-index:9999;font-family:var(--font-display);box-shadow:var(--shadow)';
        document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.display = 'block';
    setTimeout(() => { toast.style.display = 'none'; }, 3000);
}

// === INIT ===
document.addEventListener('DOMContentLoaded', function() {
    if (document.getElementById('feed-container')) {
        initSSE();
    }
});
