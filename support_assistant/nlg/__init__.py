# -*- coding: utf-8 -*-
"""
NLG模块（自然语言生成）

负责生成机器人的回复文本。
"""

from support_assistant.nlg.nlg_generator import NLGGenerator, NLGConfig, NLGResponse
from support_assistant.nlg.template_nlg import TemplateNLG
from support_assistant.nlg.response_rephraser import ResponseRephraser, RephraserConfig

__all__ = [
    "NLGGenerator",
    "NLGConfig",
    "NLGResponse",
    "TemplateNLG",
    "ResponseRephraser",
    "RephraserConfig",
]
