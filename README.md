# Software Development Framework

一个适用于不同技术栈的 Codex Skill，用于维护需求、设计、开发、验证和发布之间的联系。可以把它用于一次变更，也可以用于持续迭代的项目。

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [Wiki 首页](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) | Framework 概览和文档目录。 |
| [快速开始](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Getting-Started) | 安装两个 Skill，从 `/wish`、`/design` 到 `/dev`。 |
| [设计语言与验收](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Design-Language) | 自然语言伪代码、中文 HTML、SQL、信号量和测试用例。 |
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

在项目中打开 Codex，显式调用 `$software-development-framework` 即可使用。下列斜杠写法是 Skill 识别的提示词，和自然语言可以配合使用。

| 示例 | 结果 |
| --- | --- |
| `$software-development-framework /wish no-save 我希望报表能按时区筛选` | 以只读方式澄清场景与验收，需求足够明确时在回复中给出伪代码和源码骨架草案。 |
| `$software-development-framework /wish no-save 我想在订单列表加个筛选栏` | 用 HTML 风格的低代码语句起草界面，标明控件、布局及已确认的操作。 |
| `$software-development-framework /design no-save 细化订单提交的事务与错误路径` | 在回复中展示设计伪代码、目标语言源码骨架和验收案例。 |
| `$software-development-framework /design review 检查报表接口方案` | 核对接口、兼容性及验证路径。 |
| `$software-development-framework /design 细化订单筛选界面和提交行为` | 给出界面语句、相对或绝对布局、事件引用和交互验收。 |
| `$software-development-framework /dev 实现并验证已确认的时区筛选需求` | 在指定范围内完成开发和验收。 |
| `$software-development-framework /resume` | 核对当前进度、证据和续接位置。 |
| `$software-development-framework /release v1.2.0` | 按项目的发布流程处理指定版本并验证结果。 |

详细设计中的伪代码采用 Python 风格，允许直接写「引入 Protocol」或「如果库存不足，抛出 OutOfStock」。源码骨架采用目标项目的语言，并在项目指定的原型目录中供评审。[语法与配对示例](software-development-framework/references/design-pseudocode.md)

自然语言句子也可以夹写代码，例如用反引号标出 `stock < qty` 和 `raise OutOfStock`，把两段代码连成一条条件语句。保存前会检查反引号里的代码语法。

界面设计可混用 HTML 和中文语句，例如 `<表单 关联的函数="filter_orders" 传输到的位置="/orders" 位于相对x为1px，相对y为1px地方>`。布局按 CSS 映射，事件通过名称引用已有的行为伪代码。[界面语句与示例](software-development-framework/references/design-ui.md)

保存前，伪代码和源码骨架均须通过独立语法审查。审查 Agent 在全新会话中运行，由程序把通过结果绑定到候审内容的指纹。[Agent 配置与运行方式](software-development-framework/references/syntax-review.md)

数据库设计也可写原生 SQL 或中文类 SQL，包括建表、增删改查、外键和级联。SQL 解析加入同一保存检查，所需依赖和示例见[SQL 与中文类 SQL](software-development-framework/references/design-sql.md)。

互斥设计支持 `P/V`、`wait/signal` 和中文信号量语句，纳入保存前语法检查。[信号量互斥与源码示例](software-development-framework/references/design-semaphore.md)

详细设计的验收也用同一套伪代码编写。`test` 块描述准备、执行和断言，保存检查验证结构，开发阶段据此生成并运行目标项目的测试。[测试语法与示例](software-development-framework/references/design-acceptance.md)

## 给项目里的 Agent 立规矩

用 `$agent-rules` 制定、更新或审查共享规则。项目通用规则写入生效的 `AGENTS.md`，目录或角色专属规则放到对应位置。例如 `$agent-rules 给所有项目 Agent 加一条规则，修改 API 路由后必须运行 API 测试并记录结果`。独立语法审查继续使用专属配置和隔离会话。[Agent 规则 Skill](agent-rules/SKILL.md)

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
