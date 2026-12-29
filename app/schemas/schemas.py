from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    customer_id: str | None = None
    order_id: str | None = None
    verification_detail: str | None = None


class SourceReference(BaseModel):
    document_name: str
    excerpt: str


class ChatResponse(BaseModel):
    conversation_id: str
    message: str
    sentiment: str
    sources: list[SourceReference] = []
    ticket_id: str | None = None
    escalated: bool = False


class ConversationCreate(BaseModel):
    customer_id: str | None = None


class TicketCreate(BaseModel):
    conversation_id: str
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=5000)
    category: str = "Other"
    priority: str = "Medium"
    escalation_reason: str | None = None


class TicketUpdate(BaseModel):
    status: str
    assigned_to: str | None = None
    note: str | None = None


class OrderLookupRequest(BaseModel):
    order_id: str = Field(min_length=3, max_length=32)
    customer_id: str = Field(min_length=1, max_length=64)


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class StaffUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    role: Literal["administrator", "support_agent"]


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    username: str
    role: Literal["administrator", "support_agent"]

