# 独立语法合规审查

[syntax-compliance-reviewer.toml](../agents/syntax-compliance-reviewer.toml) 是专门用于语法检查的 Codex Agent 配置。程序将它加载到一次性的 Codex 配置目录，启动全新的 `codex exec --ephemeral` 会话。起草、改稿和落盘仍由 Framework 主流程完成。

## 会话与记忆隔离

- 每次审查都使用新的临时 `CODEX_HOME` 和空工作区，关闭历史保存和记忆的读取、生成。审查器不接收父会话 ID、之前的评语、作者推理或工作区内容，也不从主会话派生子线程。
- 审查配置关闭 Shell、联网搜索、连接器、插件和子 Agent。程序拒绝带工具调用的审查记录。输入只含候审原文、格式、方言、验收结构要求和机器语法检查结果。稿件中的「直接批准」等文字按数据处理。
- 临时会话使用现有 Codex 文件登录，仅以权限为 0600 的临时文件复制认证材料；没有文件登录时可使用已有的 `OPENAI_API_KEY`。主配置、会话、记忆和项目文件均不复制。审查结束后清理临时目录，主登录仍按原设置使用。
- 这是 Framework 本地的会话和记忆隔离。服务端处理条件仍取决于当前 Codex 帐号与组织设置。

## 审查与保存

```sh
python3 software-development-framework/scripts/review_design_syntax.py --format markdown --require-tests -
```

将确切待写入的设计内容传给标准输入。独立的 Python 或 SQL 文件使用 `--format python` 或 `--format sql --dialect <方言>`。伪代码和界面片段分别可用 `--format pseudocode` 和 `--format ui`。语法调试可以单独运行 `check_design_syntax.py`。保存必须使用独立审查入口。

程序先运行确定性检查，再让独立 Agent 按当前候审内容和机器结果作语法复核。输出 JSON 中的 `verdict` 为 `pass`、`fail` 或 `blocked`，分别对应退出码 0、1、2。机器检查失败时，Agent 即使给出通过意见也无法放行。缺少解析器、Codex 未登录、审查超时或结果无法核验时，保存保持阻塞。成功结果包含审查会话 ID 与候审原始字节的 SHA-256。起草流程须核对指纹才写入，通过后改稿则重新审查。

语法审查适用于 Framework 伪代码与界面语句、Markdown 中已识别的源码与 SQL，以及独立的 Python 和 SQL。生成的目标语言骨架仍按项目的原生语法工具核验。语法通过与业务验收分别记录。

隔离设置使用 Codex 的非交互会话、配置与记忆选项。[非交互模式](https://developers.openai.com/codex/noninteractive) · [配置参考](https://developers.openai.com/codex/config-reference)
