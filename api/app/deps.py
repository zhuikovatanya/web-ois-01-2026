from typing import Annotated

from fastapi import Depends

from app.clock import Clock, utc_now
from app.db import SessionDep
from app.services.accounts import AccountService
from app.services.events import EventService
from app.services.registrations import RegistrationService
from app.uow import UnitOfWork


def get_uow(session: SessionDep) -> UnitOfWork:
    return UnitOfWork(session)


def get_clock() -> Clock:
    return utc_now


UowDep = Annotated[UnitOfWork, Depends(get_uow)]
ClockDep = Annotated[Clock, Depends(get_clock)]


def get_event_service(uow: UowDep, now: ClockDep) -> EventService:
    return EventService(uow, now)


def get_registration_service(uow: UowDep, now: ClockDep) -> RegistrationService:
    return RegistrationService(uow, now)


def get_account_service(uow: UowDep) -> AccountService:
    return AccountService(uow)


EventServiceDep = Annotated[EventService, Depends(get_event_service)]
RegistrationServiceDep = Annotated[RegistrationService, Depends(get_registration_service)]
AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]
