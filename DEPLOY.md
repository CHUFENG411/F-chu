# 部署与运维现状

> 这份文件是「上下文会清空、但状态不能丢」的落点。每次重大部署后更新它。

## 线上

- **产品地址**：https://yidou.art/xingtu/
- **母品牌首页**：https://yidou.art/（一斗须臾，含星圖入口卡片）
- **塔罗**（原有，未动）：https://yidou.art/tarot.html
- 服务器：`ubuntu@43.135.182.109`（腾讯云**硅谷**节点，美国 → **无需 ICP 备案**，也解释了为何能直接跑）
- SSH/sudo 密码：见本地部署脚本约定（明文，上线后换 SSH key）。原脚本 `deploy-yidou.sh`。

## 架构

```
nginx (443, /etc/nginx/sites-available/yidou.art)
  /            → /var/www/yidou.art   （静态首页 index.html + tarot.html）
  /xingtu/     → symlink /var/www/yidou.art/xingtu → /opt/xingtu/demo
  /web/ /vendor/ → alias /opt/xingtu/{web,vendor}
  /api/        → proxy_pass 127.0.0.1:4173   （Python 服务）

systemd: xingtu.service → /opt/xingtu/.venv/bin/python server.py  （端口 4173）
代码在 /opt/xingtu，DeepSeek key 在 /opt/xingtu/.env（权限 600）
```

## 部署流程（改代码后）

1. 本地改 `engine/ data/ server.py demo/index.html web/api.js` 等
2. `./.venv/bin/python -c "import server"` 本地导入自检
3. scp 上传对应文件到 `/opt/xingtu/...`
4. **清 pycache**：`find /opt/xingtu -name __pycache__ -type d -exec rm -rf {} +`（改 Python 必做，否则跑旧代码——踩过两次）
5. `sudo systemctl restart xingtu`
6. 前端改 `demo/index.html` 不需重启服务，但要覆盖 `/opt/xingtu/demo/index.html`
7. `/api/usage` 冒烟

## 已上线功能

- 起盘（32省183城滚轮，省份→城市联动）、揭示动画、解读、**AI 真对话（DeepSeek）**、分享/保存 UI
- AI 对话：入口改写算命式提问；完整生成后先做出口审查，违规表达受控重写，合格后才下发；引导问题为**用户视角追问**
- 出生信息、聊天历史、起盘和 PNG 请求全部使用 POST，不进入浏览器历史与访问 URL
- 限流（`engine/guard.py`）：单 IP 100 次/天（开场不占个人次数）、全站 1000 次/天
- 2026-08-09 部署提交 `ffcf885`；部署前备份：`/opt/xingtu/.deploy-backups/pre-ffcf885-20260809-103741.tar.gz`

## 待办 / 已知问题

- 大模型登记（AI 占卜在网信办整治名单——内测发链接可，**公开投放前必须做登记 + 定性为「自我觉察」**）
- 限额目前在进程内存中，服务重启会清零；正式计费或扩大流量前需要持久化
- `paid=1` 仍是原型参数，没有真实订单、支付回调与服务端用户身份，不能按正式付费产品使用
- 变体池只写了太阳双子一条示范（copy.toml），其余待扩

## 踩过的坑（别再犯）

1. **cairosvg 在 Linux 不做多字体 fallback**：`font-family` 列表第一项不存在就整批掉字。→ 按平台给单字体名（`chart_svg.py` 顶部 `_IS_LINUX`）。符号字体只有 **DejaVu Sans** 全覆盖 23 个占星符号。
2. **浏览器里符号变 emoji**：内联 SVG 在用户设备渲染，手机没占星字体→fallback emoji。→ `render(embed_fonts=True)` 把 4KB 符号子集（`data/symbol_font.py`）base64 嵌进 SVG。PNG 路径用 `embed_fonts=False`。
3. **TDZ 崩整页**：`coverIntro()` 若在 `const $` 定义前调用 → `Cannot access '$' before initialization` → 脚本中断 → 全部函数未定义 → **页面空白+按钮无反应**。→ `coverIntro()` 必须放脚本**最末尾**。
4. **nginx alias/root 反复弄坏**：多轮手改把 `/api/` proxy 块删过、缩进坏过。→ 现在用 symlink 服务 /xingtu/，配置已理干净。
5. **DNS 劫持**（用户端）：VPN/加速器把 yidou.art 解析到 `198.18.x.x`（保留测试段）→ 打不开。真实 IP `43.135.182.109`。让用户关 VPN / 刷 DNS。
6. **pycache 缓存**：改 Python 部署后 `/api/cities` 还返回旧数据，清缓存重启才生效。

## 排障工具

- 服务器有 node v22 + jsdom（`/tmp/nm`）：可加载线上页面抓运行时 JS 错误（比盲改高效）
- curl 中文城市名要 URL 编码，否则 shell 传参乱码回落北京
