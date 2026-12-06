class DomainError(Exception):
    status: int
    detail: str
