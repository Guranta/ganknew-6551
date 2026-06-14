#!/bin/bash
set -e

# === Ganknews SSL 证书配置脚本 ===
# 用法: ./scripts/setup-ssl.sh your-domain.com

DOMAIN=$1
if [ -z "$DOMAIN" ]; then
    echo "用法: ./scripts/setup-ssl.sh your-domain.com"
    echo "示例: ./scripts/setup-ssl.sh news.example.com"
    exit 1
fi

echo "========================================"
echo "  Ganknews SSL 配置"
echo "  域名: $DOMAIN"
echo "========================================"

# 1. 确保域名已解析到服务器
read -p "确认 $DOMAIN 已解析到本服务器IP? (y/N) " confirm
if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
    echo "请先在 DNS 设置中添加 A 记录指向本服务器 IP"
    exit 1
fi

# 2. 生成 SSL Nginx 配置
echo "[1/4] 生成 Nginx SSL 配置..."
cat nginx/nginx.ssl.conf.template | sed "s/DOMAIN_PLACEHOLDER/$DOMAIN/g" > nginx/nginx.ssl.conf

# 3. 申请证书
echo "[2/4] 申请 Let's Encrypt 证书..."
docker compose run --rm certbot certonly \
    --webroot \
    --webroot-path=/var/www/certbot \
    --email admin@$DOMAIN \
    --agree-tos \
    --no-eff-email \
    -d $DOMAIN

if [ $? -ne 0 ]; then
    echo "证书申请失败！请检查："
    echo "  1. 域名是否已正确解析到本服务器"
    echo "  2. 80 端口是否被防火墙拦截"
    echo "  3. Nginx 是否已在运行（先启动: docker compose up -d nginx）"
    exit 1
fi

# 4. 切换到 SSL 配置
echo "[3/4] 切换 Nginx 到 HTTPS 模式..."
mv nginx/nginx.conf nginx/nginx.conf.bak
cp nginx/nginx.ssl.conf nginx/nginx.conf

# 5. 重启 Nginx
echo "[4/4] 重启服务..."
docker compose restart nginx

echo ""
echo "========================================"
echo "  SSL 配置完成！"
echo "  访问: https://$DOMAIN"
echo "========================================"
echo ""
echo "证书将在 90 天后过期，添加定时任务自动续期:"
echo "  echo '0 3 * * * cd $(pwd) && docker compose run --rm certbot renew && docker compose restart nginx' | sudo crontab -"
