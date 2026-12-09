# -*- coding: utf-8 -*-
"""电商示例的售后申请动作。"""

import logging
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from support_assistant.agent.actions import Action, ActionResult

logger = logging.getLogger(__name__)

ELIGIBLE_ORDER_STATUSES = ("已签收", "已完成")
POSTSALE_WINDOW = timedelta(days=7)
POSTSALE_TYPE_LABELS = {"退款": "退款", "退货": "退货退款", "换货": "换货"}


def _order_for_application(session: Session, tracker: Any, *, for_update: bool = False):
    from actions.db_table_class import OrderInfo

    order_query = select(OrderInfo).where(
        OrderInfo.order_id == tracker.get_slot("postsale_order_id"),
        OrderInfo.user_id == (tracker.get_slot("user_id") or "1001"),
    )
    if for_update:
        order_query = order_query.with_for_update()
    return session.scalars(order_query).one_or_none()


def _eligibility_error(order, cutoff: datetime) -> Optional[str]:
    if order is None:
        return "未找到您要申请售后的订单。"
    if order.order_status == "售后中":
        return "该订单已有售后申请在处理，请勿重复提交。"
    if order.order_status not in ELIGIBLE_ORDER_STATUSES:
        return "该订单当前状态不支持售后申请，请在签收后再申请。"
    if (order.delivered_time or order.create_time) < cutoff:
        return "该订单已超过 7 天售后期限。"
    if not order.order_detail:
        return "该订单缺少商品明细，暂时无法申请售后。"
    return None


class ActionAskOrderIdAfterDelivered(Action):
    @property
    def name(self) -> str:
        return "action_ask_order_id_after_delivered"

    async def run(self, tracker: Any, domain: Optional[Any] = None, **kwargs: Any) -> ActionResult:
        from actions.db import SessionLocal
        from actions.db_table_class import OrderInfo

        result = ActionResult()
        cutoff = datetime.now() - POSTSALE_WINDOW
        orders = select(OrderInfo).options(selectinload(OrderInfo.order_detail)).where(
            OrderInfo.user_id == (tracker.get_slot("user_id") or "1001"),
            OrderInfo.order_status.in_(ELIGIBLE_ORDER_STATUSES),
            func.coalesce(OrderInfo.delivered_time, OrderInfo.create_time) >= cutoff,
            OrderInfo.order_detail.any(),
        ).order_by(OrderInfo.create_time.desc())

        try:
            with SessionLocal() as session:
                buttons = []
                for order in session.scalars(orders):
                    items = "、".join(
                        f"{detail.sku_name} × {detail.sku_count}"
                        for detail in order.order_detail[:2]
                    )
                    buttons.append({
                        "title": f"{order.order_id} · {items}",
                        "payload": f"/SetSlots(postsale_order_id={order.order_id})",
                    })
                if buttons:
                    result.add_response("请选择要申请售后的订单。", buttons=buttons)
                else:
                    result.add_response("您暂时没有符合售后条件的订单。")
                    if tracker.active_flow == "apply_postsale":
                        tracker.end_flow()
        except Exception:
            logger.exception("查询售后订单失败")
            result.add_response("查询售后订单时出错，请稍后重试。")
        return result


class ActionCheckPostsaleEligible(Action):
    @property
    def name(self) -> str:
        return "action_check_postsale_eligible"

    async def run(self, tracker: Any, domain: Optional[Any] = None, **kwargs: Any) -> ActionResult:
        from actions.db import SessionLocal

        result = ActionResult()
        tracker.set_slot("postsale_eligible", False)
        try:
            with SessionLocal() as session:
                order = _order_for_application(session, tracker)
                error = _eligibility_error(order, datetime.now() - POSTSALE_WINDOW)
                if error:
                    result.add_response(error)
                else:
                    tracker.set_slot("postsale_eligible", True)
        except Exception:
            logger.exception("检查售后资格失败")
            result.add_response("检查售后资格时出错，请稍后重试。")
        return result


class ActionAskPostsaleReason(Action):
    @property
    def name(self) -> str:
        return "action_ask_postsale_reason"

    async def run(self, tracker: Any, domain: Optional[Any] = None, **kwargs: Any) -> ActionResult:
        from actions.db import SessionLocal
        from actions.db_table_class import PostsaleReason, SkuInfo

        result = ActionResult()
        try:
            with SessionLocal() as session:
                order = _order_for_application(session, tracker)
                if order and order.order_detail:
                    sku_ids = [detail.sku_id for detail in order.order_detail]
                    categories = select(SkuInfo.sku_category).where(SkuInfo.sku_id.in_(sku_ids))
                    reasons = session.scalars(select(PostsaleReason.postsale_reason).where(
                        or_(
                            PostsaleReason.product_category.in_(categories),
                            PostsaleReason.product_category.is_(None),
                        ),
                    )).all()
                    if reasons:
                        options = "\n".join(f"{index}. {reason}" for index, reason in enumerate(reasons, 1))
                        result.add_response("请填写售后原因，可参考以下选项：\n" + options)
                        return result
        except Exception:
            logger.exception("查询售后原因失败")
        result.add_response("请输入售后原因。")
        return result


class ActionApplyPostsale(Action):
    @property
    def name(self) -> str:
        return "action_apply_postsale"

    async def run(self, tracker: Any, domain: Optional[Any] = None, **kwargs: Any) -> ActionResult:
        from actions.db import SessionLocal
        from actions.db_table_class import Postsale

        result = ActionResult()
        order_id = tracker.get_slot("postsale_order_id")
        postsale_type = tracker.get_slot("postsale_type")
        reason = (tracker.get_slot("postsale_reason") or "").strip()
        if not order_id or postsale_type not in POSTSALE_TYPE_LABELS or not 1 <= len(reason) <= 500:
            result.add_response("请重新申请，并提供有效的订单、售后类型和 1 至 500 字的原因。")
            return result

        try:
            with SessionLocal() as session:
                # 锁定订单后再次核验，以免重复提交或订单在对话期间发生变化。
                order = _order_for_application(session, tracker, for_update=True)
                now = datetime.now()
                error = _eligibility_error(order, now - POSTSALE_WINDOW)
                if error:
                    result.add_response(error)
                    return result

                applications = [
                    Postsale(
                        postsale_id="pts" + uuid4().hex[:16],
                        create_time=now,
                        order_detail_id=detail.order_detail_id,
                        postsale_reason=reason,
                        postsale_status="审核中",
                        receive_id=order.receive_id,
                        refund_amount=detail.final_amount if postsale_type != "换货" else None,
                        postsale_type=postsale_type,
                    )
                    for detail in order.order_detail
                ]
                session.add_all(applications)
                order.order_status = "售后中"
                session.commit()

            type_label = POSTSALE_TYPE_LABELS[postsale_type]
            result.add_response(
                f"您的{type_label}申请已提交，当前状态为审核中。\n\n"
                f"订单号：{order_id}\n"
                f"申请原因：{reason}"
            )
        except Exception:
            logger.exception("提交售后申请失败")
            result.add_response("提交申请时出错，请稍后重试。")

        return result

