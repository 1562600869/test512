#!/usr/bin/env python3
import sqlite3
import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bookmarks.db')


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


class BookmarkHandler(BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _send_html(self, html, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))

    def _get_body(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        return json.loads(body.decode('utf-8')) if body else {}

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == '/' or parsed.path == '/index.html':
            self._send_html(INDEX_HTML)
            return

        if parsed.path == '/api/bookmarks':
            params = parse_qs(parsed.query)
            search = params.get('search', [None])[0]
            category = params.get('category', [None])[0]
            if search:
                search = unquote(search)
            if category:
                category = unquote(category)
            self._send_json(self._get_bookmarks(search, category))
            return

        if parsed.path == '/api/categories':
            self._send_json(self._get_categories())
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == '/api/bookmarks':
            data = self._get_body()
            if not data.get('url') or not data.get('title'):
                self._send_json({'error': 'URL和标题不能为空'}, 400)
                return
            bookmark_id = self._add_bookmark(data)
            self._send_json({'id': bookmark_id, **data}, 201)
            return

        self.send_response(404)
        self.end_headers()

    def do_PUT(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith('/api/bookmarks/'):
            bookmark_id = int(parsed.path.split('/')[-1])
            data = self._get_body()
            if self._update_bookmark(bookmark_id, data):
                self._send_json({'id': bookmark_id, **data})
            else:
                self._send_json({'error': '未找到该记录'}, 404)
            return

        self.send_response(404)
        self.end_headers()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith('/api/bookmarks/'):
            bookmark_id = int(parsed.path.split('/')[-1])
            if self._delete_bookmark(bookmark_id):
                self._send_json({'success': True})
            else:
                self._send_json({'error': '未找到该记录'}, 404)
            return

        self.send_response(404)
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def _get_bookmarks(self, search=None, category=None):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        query = 'SELECT * FROM bookmarks WHERE 1=1'
        params = []

        if category and category != 'all':
            query += ' AND category = ?'
            params.append(category)

        if search:
            query += ' AND (title LIKE ? OR note LIKE ?)'
            params.extend([f'%{search}%', f'%{search}%'])

        query += ' ORDER BY created_at DESC'

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [dict(row) for row in rows]

    def _get_categories(self):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT DISTINCT category FROM bookmarks ORDER BY category')
        rows = cursor.fetchall()
        conn.close()
        return [row[0] for row in rows]

    def _add_bookmark(self, data):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO bookmarks (url, title, category, note) VALUES (?, ?, ?, ?)',
            (data['url'], data['title'], data.get('category', '未分类'), data.get('note', ''))
        )
        conn.commit()
        bookmark_id = cursor.lastrowid
        conn.close()
        return bookmark_id

    def _update_bookmark(self, bookmark_id, data):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE bookmarks SET url=?, title=?, category=?, note=? WHERE id=?',
            (data['url'], data['title'], data.get('category', '未分类'), data.get('note', ''), bookmark_id)
        )
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated

    def _delete_bookmark(self, bookmark_id):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM bookmarks WHERE id=?', (bookmark_id,))
        conn.commit()
        deleted = cursor.rowcount > 0
        conn.close()
        return deleted

    def log_message(self, format, *args):
        pass


INDEX_HTML = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>本地网址收藏夹</title>
<style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
        background: #f5f7fa;
        color: #333;
        padding: 20px;
        max-width: 1000px;
        margin: 0 auto;
    }
    h1 {
        text-align: center;
        margin-bottom: 24px;
        color: #2c3e50;
    }
    .toolbar {
        background: #fff;
        padding: 16px;
        border-radius: 8px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        margin-bottom: 20px;
        display: flex;
        gap: 12px;
        flex-wrap: wrap;
        align-items: center;
    }
    .toolbar input, .toolbar select {
        padding: 8px 12px;
        border: 1px solid #ddd;
        border-radius: 4px;
        font-size: 14px;
    }
    .toolbar input[type="text"] {
        flex: 1;
        min-width: 200px;
    }
    button {
        padding: 8px 16px;
        background: #3498db;
        color: #fff;
        border: none;
        border-radius: 4px;
        cursor: pointer;
        font-size: 14px;
        transition: background 0.2s;
    }
    button:hover { background: #2980b9; }
    button.danger { background: #e74c3c; }
    button.danger:hover { background: #c0392b; }
    button.secondary { background: #95a5a6; }
    button.secondary:hover { background: #7f8c8d; }

    .modal {
        display: none;
        position: fixed;
        top: 0; left: 0;
        width: 100%; height: 100%;
        background: rgba(0,0,0,0.5);
        z-index: 1000;
        justify-content: center;
        align-items: center;
    }
    .modal.show { display: flex; }
    .modal-content {
        background: #fff;
        padding: 24px;
        border-radius: 8px;
        width: 90%;
        max-width: 480px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.2);
    }
    .modal-content h2 {
        margin-bottom: 16px;
        color: #2c3e50;
    }
    .form-group {
        margin-bottom: 14px;
    }
    .form-group label {
        display: block;
        margin-bottom: 4px;
        font-size: 14px;
        font-weight: 500;
    }
    .form-group input, .form-group textarea {
        width: 100%;
        padding: 8px 12px;
        border: 1px solid #ddd;
        border-radius: 4px;
        font-size: 14px;
    }
    .form-group textarea {
        resize: vertical;
        min-height: 60px;
    }
    .modal-actions {
        display: flex;
        gap: 10px;
        justify-content: flex-end;
        margin-top: 16px;
    }

    .bookmark-list {
        display: grid;
        gap: 12px;
    }
    .bookmark-item {
        background: #fff;
        padding: 16px;
        border-radius: 8px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        transition: transform 0.2s, box-shadow 0.2s;
    }
    .bookmark-item:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 16px rgba(0,0,0,0.1);
    }
    .bookmark-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 8px;
    }
    .bookmark-title {
        font-size: 16px;
        font-weight: 600;
        color: #2c3e50;
        text-decoration: none;
        flex: 1;
        margin-right: 12px;
    }
    .bookmark-title:hover {
        color: #3498db;
        text-decoration: underline;
    }
    .bookmark-category {
        background: #ecf0f1;
        color: #7f8c8d;
        padding: 3px 10px;
        border-radius: 12px;
        font-size: 12px;
        margin-right: 12px;
    }
    .bookmark-actions {
        display: flex;
        gap: 8px;
    }
    .bookmark-actions button {
        padding: 4px 10px;
        font-size: 12px;
    }
    .bookmark-url {
        color: #95a5a6;
        font-size: 13px;
        margin-bottom: 6px;
        word-break: break-all;
    }
    .bookmark-note {
        color: #666;
        font-size: 13px;
        line-height: 1.5;
    }
    .empty-state {
        text-align: center;
        padding: 60px 20px;
        color: #95a5a6;
    }
    .empty-state p {
        margin-top: 8px;
    }
</style>
</head>
<body>
    <h1>🔖 本地网址收藏夹</h1>

    <div class="toolbar">
        <select id="categoryFilter">
            <option value="all">全部分类</option>
        </select>
        <input type="text" id="searchInput" placeholder="搜索标题或备注...">
        <button onclick="openModal()">+ 添加网址</button>
    </div>

    <div class="bookmark-list" id="bookmarkList"></div>

    <div class="modal" id="modal">
        <div class="modal-content">
            <h2 id="modalTitle">添加网址</h2>
            <form id="bookmarkForm" onsubmit="saveBookmark(event)">
                <input type="hidden" id="bookmarkId">
                <div class="form-group">
                    <label>URL *</label>
                    <input type="url" id="bookmarkUrl" required placeholder="https://example.com">
                </div>
                <div class="form-group">
                    <label>标题 *</label>
                    <input type="text" id="bookmarkTitle" required placeholder="网站名称">
                </div>
                <div class="form-group">
                    <label>分类</label>
                    <input type="text" id="bookmarkCategory" placeholder="学习、工作、娱乐..." list="categoryList">
                    <datalist id="categoryList"></datalist>
                </div>
                <div class="form-group">
                    <label>备注</label>
                    <textarea id="bookmarkNote" placeholder="可选，添加备注信息..."></textarea>
                </div>
                <div class="modal-actions">
                    <button type="button" class="secondary" onclick="closeModal()">取消</button>
                    <button type="submit">保存</button>
                </div>
            </form>
        </div>
    </div>

<script>
let currentSearch = '';
let currentCategory = 'all';

async function fetchBookmarks() {
    let url = '/api/bookmarks';
    const params = new URLSearchParams();
    if (currentSearch) params.append('search', currentSearch);
    if (currentCategory && currentCategory !== 'all') params.append('category', currentCategory);
    if (params.toString()) url += '?' + params.toString();

    const res = await fetch(url);
    return await res.json();
}

async function fetchCategories() {
    const res = await fetch('/api/categories');
    return await res.json();
}

async function renderBookmarks() {
    const bookmarks = await fetchBookmarks();
    const listEl = document.getElementById('bookmarkList');

    if (bookmarks.length === 0) {
        listEl.innerHTML = `
            <div class="empty-state">
                <h3>还没有收藏任何网址</h3>
                <p>点击右上角"添加网址"开始收藏吧！</p>
            </div>
        `;
        return;
    }

    listEl.innerHTML = bookmarks.map(b => `
        <div class="bookmark-item">
            <div class="bookmark-header">
                <a href="${escapeHtml(b.url)}" target="_blank" class="bookmark-title">${escapeHtml(b.title)}</a>
                <span class="bookmark-category">${escapeHtml(b.category || '未分类')}</span>
                <div class="bookmark-actions">
                    <button onclick="editBookmark(${b.id})">编辑</button>
                    <button class="danger" onclick="deleteBookmark(${b.id})">删除</button>
                </div>
            </div>
            <div class="bookmark-url">${escapeHtml(b.url)}</div>
            ${b.note ? `<div class="bookmark-note">${escapeHtml(b.note)}</div>` : ''}
        </div>
    `).join('');
}

async function renderCategories() {
    const categories = await fetchCategories();
    const filterEl = document.getElementById('categoryFilter');
    const datalistEl = document.getElementById('categoryList');

    filterEl.innerHTML = '<option value="all">全部分类</option>';
    categories.forEach(cat => {
        filterEl.innerHTML += `<option value="${escapeHtml(cat)}">${escapeHtml(cat)}</option>`;
    });
    filterEl.value = currentCategory;

    datalistEl.innerHTML = categories.map(cat =>
        `<option value="${escapeHtml(cat)}">`
    ).join('');
}

async function saveBookmark(e) {
    e.preventDefault();
    const id = document.getElementById('bookmarkId').value;
    const data = {
        url: document.getElementById('bookmarkUrl').value,
        title: document.getElementById('bookmarkTitle').value,
        category: document.getElementById('bookmarkCategory').value || '未分类',
        note: document.getElementById('bookmarkNote').value
    };

    if (id) {
        await fetch(`/api/bookmarks/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
    } else {
        await fetch('/api/bookmarks', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
    }

    closeModal();
    await renderBookmarks();
    await renderCategories();
}

async function editBookmark(id) {
    const bookmarks = await fetchBookmarks();
    const bookmark = bookmarks.find(b => b.id === id);
    if (!bookmark) return;

    document.getElementById('modalTitle').textContent = '编辑网址';
    document.getElementById('bookmarkId').value = bookmark.id;
    document.getElementById('bookmarkUrl').value = bookmark.url;
    document.getElementById('bookmarkTitle').value = bookmark.title;
    document.getElementById('bookmarkCategory').value = bookmark.category || '';
    document.getElementById('bookmarkNote').value = bookmark.note || '';
    document.getElementById('modal').classList.add('show');
}

async function deleteBookmark(id) {
    if (!confirm('确定要删除这个收藏吗？')) return;
    await fetch(`/api/bookmarks/${id}`, { method: 'DELETE' });
    await renderBookmarks();
    await renderCategories();
}

function openModal() {
    document.getElementById('modalTitle').textContent = '添加网址';
    document.getElementById('bookmarkForm').reset();
    document.getElementById('bookmarkId').value = '';
    document.getElementById('modal').classList.add('show');
}

function closeModal() {
    document.getElementById('modal').classList.remove('show');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

document.getElementById('searchInput').addEventListener('input', (e) => {
    currentSearch = e.target.value;
    renderBookmarks();
});

document.getElementById('categoryFilter').addEventListener('change', (e) => {
    currentCategory = e.target.value;
    renderBookmarks();
});

document.getElementById('modal').addEventListener('click', (e) => {
    if (e.target.id === 'modal') closeModal();
});

renderBookmarks();
renderCategories();
</script>
</body>
</html>
'''


def main():
    init_db()
    server = HTTPServer(('0.0.0.0', 8080), BookmarkHandler)
    print('✅ 网址收藏夹已启动')
    print('📍 访问地址: http://localhost:8080')
    print('📁 数据库文件: bookmarks.db')
    print('⌨️  按 Ctrl+C 停止服务')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n🛑 服务已停止')
        server.server_close()


if __name__ == '__main__':
    main()
