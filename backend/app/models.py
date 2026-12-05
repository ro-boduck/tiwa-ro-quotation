from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MasterItem(Base):
    __tablename__ = "master_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sku_code: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    category_code: Mapped[str] = mapped_column(String(64), index=True)
    category_name: Mapped[str] = mapped_column(String(200))
    section_type: Mapped[str] = mapped_column(String(32), default="RO_MAIN")
    standard_name: Mapped[str] = mapped_column(String(400), index=True)
    aliases_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    unit: Mapped[str] = mapped_column(String(32), default="pcs")
    specs_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    default_shipping_cost: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(16), default="IDR")
    fx_rate_idr: Mapped[float] = mapped_column(Float, default=1.0)
    price_source: Mapped[str] = mapped_column(String(64), default="HISTORICAL_HPP")
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    price_valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    product_image_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    diagram_symbol_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    child_assemblies: Mapped[list["SubAssembly"]] = relationship(
        "SubAssembly",
        foreign_keys="SubAssembly.parent_item_id",
        back_populates="parent_item",
        cascade="all, delete-orphan",
    )


class SubAssembly(Base):
    __tablename__ = "sub_assemblies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    parent_item_id: Mapped[int] = mapped_column(ForeignKey("master_items.id", ondelete="CASCADE"), index=True)
    child_item_id: Mapped[int] = mapped_column(ForeignKey("master_items.id", ondelete="CASCADE"), index=True)
    qty_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    notes: Mapped[str] = mapped_column(String(300), default="")

    parent_item: Mapped["MasterItem"] = relationship(
        "MasterItem", foreign_keys=[parent_item_id], back_populates="child_assemblies"
    )
    child_item: Mapped["MasterItem"] = relationship("MasterItem", foreign_keys=[child_item_id])


class PriceCache(Base):
    __tablename__ = "price_cache"

    query_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    query_text: Mapped[str] = mapped_column(String(400))
    candidates_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    proposal_no: Mapped[str] = mapped_column(String(120), index=True)
    client_name: Mapped[str] = mapped_column(String(250), index=True)
    attn_name: Mapped[str] = mapped_column(String(250), default="Management")
    project_date: Mapped[str] = mapped_column(String(64), default="")
    system_type: Mapped[str] = mapped_column(String(32), default="BWRO")  # BWRO / SWRO
    capacity_m3_day: Mapped[float] = mapped_column(Float, default=96.0)
    raw_tds_ppm: Mapped[float] = mapped_column(Float, default=2000.0)
    lab_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    projection_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    field_notes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    active_modules_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    pricing_mode: Mapped[str] = mapped_column(String(32), default="TIWA_ACTUAL")  # TIWA_ACTUAL | SDD_STANDARD
    markup_material: Mapped[float] = mapped_column(Float, default=1.8)
    markup_labor: Mapped[float] = mapped_column(Float, default=2.0)
    include_ppn: Mapped[bool] = mapped_column(Boolean, default=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    narrative_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")  # DRAFT | READY | APPROVED
    is_reference: Mapped[bool] = mapped_column(Boolean, default=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    risk_tier: Mapped[str] = mapped_column(String(32), default="MEDIUM")
    data_verified_by_engineer: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    bom_items: Mapped[list["ProjectBomItem"]] = relationship(
        "ProjectBomItem",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectBomItem.sort_order",
    )


class ProjectBomItem(Base):
    __tablename__ = "project_bom_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("master_items.id", ondelete="SET NULL"), nullable=True)
    section_type: Mapped[str] = mapped_column(String(32), default="RO_MAIN")  # RO_MAIN | DISTRIBUTION
    category_code: Mapped[str] = mapped_column(String(64), index=True)
    category_name: Mapped[str] = mapped_column(String(200))
    subgroup: Mapped[str] = mapped_column(String(120), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    item_name: Mapped[str] = mapped_column(String(450))
    specs_note: Mapped[str] = mapped_column(Text, default="")
    qty: Mapped[float] = mapped_column(Float, default=0.0)
    unit: Mapped[str] = mapped_column(String(32), default="pcs")
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    shipping_cost: Mapped[float] = mapped_column(Float, default=0.0)
    power_kw: Mapped[float] = mapped_column(Float, default=0.0)
    formula_note: Mapped[str] = mapped_column(String(200), default="")
    price_status: Mapped[str] = mapped_column(String(32), default="CATALOG")  # CATALOG|MARKETPLACE|STALE|ESTIMATE|NEEDS_MANUAL_QUOTE
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    project: Mapped["Project"] = relationship("Project", back_populates="bom_items")
    master_item: Mapped["MasterItem | None"] = relationship("MasterItem")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), default="ENGINEER")  # ENGINEER | SALES | DIRECTOR | ADMIN | DEVELOPER
    password_hash: Mapped[str] = mapped_column(String(256))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    actor_username: Mapped[str] = mapped_column(String(80), index=True)
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(120), index=True)
    detail_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
