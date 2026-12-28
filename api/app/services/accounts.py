from app.models import User
from app.security import hash_password
from app.uow import UnitOfWork


class AccountService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def register_student(self, *, email: str, full_name: str, password: str) -> User:
        # Публичная регистрация всегда создаёт студента.
        user = User(email=email.strip(), full_name=full_name, role="student",
                    password_hash=hash_password(password))
        self.uow.session.add(user)
        self.uow.commit()
        return user
