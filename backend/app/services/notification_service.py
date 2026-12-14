from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.models.notification import Notification
from app.schemas.user import Account as AccountResponse


def create_notification(
    db: Session,
    *,
    target_role: str,
    target_client_id: str | None,
    event_type: str,
    order_id: str,
    message: str,
) -> None:
    """Append an order-status notification inside the caller's transaction."""
    db.add(
        Notification(
            target_role=target_role,
            target_client_id=target_client_id,
            event_type=event_type,
            order_id=order_id,
            message=message,
        )
    )


def _target_filters(account: AccountResponse) -> list:
    if account.role == "admin":
        return [Notification.target_role == "admin"]
    return [
        Notification.target_role == "user",
        Notification.target_client_id == account.client_id,
    ]


def list_notifications(db: Session, account: AccountResponse, limit: int = 20) -> dict:
    filters = _target_filters(account)
    unread_count = db.scalar(
        select(func.count(Notification.notification_id)).where(
            *filters, Notification.is_read.is_(False)
        )
    ) or 0
    rows = db.scalars(
        select(Notification)
        .where(*filters)
        .order_by(Notification.notification_id.desc())
        .limit(limit)
    ).all()
    return {
        "unread_count": int(unread_count),
        "items": [
            {
                "notification_id": row.notification_id,
                "event_type": row.event_type,
                "order_id": row.order_id,
                "message": row.message,
                "is_read": bool(row.is_read),
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }


def mark_notifications_read(
    sessions: sessionmaker,
    account: AccountResponse,
    notification_id: int | None = None,
) -> dict:
    filters = _target_filters(account)
    if notification_id is not None:
        filters.append(Notification.notification_id == notification_id)
    with sessions.begin() as db:
        result = db.execute(
            update(Notification)
            .where(*filters, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        return {"updated": int(result.rowcount or 0)}
