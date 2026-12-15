---
title: 数据结构与算法专栏简介
---

> [!quote]
>
> 数据结构与算法是程序的灵魂。

本专栏介绍「数据结构与算法」相关知识。欢迎在底部评论区留言补充或直接参与贡献🤗。

本专栏题目主要源自以下几个平台：

- [Codeforces](https://codeforces.com/)：毛子开发的刷题平台，适合高难度训练。
- [洛谷](https://www.luogu.com.cn/)：国内 OI 选手参与较多，也适合入门。
- [LeetCode](https://leetcode.cn/)：求职使用较多，题型相对固定。
- [灵茶の试炼](https://docs.qq.com/sheet/DWGFoRGVZRmxNaXFz?tab=BB08J2)：著名刷题大佬收集的题单，适合补题。

一些好用的工具：

- [Graph Editor](https://csacademy.com/app/graph_editor/)：简易有/无向图绘制工具，可以根据数据很方便地绘制 Graph。
- [CFTracker](https://cftracker.netlify.app/contests)：Codeforces 追踪器，展示每场比赛的每道题目分数，便于按难度补题。

## 专栏地图导航

```mermaid
graph TB
    %% 实体定义
    base("基础算法")
    ds("数据结构")
    dp("动态规划")
    geo("计算几何")
    string("字符串")
    g("图论")
    math("数学")
    subgraph template[代码模板]
        template_cpp("代码模板 (C++)")
        template_py("代码模板 (Python)")
    end
    lanqiao_cup("算法竞赛")

    %% 关系定义
    base --> ds & math --> g --> dp & string & geo --> template --> lanqiao_cup

    %% 跳转链接
    click base "./topic/base.html"
    click ds "./topic/ds.html"
    click dp "./topic/dp.html"
    click geo "./topic/geometry.html"
    click string "./topic/string.html"
    click g "./topic/graph.html"
    click math "./topic/math.html"
    click template_cpp "./templates.html"
    click template_py "./templates-py.html"
    click lanqiao_cup "./lan-qiao-cup/index.html"
```

<details>
<summary>冠军之路学习树</summary>
<img src="https://cdn.dwj601.cn/images/20250416124813268.jpg" alt="冠军之路学习树" />
</details>

<details>
<summary>JSCPC 铜牌，2024 年 5 月，南京大学</summary>
<img src="https://cdn.dwj601.cn/images/202501302213245.png" alt="JSCPC 铜牌，2024 年 5 月，南京大学" />
</details>

<details>
<summary>蓝桥杯 Python A 组国二，2025 年 6 月，南京邮电大学</summary>
<img src="https://cdn.dwj601.cn/images/20251014135132129.png" alt="蓝桥杯国赛合影，2025 年 6 月，南京邮电大学" />
<img src="https://cdn.dwj601.cn/images/20251014134410933.png" alt="蓝桥杯 Python A 组国二，2025 年 6 月" />
</details>
