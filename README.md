# Ganknews

基于 6551 API 的推特监控平台，支持实时推文推送、历史查询、批量导出和 Telegram 通知。

## 功能

- **实时监控**: WebSocket 长连接，监控账户有新动态即时推送
- **批量导入**: 支持粘贴多个用户名一次性导入
- **历史查询**: 按账户查看历史推文，支持媒体展示
- **多选导出**: 选择多个账户，导出 CSV / JSON
- **Telegram 推送**: 实时推文转发到 Telegram Channel / 群组 / 个人
- **Neo-Brutalist UI**: 参考 raft.build 风格，Space Grotesk + Space Mono 字体

## 快速部署

### 1. 克隆仓库
```bash
git clone https://github.com/Guranta/ganknew-6551.git
cd ganknew-6551
```

### 2. 配置环境变量
```bash
cp .env.example .env
# 编辑 .env，设置 DB_PASSWORD
```

### 3. 启动
```bash
docker compose up -d --build
```

### 4. 首次设置
访问 `http://你的服务器IP`，会自动跳转到初始化页面：
1. 设置访问密码
2. 填入 6551 API Token（从 https://6551.io/mcp 获取）
3. 完成 — WebSocket 自动连接，开始监控

---

## 绑定域名 + HTTPS

### 1. DNS 解析
在你的域名服务商添加 A 记录：
```
类型: A
主机: news（或 @）
记录值: 你的服务器IP
```

### 2. 申请 SSL 证书
```bash
./scripts/setup-ssl.sh news.example.com
```
脚本会自动：
- 申请 Let's Encrypt 免费证书
- 切换 Nginx 到 HTTPS 模式
- HTTP 自动跳转 HTTPS
- 重启服务

完成后访问 `https://news.example.com` 即可。

### 3. 证书自动续期（可选）
```bash
# 添加定时任务，每天凌晨 3 点检查续期
(crontab -l 2>/dev/null; echo "0 3 * * * cd $(pwd) && docker compose run --rm certbot renew --quiet && docker compose restart nginx") | crontab -
```

## 后续配置

### 更换 6551 API Token
设置页 → 填入新 Token → 保存，WebSocket 自动重连。

### 配置 Telegram 推送
1. 在 Telegram 找 @BotFather 创建 Bot，获取 Bot Token
2. 获取 Chat ID（个人）或 Channel 用户名（如 @mychannel）
3. 设置页 → Telegram 推送 → 填入 Bot Token + Chat ID → 启用 → 保存
4. 点击「测试推送」验证

## 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | Python + FastAPI |
| 数据库 | PostgreSQL |
| 实时推送 | SSE (Server-Sent Events) |
| WebSocket | 6551 API WebSocket |
| 前端 | Jinja2 + 原生 CSS/JS |
| 字体 | Space Grotesk + Space Mono |
| 部署 | Docker Compose |

## License

MIT
