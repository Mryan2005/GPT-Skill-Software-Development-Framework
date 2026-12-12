# Software Development Framework

一个适用于不同技术栈的 Codex 插件，用于维护需求、设计、开发、验证和发布之间的联系。可以把它用于一次变更，也可以用于持续迭代的项目。

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [Wiki 首页](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) | Framework 概览和文档目录。 |
| [快速开始](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Getting-Started) | 安装插件，从 `/wish`、`/design` 到 `/dev`。 |
| [使用示例](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Examples) | 常用命令、界面与验收配对示例、Agent 规则示例。 |
| [设计语言与验收](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Design-Language) | 自然语言伪代码、中文 HTML、SQL、信号量和测试用例。 |
| [语句手册](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Statement-Reference) | 按语句查阅写法、示例与检查规则，包括 P/V 操作和 SQL 增删改查。 |
| [独立审查与 Agent 规则](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Review-and-Agent-Rules) | 保存前的语法审查、会话隔离和项目规则配置。 |

在线阅读可直接打开 Wiki。需要在本地查看对应版本时，按下文的 [Wiki 子模块说明](#wiki-文档) 检出。

## 使用门槛

使用本 Framework 编写或评审设计伪代码、源码骨架及验收用例前，需要具备以下基础。

- **软件工程的 UML 用例图**：能阅读和绘制用例图，识别参与者、用例和系统边界，并能用关联、包含（`«include»`）和扩展（`«extend»`）表达需求。
- **C 语言的 `goto`**：会使用标签和 `goto`，能跟踪跳转后的错误处理与资源清理路径。
- **Python**：能阅读和编写 Python，熟悉缩进、函数、条件、循环、异常处理和 `with` 语句。Framework 的伪代码采用 Python 风格。
- **Java 的类设计**：会设计类和接口，能明确对象职责、状态归属、方法签名和组件之间的依赖。
- **SQL 与数据库理论基础**：理解关系模型、主键、外键、约束和事务，能写 SQL 增删改查与建表语句，并理解级联更新和删除的影响。
- **操作系统的 P/V 操作**：理解信号量、临界区和互斥，能用 `P/wait` 获取许可、用 `V/signal` 释放许可，并检查异常和提前退出时的释放路径。

## 安装

### Codex CLI

```sh
codex plugin marketplace add Mryan2005/GPT-Skill-Software-Development-Framework --ref main
codex plugin add software-development-framework@mryan2005-framework
```

### Codex 桌面端

通过上面的命令注册仓库市场后打开 Codex，进入「插件」，搜索 **Software Development Framework** 并安装。已由 CLI 安装时，在新的项目会话中使用插件即可。两个 Skill 分别是 `$software-development-framework` 和 `$agent-rules`。

### 开始设计

用 `/wish` 形成愿望初稿，明确目标、范围和待确认项。用 `/design` 细化接口、状态、异常、伪代码、源码骨架与逐项验收，再通过 `/dev` 实现并运行项目测试。各阶段沿用同一份需求清单，逐条保留答案、限制和例外。普通模式在项目外保存本地引导记录，`no-save` 在回复中展示完整清单。UML 以文本围栏保存在设计 Markdown 中。

`/design` 先查已有实现和测试，在设计小节标明复用位置或新增理由。`/dev` 复核实际调用链，验证新功能和受影响的旧入口。相同业务规则尽量只维护一处，副作用或职责不同的部分保持独立。

保存前核对需求覆盖，并通过独立语法与逻辑审查。检查入口需要 Python 3.10 或以上，SQL 检查另需安装随 Skill 提供的依赖，独立审查需要可运行且能登录的 Codex CLI。[独立审查与环境要求](plugins/software-development-framework/skills/software-development-framework/references/syntax-review.md)

用 `$agent-rules` 维护项目共享规则及其适用范围。独立审查使用专属配置和隔离会话。[Agent 规则 Skill](plugins/software-development-framework/skills/agent-rules/SKILL.md)

## 反馈

在 Codex 中说「报告SoftwareDevelopmentFramework插件问题」，可获得供检查和编辑的公开反馈草稿。也可从表单选择问题报告或功能建议。[GitHub Issue 表单](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/issues/new/choose)

## Wiki 文档

[`wiki/`](wiki) 是 [项目 Wiki](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) 的 Git 子模块。主仓库记录对应的 Wiki 提交。

首次克隆时一并检出文档：

```sh
git clone --recurse-submodules https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework.git
```

已克隆主仓库时，在仓库根目录运行：

```sh
git submodule update --init wiki
```

需要升级主仓库记录的 Wiki 版本时，运行 `git submodule update --remote wiki`，检查新的文档提交并提交更新后的 `wiki` 引用。

## 许可

本仓库以 **GNU Affero General Public License v3.0 only** 发布。SPDX 标识为 `AGPL-3.0-only`。完整条款见 [LICENSE](LICENSE)。

该许可适用于本 Skill 及其版权法意义上的派生作品。使用 Skill 开发独立的项目时，项目仍按其自身的许可证分发。
