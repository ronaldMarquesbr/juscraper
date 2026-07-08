from getpass import getpass
from pathlib import Path
import sys

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from repositories.user_repository import UserRepository  # noqa: E402


load_dotenv(ROOT_DIR / ".env")


def main():
    repo = UserRepository()

    name = input("Nome do admin: ").strip()
    email = input("E-mail do admin: ").strip()
    password = getpass("Senha do admin: ").strip()

    if not name or not email or not password:
        print("Nome, e-mail e senha são obrigatórios.")
        return

    existing_user = repo.get_by_email(email)

    if existing_user:
        print("Já existe um usuário com esse e-mail.")
        return

    user = repo.create_user(
        name=name,
        email=email,
        password=password,
        role="ADMIN",
        lawyer_id=None,
        active=True,
    )

    print("Usuário administrador criado com sucesso:")
    print(user)


if __name__ == "__main__":
    main()
