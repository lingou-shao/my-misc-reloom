"""受控替身：本机没装 numpy（bench22.systems 在模块顶层 `import numpy`）。

官方 harness 只在**参考基线**（qwen-base 的向量检索）运行期用 numpy；
`loom-valve` 不调用任何 numpy 函数。这里只在真 numpy 不可用时顶住 import，
一旦有代码真的使用 numpy 属性就立刻抛错，绝不伪造数值。
"""


def __getattr__(name):
    raise RuntimeError(f"numpy is not installed; harness stub cannot provide numpy.{name}")
