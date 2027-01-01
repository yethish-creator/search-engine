"""Domain errors. Controllers translate these into HTTP responses."""


class DomainNotFoundError(Exception):
    """The company's official website could not be detected."""

    def __init__(self, company: str):
        self.company = company
        super().__init__(f"Could not detect {company}'s website; pass a domain explicitly.")
