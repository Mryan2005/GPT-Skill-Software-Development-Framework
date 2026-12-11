# Software Development Framework

一个适用于不同技术栈的 Codex Skill，用于维护需求、设计、开发、验证和发布之间的联系。可以把它用于一次变更，也可以用于持续迭代的项目。

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [Wiki 首页](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) | Framework 概览和文档目录。 |
| [快速开始](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Getting-Started) | 安装两个 Skill，从 `/wish`、`/design` 到 `/dev`。 |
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

把仓库中的 `software-development-framework/` 和 `agent-rules/` 目录完整复制到项目的 `.agents/skills/`，保留各 Skill 内的相对位置。

```sh
git clone https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework.git
mkdir -p /path/to/project/.agents/skills
cd GPT-Skill-Software-Development-Framework
cp -R software-development-framework agent-rules /path/to/project/.agents/skills/
```

在项目中打开 Codex，调用 `$software-development-framework` 进入开发工作流。常用命令、界面与验收配对示例可在 [Wiki 使用示例](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Examples) 中查看。

详细设计可使用自然语言夹写代码、按位置／动作／样式编写的界面语句、SQL、信号量与测试验收语句。伪代码和源码骨架保存前须通过独立语法审查。[设计语言与验收](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Design-Language) · [独立语法审查](software-development-framework/references/syntax-review.md)

## 给项目里的 Agent 立规矩

用 `$agent-rules` 制定、更新或审查共享规则。项目通用规则写入生效的 `AGENTS.md`，目录或角色专属规则放到对应位置。独立语法审查继续使用专属配置和隔离会话。[Agent 规则 Skill](agent-rules/SKILL.md)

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
