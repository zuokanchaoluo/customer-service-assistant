# -*- coding: utf-8 -*-
"""
support_assistant API模块

提供基于FastAPI的Web服务接口。
"""

from support_assistant.api.server import SupportServer, create_app

__all__ = [
    "SupportServer",
    "create_app",
]
