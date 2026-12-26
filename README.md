
<div align="center">

<img src="docs/banner.svg" alt="询盘助手：新询盘一到，手机先响；回个编号，客户就是你的。" width="100%">

<h3>外贸公共邮箱的 AI 值守员：抢先回复新询盘，顺手把每一封邮件变成客户资源</h3>

<p>
<img alt="version" src="https://img.shields.io/badge/version-2.0.0-6366f1?style=for-the-badge">
<img alt="docker" src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white">
<img alt="deepseek" src="https://img.shields.io/badge/AI-DeepSeek-4D6BFE?style=for-the-badge">
<img alt="nas" src="https://img.shields.io/badge/飞牛_NAS-一键部署-0EA5E9?style=for-the-badge">
</p>

<p>
<img alt="python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
<img alt="fastapi" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
<img alt="postgres" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white">
<img alt="react" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black">
<img alt="vite" src="https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white">
<img alt="tailwind" src="https://img.shields.io/badge/Tailwind-v4-06B6D4?logo=tailwindcss&logoColor=white">
<img alt="shadcn" src="https://img.shields.io/badge/shadcn%2Fui-000000?logo=shadcnui&logoColor=white">
<img alt="telegram" src="https://img.shields.io/badge/Telegram-26A5E4?logo=telegram&logoColor=white">
<img alt="feishu" src="https://img.shields.io/badge/飞书_%2F_Lark-00D6B9">
<img alt="tests" src="https://img.shields.io/badge/tests-30_passed-22C55E">
</p>

<p>
<a href="#-为什么需要它">为什么需要它</a> ·
<a href="#-核心功能">核心功能</a> ·
<a href="#-界面预览">界面预览</a> ·
<a href="#-5-分钟部署">5 分钟部署</a> ·
<a href="#-在手机上审核">手机审核</a> ·
<a href="#-可靠性设计">可靠性</a> ·
<a href="#-常见问题">常见问题</a>
</p>

</div>

---

## 🏁 为什么需要它

### 公共邮箱里，谁先回，客户就是谁的

很多外贸公司都有一个 `sales@` / `info@` 公共邮箱，**所有业务员都能登录**。规矩往往是：

> **谁先回复新客户的第一封询盘，这个客户就归谁。**

于是每天上演同一场赛跑：有人一直挂着 Outlook 刷新，有人在路上、在开会、在睡觉——询盘被别人先回了，客户也就没了。
而新客户的耐心同样有限：**海外买家通常同时询好几家，最先回复的那家，最可能拿到下一封邮件。**

**询盘助手替你守着这个邮箱。** 新询盘到达后，AI 判断它是不是真正的新客户，翻译成中文推到你的 Telegram 或飞书；
你在手机上看一眼、回一个编号，系统就以公共邮箱的身份 **“回复所有人”**，原邮件里的抄送一个不落。
从邮件到达到你手机响起，通常只要半分钟左右——在别人还没刷新收件箱的时候，你已经回完了。

### 它解决的问题

| 😩 以前 | 🚀 现在 |
|---|---|
| 得一直盯着公共邮箱，离开电脑就可能错过询盘 | 新询盘 **主动推送到手机**（Telegram / 飞书），走到哪都不漏 |
| 英文、西语、俄语……外语询盘要先复制去翻译 | AI 直接给出 **中文标题、中文全文、一句话摘要** |
| 一天几十封邮件，垃圾、营销、钓鱼混在一起 | **11 类自动分类**，诈骗与垃圾邮件直接隔离，只把真询盘推给你 |
| 回复要打开电脑、找邮件、点“全部回复”、核对抄送 | 手机上 **回一个编号**，自动“回复所有人”，并可存入“已发送” |
| 来往的客户、货代、供应商散落在邮件里，人走了资源也走了 | 每封有价值的邮件都被 **清洗进联系人库和公司库**，可搜索、可导出 Excel |
| 不知道 AI 花了多少钱、系统是不是还活着 | 网页控制台实时显示 **运行状态、AI 用量和费用、运行日志** |

---

## ✨ 核心功能

<table>
<tr>
<td width="50%" valign="top">

### ⚡ 新询盘秒级推送
- 每 20 秒检查一次收件箱和垃圾邮件文件夹（文件夹可选）
- DeepSeek 判断是不是 **新客户的第一封询盘**，并给出置信度
- 推送内容：中文标题、摘要、客户公司、国家、电话（自动识别国家）、意向产品
- 同时支持 **Telegram** 和 **飞书 / Lark**，可二选一或同时推送

</td>
<td width="50%" valign="top">

### 📮 一个编号，回复所有人
- 在聊天里回复 `001`，即以公共邮箱身份 **回复所有人**
- 原邮件的收件人、抄送全部保留，还能追加固定抄送（例如你自己的邮箱）
- 自动带上 `In-Reply-To` / `References`，客户那边显示为同一个对话
- 可设置“已发送”文件夹，回复会同步存进去，同事在 Outlook 里也看得到

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🧹 邮件清洗 · 客户资源库
- 每封邮件分为 11 类：新询盘、客户往来、货代、供应商、服务商、内部、通知、营销、垃圾、诈骗……
- 诈骗、垃圾、营销、通知 **不进资源库**，只留记录并定期清理
- 客户、货代、供应商等有价值来信，自动提取：**主营产品、国家、联系人姓名、邮箱、电话、职位、他抄送的所有人、签名里的同事**
- 按邮箱域名自动合并为公司，同一家公司的人聚在一起

</td>
<td width="50%" valign="top">

### 🖥️ 网页控制台
- **运行总览**：后台任务状态、今日数据、近 30 天邮件图表，可暂停 / 恢复
- **询盘审核**：看清将要发出的回复（收件人、抄送、正文）再确认
- **邮件记录 / 联系人 / 公司**：全文搜索、多条件筛选、编辑分类和备注
- **导出 Excel / CSV**、**AI 用量与费用统计**、**运行日志**
- 所有配置（邮箱、Telegram、飞书、DeepSeek、代理、回复模板）都在网页里填写，每项都有“测试连接”按钮

</td>
</tr>
</table>

### 🔄 一封询盘的旅程

```mermaid
sequenceDiagram
    autonumber
    participant C as 🌍 海外客户
    participant M as 📬 公共邮箱
    participant A as 🤖 询盘助手
    participant AI as 🧠 DeepSeek
    participant P as 📱 你的手机
    C->>M: 发来第一封询盘
    A->>M: 每 20 秒按 UID 只取新邮件
    A->>AI: 分类 + 翻译 + 提取联系人
    AI-->>A: 新客户询盘（置信度：高）
    A->>A: 写入联系人库 / 公司库，生成编号 001
    A->>P: 推送中文摘要（Telegram / 飞书）
    P->>A: 回复 “001”
    A->>C: 以公共邮箱身份“回复所有人”
    A->>M: 存入“已发送”（可选）
    A->>P: ✅ 编号 001 已回复
```

---

## 📸 界面预览

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dashboard-dark.png">
  <img src="docs/screenshots/dashboard.png" alt="运行总览" width="100%">
</picture>
<sub><b>运行总览</b>：今日数据、近 30 天邮件趋势、每个后台任务的实时状态（跟随系统自动切换深色模式）</sub>

</div>

<br>

<table>
<tr>
<td width="50%"><img src="docs/screenshots/tickets.png" alt="询盘审核"><p align="center"><sub><b>询盘审核</b>：发出前看清收件人、抄送和正文</sub></p></td>
<td width="50%"><img src="docs/screenshots/emails.png" alt="邮件记录"><p align="center"><sub><b>邮件详情</b>：中文整理 / 原文 / AI 提取信息</sub></p></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/contacts.png" alt="联系人"><p align="center"><sub><b>联系人</b>：他是谁、哪家公司、和谁一起发信</sub></p></td>
<td width="50%"><img src="docs/screenshots/companies.png" alt="公司"><p align="center"><sub><b>公司库</b>：按国家、分类、主营产品筛选并导出</sub></p></td>
</tr>
<tr>
<td colspan="2"><img src="docs/screenshots/usage.png" alt="AI 用量"><p align="center"><sub><b>AI 用量</b>：每天调用次数、tokens 和费用一目了然</sub></p></td>
</tr>
</table>

<sub>截图中的公司与联系人均为演示数据。</sub>

---

## 🚀 5 分钟部署

只需要一台能跑 Docker 的机器：飞牛 NAS、群晖、云服务器、甚至一台常开的电脑都行。

```bash
git clone https://github.com/jedliuai/email-first-reply-wins.git
cd email-first-reply-wins
cp .env.example .env          # 只需设置 POSTGRES_PASSWORD
docker compose up -d --build
```

然后浏览器打开 **`http://你的机器IP:18580`**：

1. **设置管理员密码**（第一次打开时）
2. **设置 → 邮箱**：填写公共邮箱账号、密码（或授权码）、IMAP / SMTP 地址，点「测试」
3. **设置 → AI 分析**：填写 DeepSeek API Key，可写一段公司简介帮助 AI 判断询盘
4. **设置 → 通知渠道**：选择 Telegram 或飞书，生成绑定码后在聊天里发送 `绑定 123456`
5. 回到「运行总览」，看到各项任务都是绿色就完成了 🎉

> [!TIP]
> 首次启动只记录当前邮箱位置，**不会处理以前的旧邮件**，也不会改变任何邮件的已读状态。想先观察效果，可以在「设置 → 自动回复」里打开 **演练模式**：一切照常运行，但不会真的发出邮件。

| 容器 | 作用 |
|---|---|
| `inquiry-agent` | 网页控制台 + 后台任务（收信、AI 分析、推送、聊天指令、定时清理） |
| `inquiry-agent-db` | PostgreSQL 16，存放全部数据，已针对持续写入调优 |

| 目录 | 内容 |
|---|---|
| `./pgdata` | 数据库 |
| `./data/raw` | 原始邮件 `.eml`（默认保留 180 天） |
| `./logs` | 程序日志 |

**备份**：`docker compose stop` 后复制整个目录。**升级**：拉取新代码后再执行一次 `docker compose up -d --build`。

---

## 📱 在手机上审核

<table>
<tr><th>你发送</th><th>效果</th></tr>
<tr><td><code>001</code> · <code>1 3 5</code> · <code>#1,#3</code></td><td>回复对应询盘（<b>整条消息只有编号</b>时才执行，聊天里随口提到数字不会误发）</td></tr>
<tr><td><code>跳过 001</code></td><td>不回复，标记为已跳过</td></tr>
<tr><td><code>绑定 123456</code></td><td>把当前私聊或群聊绑定为通知会话（绑定码在网页里生成，10 分钟有效）</td></tr>
<tr><td><code>帮助</code></td><td>查看全部指令</td></tr>
</table>

推送示例：

```text
📩 新客户询盘待审核
编号：001
识别置信度：high　文件夹：INBOX

邮件标题：询价：维生素 C 25 公斤桶装，CIF 曼萨尼约

邮件正文：
您好，我们是墨西哥的医药原料进口商 Medilab。我们对维生素 C（抗坏血酸）
BP/USP 感兴趣，25 公斤桶装，月用量约 2 个 20 尺柜。请报 CIF 曼萨尼约价格……

发件人邮箱：carlos@medilab-mx.example
公司：Medilab S.A. de C.V.（墨西哥）
产品：维生素 C

电话：
- +52 55 1234 5678（墨西哥）

一句话总结：墨西哥 Medilab 首次询价维生素 C，月需求 2 个柜，要求报 CIF 价和 COA。

回复 001 即自动回复所有人；回复「跳过 001」则不处理。没有你的确认，我不会发送任何邮件。
```

> [!NOTE]
> 未绑定的会话发来的消息一律忽略。回复失败（例如邮箱临时连不上）时会告诉你原因，处理好后 **再回一次编号** 即可重发。

---

## 🛡️ 可靠性设计

这是一个要 7×24 小时跑在 NAS 上、还会替你发邮件的程序，所以每一个环节都按“出错了也不能丢、不能乱发”来设计：

| 场景 | 处理方式 |
|---|---|
| 📥 **收信** | 按 IMAP UID 记录处理到哪一封，每次只下载新邮件；只读方式打开，同事先在 Outlook 点开过的邮件也不会漏 |
| 🔐 **邮箱密码错误** | 立即在控制台提示，10 分钟后才重试，避免邮箱因频繁登录失败被锁 |
| 🧠 **DeepSeek 故障** | 邮件排队重试 6 次（1 → 60 分钟递增），之后才用关键词兜底；兜底结果只推送明显像询盘的邮件，**不会刷屏** |
| 📱 **Telegram / 飞书断线** | 推送消息先写入数据库再发送，断线自动重试，**询盘不会丢** |
| ✉️ **重复回复** | 每个编号只能被“领取”一次，多人同时点也只会发一封 |
| 🔁 **后续往来** | 同一邮件往来里的后续邮件不重复推送，但其中的联系人照样入库 |
| 🪞 **自己的回复** | 识别系统自己发出的自动回复和多个文件夹里的重复邮件，直接跳过 |
| 🧽 **数据膨胀** | 原始邮件、垃圾邮件、运行日志按天数自动清理，天数可在网页调整 |
| 🔒 **网页安全** | 管理员密码 scrypt 加密存储，连续输错自动限流；修改密码后旧登录全部失效；密钥在网页上只显示为 `••••••••` |

### 收信中断时怎么排查

运行总览会显示邮件监控和外部连接状态。邮件检查失败会写入运行日志，相同错误连续出现时只记一次，恢复时另记一条。下载或保存失败会保留失败前的收信位置，后续轮询自动重试。遇到一直失败的邮件，请按日志中的文件夹和 UID 排查。

后台每 30 秒检查已配置的 AI 和飞书服务的 DNS 与 TCP 连接，不消耗 AI 额度。邮箱和聊天监听使用真实任务状态。持续异常满 60 秒后，`/api/health` 返回 HTTP 503，运行总览也会告警。Docker 按自身的探测间隔和重试次数更新健康状态。外部连接检查不验证 API 余额或权限。

收信、监听和外部连接持续异常时，系统会向已绑定渠道排队发送告警。若通知渠道也断网，消息可能延迟，恢复后只保留最新的待发状态。可使用独立的局域网监控工具检查 `/api/health`，这样即使通知渠道不可用也能发现故障。

若 NAS 能解析域名，应用日志却出现 `Temporary failure in name resolution`，检查应用容器的 `/etc/resolv.conf` 中的 `ExtServers`。变更 VPN 或 DNS 后，旧容器可能继续使用旧地址。确认局域网解析器可用后，在部署机器的 `.env` 中设置 `APP_DNS` 为该解析器的 IP 地址，再把下面的 DNS 配置合并到 `docker-compose.override.yml` 的 `app` 服务中，保留原有端口和其他配置。

```yaml
services:
  app:
    dns:
      - "${APP_DNS:?请先在 .env 中设置 APP_DNS}"
```

运行 `docker compose up -d --no-deps --force-recreate app` 使配置生效。保留数据库和各文件夹的 UID，核对收信、分析和推送进度。断网期间已从监控文件夹移除的邮件不会自动补回。

---

## 💰 费用

每封邮件只调用一次 DeepSeek（分类、翻译、提取一次完成），重复的提示词部分会命中 DeepSeek 缓存，按更低的价格计费。
以一封普通询盘约 2,000 输入 tokens、500 输出 tokens 估算，**每封约 ¥0.005，每天 100 封邮件大约 5 毛钱**。
实际花费在「AI 用量」页面逐日可查，单价可按 DeepSeek 官网调整。

---

## 🧱 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.12 · FastAPI · uvicorn · 后台线程 + 监督器（改设置即热重载，任务崩溃自动重启） |
| 数据库 | PostgreSQL 16 · psycopg3 连接池 · `pg_trgm` 三元组索引支撑模糊搜索 · 纯 SQL 迁移 |
| AI | DeepSeek（OpenAI 兼容接口，JSON 模式） |
| 消息 | Telegram Bot API（长轮询，支持 HTTP / SOCKS5 代理）· 飞书 / Lark 开放平台长连接 |
| 前端 | React 19 · Vite 6 · TypeScript · Tailwind CSS v4 · shadcn/ui · TanStack Query · Recharts |
| 部署 | 多阶段 Dockerfile（默认使用国内 npm / PyPI 镜像，NAS 上构建约 2 分钟）· Docker Compose |

<details>
<summary><b>📁 目录结构</b></summary>

```text
.
├── backend/inquiry_agent/
│   ├── main.py          # 启动入口：连接数据库、迁移、启动后台任务
│   ├── api.py           # 网页控制台的全部接口
│   ├── workers.py       # 收信 / 分析 / 推送 / 指令 / 清理 等后台任务与监督器
│   ├── service.py       # 业务核心：入库、AI 分析、生成询盘、回复、重试
│   ├── mailbox.py       # IMAP（按 UID 增量收信）与 SMTP
│   ├── mailparse.py     # 邮件解析、回复所有人的收件人规划
│   ├── ai.py            # DeepSeek 提示词与调用
│   ├── core.py          # 分类、电话国家识别、聊天指令解析
│   ├── contacts.py      # 联系人 / 公司清洗与合并
│   ├── channels.py      # Telegram 与飞书
│   ├── settings.py      # 网页可编辑的全部配置项
│   └── migrations/      # 数据库结构
├── frontend/            # React 控制台
├── tests/               # pytest（需要 PostgreSQL）
├── Dockerfile
└── docker-compose.yml
```

</details>

<details>
<summary><b>🧪 本地开发</b></summary>

```bash
# 后端测试（需要一个空的 PostgreSQL，测试会重建 public schema）
TEST_DATABASE_URL=postgresql://user:pass@host:5432/db python -m pytest -q

# 前端开发服务器（/api 代理到 http://localhost:8080，可用 API_TARGET 修改）
cd frontend && npm install && npm run dev
```

</details>

---

## ❓ 常见问题

<details>
<summary><b>会不会自己乱发邮件给客户？</b></summary>

不会。只有你在网页上点「确认回复所有人」，或在已绑定的聊天里发送 **只包含编号** 的消息时才会发信。想完全不发信，可以打开演练模式。
</details>

<details>
<summary><b>会影响同事使用公共邮箱吗？</b></summary>

不会。程序以只读方式读取邮件，不会把邮件标为已读，也不会移动或删除任何邮件。唯一的写入是（在你设置了“已发送”文件夹时）把你确认发出的回复存进去。
</details>

<details>
<summary><b>以前的邮件会被处理吗？</b></summary>

不会。首次启动时只记下每个文件夹当前的位置，之后到达的邮件才会被分析。
</details>

<details>
<summary><b>数据存在哪里？安全吗？</b></summary>

全部数据都在你自己的机器上（`./pgdata` 和 `./data`）。只有邮件正文会发送给 DeepSeek 做分析，推送摘要会发到你选择的 Telegram / 飞书。
</details>

<details>
<summary><b>国内连不上 Telegram 怎么办？</b></summary>

在「设置 → 通知渠道」里填写代理（如 `socks5h://192.168.1.2:7890`），或直接改用飞书。
</details>

<details>
<summary><b>飞书怎么接入？</b></summary>

在飞书开放平台创建企业自建应用，开启机器人能力，事件订阅选择“长连接”并订阅“接收消息”，把 App ID 和 App Secret 填进网页设置，然后把机器人拉进群，在群里发送绑定码即可。网页设置页里有逐步说明。
</details>

---

## 🗺️ 路线图

- [x] Docker 部署 + 网页控制台
- [x] Telegram / 飞书双通道审核
- [x] 邮件清洗与客户资源库，Excel / CSV 导出
- [x] AI 用量与费用统计
- [ ] 打包为 **飞牛 NAS 应用**，在应用中心一键安装（稳定试用后推出）

<div align="center">
<br>
<sub>如果它帮你抢到了客户，欢迎点一个 ⭐</sub>
</div>

---

<!-- jedliuai-footer -->
由 **[杰德Jed](https://jedliuai.com/)**（Jed Liu）维护 · 用 AI 重构工作、生活与创作。<br />
[这个项目的介绍](https://jedliuai.com/lab/inquiry-agent/) · [全部开源项目](https://jedliuai.com/open-source/) · [GitHub](https://github.com/jedliuai) · [YouTube](https://www.youtube.com/@jedliuai)
