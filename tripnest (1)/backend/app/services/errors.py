class BookingError(Exception):
    """Base class. `status` is the HTTP status the API should return."""

    status = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidRequest(BookingError):
    status = 422


class NotFound(BookingError):
    status = 404


class SoldOut(BookingError):
    status = 409


class Conflict(BookingError):
    status = 409
