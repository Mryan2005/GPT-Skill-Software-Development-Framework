# 开发与验收

## 实现

- 有详细设计时先[核验交接包](handoff.md)，按修订和小节定位实现。无设计的小任务从请求提取可验收条件。确认生产入口、调用方、现有测试和约束。在 Git 项目改动前用 `git rev-parse HEAD` 记录起点 `BASE`，区分已有改动。
- 动手前查找相邻实现和调用点，按当前代码复核设计中的复用选择。契约兼容就调用现有实现，避免复制规则、另建状态或堆叠无关分支。仅在确有共同职责时提取共享逻辑，保留不同的副作用和依赖边界。只整理本次涉及的代码。若与获批契约冲突，按交接流程退回对应小节。
- 每条需求先确定能检出错误的用例。可复现的回归先在原实现观察预期失败。沿真实入口修改，保留接口、格式和旧调用方契约。多来源合并或匹配时核实首项、覆盖和消费方式，直接断言完整类型、顺序与结果。核对默认值、边界、单位、错误、重试和并发后的状态及禁止的副作用。
- 复用项目测试夹具，按用例 ID 补齐测试，只替换必要外部依赖。保留[获批测试和夹具](design-acceptance.md#保留已批准的可执行验收)。审阅实际差异，沿调用链确认复用确实生效。用可区分的边界输入验证新行为，运行相关回归，核对旧入口及其副作用。期望值独立于被测逻辑。没触发行为或只有无条件断言时补测重跑。

## 可执行验收

以下脚本均位于当前 Skill 的 `scripts/`。项目能生成 JUnit 时，用 `verify_dev_coverage.py` 运行原有测试入口。将 `MAP` 指向 JSON 映射文件。选择器为报告中的 `classname#name`，无类名时用 `name`。

| 输入 | 需求与用例映射 |
| --- | --- |
| 无设计 | `{"R001":["tests.Orders#test_declined","tests.Orders#test_success"]}` |
| [交接包](handoff.md)或 `--design <获批候审包>` | `{"R001":{"declined":["tests.Orders#test_declined"],"success":["tests.Orders#test_success"]}}` |

例如从项目根目录运行，`SCRIPTS` 为脚本目录的绝对路径。

```sh
python3 "$SCRIPTS/verify_dev_coverage.py" --project "$PWD" --task "$TASK" --map "$MAP" \
  --snapshot orders.py --snapshot tests/test_orders.py -- \
  python3 -m pytest --junitxml={junit} tests/test_orders.py
```

- `--task` 默认覆盖最新清单。限定范围或没有清单时，逐个传 `--requirement R001` 等稳定 ID，映射只列该范围。保留排除、延期项，范围内未决项阻塞验收。
- `--snapshot` 逐个列出相关实现、测试、配置与夹具，包括本轮直接复用且影响结果的项目源码，即使该文件没有改动。获批验收文件自动纳入。工具替换 `{junit}` 并记录报告和文件指纹。检查回执的 `scope` 和 `status`。漏测、跳过、歧义、未知或失败均不能计为通过。

### 核验修复

需要前后对照时，在隔离原版和修复版使用相同需求范围、映射、项目相对参数、测试、夹具和快照路径。每个测试或夹具用 `--test-file`，每个反例用 `--witness`。同一断言须在原版报告失败、修复后通过，启动错误和跳过不算。

```sh
python3 "$SCRIPTS/verify_dev_repair.py" "$ORIGINAL_RECEIPT" "$REPAIRED_RECEIPT" \
  --test-file tests/test_orders.py --witness R001 'tests.Orders#test_declined'
```

## 两位独立评审员

提交完成结论前，用同一份 JSON 证据启动独立需求验收与源码评审。只提供原始材料，不附实现者结论或另一位的评语。

```sh
python3 "$SCRIPTS/review_dev_change.py" --project "$PWD" --base "$BASE" "$REVIEW_PACKET"
```

| 字段 | 本轮证据 |
| --- | --- |
| `requirements` | 范围内全部已确认项，每项含 `id`、用户原句 `source` 和确认内容 `text`。 |
| `diff` | `--base` 自动读取快照内的实际差异，包括未跟踪文件。直接提供真实差异时省略 `--base`。验证已有行为可传空字符串并附源码依据。 |
| `evidence` | 含 `source` 与 `text` 的摘录数组。列明命令或操作、可定位的结果及改动的断言。涉及复用时附设计依据、共享实现与调用点的必要摘录，尤其是差异中看不到的代码。 |
| `acceptance` | 当前验收报告。手工或其他格式按相同的 `status`、`requirements` 结构记录，每条通过项用 `evidence` 写实际操作与观察。交接任务的手工结果还须用 `cases` 逐项记录获批用例。 |
| `design_revision`、`design_sha256` | 有获批设计时提供修订和原始候审包指纹。交接任务沿用[同一交接参数与指纹](handoff.md#开发验收与评审)。 |

只有本轮验收通过、两位评审在不同会话均通过且证据仍有效，才能确认完成。源码、测试、需求或差异变化后重跑。有效反例先写成失败测试，修复后以相同输入复验并重新评审。无法评审时保留未完成状态。汇报通过数、总数、未验证项，区分构建、行为验收和评审结果。
