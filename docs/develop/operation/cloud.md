---
title: 云服务
icon: lucide/cloud
---

很多时候我们需要一台 7*24 待命的机器托管我们的服务，鉴于本地门槛较高（场地、稳定性、安全性等），此时付费使用云服务商提供的服务是一个不错的选择。

本文主要围绕 Cloudflare（后简称 CF）生态介绍云服务的相关产品以及使用方法。

## 域名

域名用于包装服务器的 IP 地址，用户在访问域名时，[Name Server](../../base/cs/computer-network/application-layer.md#dns-协议) 会将域名转换为 IP，进而提供服务。每家域名供应商几乎都会定义自己的 Name Server。

### 域名选择

域名是你提供服务的入口，隐藏了难以记住的服务器 IP。常见的域名供应商有阿里云万网、Spaceship 等。CF 也提供了域名注册服务。

### 域名接入 CF Domain

为了使用 CF 的一系列云上基础设施，我们需要将在其他地方注册购买的域名接入 CF Domain，原理就是把域名的 Name Server 修改为 CF 的 Name Server。

操作上，进入 CF 的 dashboard 后，进入 `Domains` >> `Overview` >> `Add domain` >> `Connect a domain`。之后按照教程，选择 Free Plan，然后到域名注册商那里把 Name Server 修改为 CF 提供的 Name Server，就算接入成功了。

### 域名解析 CF DNS

接入成功后，就可以进入域名栏目进行常规的域名操作。最重要的一步就是 [DNS](../../base/cs/computer-network/application-layer.md#dns-协议) 解析，即把你的域名绑定到对应的服务上（最常见的绑定到你服务器的公网 IP 地址）。

CF DNS 有一个非常好用的特性就是流量代理（即域名解析时显示的一个小橙云按钮）。你可以选择启用，也可以选择不启用。

如果启用 CF 流量代理，所有流量会先经过 CF Edge Server，再回源到 Server。基本的数据包传递链路如下图所示：

```mermaid
sequenceDiagram
    participant C as Client
    participant CF as CF Layer
    participant S as Server

    C->>CF: 域名请求
    CF->>C: CF Proxy IP
    C->>CF: 服务请求
    CF->>S: 服务请求
    S->>CF: 服务响应
    CF->>C: 服务响应
```

如果不启用 CF 流量代理，所有流量都会直接进入服务器。基本的数据包传递链路如下图所示：

```mermaid
sequenceDiagram
    participant C as Client
    participant CF as CF Layer
    participant S as Server

    C->>CF: 域名请求
    CF->>C: Server IP
    C->>S: 服务请求
    S->>C: 服务响应
```

是否启用 CF 流量代理取决于具体的业务场景。如果希望享受 CF 提供的免费 SSL 证书服务、隐藏 Server 的真实 IP、防流量盗刷等等可以启动 CF 流量代理；如果业务依赖客户端和 Server 的直连或者降低延迟，就不能启用 CF 流量代理。

### 加密证书 CF SSL

如果启用了 CF 流量代理，就可以使用免费且自动续签的 CF Edge SSL 证书和 CF Origin SSL 证书（证书来自 Google Trust Services 机构）。前者解决客户端到 CF 代理的加密，后者解决 CF 代理到源服务器的加密。我们只需要把 CF Origin SSL 配置在服务器即可。CF Origin SSL 最方便的地方在于，其可以申请长达 15 年的证书，期间不需要操心进行任何证书续签的事。

### 加密证书 Let's Encrypt

如果域名解析到了 CF DNS 但又关闭了 CF 流量代理，客户端直连 Server 时显然就无法使用 CF 的 SSL 加密了。此时我们可以使用 `certbot` 来管理 SSL 证书（证书来自 Let's Encrypt 机构）。同样免费且无需手动更新 SSL 证书。具体地：

安装 certbot：

```bash
sudo apt update && sudo apt install -y certbot python3-certbot-dns-cloudflare
```

创建 [CF API Token](https://dash.cloudflare.com/profile/api-tokens) 赋予 DNS 编辑权限，然后写入凭据：

```bash
sudo mkdir -p /etc/letsencrypt
sudo vim /etc/letsencrypt/cloudflare.ini
# 填入
# dns_cloudflare_api_token=<YOUR_API_TOKEN>
```

设置权限：

```bash
sudo chmod 600 /etc/letsencrypt/cloudflare.ini
```

申请证书：

```bash
sudo certbot certonly \
    --dns-cloudflare \
    --dns-cloudflare-credentials /etc/letsencrypt/cloudflare.ini \
    -d "*.example.com"
```

查看证书：

```bash
sudo certbot certificates

# 后续在配置 Nginx 的证书路径时，填入上述命令打印的路径即可
```

设置证书自动续期：

```bash
# 自动续期 Let's 证书
sudo systemctl enable --now certbot.timer

# 续期证书后自动刷新 Nginx 服务
sudo mkdir -p /etc/letsencrypt/renewal-hooks/deploy
printf '#!/bin/sh\nsystemctl reload nginx\n' | \
    sudo tee /etc/letsencrypt/renewal-hooks/deploy/nginx.sh
sudo chmod +x /etc/letsencrypt/renewal-hooks/deploy/nginx.sh
```

## 静态资源

### 静态页面 CF Pages

[CF Pages](https://developers.cloudflare.com/pages/) 提供了免费的静态网页托管服务，结合 CF 的防护，可以实现零成本、高安全的网页托管。

为了便于 CI/CD，我推荐使用 [GitHub](./github.md) 托管代码，CF 可以自动检测更新并运行构建命令发布或更新网页。基本逻辑如下：

1. 进入 `Compute` >> `Workers & Pages` >> `Create application` >> `Deploy Pages`。
2. 如果没有高频迭代需求，可以直接把网页拖拽进去，否则选择 Import Git Repostory。
3. 接下来连接 GitHub 的仓库并配置构建命令。
4. 启动部署后过一段时间就可以看到你的静态网页被托管在了 `xxx.pages.dev` 上。

后续如果在 GitHub 更新了代码，CF Pages 会自动检测到变化并重新构建发布，整个 CI/CD 流程对开发者完全透明，非常方便。另外也可以在 Metrics 中启用 CF Web Analytics，以及在 Custom domains 中自定义域名。

### 对象存储 CF R2

[CF R2](https://developers.cloudflare.com/r2/) 提供了便捷的对象存储服务，但是需要提供付费方式才能使用，实测绑定 PayPal 后就可以正常使用，别的方法就八仙过海各显神通了。

对于可使用的用户，CF R2 提供了 10GB 的免费存储空间以及每月一定次数 CRUD 的操作，在个人或小型业务场景下完全足够。此外，CF R2 也支持自定义域名以达到资源 CDN 的效果。最重要的是，CF R2 的所有上下行流量均免费。

## 动态服务

### 服务器选择

如果你需要一台机器 24 小时运行你的应用，云服务器是不二选择。目前支付友好的平台除了国内的阿里云、腾讯云等，还有国外的 DigitalOcean。各种二三流的云服务器平台需要读者自行承担跑路风险。

新手推荐购买阿里云新用户的 2C2G3M 云服务器，前两年都只要 99 元。老手想必都有自己的路子，就不多赘述。

### 服务管理 Docker Compose

连接上云服务器后就可以部署自己的应用了。笔者习惯使用 [docker compose](./docker/container.md#多容器编排) 部署应用同时把数据保存在项目目录而非 docker volume，因为这方便管理和快速迁移。代价就是需要把应用打包到 docker hub 之类的软件平台，读者可以选择自己熟悉的方式部署应用。

### 网关管理 Nginx

应用部署好以后，还需要使用 Nginx 把服务端口和域名绑定，确保流量能够正确代理到对应的应用。同时需要在 CF Domains 申请一张 Origin SSL 证书并安装到服务器上，目前 CF 提供最长 15 年的 Origin SSL，安装一次以后开发者就无需操心 SSL 证书的更新了。读者可移步 [Nginx](./nginx/index.md) 文档作进一步了解。

最后，你需要在云平台把服务器的 443 端口放通，确保用户可以通过 HTTPS 协议访问到你的服务。

## 第三方服务

### 状态监控服务

UptimeRobot

### 邮箱服务

Resend

### 支付服务

ZPAY

### 用户分析

[CF Web Analytics](https://developers.cloudflare.com/web-analytics/) 提供了开箱即用的网页监控服务，启用后会自动在页面注入 JS 脚本用来统计用户信息与网页流量。

其他选项还包括 Google Analytics、百度统计等，但都需要自己把监测脚本写到 Web 里。另外百度统计只能保存一年的信息，如果有条件使用 CF Web Analytics 和 Google Analytics 就不要考虑百度统计了。

## 案例分析

综合考虑成本、可维护性、可迭代性，笔者总结出了一套相对成熟的方案，适合个人捣鼓：

```mermaid
graph LR
  User
  DNS["DNS (CF DNS)"]

  subgraph static[静态资源（基于 CF）]
    direction TB
    wiki[博客]
    cdn[图床]
    other_static[......]
    wiki ~~~ cdn ~~~ other_static
  end

  subgraph service[动态服务（基于云服务器）]
    direction TB
    nginx[Nginx]
    api[模型网关服务]
    go[短链服务]
    native[原生服务]
    other_service[......]
    nginx --> other_service & go & api & native
  end

  subgraph third_part[第三方服务]
    direction TB
    pay[支付服务]
    email[邮件服务]
    monitor[状态监控服务]
    other_third[......]
    pay ~~~ email ~~~ monitor ~~~ other_third
  end

  User -->|*.example.com| DNS --> static & nginx

  static <---->|较少| third_part
  service <---->|较多| third_part
```

我们可以从 User 视角分析这个架构。User 视角只有不同的域名，背后对应两大类服务：

- 静态资源服务：单纯依赖 Cloudflare 的托管能力，把数据上传即可，无需操心其他运维的事情。
- 动态资源服务：依赖云服务器，需要考虑服务解析等事务，此时最佳实践就是把非 Native App 全部用容器（例如 [Docker](./docker/container.md)、Podman 等等）部署并管理，同时数据全部 Bind Mount 到同一个文件夹。这么做非常便于运维与迁移。此外 Nginx 也可以纳入容器管理，但需要一些额外的网络配置。
