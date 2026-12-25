import math
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, status, HTTPException, Response, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.schemas import ErrorResponse, UserRead, RegisterRequest, LoginRequest
from app.db import SessionDep, violated_constraint
from app.models import User, AuthSession, LoginAttempt
from app.security import (
    hash_password,
    verify_password,
    new_session_token,
    token_digest,
    SESSION_TTL, SESSION_COOKIE, COOKIE_SECURE
)

router = APIRouter(prefix="/api/auth", tags=["Вход"])

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Не выполнен вход"}}

ATTEMPT_LIMIT = 5                      # неудачных попыток подряд
ATTEMPT_WINDOW = timedelta(minutes=15)  # за какой период они считаются


class PasswordChangeRequest(BaseModel):
    old_password: str = Field(examples=["old password 123"])
    new_password: str = Field(min_length=15, max_length=128, examples=["new correct password"])


def login_block_minutes(session: Session, email: str, now: datetime) -> int | None:
    """Сколько минут ждать до новой попытки, если лимит исчерпан. None, если попытка разрешена.

    Лимит считается по неудачным попыткам за последние 15 минут. Успешный вход их не сбрасывает.
    """
    attempts = session.scalars(
        select(LoginAttempt.attempted_at)
        .where(LoginAttempt.email == email, LoginAttempt.attempted_at > now - ATTEMPT_WINDOW)
        .order_by(LoginAttempt.attempted_at)
    ).all()
    if len(attempts) < ATTEMPT_LIMIT:
        return None
    # Лимит снимется, когда самая старая из «лишних» попыток выйдет из окна.
    unlock_at = attempts[len(attempts) - ATTEMPT_LIMIT] + ATTEMPT_WINDOW
    return max(1, math.ceil((unlock_at - now).total_seconds() / 60))


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse, "description": "Email уже зарегистрирован"}},
    summary="Регистрация студента",
)
def register(payload: RegisterRequest, session: SessionDep):
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "users_email_key":
            raise HTTPException(status.HTTP_409_CONFLICT, "Этот email уже зарегистрирован") from exc
        raise
    return user


@router.post(
    "/login",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse, "description": "Неверный логин или пароль"},
        429: {"model": ErrorResponse, "description": "Слишком много неудачных попыток за 15 минут"},
    },
    summary="Вход",
)
def login(payload: LoginRequest, response: Response, session: SessionDep):
    email = payload.email.strip().lower()
    now = datetime.now(timezone.utc)

    # Проверка лимита идёт до проверки пароля: шестая попытка отказывается, даже с верным паролем.
    minutes = login_block_minutes(session, email, now)
    if minutes is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком много попыток, попробуйте через {minutes} минут",
        )

    user = session.scalars(select(User).where(func.lower(User.email) == email)).first()
    if not verify_password(user.password_hash if user else None, payload.password):
        session.add(LoginAttempt(email=email, attempted_at=now))
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")
    if not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")

    token = new_session_token()
    session.add(
        AuthSession(
            token_hash=token_digest(token),
            user=user,
            expires_at=datetime.now(timezone.utc) + SESSION_TTL,
        )
    )
    session.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )

    return user


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=UNAUTHORIZED,
    summary="Выход"
)
def logout(request: Request, response: Response, user: CurrentUser, session: SessionDep):
    token = request.cookies.get(SESSION_COOKIE, "")
    session.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(token)))
    session.commit()
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=COOKIE_SECURE, samesite="lax")


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **UNAUTHORIZED,
        400: {"model": ErrorResponse, "description": "Старый пароль неверен"},
        422: {"description": "Новый пароль короче 15 символов"},
    },
    summary="Смена пароля",
    description=(
        "Меняет пароль (хеш Argon2) и удаляет все остальные сессии пользователя. "
        "Текущая сессия остаётся рабочей."
    ),
)
def change_password(
        payload: PasswordChangeRequest,
        request: Request,
        user: CurrentUser,
        session: SessionDep,
):
    if not verify_password(user.password_hash, payload.old_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Старый пароль неверен")

    user.password_hash = hash_password(payload.new_password)
    current_digest = token_digest(request.cookies.get(SESSION_COOKIE, ""))
    session.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.token_hash != current_digest,
        )
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead, responses=UNAUTHORIZED, summary="Кто я")
def me(user: CurrentUser):
    return user
