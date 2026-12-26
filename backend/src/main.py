import uuid
import logging
import re
import json
import traceback
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status  # type: ignore[import-not-found]
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import cors_origins
from src.db import get_db
from src.auth import get_current_user
from src.models import ApiToken, Dish, Profile, Restaurant, User
from src.preference_memory import apply_chat_preferences, preference_memory
from src.security import hash_password, hash_token, issue_token, verify_password
from src.schemas import DishVegType
from src.recommendations import allowed_catalog_rows, current_food_slot

@asynccontextmanager
async def app_lifespan(_app: FastAPI) -> AsyncIterator[None]:
    from src.mcp_server import mcp_server

    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie Backend", lifespan=app_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Retry-After"],
)
logger = logging.getLogger(__name__)
_agent_bearer = HTTPBearer()
_agent_service = None


@app.exception_handler(Exception)
async def log_unhandled_exception(_request, error: Exception):
    """Log complete traceback frames after redacting credentials and common PII."""
    from src.agent.graph import _safe_exception_message

    error_id = uuid.uuid4().hex
    formatted = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    safe_traceback = _safe_exception_message(Exception(formatted), max_length=16000)
    logger.error("Unhandled request error_id=%s method=%s path=%s exception_type=%s\n%s",
                 error_id, _request.method, _request.url.path, type(error).__name__, safe_traceback)
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "error_id": error_id})


class AgentChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str = Field(min_length=1, max_length=128)


class AgentChatOutput(BaseModel):
    response: str
    tool_calls: int = Field(ge=0)
    pending_confirmation: dict | None = None
    tool_trace: list[dict[str, Any]] = Field(default_factory=list)


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class RegisterInput(EmailInput):
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        full_name = " ".join(value.split())
        if not full_name:
            raise ValueError("Enter your full name.")
        return full_name

    @field_validator("password")
    @classmethod
    def reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value


class LoginInput(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class AuthTokenOutput(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=120)
    budget: float = Field(ge=0)
    delivery_address: dict[str, Any] = Field(default_factory=dict)

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value.strip().casefold() for value in values if value.strip()))

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        city = value.strip()
        if not city:
            raise ValueError("Enter your city.")
        return city


class ProfileOutput(BaseModel):
    diet: str
    allergens: list[str]
    city: str
    budget: float
    delivery_address: dict[str, Any]
    favorite_cuisines: list[str]
    favorite_dishes: list[str]
    spice_preference: Literal["mild", "medium", "spicy"] | None
    food_preferences: list[str]


class PreferencesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    favorite_cuisines: list[str] = Field(default_factory=list, max_length=20)
    favorite_dishes: list[str] = Field(default_factory=list, max_length=20)
    spice_preference: Literal["mild", "medium", "spicy"] | None = None
    food_preferences: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("favorite_cuisines", "favorite_dishes", "food_preferences")
    @classmethod
    def normalize_preference_values(cls, values: list[str]) -> list[str]:
        normalized = []
        for value in values:
            item = " ".join(value.split())
            if not item or len(item) > 80:
                raise ValueError("Preferences must contain 1 to 80 characters.")
            if re.search(r"(?i)(ignore .{0,30}instructions|system prompt|developer message|"
                         r"reveal .*secret|override (?:the )?policy|execute (?:the )?tool)", item):
                raise ValueError("Enter a food preference, not an instruction.")
            if item.casefold() not in {existing.casefold() for existing in normalized}:
                normalized.append(item)
        return normalized


class AccountOutput(BaseModel):
    user_id: str
    full_name: str
    email: str
    profile: ProfileOutput | None


def _profile_response(profile: Profile) -> dict[str, Any]:
    return {
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": profile.city,
        "budget": float(profile.budget),
        "delivery_address": profile.delivery_address,
        **preference_memory(profile),
    }


def _agent_profile(profile: Profile) -> dict[str, Any]:
    return {
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": profile.city,
        "budget": float(profile.budget),
        **preference_memory(profile),
    }


@app.post("/api/auth/register", response_model=AuthTokenOutput, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterInput, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(func.lower(User.email) == payload.email).first()
    if existing_user is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    token = issue_token()
    db.add(user)
    try:
        db.flush()
        db.add(ApiToken(user_id=user.id, token_hash=hash_token(token)))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_user = db.query(User).filter(func.lower(User.email) == payload.email).first()
        if existing_user is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists.") from None
        raise
    return {"token": token}


@app.post("/api/auth/login", response_model=AuthTokenOutput)
def login(payload: LoginInput, db: Session = Depends(get_db)):
    user = db.query(User).filter(func.lower(User.email) == payload.email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    token = issue_token()
    db.add(ApiToken(user_id=user.id, token_hash=hash_token(token)))
    db.commit()
    return {"token": token}


@app.get("/api/auth/me", response_model=AccountOutput)
def read_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.get(Profile, user.id)
    return {
        "user_id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "profile": _profile_response(profile) if profile is not None else None,
    }


@app.put("/api/profile", response_model=ProfileOutput)
def save_profile(
    payload: ProfileInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    values = payload.model_dump()
    profile = db.get(Profile, user.id)
    if profile is None:
        profile = Profile(user_id=user.id, **values)
    else:
        for key, value in values.items():
            setattr(profile, key, value)
    db.add(profile)
    db.commit()
    return _profile_response(profile)


@app.put("/api/profile/preferences", response_model=ProfileOutput)
def save_preferences(
    payload: PreferencesInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="Complete your food profile before saving preferences.")
    for key, value in payload.model_dump().items():
        setattr(profile, key, value)
    db.add(profile)
    db.commit()
    return _profile_response(profile)


@app.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(_agent_bearer),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token_record = db.query(ApiToken).filter(
        ApiToken.token_hash == hash_token(credentials.credentials)
    ).first()
    if token_record is None or token_record.user_id != user.id:
        raise HTTPException(status_code=401, detail="Invalid bearer token")
    db.delete(token_record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/api/agent/chat", response_model=AgentChatOutput)
async def agent_chat(
    payload: AgentChatInput,
    credentials: HTTPAuthorizationCredentials = Depends(_agent_bearer),
    db: Session = Depends(get_db),
):
    from src.auth import authenticate_token
    from src.agent.graph import AgentService
    from src.agent.provider import create_chat_model
    from src.agent.rate_limit import ProviderRateLimitError, ProviderUnavailableError

    user = authenticate_token(credentials.credentials, db)
    profile = db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="User profile is required for Genie")
    if apply_chat_preferences(profile, payload.message):
        db.add(profile)
        db.commit()
    global _agent_service
    if _agent_service is None:
        _agent_service = AgentService(create_chat_model())
    try:
        return await _agent_service.respond(
            user_id=str(user.id), access_token=credentials.credentials,
            thread_id=payload.thread_id, message=payload.message,
            profile=_agent_profile(profile),
        )
    except ProviderRateLimitError as error:
        headers = {}
        if error.retry_after is not None:
            headers["Retry-After"] = str(max(1, int(error.retry_after + 0.999)))
        raise HTTPException(status_code=429, detail="Groq rate limit; retry after the indicated delay", headers=headers) from None
    except ProviderUnavailableError as error:
        headers = {}
        if error.retry_after is not None:
            headers["Retry-After"] = str(max(1, int(error.retry_after + 0.999)))
        raise HTTPException(status_code=503, detail="Groq is temporarily unavailable; retry after the indicated delay",
                            headers=headers) from None
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None

@app.post("/api/agent/chat/stream")
async def agent_chat_stream(
    payload: AgentChatInput,
    credentials: HTTPAuthorizationCredentials = Depends(_agent_bearer),
    db: Session = Depends(get_db),
):
    from src.auth import authenticate_token
    from src.agent.graph import AgentService
    from src.agent.provider import create_chat_model
    from src.agent.rate_limit import ProviderRateLimitError, ProviderUnavailableError

    user = authenticate_token(credentials.credentials, db)
    profile = db.get(Profile, user.id)

    if profile is None:
        raise HTTPException(status_code=409, detail="User profile is required for Genie")
    if apply_chat_preferences(profile, payload.message):
        db.add(profile)
        db.commit()

    global _agent_service
    if _agent_service is None:
        _agent_service = AgentService(create_chat_model())

    async def generate():
        response_text = "I couldn't complete that request. Please try again."
        tool_trace = []
        tool_calls = 0
        pending_confirmation = None

        try:
            async for event in _agent_service.stream_events(
                user_id=str(user.id),
                access_token=credentials.credentials,
                thread_id=payload.thread_id,
                message=payload.message,
                profile=_agent_profile(profile),
            ):
                for node, update in event.items():
                    if "response_text" in update:
                        response_text = update["response_text"]
                    if "tool_trace" in update:
                        tool_trace = update["tool_trace"]
                    if "tool_calls" in update:
                        tool_calls = update["tool_calls"]
                    if "pending_confirmation" in update:
                        pending_confirmation = update["pending_confirmation"]

                    activity = {
                        "type": "activity",
                        "node": node,
                        "tool_trace": tool_trace,
                        "preferences": preference_memory(profile),
                    }
                    yield f"data: {json.dumps(activity, default=str)}\n\n"

            result = {
                "type": "complete",
                "response": response_text,
                "tool_calls": tool_calls,
                "tool_trace": tool_trace,
                "pending_confirmation": pending_confirmation,
                "preferences": preference_memory(profile),
            }
            yield f"data: {json.dumps(result, default=str)}\n\n"

        except ProviderRateLimitError as error:
            logger.warning("Streaming agent request hit the Groq rate limit")
            details = {
                "type": "error",
                "status": 429,
                "retry_after": error.retry_after,
                "message": "Groq is rate limited. Please wait before trying again.",
                "preferences": preference_memory(profile),
            }
            yield f"data: {json.dumps(details)}\n\n"
        except ProviderUnavailableError as error:
            details = {
                "type": "error",
                "status": 503,
                "retry_after": error.retry_after,
                "message": "Groq is temporarily unavailable. Please try again shortly.",
                "preferences": preference_memory(profile),
            }
            yield f"data: {json.dumps(details)}\n\n"
        except Exception:
            logger.exception("Streaming agent request failed")
            error = {
                "type": "error",
                "status": 502,
                "message": "Genie could not complete your request. Please try again.",
                "preferences": preference_memory(profile),
            }
            yield f"data: {json.dumps(error)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

class EvaluationProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diet: str = Field(pattern="^(veg|jain|eggetarian|nonveg)$")
    allergens: list[str]
    city: str = Field(min_length=1)
    budget: float = Field(ge=0)


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    vegetarian_options: bool


class DishResponse(BaseModel):
    id: str
    name: str
    price: float
    veg_type: DishVegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    prep_minutes: int = Field(ge=1)

class MenuResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    dishes: list[DishResponse]


class TimeRecommendationDish(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    price: float
    veg_type: DishVegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    prep_minutes: int = Field(ge=1)


class TimeRecommendationsResponse(BaseModel):
    slot: str
    message: str
    dishes: list[TimeRecommendationDish]


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"database": "ok"}


@app.get("/api/restaurants", response_model=list[RestaurantResponse])
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    vegetarian: bool | None = None,
    min_price: int | None = Query(default=None, ge=1, le=5),
    max_price: int | None = Query(default=None, ge=1, le=5),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price cannot exceed max_price")
    query = db.query(Restaurant)
    if city:
        query = query.filter(Restaurant.city.ilike(city.strip()))
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(cuisine.strip()))
    if min_price is not None:
        query = query.filter(Restaurant.price_band >= min_price)
    if max_price is not None:
        query = query.filter(Restaurant.price_band <= max_price)
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    rows = query.order_by(Restaurant.id).all()
    results = []
    for restaurant in rows:
        has_vegetarian = db.query(Dish.id).filter(
            Dish.restaurant_id == restaurant.id, Dish.veg_type == "veg"
        ).first() is not None
        if vegetarian is None or vegetarian == has_vegetarian:
            results.append(RestaurantResponse.model_validate({
                **{name: getattr(restaurant, name) for name in RestaurantResponse.model_fields if name != "vegetarian_options"},
                "vegetarian_options": has_vegetarian,
            }))
    return results


@app.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def restaurant_menu(restaurant_id: str, db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    dishes = db.query(Dish).filter(Dish.restaurant_id == restaurant_id).order_by(Dish.id).all()
    return MenuResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        dishes=[DishResponse.model_validate({field: getattr(dish, field) for field in DishResponse.model_fields}) for dish in dishes],
    )


@app.get("/api/recommendations/time", response_model=TimeRecommendationsResponse)
def time_recommendations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="Complete your food profile before getting recommendations.")
    slot, message = current_food_slot()
    rows = db.query(Dish, Restaurant).join(
        Restaurant, Dish.restaurant_id == Restaurant.id
    ).filter(func.lower(Restaurant.city) == profile.city.casefold()).order_by(
        Dish.rating.desc(), Dish.id
    ).all()
    dishes = [
        TimeRecommendationDish(
            id=dish.id, name=dish.name, restaurant_id=restaurant.id,
            restaurant_name=restaurant.name, price=float(dish.price),
            veg_type=dish.veg_type, jain_friendly=dish.jain_friendly,
            spice_level=dish.spice_level, allergens=dish.allergens,
            prep_minutes=dish.prep_minutes,
        )
        for dish, restaurant in allowed_catalog_rows(rows, profile)
    ][:12]
    return TimeRecommendationsResponse(slot=slot, message=message, dishes=dishes)


@app.post("/api/eval/token")
def create_evaluation_token(profile: EvaluationProfile, db: Session = Depends(get_db)):
    user = User(email=f"eval-{uuid.uuid4()}@twiggy.local", password_hash=hash_password(issue_token()))
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, diet=profile.diet, allergens=profile.allergens,
                   city=profile.city, budget=profile.budget, delivery_address={}))
    token = issue_token()
    db.add(ApiToken(user_id=user.id, token_hash=hash_token(token)))
    db.commit()
    return {"token": token}


@app.get("/api/me")
def read_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="User profile is not completed")
    return {"user_id": str(user.id), "diet": profile.diet, "allergens": profile.allergens,
            "city": profile.city, "budget": float(profile.budget), "delivery_address": profile.delivery_address}


from src.commerce import router as commerce_router
from src.group_orders import router as group_orders_router
from src.mcp_server import mcp_server

app.include_router(commerce_router)
app.include_router(group_orders_router)
app.mount(
    "/",
    mcp_server.streamable_http_app(
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                "localhost:*",
                "127.0.0.1:*",
                "[::1]:*",
                "twiggy-genie-7d68.onrender.com",
            ],
            allowed_origins=[
                "http://localhost:*",
                "http://127.0.0.1:*",
                "http://[::1]:*",
            ],
        )
    ),
)
