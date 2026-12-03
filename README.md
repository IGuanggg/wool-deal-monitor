# 🍼 好价 & 多品类羊毛线报监控中心 (Docker 版)

基于开源项目 [`archie96211/smzdm`](https://github.com/archie96211/smzdm) 深度改造的 **Linux Docker 容器化版本**。剥离了原项目的 Windows 桌面托盘依赖，升级为 **双源线报聚合 + 多品类内置模板库 + 全渠道实时推送（Bark / 钉钉 / 微信公众号 / 微信小程序）** 的 7×24 小时好价监控服务。

---

## ✨ 核心改造亮点

1. **纯容器化轻量架构**
   - 移除 `pywebview`、`pystray` 等 Windows 桌面依赖，多阶段构建（Node 22 编译前端静态包 + Python 3.12-slim 运行 FastAPI + SQLite WAL），同时支持 `amd64`（云服务器/软路由/NAS）与 `arm64`（Mac / 树莓派）。
2. **双源聚合抓取 + 母婴/白菜智能提价**
   - **什么值得买好价流**：覆盖国内精选、发现好价、海淘频道，自动剔除评测长文。
   - **线报酷开放 API + 自定义 RSS/Atom**：无需密钥同步微博/赚客吧/豆瓣羊毛组线报，可随时挂载自建 RSSHub，针对无独立价格字段的线报自动从标题识别到手价（自动规避 `24片`、`80抽`、`50ml` 等规格数字误判）。
3. **内置 5 大类可扩展预设模板库**
   - `🍼 母婴试用羊毛`：纸尿裤/拉拉裤试用车、手口湿巾/棉柔巾白菜车、婴童面霜/抚触油小样、奶粉新客礼与储奶袋/隔尿垫体验装（首次启动默认自动加载）。
   - `👶 母婴正装囤货`：好奇/帮宝适/Babycare 正装囤货、爱他美/皇家美素佳儿口粮奶粉、得宝积木/费雪玩具绘本。
   - `🏠 日百家清 & 全站白菜`：维达/心相印整箱抽纸、洗衣凝珠、全站 U先试用与 1 元包邮车。
   - `🥛 牛奶生鲜 & 零食茶饮`：特仑苏/金典整箱纯牛奶、京东生鲜神价。
   - `💻 数码存储 & 母婴家电`：奶瓶消毒柜/恒温壶、2TB SSD 固态硬盘、iPad 百亿补贴。
   - 支持在 Web 界面右上角 **「品类模板库」** 按分类一键导入，或在 [`src/presets.py`](./src/presets.py) 中继续扩展新类目。
4. **全渠道实时通知（均支持 Web 后台一键发测试）**
   - **📱 Bark（iPhone 首选）**：支持时效性通知突破专注模式，点击通知直接打开领券/下单页，支持多设备 Key 逗号分隔同时推送。
   - **💬 钉钉群机器人**：支持 `SEC...` 加签密钥与图文 ActionCard 按钮卡片。
   - **📢 微信公众号推送**：
     - *免开发方式*：原生支持 **WxPusher** 与 **PushPlus**，扫码关注即可微信收消息。
     - *自有公众号官方接口*：支持微信服务号/测试号 `message/template/send` 模板消息，内置 AccessToken 自动缓存续期，支持点击卡片跳商品链接或直接拉起关联小程序。
   - **🧩 微信小程序推送**：
     - *小程序云函数/后端 Webhook（推荐）*：抓到新品实时向你的小程序后端 POST 标准结构化好价 JSON（带 `X-Monitor-Signature` HMAC-SHA256 签名），方便入库展示并按用户订阅次数批量分发。
     - *小程序官方订阅消息直推*：对接 `message/subscribe/send`，内置按微信字段前缀（`thing*` 20字、`amount*`、`phrase*` 等）自动格式化截断，避免 `47003` 参数报错。
5. **个人极简密码门禁 & 容器更新三重防丢**
   - **单密码解锁**：无需繁琐账号体系，打开网页仅需输入一个密码即可解锁控制台（初始默认密码为 `adminadmin`，进入后可在右上角 **「备份与密码」** 随时修改并加密持久化，内置公网防爆破限流）。
   - **三重防数据丢失**：① 全部数据库与密码配置持久化在 `./data:/app/data` 挂载卷；② 每次容器重启/镜像升级前自动调用 SQLite 在线热备生成快照（保存在 `./data/backups/`），停机 `SIGTERM` 自动执行 WAL 刷盘；③ 前端内置一键导出/导入全量配置 JSON 与数据库快照在线下载/回滚。
6. **自动剥壳 + 走我自己的高佣返利转链（省上加省）**
   - **智能剥壳解链**：抓到什么值得买 / 线报酷爆料后，自动提取底层真实的淘宝/天猫/京东/拼多多链接或淘口令，剥离原博主推广尾巴还原纯净商品链接。
   - **四大转链通道**：内置 **折淘客**（淘宝+京东数字 UnionID 免审）、**订单侠**（支持猫超/U先隐藏券 + 京东自动配券 + 拼多多）、**京东联盟官方开放平台直连**（官方 0 抽成）以及**自定义万能转链 API**。
   - **推送体验升级**：推送卡片直达你的专属返利短链并展示预估返利金额（同时保留原爆料链接方便看凑单评论）；iPhone Bark 推送自动附带 `copy` 参数，长按通知直接复制你的专属返利淘口令；Web 后台还内置 **「在线手动洗链工具」**，日常网购粘贴任意链接秒转自己返利。

---

## 🚀 一键 Docker 部署

### 方式一：直接拉取预编译镜像（推荐 NAS / 1Panel / 免编译秒装）

仓库已配置 GitHub Actions 自动构建 `linux/amd64` 与 `linux/arm64` 双架构镜像并发布至 GHCR，无需克隆源码即可运行（详见 [docker-compose.ghcr.yml](./docker-compose.ghcr.yml)）：

```yaml
services:
  wool-monitor:
    image: ghcr.io/iguanggg/wool-deal-monitor:latest
    container_name: baby-wool-monitor
    restart: unless-stopped
    ports:
      - "18080:18080"
    environment:
      - TZ=Asia/Shanghai
      - ACCESS_PASSWORD=adminadmin        # 首次初始密码（网页改密后以数据库为准）
      - INIT_PRESET_CATEGORY=baby_trial   # baby_trial | all | none
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
```

直接保存为 `docker-compose.yml` 后执行：

```bash
# 首次启动
docker compose up -d

# 后续更新升级新版本（数据与密码保存在 ./data 中，升级自动热备零丢失）
docker compose pull && docker compose up -d
```

### 方式二：克隆源码本地构建（适合二次开发或自定义内置模板）

```bash
# 1. 复制环境变量配置（可选）
cp .env.example .env

# 2. 构建镜像并后台启动
docker compose up -d --build

# 3. 查看运行日志
docker compose logs -f
```

启动后浏览器访问：**`http://<你的服务器或NAS_IP>:18080`**

- SQLite 数据库与图片缓存持久化在 `./data` 目录
- 按天轮转运行日志保存在 `./logs` 目录

---

## 🛠️ 使用流程建议

1. 打开 Web 界面后，点击右上角 **「推送配置」**，填入你的 **Bark Key** 或 **钉钉 Webhook**（以及公众号/小程序参数），点 **「测试推送」** 确认手机能收到通知后保存。
2. 首次启动已默认帮你建好 4 个 **母婴试用装方案**；如需监控正装纸尿裤、抽纸、牛奶或数码家电，点击左上角/右上角 **「品类模板库」** 一键勾选导入即可。
3. 每个关键词首次扫描只入库建立历史基线（防止老商品刷屏），从第二轮扫描起一旦出现符合价格区间且未命中排除词的新线报，即刻秒推到手机。
4. 如需自定义新增内置品类模板，直接编辑 [`src/presets.py`](./src/presets.py) 中的 `PRESET_CATEGORIES` 与 `DEAL_PRESETS` 后重新构建即可。

---

## 📦 小程序后端 Webhook 回调数据格式示例

当开启「小程序推送 → Webhook 回调」时，每次抓到新好价会向你配置的地址发送 `POST` 请求（含 `X-Monitor-Timestamp` 与 `X-Monitor-Signature` 头）：

```json
{
  "event": "new_deal",
  "sent_at": "2026-12-03 17:45:00",
  "scheme": {
    "id": 1,
    "name": "🍼 纸尿裤/拉拉裤试用车",
    "category": "baby_trial"
  },
  "deal": {
    "id": "xb_982341",
    "title": "天猫U先 好奇小森林纸尿裤L码4片试用装",
    "price": "约 ¥1.9",
    "price_num": 1.9,
    "mall": "线报酷·天猫线报",
    "source": "xianbao",
    "time": "2026-12-03 17:44",
    "keyword": "好奇 试用装",
    "url": "https://...",
    "image_url": "https://..."
  }
}
```
