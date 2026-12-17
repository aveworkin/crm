from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    title: str
    message: str
    reminder_at: datetime
    created_at: datetime
    read_at: datetime | None


class UnreadNotificationCount(BaseModel):
    unread_count: int


class NotificationsMarkedRead(BaseModel):
    updated_count: int
