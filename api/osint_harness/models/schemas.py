"""Shared Pydantic models — the contracts all modules code against."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Platform(str, enum.Enum):
    INSTAGRAM = "instagram"
    REDDIT = "reddit"
    TWITTER = "twitter"
    FACEBOOK = "facebook"
    LINKEDIN = "linkedin"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"
    GOOGLE_MAPS = "google_maps"
    OTHER = "other"


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AccountStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    NEEDS_VERIFICATION = "needs_verification"
    RATE_LIMITED = "rate_limited"
    LOGGED_OUT = "logged_out"


class LLMProvider(str, enum.Enum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OPENROUTER = "openrouter"


# ---------------------------------------------------------------------------
# Identity & Accounts
# ---------------------------------------------------------------------------

class Persona(BaseModel):
    first_name: str
    last_name: str
    display_name: str
    bio: str = ""
    date_of_birth: str | None = None
    gender: str | None = None
    location: str | None = None
    interests: list[str] = Field(default_factory=list)


class BrowserProfile(BaseModel):
    user_agent: str | None = None
    locale: str = "en-US"
    timezone: str = "America/New_York"
    proxy: str | None = None
    profile_name: str | None = None


class Identity(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    persona: Persona
    email: str | None = None
    browser_profile: BrowserProfile = Field(default_factory=BrowserProfile)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: datetime | None = None
    notes: str = ""


class Account(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    identity_id: uuid.UUID
    platform: Platform
    username: str
    password: str
    status: AccountStatus = AccountStatus.ACTIVE
    cookies_encrypted: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login_at: datetime | None = None


# ---------------------------------------------------------------------------
# Browser Session (mirrors tabductor session state)
# ---------------------------------------------------------------------------

class BrowserSessionState(BaseModel):
    session_id: str
    status: str
    url: str | None = None
    title: str | None = None
    profile_name: str | None = None
    connected_at: str | None = None
    last_seen_at: str | None = None


class NavigateResult(BaseModel):
    url: str | None = None
    title: str | None = None
    connected: bool = True
    timed_out: bool = False


class RunJsResult(BaseModel):
    success: bool
    result: Any = None
    error: dict[str, Any] | None = None
    logs: list[dict[str, Any]] = Field(default_factory=list)


class ScreenshotResult(BaseModel):
    data: str  # base64


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

class TaskType(str, enum.Enum):
    SIGNUP = "signup"
    LOGIN = "login"
    SCRAPE_PROFILE = "scrape_profile"
    SCRAPE_FOLLOWERS = "scrape_followers"
    SCRAPE_POSTS = "scrape_posts"
    SEARCH_USERS = "search_users"
    REVERSE_IMAGE_SEARCH = "reverse_image_search"
    GEOLOCATE_IMAGE = "geolocate_image"
    USERNAME_ENUM = "username_enum"
    SOCIAL_GRAPH = "social_graph"
    CUSTOM = "custom"


class TaskCreate(BaseModel):
    task_type: TaskType
    params: dict[str, Any] = Field(default_factory=dict)
    identity_id: uuid.UUID | None = None
    investigation_id: uuid.UUID | None = None
    priority: int = 0


class TaskState(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    task_type: TaskType
    status: TaskStatus = TaskStatus.PENDING
    params: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    identity_id: uuid.UUID | None = None
    investigation_id: uuid.UUID | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: datetime | None = None
    completed_at: datetime | None = None


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------

class LLMRequest(BaseModel):
    provider: LLMProvider = LLMProvider.ANTHROPIC
    model: str
    messages: list[dict[str, Any]]
    max_tokens: int = 4096
    temperature: float = 0.0
    system: str | None = None


class LLMResponse(BaseModel):
    content: str
    model: str
    provider: LLMProvider
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    duration_ms: int = 0


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

class AuditEntry(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    action: str
    task_id: uuid.UUID | None = None
    identity_id: uuid.UUID | None = None
    target_url: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    llm_calls: list[LLMResponse] = Field(default_factory=list)
    duration_ms: int = 0


# ---------------------------------------------------------------------------
# Collected OSINT data
# ---------------------------------------------------------------------------

class SocialProfile(BaseModel):
    platform: Platform
    username: str
    display_name: str | None = None
    bio: str | None = None
    follower_count: int | None = None
    following_count: int | None = None
    post_count: int | None = None
    profile_url: str | None = None
    avatar_url: str | None = None
    is_verified: bool = False
    is_private: bool = False
    raw_data: dict[str, Any] = Field(default_factory=dict)
    scraped_at: datetime = Field(default_factory=datetime.utcnow)


class SocialRelationship(BaseModel):
    source_platform: Platform
    source_username: str
    target_platform: Platform
    target_username: str
    relationship_type: str  # "follows", "followed_by", "mutual"
    discovered_at: datetime = Field(default_factory=datetime.utcnow)


class GeoLocation(BaseModel):
    latitude: float
    longitude: float
    address: str | None = None
    confidence: float = 0.0
    source: str = ""  # "exif", "visual_match", "text_mention"


# ---------------------------------------------------------------------------
# Email (mailboxes client)
# ---------------------------------------------------------------------------

class EmailMessage(BaseModel):
    id: int
    to_user: str
    to_domain: str
    from_addr: str
    subject: str
    received_at: str
    body: str | None = None


# ---------------------------------------------------------------------------
# API request/response wrappers
# ---------------------------------------------------------------------------

class IdentityCreate(BaseModel):
    persona: Persona
    browser_profile: BrowserProfile = Field(default_factory=BrowserProfile)
    auto_create_email: bool = True
    notes: str = ""


class InvestigationCreate(BaseModel):
    name: str
    description: str = ""


class Investigation(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str
    description: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
