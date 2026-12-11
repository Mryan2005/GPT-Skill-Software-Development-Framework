# 信号量互斥

| 伪代码 | 中文写法 | 行为 |
| --- | --- | --- |
| `P(sem)` 或 `wait(sem)` | 等待信号量 sem | 原子地取得一个许可。没有可用许可时等待，取得后才进入临界区。 |
| `V(sem)` 或 `signal(sem)` | 释放信号量 sem | 原子地归还一个许可，让一个等待者有机会取得许可。 |

每个操作占一条语句，接收一个信号量引用，可以是名字、属性或下标。这里的 `wait/signal` 表示信号量操作。用条件变量或事件通知时，按项目接口写明谓词和唤醒条件。许可的等待顺序由目标实现决定，设计若依赖公平性需明确所选实现。[Python 信号量](https://docs.python.org/3/library/threading.html#semaphore-objects)

## 用一个许可保护共享资源

为同一份共享资源初始化一个许可。可能并发访问该资源的代码路径共享同一个信号量实例。成功取得许可后进入 `try`，在 `finally` 归还许可。检查提前返回、异常和跳转均会经过释放，取得许可失败的路径不释放。持有许可时避免再次等待同一信号量。涉及进程级共享或异步任务时，选择与实际执行环境相匹配的同步原语。

```pseudocode
class Gate:
    def __init__(self):
        self.sem = Semaphore(1)

    def run(self, action):
        P(self.sem)
        try:
            返回 action() 的结果。
        finally:
            V(self.sem)
```

同一逻辑也可以用 `wait` / `signal` 或中文语句表达：

```pseudocode
def run_with_gate(sem, action):
    等待信号量 sem
    try:
        返回 action() 的结果。
    finally:
        释放信号量 sem。
```

下面是同一进程内线程共享的 Python 源码映射。不同调用方应共享所保护资源对应的 `Gate` 实例。

```python
from threading import BoundedSemaphore
from typing import Callable, TypeVar


T = TypeVar("T")


class Gate:
    def __init__(self) -> None:
        self._sem = BoundedSemaphore(1)

    def run(self, action: Callable[[], T]) -> T:
        self._sem.acquire()
        try:
            return action()
        finally:
            self._sem.release()
```

## 验收

- 两个执行者竞争同一资源时，临界区同时最多有一个执行者。第二个执行者在前一个释放后可以进入。
- 临界区抛出异常后，其他执行者仍能取得许可，原异常继续传播。
- 保存前的语法检查拒绝空操作、多个参数、字面量参数或把信号量操作嵌在表达式里的写法。互斥范围、许可实例共享、各退出路径的释放以及死锁由设计评审和并发测试核对。
