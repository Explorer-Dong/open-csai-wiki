---
title: 基础知识专栏简介
---

> [!quote] 宋 · 苏轼《稼说送张琥》
>
> 博观而约取，厚积而薄发。

本专栏介绍「计算机和人工智能」相关知识。欢迎在底部评论区留言补充或直接参与贡献🤗。

## 专栏地图导航

```mermaid
flowchart LR
    %% 实体定义（人工智能）
    python(Python 编程)
    数字图像处理(数字图像处理)
    机器学习(机器学习)
    深度学习(深度学习)
    强化学习(强化学习)
    语音信号处理(语音信号处理)
    自然语言处理(自然语言处理)
    计算机视觉(计算机视觉)

    %% 关系定义
    深度学习 --> 语音信号处理 & 自然语言处理 & 计算机视觉
    数字图像处理 --> 计算机视觉

    %% 实体定义（数学）
    高等数学(高等数学)
    线性代数(线性代数)
    概率统计(概率统计)
    优化方法(优化方法)

    %% 关系定义
    高等数学 & 线性代数 & 概率统计 --> 优化方法 --> python --> 机器学习 & 深度学习 & 强化学习

    %% 跳转链接
    click python "./ai/python/index.html"
    click 数字图像处理 "./ai/digital-image-processing.html"
    click 机器学习 "./ai/machine-learning/index.html"
    click 深度学习 "./ai/deep-learning.html"
    click 强化学习 "./ai/reinforcement-learning.html"
    click 语音信号处理 "./ai/speech-signal-processing/index.html"
    click 自然语言处理 "./ai/natural-language-processing/index.html"
    click 计算机视觉 "./ai/computer-vision/index.html"

    click 高等数学 "./math/advanced-math/index.html"
    click 线性代数 "./math/linear-algebra/index.html"
    click 概率统计 "./math/probability-and-statistics/index.html"
    click 优化方法 "./math/optimization-method/index.html"
```

```mermaid
flowchart LR
    %% 实体定义（计算机）
    cpp(C++ 编程)
    数据结构与算法(数据结构与算法)
    数字逻辑电路(数字逻辑电路)
    计算机系统基础(计算机系统基础)
    数据库(数据库)
    操作系统(操作系统)
    计算机组成(计算机组成)
    计算机网络(计算机网络)

    %% 关系定义
    cpp --> 数据结构与算法 --> 计算机系统基础
    数字逻辑电路 --> 计算机系统基础 --> 数据库 & 操作系统 & 计算机组成 & 计算机网络

    %% 跳转链接
    click cpp "./cs/cplusplus/index.html"
    click 数字逻辑电路 "./cs/digital-logic-circuit.html"
    click 计算机系统基础 "./cs/computer-system-base/index.html"
    click 数据库 "./cs/database.html"
    click 数据结构与算法 "../ds-and-algo/index.html"
    click 操作系统 "./cs/operating-system/index.html"
    click 计算机组成 "./cs/computer-organization/index.html"
    click 计算机网络 "./cs/computer-network/index.html"
```
