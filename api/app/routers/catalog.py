from fastapi import APIRouter, HTTPException, status

from app import storage
from app.schemas import Club, ClubCreate, ErrorResponse, Room

router = APIRouter(prefix="/api", tags=["Справочники"])

CLUB_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Клуб не найден"}}
NAME_TAKEN = {409: {"model": ErrorResponse, "description": "Клуб с таким названием уже есть"}}


def _name_taken(name: str, except_id: int | None = None) -> bool:
    """Сравнение названий без учёта регистра; сам клуб при переименовании не считается."""
    wanted = name.casefold()
    return any(
        club["name"].casefold() == wanted and club["id"] != except_id
        for club in storage.CLUBS.values()
    )


def _get_club_or_404(club_id: int) -> dict:
    club = storage.CLUBS.get(club_id)
    if club is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клуб не найден")
    return club


@router.get("/clubs", response_model=list[Club], summary="Клубы")
def list_clubs():
    return list(storage.CLUBS.values())


@router.get(
    "/clubs/{club_id}",
    response_model=Club,
    responses=CLUB_NOT_FOUND,
    summary="Один клуб",
)
def get_club(club_id: int):
    return _get_club_or_404(club_id)


@router.post(
    "/clubs",
    response_model=Club,
    status_code=status.HTTP_201_CREATED,
    responses={**NAME_TAKEN},
    summary="Создать клуб",
    description="Название от 2 до 100 символов; пробелы по краям обрезаются. Регистр не важен для уникальности.",
)
def create_club(payload: ClubCreate):
    if _name_taken(payload.name):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Клуб «{payload.name}» уже есть")
    club = {"id": storage.next_club_id(), "name": payload.name}
    storage.CLUBS[club["id"]] = club
    return club


@router.patch(
    "/clubs/{club_id}",
    response_model=Club,
    responses={**CLUB_NOT_FOUND, **NAME_TAKEN},
    summary="Переименовать клуб",
)
def rename_club(club_id: int, payload: ClubCreate):
    club = _get_club_or_404(club_id)
    if _name_taken(payload.name, except_id=club_id):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Клуб «{payload.name}» уже есть")
    club["name"] = payload.name
    return club


@router.delete(
    "/clubs/{club_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **CLUB_NOT_FOUND,
        409: {"model": ErrorResponse, "description": "У клуба есть мероприятия"},
    },
    summary="Удалить клуб",
    description="Клуб с мероприятиями не удаляется: сначала удалите или перенесите мероприятия.",
)
def delete_club(club_id: int):
    _get_club_or_404(club_id)
    events_count = sum(1 for event in storage.EVENTS.values() if event["club_id"] == club_id)
    if events_count:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"У клуба есть мероприятия: {events_count}",
        )
    del storage.CLUBS[club_id]


@router.get("/rooms", response_model=list[Room], summary="Аудитории")
def list_rooms():
    return list(storage.ROOMS.values())
