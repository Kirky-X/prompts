# exceptions.py
"""自定义异常类"""
from typing import Optional


class PromptNotFoundException(Exception):
    """当找不到指定的Prompt时抛出。"""

    pass


class VersionNotFoundException(Exception):
    """当找不到指定的Prompt版本时抛出。"""

    pass


class ConcurrencyException(Exception):
    """当发生乐观锁冲突时抛出。"""

    pass


class InvalidDataException(Exception):
    """当输入数据无效时抛出。"""

    pass


class ValidationError(Exception):
    """当数据验证失败时抛出。"""

    def __init__(self, message: str, errors: Optional[list] = None):
        super().__init__(message)
        self.errors = errors or []

    def __str__(self):
        if self.errors:
            return f"{super().__str__()}: {self.errors}"
        return super().__str__()
