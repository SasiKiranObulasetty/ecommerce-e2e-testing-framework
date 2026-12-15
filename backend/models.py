"""Pydantic v2 request and response models for the E-Commerce Store API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HealthOut(BaseModel):
    status: str
    service: str
    products_seeded: int
    coupons_seeded: int


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address format")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserPublic(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    category: str
    description: str
    price: float
    stock: int
    image_emoji: str


class CatalogResponse(BaseModel):
    items: list[ProductOut]
    total: int
    categories: list[str]


class CartItemAdd(BaseModel):
    product_id: int = Field(..., ge=1)
    quantity: int = Field(1, ge=1, le=100)


class CartItemUpdate(BaseModel):
    quantity: int = Field(..., ge=0, le=100)


class CartCouponApply(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class CartItemOut(BaseModel):
    product_id: int
    sku: str
    name: str
    category: str
    image_emoji: str
    unit_price: float
    quantity: int
    stock_available: int
    line_total: float


class CartOut(BaseModel):
    items: list[CartItemOut]
    item_count: int
    coupon_code: Optional[str] = None
    subtotal: float
    discount_amount: float
    shipping_amount: float
    tax_amount: float
    total_amount: float
    free_shipping_threshold: float


class CouponValidateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    subtotal: float = Field(..., ge=0)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class CouponOut(BaseModel):
    code: str
    discount_type: Literal["percent", "fixed"]
    discount_value: float
    min_subtotal: float
    max_discount: Optional[float] = None
    discount_amount: float
    valid: bool


class CheckoutRequest(BaseModel):
    shipping_name: str = Field(..., min_length=2, max_length=100)
    shipping_address: str = Field(..., min_length=5, max_length=240)
    payment_last4: str = Field(..., pattern=r"^\d{4}$")

    @field_validator("shipping_name", "shipping_address")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned


class OrderItemOut(BaseModel):
    product_id: int
    sku: str
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


class OrderOut(BaseModel):
    id: int
    order_number: str
    user_id: int
    status: str
    coupon_code: Optional[str] = None
    subtotal: float
    discount_amount: float
    shipping_amount: float
    tax_amount: float
    total_amount: float
    shipping_name: str
    shipping_address: str
    payment_last4: str
    created_at: str
    items: list[OrderItemOut]


class OrderListOut(BaseModel):
    orders: list[OrderOut]
    total: int
