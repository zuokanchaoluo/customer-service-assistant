# -*- coding: utf-8 -*-
"""
理解节点

负责调用 LLMCommandGenerator 生成命令，并调用 CommandProcessor 处理命令。
这是消息处理流程的第一个核心节点。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from support_assistant.core.tracker import BotMessage, UserMessage
from support_assistant.dialogue_understanding.commands.flow_commands import StartFlowCommand
from support_assistant.dialogue_understanding.commands.slot_commands import SetSlotCommand
from support_assistant.dialogue_understanding.processor import ProcessResult
from support_assistant.shared.constants import ACTION_LISTEN

if TYPE_CHECKING:
    from support_assistant.agent.graph.state import MessageProcessingState
    from support_assistant.dialogue_understanding.commands.base import Command

logger = logging.getLogger(__name__)


def parse_set_slots_payload(payload: str) -> List["Command"]:
    """解析 /SetSlots(slot=value) 格式的 payload。
    
    支持按钮点击时直接解析槽位设置，绕过 LLM 处理。
    
    支持的格式：
    - /SetSlots(order_id=123)
    - /SetSlots(order_id="订单123")
    - /SetSlots(slot1=value1, slot2=value2)
    
    Args:
        payload: 以 /SetSlots( 开头的字符串
        
    Returns:
        SetSlotCommand 列表
    """
    commands: List["Command"] = []
    
    # 提取括号内的内容
    match = re.match(r'/SetSlots\((.+)\)$', payload.strip())
    if not match:
        logger.warning(f"[parse_set_slots_payload] 无法解析 payload: {payload}")
        return commands
    
    content = match.group(1)
    
    # 解析 key=value 对
    # 支持格式: slot=value, slot="value with spaces", slot='value'
    pattern = r'(\w+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^,\s]+))'
    for m in re.finditer(pattern, content):
        slot_name = m.group(1)
        # 取第一个非空的值（带引号或不带引号）
        slot_value = m.group(2) or m.group(3) or m.group(4)
        
        # 尝试转换数字
        if slot_value.isdigit():
            slot_value = int(slot_value)
        elif slot_value.lower() == 'true':
            slot_value = True
        elif slot_value.lower() == 'false':
            slot_value = False
        
        commands.append(SetSlotCommand(name=slot_name, value=slot_value))
        logger.info(f"[parse_set_slots_payload] 解析槽位: {slot_name}={slot_value}")
    
    return commands


async def understand_node(state: "MessageProcessingState") -> Dict[str, Any]:
    """理解节点：生成命令并处理。
    
    该节点执行以下步骤：
    1. 直接处理按钮发送的 /Select 和 /SetSlots payload
    2. 将用户输入封装为 UserMessage 并更新 tracker
    3. 调用 LLMCommandGenerator 生成命令
    4. 调用 CommandProcessor 处理命令
    
    Args:
        state: 当前图状态
        
    Returns:
        状态更新字典
    """
    tracker = state["tracker"]
    input_message = state["input_message"]
    metadata = state.get("metadata", {})
    domain = state.get("domain")
    flows = state.get("flows")
    
    command_generator = state.get("_command_generator")
    command_processor = state.get("_command_processor")
    
    logger.info(f"[understand_node] 处理消息: {input_message[:50]}...")
    
    # 从历史消息选择查询项时，流程可能已经结束。
    payload = input_message.strip()
    commands: List["Command"] = []
    feedback = None
    if payload.startswith("/Select("):
        selection = re.fullmatch(r"/Select\(([\w-]+),\s*(\w+)=([\w-]+)\)", payload)
        feedback = "这个选项当前无法使用，请重新发起对应操作。"
        if selection and flows and command_processor:
            flow_id, slot_name, value = selection.groups()
            flow = flows.get_flow(flow_id)
            if flow and (flow.metadata or {}).get("repeatable_selection") == slot_name:
                can_start = tracker.dialogue_stack.is_empty()
                frame = tracker.dialogue_stack.top_flow_frame()
                is_collecting = frame and frame.flow_id == flow_id and frame.slot_to_collect == slot_name
                if can_start or is_collecting:
                    if can_start:
                        commands.append(StartFlowCommand(flow=flow_id))
                    commands.append(SetSlotCommand(name=slot_name, value=value))
                    feedback = None
                else:
                    feedback = "请先完成当前操作，再选择这条查询。"
    elif payload.startswith("/SetSlots("):
        commands = parse_set_slots_payload(payload)

    if feedback or (commands and command_processor):
        tracker.update_with_message(UserMessage(
            text=input_message,
            sender_id=tracker.sender_id,
            metadata={"payload": True, **metadata},
        ))
        if feedback:
            response = {"text": feedback}
            tracker.add_bot_message(BotMessage(text=feedback, data=response))
            return {
                "tracker": tracker,
                "final_responses": [response],
                "process_result": ProcessResult(next_action=ACTION_LISTEN),
                "node_history": state.get("node_history", []) + ["understand"],
            }
        return {
            "tracker": tracker,
            "current_commands": None,
            "process_result": command_processor.process(commands, tracker),
            "node_history": state.get("node_history", []) + ["understand"],
        }
    
    # 2. 创建用户消息并更新 tracker
    user_message = UserMessage(
        text=input_message,
        sender_id=tracker.sender_id,
        metadata=metadata,
    )
    tracker.update_with_message(user_message)
    
    # 初始化结果
    current_commands = None
    events = []
    process_result = None
    
    try:
        # 2. 使用命令生成器生成命令
        if command_generator:
            flows_list = flows.flows if flows else []
            generation_result = await command_generator.generate(
                tracker, domain, flows_list
            )
            current_commands = generation_result
            
            logger.warning(
                f"[understand_node] 生成了 {len(generation_result.commands)} 个命令: "
                f"{[str(c) for c in generation_result.commands]}"
            )
            
            # 3. 使用命令处理器处理命令
            if generation_result.commands and command_processor:
                process_result = command_processor.process(
                    generation_result.commands, tracker
                )
                events = process_result.events
                
                logger.info(
                    f"[understand_node] 处理了 {process_result.commands_executed} 个命令, "
                    f"产生 {len(events)} 个事件, "
                    f"下一动作: {process_result.next_action}"
                )
        else:
            logger.warning("[understand_node] 未配置命令生成器，跳过命令生成")
            
    except Exception as e:
        logger.error(f"[understand_node] 处理失败: {e}")
        return {
            "tracker": tracker,
            "current_commands": None,
            "error": str(e),
            "node_history": state.get("node_history", []) + ["understand"],
        }
    
    return {
        "tracker": tracker,
        "current_commands": current_commands,
        "process_result": process_result,
        "node_history": state.get("node_history", []) + ["understand"],
    }


# 导出
__all__ = ["understand_node"]
